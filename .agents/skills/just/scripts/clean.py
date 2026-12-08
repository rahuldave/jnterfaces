"""Preview or remove completed task workspaces, local branches and stale Git references.

The required just skill carries this implementation so installed projects need
only Git, uv and Python's standard library. Language caches belong to profiles.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import Iterator
import uuid


class CleanError(Exception):
    """An uncertain repository or ownership record that cleanup must preserve."""


class Repository:
    """Read Git state without refreshing the index, and keep cleanup state per repository."""

    def __init__(self, directory: Path) -> None:
        self.root = directory.resolve()
        self.env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0', 'LC_ALL': 'C'}
        self.root = Path(self.git('rev-parse', '--show-toplevel').strip())
        common = self.git('rev-parse', '--git-common-dir').strip()
        self.common = (self.root / common).resolve()
        self.state = self.common / 'jnterfaces-clean.json'
        self.workflow = 'git'
        record = self.root / '.agents/stack.json'
        if record.exists():
            try:
                saved = json.loads(record.read_text())
                self.workflow = ((saved.get('variants') or {}).get('tasker')
                                 or (saved.get('answers') or {}).get('tasker') or 'git')
            except (OSError, ValueError, AttributeError) as exc:
                raise CleanError(f'Cannot read the workflow in {record}: {exc}') from exc
        if (self.root / '.jj').exists() or self.workflow not in {'git', 'gitwt'}:
            raise CleanError('Cleanup needs an adapter for this workflow; the Git adapter will not run')

    def command(self, *args: str) -> subprocess.CompletedProcess[str]:
        """Run an argument vector, without a shell or implicit network access."""
        try:
            return subprocess.run(['git', '-C', str(self.root), *args], env=self.env,
                                  capture_output=True, text=True, errors='surrogateescape', timeout=60)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CleanError(f'Git could not run: {exc}') from exc

    def git(self, *args: str) -> str:
        """Return Git output, treating an error as uncertainty rather than empty state."""
        result = self.command(*args)
        if result.returncode:
            raise CleanError(result.stderr.strip() or f'git {args[0]} failed')
        return result.stdout

    def oid(self, ref: str) -> str | None:
        """Resolve a commit, including a base supplied by the caller."""
        result = self.command('rev-parse', '--verify', '--end-of-options', f'{ref}^{{commit}}')
        return result.stdout.strip() if result.returncode == 0 else None

    def base(self, given: str | None = None) -> str:
        """Find the intended integration branch; never use a topic's upstream as proof."""
        if given:
            if not self.oid(given):
                raise CleanError(f'Cannot resolve the base {given}')
            ref = self.git('rev-parse', '--symbolic-full-name', '--verify', '--end-of-options', given).strip()
            if not ref.startswith(('refs/heads/', 'refs/remotes/')):
                raise CleanError('The base must name a local or remote tracking branch')
            return ref
        symbolic = self.command('symbolic-ref', '--quiet', 'refs/remotes/origin/HEAD')
        candidates = [symbolic.stdout.strip()] if symbolic.returncode == 0 else []
        candidates += ['refs/remotes/origin/main', 'refs/heads/main',
                       'refs/remotes/origin/master', 'refs/heads/master']
        for ref in candidates:
            if self.oid(ref):
                return ref
        raise CleanError('No integration branch is known; use --base to name it')

    def ancestor(self, head: str, base: str) -> bool:
        """Require ancestry; uncertain squash merges keep their branch and workspace."""
        result = self.command('merge-base', '--is-ancestor', head, base)
        if result.returncode not in {0, 1}:
            raise CleanError(result.stderr.strip() or 'Cannot check integration')
        return result.returncode == 0

    def worktrees(self) -> list[dict]:
        """Parse NUL-delimited records, including paths that contain spaces or newlines."""
        found: list[dict] = []
        for field in self.git('worktree', 'list', '--porcelain', '-z').split('\0'):
            key, _, value = field.partition(' ')
            if key == 'worktree':
                found.append({'path': value})
            elif key and found:
                found[-1][key] = value if value else True
        return found

    def records(self) -> dict:
        """Read the ownership ledger; malformed or linked ledgers stop the operation."""
        if self.state.is_symlink():
            raise CleanError('The cleanup ledger is a symbolic link; it stays untouched')
        if not self.state.exists():
            return {}
        try:
            data = json.loads(self.state.read_text())
            records = data['records']
            if data.get('version') != 1 or not isinstance(records, dict):
                raise ValueError('unsupported ledger format')
            for name, record in records.items():
                if (not isinstance(name, str) or not isinstance(record, dict)
                        or not isinstance(record.get('owner'), str)
                        or not isinstance(record.get('base'), str)
                        or record.get('state') not in {'active', 'finished', 'removed'}):
                    raise ValueError('invalid task record')
                if record['state'] == 'finished':
                    if (not re.fullmatch(r'[0-9a-f]{40,64}', str(record.get('head', '')))
                            or not isinstance(record.get('finished'), (int, float))
                            or not math.isfinite(record['finished'])
                            or not isinstance(record.get('reflog'), str)):
                        raise ValueError('invalid finished task record')
                if record.get('worktree') is not None and (
                        not isinstance(record['worktree'], str) or not Path(record['worktree']).is_absolute()):
                    raise ValueError('invalid workspace path')
            return records
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise CleanError(f'Cannot read the cleanup ledger: {exc}') from exc

    def save(self, records: dict) -> None:
        """Replace one local ledger atomically, preserving completed commit IDs for inspection."""
        if self.state.is_symlink():
            raise CleanError('The cleanup ledger became a symbolic link')
        with tempfile.NamedTemporaryFile('w', dir=self.common, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump({'version': 1, 'records': records}, handle, indent=2)
            handle.write('\n')
        try:
            os.replace(temporary, self.state)
        finally:
            temporary.unlink(missing_ok=True)

    def reflog(self, branch: str) -> str:
        """Detect commits, resets and branch reuse after a task was marked finished."""
        name = self.git('rev-parse', '--git-path', f'logs/refs/heads/{branch}').strip()
        path = self.root / name
        if not path.is_file() or path.is_symlink():
            raise CleanError('The branch has no ordinary reflog to verify its identity')
        stat = path.stat()
        return hashlib.sha256(path.read_bytes() + str(stat.st_mtime_ns).encode()).hexdigest()

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Serialize cleanup writers without leaving a stale lock after a process exits."""
        import fcntl
        path = self.common / 'jnterfaces-clean.lock'
        flags = os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0)
        try:
            fd = os.open(path, flags, 0o600)
        except OSError as exc:
            raise CleanError(f'Cannot open the cleanup lock: {exc}') from exc
        with os.fdopen(fd, 'w') as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise CleanError('Another cleanup writer is running') from exc
            yield


def protected(branch: str, trees: list[dict]) -> bool:
    """Keep integration branches and the primary checkout's branch."""
    primary = trees[0].get('branch', '').removeprefix('refs/heads/') if trees else ''
    return branch in {'main', 'master', 'develop', primary} or branch.startswith('release/')


def integration_branch(repo: Repository, base: str) -> str:
    """Protect a custom integration branch, including the local name of a remote base."""
    ref = repo.git('rev-parse', '--symbolic-full-name', '--verify', '--end-of-options', base).strip()
    if ref.startswith('refs/heads/'):
        return ref.removeprefix('refs/heads/')
    if ref.startswith('refs/remotes/'):
        return ref.split('/', 3)[3]
    return ''


def track(repo: Repository, args: argparse.Namespace) -> None:
    """Register a task branch, and optionally its Git worktree, before development."""
    branch = args.branch or repo.git('symbolic-ref', '--short', 'HEAD').strip()
    if (not re.fullmatch(r'[A-Za-z0-9_./-]+', branch)
            or repo.command('check-ref-format', '--branch', branch).returncode):
        raise CleanError('Use an ordinary local branch name')
    trees = repo.worktrees()
    base = repo.base(args.base)
    if (branch in {'main', 'master', 'develop'} or branch.startswith('release/')
            or branch == integration_branch(repo, base)
            or not repo.oid(f'refs/heads/{branch}')):
        raise CleanError('Register an existing task branch, rather than an integration branch')
    records = repo.records()
    old = records.get(branch)
    if old and old['state'] != 'removed' and old['owner'] != args.owner:
        raise CleanError('Another task owns this branch')
    path = str(Path(args.worktree).resolve()) if args.worktree else None
    if path:
        tree = next((item for item in trees if Path(item['path']).resolve() == Path(path)), None)
        if not tree or tree.get('branch') != f'refs/heads/{branch}' or tree == trees[0]:
            raise CleanError('Register a secondary Git worktree on the task branch')
    if args.parent and not repo.oid(f'refs/heads/{args.parent}'):
        raise CleanError('The parent must be an existing local branch')
    records[branch] = {'owner': args.owner, 'base': base, 'state': 'active',
                       'worktree': path, 'parent': args.parent, 'started': time.time()}
    repo.save(records)
    emit({'part': 'clean-track', 'path': branch, 'action': 'record', 'reason': 'task ownership registered'}, args.json)


def finish(repo: Repository, args: argparse.Namespace) -> None:
    """Mark one owner's recorded branches finished, without deleting any workspace."""
    records = repo.records()
    owned = [(branch, item) for branch, item in records.items()
             if item['owner'] == args.owner and item['state'] != 'removed']
    if not owned:
        raise CleanError('No registered task has this owner')
    for branch, item in owned:
        head = repo.oid(f'refs/heads/{branch}')
        if not head:
            raise CleanError(f'The registered branch {branch} is gone')
        item.update(state='finished', head=head, finished=time.time(), reflog=repo.reflog(branch))
    repo.save(records)
    for branch, _ in owned:
        emit({'part': 'clean-finish', 'path': branch, 'action': 'record', 'reason': 'task marked finished'}, args.json)


def task_reason(repo: Repository, branch: str, item: dict | None, args: argparse.Namespace,
                records: dict, trees: list[dict]) -> str | None:
    """Explain why a local branch and its workspace must stay."""
    if protected(branch, trees):
        return 'integration or primary branch'
    if not re.fullmatch(r'[A-Za-z0-9_./-]+', branch):
        return 'branch name needs a workflow adapter'
    if not item:
        return 'no ownership record; register it explicitly before cleanup'
    base = repo.base(args.base or item['base'])
    if branch == integration_branch(repo, base):
        return 'intended integration branch'
    if item['state'] != 'finished':
        return 'task is active or this branch name has already been retired'
    if any(other != branch and record.get('parent') == branch and record['state'] != 'removed'
           for other, record in records.items()):
        return 'another registered branch depends on it'
    if time.time() - item['finished'] < args.min_age * 3600:
        return 'task finished too recently'
    head = repo.oid(f'refs/heads/{branch}')
    if head != item['head'] or repo.reflog(branch) != item['reflog']:
        return 'branch changed after the task finished'
    if not repo.ancestor(head, base):
        return 'not proven integrated into the intended base; squash merges need separate review'
    if repo.git('stash', 'list', '--format=%gd').strip():
        return 'repository has a stash'
    return None


def workspace_reason(repo: Repository, tree: dict, records: dict, args: argparse.Namespace,
                     trees: list[dict]) -> str | None:
    """Protect active work and every ignored file not declared disposable by the project."""
    branch = str(tree.get('branch', '')).removeprefix('refs/heads/')
    path = Path(tree['path'])
    if tree == trees[0] or path.resolve() == repo.root:
        return 'primary or current checkout'
    if 'locked' in tree:
        return 'worktree is locked'
    if path.is_symlink() or not path.is_dir():
        return 'workspace is missing or linked; only metadata cleanup may apply'
    item = records.get(branch)
    if not item or item.get('worktree') != str(path.resolve()):
        return 'workspace has no matching ownership record'
    reason = task_reason(repo, branch, item, args, records, trees)
    if reason:
        return reason
    local = Repository(path)
    if local.git('status', '--porcelain=v1', '-z', '--untracked-files=all'):
        return 'workspace has changes or untracked files'
    gitdir = Path(local.git('rev-parse', '--absolute-git-dir').strip())
    operations = ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'BISECT_LOG',
                  'rebase-merge', 'rebase-apply', 'sequencer')
    if any((gitdir / name).exists() for name in operations):
        return 'a Git operation is in progress'
    ignored = set(filter(None, local.git('ls-files', '-z', '--others', '--ignored', '--exclude-standard').split('\0')))
    policy = Path(trees[0]['path']) / '.worktreedisposable'
    allowed: set[str] = set()
    if policy.is_file() and not policy.is_symlink():
        listing = ('-c', 'core.ignorecase=false', 'ls-files', '-z', '--others', '--ignored')
        allowed = set(filter(None, local.git(*listing, f'--exclude-from={policy}').split('\0')))
        # Honor explicit keep patterns even beneath a folder that Git ignores whole.
        kept = [line[1:] for line in policy.read_text().splitlines() if line.startswith('!')]
        if kept:
            with tempfile.NamedTemporaryFile('w') as handle:
                handle.write('\n'.join(kept) + '\n')
                handle.flush()
                allowed -= set(filter(None, local.git(*listing, f'--exclude-from={handle.name}').split('\0')))
    if ignored - allowed:
        return 'workspace contains ignored files that the project has not declared disposable'
    latest = max((gitdir / 'HEAD').stat().st_mtime, (gitdir / 'index').stat().st_mtime)
    for folder, dirs, files in os.walk(path, followlinks=False):
        dirs[:] = [name for name in dirs if name != '.git']
        for name in dirs + files:
            latest = max(latest, (Path(folder) / name).lstat().st_mtime)
    if time.time() - latest < args.min_age * 3600:
        return 'workspace has recent file activity'
    return None


