# Working preferences

## Scope and reports

Answer the question in a few lines. Report the result before the background,
and define unfamiliar terms. Keep routine updates short.

Finish the requested work and fix problems introduced by it before reporting.
Report adjacent problems once, without starting a chain of unrelated changes.
Size the work and its review to the change.

For a work report, use a short line for each state when it helps the reader.
The states are Done, Not done, Issues, and For you. Call the whole task done only when all
requested work is finished. Name blockers and decisions that remain.

A clarification supplies information, rather than new permission.
Continue work already authorized by the user. When the user requests a
proposal before implementation, wait for their response to that proposal.

When the user requests a prompt for another agent, copy it with `pbcopy`
as well as presenting it, and say that it is on the clipboard.

## Review and delivery

Use a fresh adversarial reviewer before a commit. Fix findings that can lose
data or break documented behavior, and test those fixes. Record unrelated
findings as follow-up work.

Watch the trend in review findings. If findings stay flat or grow across
rounds, reconsider the design and bring the open list to the user.
Stop after five rounds. After a clean review, keep new ideas for another task.

Keep agents out of CI. CI runs deterministic checks, with locally recorded
review results when the project has such a gate.

Complete authorized delivery work through review and CI. After a merge,
remove the task's branches and worktrees when their state permits it.
Keep the main checkout and unrelated work intact.

Before discussing another project's work, read its current files and Git
history. In a read-only repository, do not fetch, pull or change Git state.
Use `git ls-remote` or `gh` if remote evidence is needed.

The old commit attribution rule names Claude and came from teaching projects.
Do not attribute Codex work to Claude or copy teaching-specific history rules
into this project's commits.

## Sources

These preferences came from `~/.claude/CLAUDE.md` and the relevant notes in
the shared Claude memory for the Projects folder. Roughdraft guidance also
appears in `~/.config/agents/AGENTS.md`.

The shared memories also contain plans for unrelated projects and old status
reports. They were not imported into this project's working instructions.
