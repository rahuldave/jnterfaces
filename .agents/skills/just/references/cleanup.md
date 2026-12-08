# Shared workspace cleanup

`just clean` previews cleanup for one project and its registered workspaces.
`--apply` requests removal. Shared cleanup handles Git state and workspaces.
Language profiles choose their own cache and build policies.

## Commands

| Command | Purpose |
|---|---|
| `just clean` | Preview shared workspace cleanup and cache cleanup from profiles that explicitly opt in. |
| `just clean-workspace` | Preview worktrees, local branches and stale Git records. |
| `just clean-branches` | Select completed local task branches. |
| `just clean-worktrees` | Select completed secondary task worktrees. |
| `just clean-refs` | Select expired worktree records. With `--network`, also inspect stale local references to branches on origin. |
| `just clean-track --owner TASK --branch BRANCH` | Register a task branch before work. Without `--branch`, use the current branch. |
| `just clean-finish --owner TASK` | Mark that owner's registered work finished, without deleting it. |
| `just update` | Run `just install --update`, preserving the project's saved choices. |

Removal commands also accept `--json`, `--base BRANCH` and `--min-age HOURS`.
The minimum idle time is two hours. `--min-age 0` removes that waiting period,
but keeps the ownership, completion, integration and workspace checks.
`--base` must name a local or remote tracking branch.

`--network` permits a read-only query of origin. It does not fetch, push or
delete remote branches. Without it, remote tracking references stay.
The first implementation supports the standard origin fetch mapping.
Other mappings stay for an adapter to handle.
Stale references with unintegrated commits stay, as does the intended base.

`--json` prints one JSON object per item, with `part`, `path`, `action` and
`reason`. Preview adds `result` as `planned` or `kept`. Apply reports each
removal, failure or item kept after its state changed.

## Record the task lifecycle

In a Git workflow, create the task branch, then record it:

```bash
just clean-track --owner TASK --branch BRANCH
```

In a GitWT workflow, which uses a separate working folder for each task,
also record that folder:

```bash
just clean-track --owner TASK --branch BRANCH --worktree PATH
```

For a stacked branch, add `--parent PARENT_BRANCH`. The parent stays while
the ledger has a dependent branch that has not been removed.
After the task is finished, mark its owner:

```bash
just clean-finish --owner TASK
```

Return to the primary checkout before cleaning a task worktree.
For branch cleanup, the invoking checkout must contain the task's work too.
For example, update the primary checkout after its merge before cleaning.
`clean-worktrees` keeps branches, so it can run separately.

The local ownership ledger is `jnterfaces-clean.json` in Git's common
directory. Every worktree shares it. It records active and finished tasks,
the intended base, parent branches, completed commit IDs and workspace paths.
It is local Git state, rather than a file to commit or copy between machines.
Writers use a lock and replace the ledger atomically.

An existing branch or workspace with no record stays. To adopt known work,
register it explicitly, then mark it finished when appropriate. A branch
prefix such as `codex/` or `claude/` does not prove ownership.
Use branch names made of letters, digits, `.`, `_`, `/` and `-`.

## What stays

Cleanup keeps the primary checkout, the invoking checkout, integration
branches, active tasks, locked worktrees and registered parent branches.
It also keeps untracked files, edits, stashes and Git operations in progress.
Changed or reused branch names need a new ownership record.

The implementation proves integration by ancestry into the intended base.
A pushed topic branch is not proof. Squash merges whose original commits
are absent from the base stay for separate review.
Branch deletion uses ordinary `git branch -d`, with the topic upstream
disabled for that invocation, so Git also checks the invoking HEAD.
Cleanup rechecks each candidate before removing it and never uses force.

Ignored files do not all count as disposable. Before removing a worktree,
cleanup checks each ignored file against `.worktreedisposable` in the primary
checkout. Unknown files and explicit keep patterns preserve the worktree.
The worktree stays if any file has recent activity.

Missing worktree records use a two-week expiry. Cleanup prunes
only when every eligible record names a missing workspace whose commit
is integrated. If any record is present, locked, unknown or unintegrated,
the whole metadata batch stays. One fixed expiry applies throughout the run.

The saved `git` and `gitwt` variants use the Git adapter. Other variants,
and repositories with `.jj` metadata, require an adapter and stop safely.
Cleanup stays outside `just check` and CI.

## Profile extension contract

Profiles can supply `clean-cache`, `clean-build` and `clean-deps` recipes.
The installer combines these names across installed profiles, as it does
for `lint`. A project recipe of the same name takes its place.

Routine cleanup includes a profile's `clean-cache` only after the profile
declares this optional key in `profile.json`:

```json
{"cleanup": ["clean-cache"]}
```

The recipe must accept `*args`, preview with no removal by default, remove
only with `--apply`, and produce JSON lines with `--json`.
The shared dispatcher forwards those two flags only. It calls the opted-in
module directly, so an existing project or role `clean-cache` is not enrolled
by its name. Profiles without the declaration keep their existing behavior.
If an upgrade preserves edited profile files, that profile stays outside
routine cleanup until its installed implementation matches the declared contract.

Keep dependency resets and expensive build removal in explicit `clean-deps`
and `clean-build` commands. The shared layer supplies no language deletion
rules. Profiles must protect tracked files, active tools, configured external
paths and build artifacts that the user wants to retain.

Scratch cleanup, log retention, remote branch deletion and task closure are
outside this first implementation.