def entry(part: str, path: str, reason: str | None, **extra: object) -> dict:
    """Make one stable plan row for people and agents."""
    return {'part': part, 'path': path, 'action': 'keep' if reason else 'remove',
            'reason': reason or 'owned, finished and integrated', **extra}


def metadata(repo: Repository, args: argparse.Namespace, trees: list[dict]) -> list[dict]:
    """Use a fixed two-week expiry, while keeping unknown or unintegrated missing workspaces."""
    result = repo.command('worktree', 'prune', '--dry-run', '--verbose', f'--expire={args.expiry}')
    if result.returncode:
        raise CleanError(result.stderr.strip() or 'Cannot check expired worktree records')
    output = result.stdout + result.stderr
    rows = output.splitlines()
    if not rows:
        return []
    admin = repo.common / 'worktrees'
    names = [path.name for path in admin.iterdir() if path.is_dir() and not path.is_symlink()]
    eligible: list[str] = []
    reason = None
    for row in rows:
        matches = [name for name in names if row.startswith(f'Removing worktrees/{name}: ')]
        if len(matches) != 1:
            reason = 'Git prune output could not be matched to its records'
            break
        name = matches[0]
        eligible.append(name)
        pointer = admin / name / 'gitdir'
        if pointer.is_symlink() or not pointer.is_file():
            reason = 'a stale metadata pointer cannot be verified'
            break
        path = Path(pointer.read_text().strip()).parent
        tree = next((item for item in trees if Path(item['path']) == path), None)
        if (path.exists() or path.is_symlink() or not tree or 'locked' in tree
                or not repo.ancestor(str(tree.get('HEAD', '')), repo.base(args.base))):
            reason = 'a prune candidate is present, locked, unknown or not integrated'
            break
    item = entry('clean-refs', 'git worktree metadata', reason, records=eligible, _prune=rows)
    if reason is None:
        item['reason'] = 'expired records of missing workspaces whose commits are integrated'
    return [item]


