"""Exercise removal and preservation in real temporary Git repositories only."""
import json
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock


REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / '.agents/skills/just/scripts/clean.py'
SPEC = importlib.util.spec_from_file_location('workspace_clean', SCRIPT)
CLEAN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLEAN)


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'project with spaces'
        self.root.mkdir()
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', 'cleanup@example.invalid')
        self.git('config', 'user.name', 'Cleanup test')
        (self.root / 'source.txt').write_text('base\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')

    def git(self, *args, cwd=None):
        return subprocess.run(['git', '-C', str(cwd or self.root), *map(str, args)],
                              check=True, capture_output=True, text=True).stdout.strip()

    def clean(self, part, *args, ok=True):
        result = subprocess.run([sys.executable, str(SCRIPT), '--dir', str(self.root), part, *map(str, args)],
                                capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return result

    def rows(self, part='workspace', *args):
        return [json.loads(line) for line in self.clean(part, '--json', '--min-age', '0', *args).stdout.splitlines()]

    def task(self, worktree=False, merge=True, finish=True, branch='task/one'):
        self.git('branch', branch)
        path = Path(self.temp.name) / 'task worktree\nwith newline' if worktree else self.root
        flags = ['--branch', branch, '--owner', branch]
        if worktree:
            self.git('worktree', 'add', str(path), branch)
            flags += ['--worktree', str(path)]
        self.clean('track', *flags)
        if not worktree:
            self.git('checkout', '-q', branch)
        (path / 'task.txt').write_text('completed work\n')
        self.git('add', '.', cwd=path)
        self.git('commit', '-qm', 'task work', cwd=path)
        if not worktree:
            self.git('checkout', '-q', 'main')
        if finish:
            self.clean('finish', '--owner', branch)
        if merge:
            self.git('merge', '--ff-only', branch)
        return path

    def branch_exists(self, branch='task/one'):
        return subprocess.run(['git', '-C', str(self.root), 'show-ref', '--verify', f'refs/heads/{branch}'],
                              capture_output=True).returncode == 0

    def test_preview_preserves_branch_and_worktree_then_apply_removes_both(self):
        path = self.task(worktree=True)
        rows = self.rows()
        self.assertEqual({row['part'] for row in rows if row['action'] == 'remove'},
                         {'clean-worktrees', 'clean-branches'})
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists())
        self.rows('workspace', '--apply')
        self.assertFalse(path.exists())
        self.assertFalse(self.branch_exists())
        self.assertTrue(self.branch_exists('main'))
        self.assertTrue((self.root / 'source.txt').exists())

    def test_plain_git_task_can_register_before_work_and_clean_after_switching_back(self):
        self.git('checkout', '-qb', 'task/current')
        self.clean('track', '--owner', 'plain')
        (self.root / 'task.txt').write_text('work\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'work')
        self.clean('finish', '--owner', 'plain')
        self.assertTrue(all(row['action'] == 'keep' for row in self.rows('branches')))
        self.git('checkout', '-q', 'main')
        self.git('merge', '--ff-only', 'task/current')
        self.rows('branches', '--apply')
        self.assertFalse(self.branch_exists('task/current'))

    def test_worktree_only_keeps_its_branch(self):
        path = self.task(worktree=True)
        self.rows('worktrees', '--apply')
        self.assertFalse(path.exists())
        self.assertTrue(self.branch_exists())

    def test_branches_only_keeps_a_checked_out_task(self):
        path = self.task(worktree=True)
        self.rows('branches', '--apply')
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists())

    def test_active_and_unregistered_branches_stay(self):
        self.task(finish=False)
        self.git('branch', 'someones-work')
        self.rows('workspace', '--apply')
        self.assertTrue(self.branch_exists())
        self.assertTrue(self.branch_exists('someones-work'))

    def test_unmerged_task_stays_even_when_pushed_to_its_upstream(self):
        self.task(merge=False)
        remote = Path(self.temp.name) / 'origin.git'
        self.git('init', '--bare', '-q', remote)
        self.git('remote', 'add', 'origin', remote)
        self.git('push', '-u', 'origin', 'task/one')
        self.rows('branches', '--apply')
        self.assertTrue(self.branch_exists())

    def test_squash_merge_preserves_unique_branch_history(self):
        self.task(merge=False)
        self.git('merge', '--squash', 'task/one')
        self.git('commit', '-qm', 'squash task')
        self.rows('branches', '--apply')
        self.assertTrue(self.branch_exists())

    def test_new_commits_or_branch_reuse_after_finish_stay(self):
        self.task()
        self.git('branch', '-f', 'task/one', 'main~1')
        self.rows('branches', '--apply')
        self.assertTrue(self.branch_exists())
        self.git('branch', '-D', 'task/one')
        self.git('branch', 'task/one', 'main')
        self.rows('branches', '--apply')
        self.assertTrue(self.branch_exists())

    def test_dirty_untracked_and_locked_worktrees_stay(self):
        path = self.task(worktree=True)
        (path / 'source.txt').write_text('new edits\n')
        self.rows('workspace', '--apply')
        self.assertTrue(path.exists())
        self.git('restore', 'source.txt', cwd=path)
        (path / 'new-source.txt').write_text('untracked work\n')
        self.rows('workspace', '--apply')
        self.assertTrue(path.exists())
        (path / 'new-source.txt').unlink()
        self.git('worktree', 'lock', str(path))
        self.rows('workspace', '--apply')
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists())

    def test_current_secondary_worktree_stays(self):
        path = self.task(worktree=True)
        result = subprocess.run([sys.executable, str(SCRIPT), '--dir', str(path), 'workspace',
                                 '--apply', '--min-age', '0', '--json'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists())

    def test_unknown_ignored_files_and_explicit_keep_patterns_stay(self):
        path = self.task(worktree=True)
        # A tracked ignore rule is present in both workspaces, but it is not a disposal policy.
        (self.root / '.git/info/exclude').write_text('.secret/\n')
        secret = path / '.secret'
        secret.mkdir()
        (secret / 'keep').write_text('important ignored content\n')
        self.rows('workspace', '--apply')
        self.assertTrue((secret / 'keep').exists())
        (self.root / '.worktreedisposable').write_text('.secret/\n!.secret/keep\n')
        self.rows('workspace', '--apply')
        self.assertTrue((secret / 'keep').exists())
        (self.root / '.worktreedisposable').write_text('.secret/\n')
        self.rows('workspace', '--apply')
        self.assertFalse(path.exists())

    def test_in_progress_operation_and_stash_stay(self):
        path = self.task(worktree=True)
        gitdir = Path(self.git('rev-parse', '--absolute-git-dir', cwd=path))
        (gitdir / 'rebase-merge').mkdir()
        self.rows('workspace', '--apply')
        self.assertTrue(path.exists())
        (gitdir / 'rebase-merge').rmdir()
        (self.root / 'source.txt').write_text('stashed work\n')
        self.git('stash', 'push', '-qm', 'keep this')
        self.rows('workspace', '--apply')
        self.assertTrue(path.exists())
        self.assertTrue(self.git('stash', 'list'))

    def test_recent_activity_and_recent_completion_stay(self):
        self.task(worktree=True)
        result = self.clean('workspace', '--apply', '--json')
        self.assertFalse(any(row['action'] == 'remove' for row in map(json.loads, result.stdout.splitlines())))

    def test_registered_dependency_protects_parent(self):
        self.task()
        self.git('branch', 'task/child', 'task/one')
        self.clean('track', '--owner', 'child', '--branch', 'task/child', '--parent', 'task/one')
        self.rows('branches', '--apply')
        self.assertTrue(self.branch_exists())

    def test_custom_integration_branch_cannot_be_adopted_or_deleted(self):
        self.git('branch', 'trunk')
        result = self.clean('track', '--owner', 'bad', '--branch', 'trunk', '--base', 'trunk', ok=False)
        self.assertEqual(result.returncode, 2)
        # Even a ledger made by an older implementation must not make a custom base deletable.
        repo = CLEAN.Repository(self.root)
        with repo.lock():
            repo.save({'trunk': {'owner': 'legacy', 'base': 'refs/heads/trunk', 'state': 'finished',
                                 'head': repo.oid('trunk'), 'finished': 0, 'reflog': repo.reflog('trunk')}})
        self.rows('branches', '--apply')
        self.assertTrue(self.branch_exists('trunk'))

    def test_checkout_appearing_at_deletion_is_kept_by_git(self):
        self.task()
        original = CLEAN.Repository.command
        path = Path(self.temp.name) / 'new active checkout'

        def concurrent_checkout(repo, *args):
            if 'branch' in args and '-d' in args:
                self.git('worktree', 'add', str(path), 'task/one')
            return original(repo, *args)

        with mock.patch.object(CLEAN.Repository, 'command', concurrent_checkout), contextlib.redirect_stdout(io.StringIO()):
            result = CLEAN.main(['--dir', str(self.root), 'branches', '--apply', '--min-age', '0'])
        self.assertEqual(result, 1)
        self.assertTrue(path.exists())
        self.assertTrue(self.branch_exists())

    def test_new_unintegrated_tip_on_topic_upstream_is_kept_at_deletion(self):
        self.task()
        self.git('config', 'branch.task/one.remote', 'origin')
        self.git('config', 'branch.task/one.merge', 'refs/heads/task/one')
        self.git('config', 'remote.origin.fetch', '+refs/heads/*:refs/remotes/origin/*')
        original = CLEAN.Repository.command

        def concurrent_commit(repo, *args):
            if 'branch' in args and '-d' in args:
                tip = self.git('commit-tree', 'main^{tree}', '-p', 'main', '-m', 'new unintegrated work')
                self.git('update-ref', 'refs/heads/task/one', tip)
                self.git('update-ref', 'refs/remotes/origin/task/one', tip)
            return original(repo, *args)

        with mock.patch.object(CLEAN.Repository, 'command', concurrent_commit), contextlib.redirect_stdout(io.StringIO()):
            result = CLEAN.main(['--dir', str(self.root), 'branches', '--apply', '--min-age', '0'])
        self.assertEqual(result, 1)
        self.assertTrue(self.branch_exists())

    def test_gitwt_variant_uses_recorded_task_worktree_and_unknown_variant_stays(self):
        path = self.task(worktree=True)
        config = self.root / '.agents/stack.json'
        config.parent.mkdir()
        config.write_text(json.dumps({'variants': {'tasker': 'jj'}}))
        self.assertEqual(self.clean('workspace', '--apply', ok=False).returncode, 2)
        self.assertTrue(path.exists())
        config.write_text(json.dumps({'variants': {'tasker': 'gitwt'}}))
        self.rows('workspace', '--apply')
        self.assertFalse(path.exists())

    def test_malformed_and_linked_ledger_fail_closed(self):
        state = self.root / '.git/jnterfaces-clean.json'
        state.write_text('broken JSON')
        self.assertEqual(self.clean('workspace', '--apply', ok=False).returncode, 2)
        state.unlink()
        target = Path(self.temp.name) / 'outside.json'
        target.write_text('{}')
        state.symlink_to(target)
        self.assertEqual(self.clean('workspace', '--apply', ok=False).returncode, 2)
        self.assertEqual(target.read_text(), '{}')

    def test_unsupported_workflow_and_invalid_age_fail_before_removal(self):
        self.task()
        (self.root / '.jj').mkdir()
        self.assertEqual(self.clean('workspace', '--apply', ok=False).returncode, 2)
        (self.root / '.jj').rmdir()
        for age in ('nan', 'inf', '-1'):
            self.assertNotEqual(self.clean('workspace', '--apply', '--min-age', age, ok=False).returncode, 0)
        self.assertTrue(self.branch_exists())

    def missing_worktree(self, merged=True):
        path = Path(self.temp.name) / ('gone' if merged else 'gone-unmerged')
        if not merged:
            self.task(merge=False)
        self.git('worktree', 'add', '--detach', str(path), 'main' if merged else 'task/one')
        gitdir = Path(self.git('rev-parse', '--absolute-git-dir', cwd=path))
        shutil.rmtree(path)
        old = time.time() - 31 * 86400
        for file in gitdir.iterdir():
            os.utime(file, (old, old))
        os.utime(gitdir, (old, old))
        return gitdir

    def test_expired_missing_worktree_metadata_is_previewed_then_pruned(self):
        gitdir = self.missing_worktree()
        rows = self.rows('refs')
        self.assertTrue(any(row['action'] == 'remove' and row['path'] == 'git worktree metadata' for row in rows), rows)
        self.assertTrue(gitdir.exists())
        self.rows('refs', '--apply')
        self.assertFalse(gitdir.exists())

    def test_missing_worktree_with_unmerged_head_is_not_pruned(self):
        gitdir = self.missing_worktree(merged=False)
        self.rows('refs', '--apply')
        self.assertTrue(gitdir.exists())

    def test_prune_keeps_an_unmerged_record_that_ages_past_the_frozen_cutoff(self):
        eligible = self.missing_worktree()
        unmerged = self.missing_worktree(merged=False)
        # Reuse the current wall time rounded to Git's one-second date resolution.
        now = int(time.time())
        boundary = now - 14 * 86400 + 1
        for file in unmerged.rglob('*'):
            os.utime(file, (boundary, boundary))
        os.utime(unmerged, (boundary, boundary))
        original = CLEAN.Repository.command

        def delay_prune(repo, *args):
            if args[:2] == ('worktree', 'prune') and '--dry-run' not in args:
                time.sleep(2)
            return original(repo, *args)

        with mock.patch.object(CLEAN.Repository, 'command', delay_prune), contextlib.redirect_stdout(io.StringIO()):
            result = CLEAN.main(['--dir', str(self.root), 'refs', '--apply'])
        self.assertEqual(result, 0)
        self.assertFalse(eligible.exists())
        self.assertTrue(unmerged.exists())

    def test_network_option_prunes_only_local_stale_tracking_refs(self):
        origin = Path(self.temp.name) / 'origin.git'
        self.git('init', '--bare', '-q', origin)
        self.git('remote', 'add', 'origin', origin)
        self.git('push', 'origin', 'main', 'main:retired')
        self.git('fetch', 'origin')
        self.git('remote', 'set-head', 'origin', 'main')
        self.git('--git-dir', str(origin), 'update-ref', '-d', 'refs/heads/retired')
        self.rows('refs', '--apply')
        self.assertTrue(self.git('show-ref', 'refs/remotes/origin/retired'))
        self.rows('refs', '--network')
        self.assertTrue(self.git('show-ref', 'refs/remotes/origin/retired'))
        self.rows('refs', '--network', '--apply')
        self.assertNotEqual(subprocess.run(['git', '-C', str(self.root), 'show-ref', '--verify',
                                           'refs/remotes/origin/retired'], capture_output=True).returncode, 0)
        self.assertTrue(self.git('symbolic-ref', 'refs/remotes/origin/HEAD'))
        self.assertTrue(self.git('--git-dir', str(origin), 'show-ref', 'refs/heads/main'))

    def test_stale_tracking_reference_keeps_unique_unintegrated_work(self):
        self.task(merge=False)
        origin = Path(self.temp.name) / 'origin.git'
        self.git('init', '--bare', '-q', origin)
        self.git('remote', 'add', 'origin', origin)
        self.git('push', 'origin', 'main', 'task/one:abandoned')
        self.git('fetch', 'origin')
        self.git('remote', 'set-head', 'origin', 'main')
        self.git('--git-dir', str(origin), 'update-ref', '-d', 'refs/heads/abandoned')
        self.rows('refs', '--network', '--apply')
        self.assertTrue(self.git('show-ref', 'refs/remotes/origin/abandoned'))


if __name__ == '__main__':
    unittest.main()
