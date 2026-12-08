# Workspace cleanup survey and proposed commands

This survey preceded the approved basic cleanup implementation.
The current commands and profile contract are in
[the shipped cleanup reference](../../.agents/skills/just/references/cleanup.md).
Scratch cleanup and log retention remain future work.

The main shared cleanup needs are leftover local branches, stale Git
records, abandoned task workspaces and scratch files. Language profiles
should choose how to clean their caches and build outputs. At the time of
this survey, the proposal below had not been implemented and no cleanup
command had run.

## What the audit found

The audit ran on December 8, 2026, under `~/Projects`. It scanned directories
to five levels, skipped symbolic links and cache contents, and inspected
Git state without fetching or changing other repositories.
It also checked scratch directories under `/private/tmp/claude-501`.

| Finding | Evidence | Proposed treatment |
|---|---|---|
| Local branch litter | The scan found 330 local branches. About 200 noncurrent branches, excluding `main` and `master`, pass an ancestry check against a locally known base. Gossil has 143 local branches. | Candidates for review, with ownership and dependency checks before removal. |
| Stale remote tracking references | Read-only remote queries found 32 obsolete references across jnterfaces, agent_gest_git_skills, Python and TypeScript profiles. | Prune local references to branches that no longer exist remotely. |
| Missing worktree record | jnterfaces records a detached temporary checkout whose folder is gone, and Git marks it prunable. | Prune stale Git worktree metadata after checking locks and expiry. |
| Existing task worktree | `Lanes/.local/pickup-work` has modified tracked files and new source files, although its branch passes the ancestry check. | Preserve it. A merged branch alone cannot justify workspace deletion. |
| Empty workspace folders | All 11 discovered worktree shelves are empty, including five sibling `*.worktrees` folders. | Remove an owned shelf only when empty and no workflow needs it. |
| Scratch remnants | The bounded temporary scan found 57 directories with `.git` markers. All failed `git status`; one checked marker was a dangling symbolic link. | Report them as remnants of unknown safety, rather than clean clones ready for deletion. |
| Loose files and large logs | Projects has 24 loose logs, PR drafts, text files and an archive. Gossil's `.agents/log` measures about 675 MiB. | Clean only registered scratch files and expired logs, with a retention policy. |
| Other workflow types | The scan found two directories with `.jj` metadata. | Require a Jujutsu adapter, rather than applying Git rules. |

The branch count is an inventory, not a deletion list. The audit did not
prove ownership, check open pull request dependencies or refresh local base
branches. A prefix such as `claude/` cannot identify the task that owns a branch.
The stale remote references were checked with `git ls-remote`, without a fetch.

## Generated files and environments

`du -sk` reported the following footprints. Separate measurements can count
shared files more than once, so the figures do not promise recoverable space.
Directory names identify candidates for inspection, not permission to delete.

| Kind | Observed footprint | Owner of cleanup policy |
|---|---|---|
| Rust `target/` | 9 folders, 15.5 GiB | Rust profile, with retention for useful compiled artifacts. |
| Python `.venv/` | 18 folders, 4.0 GiB | Python profile, as an explicit dependency reset. |
| `node_modules/` | 10 folders, 3.1 GiB | TypeScript profile, as an explicit dependency reset. |
| Pixi `.pixi/` | 14 folders, 6.0 GiB | A future Pixi policy, outside the three current profile handoffs. |
| Python bytecode folders | 129 folders, 22 MiB | Python profile, as routine cache cleanup. |
| pytest, mypy and Ruff caches | 38 folders, about 68 MiB | Their installed profile tools. |
| Build and publication folders | `dist/` 1.9 GiB, `build/` 334 MiB, `_site/` 213 MiB | The builder or publisher that created them. |
| Rust coverage fragments | 369 `.profraw` files outside skipped trees | Rust profile, after coverage checks finish. |

Some output folders contain book packages, audits and release staging files.
The server-migration folder also contains preservation records. Such contents
need a project policy, even when their folder name resembles a build output.

## Proposed commands

Every removal command should preview by default and require `--apply` to
remove anything. Each plan should name the owner, item, reason and result.
Keep the scope to one project and its registered workspaces by default.

| Target | Scope |
|---|---|
| `just clean` | Compose routine workspace hygiene and the routine cache cleanup supplied by installed profiles. |
| `just clean-workspace` | Compose the shared workspace targets below, without deleting language dependencies or warm build caches. |
| `just clean-branches` | Remove owned, integrated local task branches that no checkout or open task still needs. |
| `just clean-worktrees` | Remove owned, inactive task worktrees whose work and disposable contents have been accounted for. Remove their empty owned shelves afterward. |
| `just clean-refs` | Prune expired worktree records and obsolete remote tracking references. Remote branch queries require a deliberate network option. |
| `just clean-scratch` | Remove registered, finished scratch workspaces and temporary files after a retention period. |
| `just clean-cache` | Run routine cache cleanup from each installed profile. |
| `just clean-build` | Request profile-specific removal of build outputs, with a stated rebuild cost. Keep it outside routine cleanup. |
| `just clean-deps` | Request profile-specific removal of reproducible dependency environments. Keep it outside routine cleanup. |
| `just clean-logs` | Remove expired operational logs while retaining current review, check and recovery evidence. Keep it outside routine cleanup. |

`clean-branches`, `clean-worktrees`, `clean-refs` and `clean-scratch` form
the proposed shared workspace cleanup. Profile commands contribute through
the common entry points, without each profile implementing branch deletion.
The existing `worktrees-prune` provides useful checks, but it keeps branches
and lacks ownership checks, so it needs an adapter before reuse.

## Rules for workflow adapters

An adapter applies cleanup rules for one workflow. GitWT means one Git
worktree, or working folder, for each task.

- In Git mode, clean completed task branches and recorded helper workspaces.
- In GitWT mode, also clean the recorded worktree for each completed task.
- For another workflow, call its adapter or report that cleanup is unsupported.
  A directory containing `.jj` metadata must not silently use the Git adapter.
- Record ownership when the workflow creates a branch, worktree or scratch
  directory. Existing unrecorded items remain report-only until adopted.
- Keep the primary checkout, current checkout, locked workspaces, active tasks,
  branches with dependents, dirty files, stashes and unknown ignored contents.
- Verify integration into the intended base. A pushed branch is not enough.
  Keep uncertain squash merges until forge evidence or another approved test
  proves that the exact work reached the base.
- Recheck state immediately before removal. A preview does not reserve an item.
- Distinguish missing workspaces from temporarily unavailable disks.
  Use Git's prune eligibility and expiry rules for missing worktree records.
- Keep cleanup outside `just check` and CI.

## Boundaries for the first implementation

Start with the shared command contract, ownership records and workflow
adapters. The profile agents can investigate their policies using the
[Python](cleanup-python.md), [TypeScript](cleanup-typescript.md) and
[Rust](cleanup-rust.md) notes.

Keep remote branch deletion as a separate future target, because it changes
the forge and can affect stacked pull requests. Do not change repository
settings as part of local cleanup. Do not close tasks or issues because a
branch merged, and do not sweep global package caches, Git recovery history,
source data, secrets, installed tools or backups.

The user requested this proposal before implementation. The target split
and retention rules above belong to that proposal. Use the current cleanup
reference for the approved basic implementation.