def remote_refs(repo: Repository, args: argparse.Namespace) -> list[dict]:
    """Find stale local references with a fresh read; never delete a remote branch."""
    if not args.network:
        return [entry('clean-refs', 'remote tracking references', 'use --network for a read-only remote query')]
    spec = repo.command('config', '--get-all', 'remote.origin.fetch')
    if spec.returncode == 1:
        return []
    if spec.returncode or spec.stdout.strip().lstrip('+') != 'refs/heads/*:refs/remotes/origin/*':
        return [entry('clean-refs', 'origin', 'nonstandard fetch rules need a workflow adapter')]
    heads = {line.split('\t', 1)[1] for line in repo.git('ls-remote', '--heads', 'origin').splitlines() if '\t' in line}
    found = []
    listing = repo.git('for-each-ref', '--format=%(refname)%00%(objectname)%00%(symref)', 'refs/remotes/origin/')
    for line in listing.splitlines():
        ref, oid, symbolic = line.split('\0')
        if not symbolic and 'refs/heads/' + ref.removeprefix('refs/remotes/origin/') not in heads:
            base = repo.base(args.base)
            reason = ('intended integration reference' if ref == base else
                      None if repo.ancestor(oid, base) else 'stale reference contains unintegrated work')
            item = entry('clean-refs', ref, reason, head=oid)
            if reason is None:
                item['reason'] = 'branch no longer exists on origin and its commits are integrated'
            found.append(item)
    return found


