# Cleanup design context

## Current request

The user approved implementing the basic shared cleanup in jnterfaces after
the Projects survey. Ship it through the installer so other repositories
receive the commands on update. Exercise removals only in disposable fixtures.
Existing projects do not need to be cleaned as part of delivery.

Shared hygiene includes branches and worktrees left by development workflows.
Its behavior depends on the selected workflow, such as Git or GitWT.
GitWT uses a separate Git worktree, or working folder, for each task.
Keep the design open to another workflow with different cleanup rules.

Language profiles own their generated files and caches. The Rust profile
should retain artifacts that keep compilation fast. The Python profile may
remove bytecode files. The TypeScript profile should choose its own rules.
Do not put those language rules into shared workspace cleanup.

## Earlier proposal

The local design collection has a proposal at
`~/Projects/skills-design/clean.md`, titled
"A just clean that profiles and roles can extend".
It was written in November 2026 and describes unimplemented work.
Its measurements and statements about repository state need a fresh audit.

The proposal suggests these boundaries:

- jnterfaces composes the cleanup parts of installed profiles and roles.
- Workflow parts handle worktrees, branches and registered temporary clones.
- Profiles handle disposable outputs, with care for Rust build times.
- `just clean` previews a plan, and `--apply` requests removal.
- A plan explains what stays and why, as well as what can go.
- Cleanup runs outside `just check` and CI.
- Cleanup keeps active or locked worktrees, unmerged work and unknown files.
- Ownership records identify branches and clones created by a workflow.
  A branch prefix alone does not prove ownership.
- Open tasks and issues need a report, because a merged branch does not
  prove that the whole task is complete.

The earlier proposal also covers remote branch policy, clone registration
and hooks in task workflows. Treat those as design inputs for review,
rather than as approved implementation requirements.

## Existing tools

The tasker package already supplies `just worktrees` and
`just worktrees-prune --dry-run`. Its prune command keeps branches and
does not check ownership. Review its current rules before reusing it.

The installer saves workflow variants in `.agents/stack.json` in target
projects. This source checkout has the package catalog `stack.json`,
which is a different file. Installed copies change only after reinstall.

The shipped basic contract is in
[the cleanup reference](../../.agents/skills/just/references/cleanup.md).
It covers task ownership, completion, branches, worktrees, stale references
and explicit profile opt-in. Scratch and log cleanup remain future work.