def plan(repo: Repository, args: argparse.Namespace) -> list[dict]:
    """Plan worktrees before branches, so a combined preview includes both removals."""
    records, trees = repo.records(), repo.worktrees()
    found = []
    removing: set[str] = set()
    if args.part in {'clean', 'workspace', 'worktrees'}:
        for tree in trees[1:]:
            try:
                reason = workspace_reason(repo, tree, records, args, trees)
            except (CleanError, OSError) as exc:
                reason = f'cannot verify workspace: {exc}'
            found.append(entry('clean-worktrees', tree['path'], reason, head=tree.get('HEAD')))
            if reason is None:
                removing.add(tree['path'])
    if args.part in {'clean', 'workspace', 'branches'}:
        for branch in repo.git('for-each-ref', '--format=%(refname:strip=2)', 'refs/heads/').splitlines():
            head = repo.oid(f'refs/heads/{branch}')
            try:
                reason = task_reason(repo, branch, records.get(branch), args, records, trees)
                checkouts = [tree for tree in trees if tree.get('branch') == f'refs/heads/{branch}']
                if not reason and any(tree['path'] not in removing for tree in checkouts):
                    reason = 'branch is checked out in a workspace that stays'
                if not reason and (not head or not repo.ancestor(head, 'HEAD')):
                    reason = 'the invoking checkout does not contain this work yet'
            except (CleanError, OSError) as exc:
                reason = f'cannot verify branch: {exc}'
            found.append(entry('clean-branches', f'refs/heads/{branch}', reason,
                               head=head,
                               base=repo.base(args.base or records[branch]['base']) if reason is None else None))
    if args.part in {'clean', 'workspace', 'refs'}:
        found += metadata(repo, args, trees) + remote_refs(repo, args)
    return found


def emit(item: dict, as_json: bool) -> None:
    """Print JSON lines or one concise explanation per item."""
    public = {key: value for key, value in item.items() if not key.startswith('_')}
    if as_json:
        print(json.dumps(public, ensure_ascii=True))
    else:
        print(f'{item.get("result", item["action"])} {item["path"]}: {item["reason"]}')


def apply(repo: Repository, args: argparse.Namespace, items: list[dict]) -> bool:
    """Recheck each item; ordinary worktree removal and compare-and-delete protect live state."""
    failed = False
    for item in items:
        if item['action'] == 'keep':
            emit(item, args.json)
            continue
        current = next((row for row in plan(repo, args)
                        if (row['part'], row['path']) == (item['part'], item['path'])), None)
        if (not current or current['action'] != 'remove' or current.get('head') != item.get('head')
                or current.get('_prune') != item.get('_prune')):
            emit({**item, 'result': 'kept', 'reason': 'state changed since the plan'}, args.json)
            continue
        if item['part'] == 'clean-worktrees':
            result = repo.command('worktree', 'remove', item['path'])
        elif '_prune' in item:
            result = repo.command('worktree', 'prune', '--verbose', f'--expire={args.expiry}')
        elif item['part'] == 'clean-branches':
            branch = item['path'].removeprefix('refs/heads/')
            # branch -d protects checkouts and verifies the current tip. Disable upstream resolution for this
            # invocation, so Git uses HEAD rather than a topic upstream which may contain unintegrated work.
            # We separately require integration into the intended base, and do not persist this configuration.
            remote = 'jnterfaces-clean-' + uuid.uuid4().hex
            result = repo.command('-c', f'branch.{branch}.remote={remote}', 'branch', '-d', '--', branch)
        else:
            result = repo.command('update-ref', '--no-deref', '-d', item['path'], item['head'])
        if result.returncode:
            failed = True
            emit({**item, 'result': 'failed', 'reason': result.stderr.strip()}, args.json)
        else:
            if item['part'] == 'clean-branches':
                records = repo.records()
                records[item['path'].removeprefix('refs/heads/')]['state'] = 'removed'
                repo.save(records)
            emit({**item, 'result': 'removed'}, args.json)
    return failed


def hours(value: str) -> float:
    """Reject negative, infinite and nonnumeric ages before any operation."""
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('age must be a finite number of hours') from exc
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError('age must be a finite, nonnegative number of hours')
    return number


def main(argv: list[str] | None = None) -> int:
    """Expose the shared recipe contract with preview as the default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest='part', required=True)
    for part in ('clean', 'workspace', 'branches', 'worktrees', 'refs', 'track', 'finish'):
        command = commands.add_parser(part)
        command.add_argument('--json', action='store_true', help='print one JSON object per item')
        if part in {'track', 'finish'}:
            command.add_argument('--owner', required=True, help='stable task or session identifier')
        else:
            command.add_argument('--apply', action='store_true', help='remove eligible items after rechecking')
            command.add_argument('--base', help='intended integration branch')
            command.add_argument('--min-age', type=hours, default=2.0, help='minimum idle hours (default: 2)')
            command.add_argument('--network', action='store_true', help='query origin before pruning local remote refs')
        if part == 'track':
            command.add_argument('--branch', help='local task branch (default: current branch)')
            command.add_argument('--worktree', help='secondary task worktree to register')
            command.add_argument('--parent', help='local branch on which this task depends')
            command.add_argument('--base', help='intended integration branch')
        if part == 'clean':
            command.add_argument('--cache-justfile', help=argparse.SUPPRESS)
            command.add_argument('--cache-module', action='append', default=[], help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    # The same absolute cutoff is used by preview, rechecks and prune; a record cannot age into the batch.
    args.expiry = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - 14 * 86400))
    try:
        repo = Repository(args.dir)
        mutates = args.part in {'track', 'finish'} or args.apply
        with repo.lock() if mutates else nullcontext():
            if args.part in {'track', 'finish'}:
                if not args.owner.strip() or any(ord(char) < 32 for char in args.owner):
                    raise CleanError('Use a nonempty task owner without control characters')
                (track if args.part == 'track' else finish)(repo, args)
                return 0
            items = plan(repo, args)
            if args.apply:
                failed = apply(repo, args, items)
            else:
                failed = False
                for item in items:
                    emit({**item, 'result': 'planned' if item['action'] == 'remove' else 'kept'}, args.json)
            if not items:
                if not args.json:
                    print('No cleanup candidates.')
            if not failed and args.part == 'clean' and args.cache_justfile:
                flags = (['--apply'] if args.apply else []) + (['--json'] if args.json else [])
                for module in args.cache_module:
                    result = subprocess.run(['just', '--justfile', args.cache_justfile, module, 'clean-cache', *flags],
                                            cwd=repo.root, env=repo.env)
                    if result.returncode:
                        return result.returncode
            return int(failed)
    except (CleanError, OSError) as exc:
        print(f'clean: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
