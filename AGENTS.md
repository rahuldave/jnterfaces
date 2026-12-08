# Working on jnterfaces

This repository is the source of the skills `just`, `jagt-protocol` and `cx`.
Other repositories install copies of the skills.

Read [.codex/memory/MEMORY.md](.codex/memory/MEMORY.md) at the start of work.
It links to the project context and working preferences adapted from Claude.
Read the linked notes when their subject applies to the task.

## Current objective

Implement shared cleanup commands that profiles and workflow variants can extend.
The user approved the basic workspace cleanup after the Projects survey.
Ship the implementation and instructions through the installer, and test
removal only in disposable fixtures. Do not clean existing projects.
See [.codex/memory/cleanup-design.md](.codex/memory/cleanup-design.md) for the
scope and the earlier proposal.

## Repository rules

- Work on a `codex/*` topic branch, and open a reviewed pull request to `main`.
- Run `just check` before every commit.
- `just check` runs `just package-lint`, which clones skill-package-maker from
  GitHub, so `just check` needs the network.
- `just check` builds the docs site with `just docs-check`, the step that the
  docs role puts in `just check` of each project. A broken page or link
  fails the step. The step builds the site in a temporary folder, so it
  changes nothing in `docs/` and in `gh-pages`. The step needs `jlog`.
- Write Markdown by the nossaifd writing guide, and check it with `just prose-check`.
- Keep the skills free of paths from one machine. An installed copy has no
  `docs/` folder, so a skill names only files inside `.agents/skills/`.
- A merge publishes the source only. Installed copies change only when someone
  runs `just install` again in each repository.
- If a change renames or removes a file that other packages link to, update
  those packages too. agent_gest_git_skills links to
  `.agents/skills/just/references/command_contract.md`, to the jagt wrappers
  and to `.agents/skills/cx/SKILL.md`.
- Keep the skills composable. `just` is the only required skill. A link to
  `cx`, to `jagt-protocol` or to a skill of another package needs a fallback in
  its paragraph. `just lint` checks this rule.
- `stack.json` lists the packages, their roles, the old names and the
  profiles. When you add a package, a role or a profile, or change a default,
  change `stack.json` and the tables in `README.md` together.
- Only this repository has an installer. A project may assume `just`, `uv` and `jlog`
  only. Run Python with `uv run`, not `python3`, and get every other tool
  through `uv` or `uvx`.

## Commands and tools

Use the recipes in the `Justfile` for project operations. If a needed
operation has no recipe, add one as part of its implementation.

| Purpose | Command or reference |
|---|---|
| List project commands | `just` |
| Check syntax and links between skills | `just lint` |
| Run tests, or one module | `just test`, `just test tests/test_install_stack.py` |
| Check the package manifest | `just package-lint` |
| Check every commit | `just check` |
| Check Markdown prose | `just prose-check <path-to-nossaifd-check.py>` |
| Check or preview the docs site | `just docs-check`, `just docs` |
| Build or publish the docs site | `just docs-build`, `just docs-publish` |
| Test an installation in another project | `just install-into <target> [names]` |
| Check the next release tag | `just release-check` |
| Manage pull requests and CI results | Git and `gh` |
| Preview shared cleanup | `just clean`, `just clean-workspace` |
| Select cleanup parts | `just clean-branches`, `just clean-worktrees`, `just clean-refs` |
| Record task ownership and completion | `just clean-track --owner TASK`, `just clean-finish --owner TASK` |

`uv` supplies Python and project tools. `jlog` logs each generated recipe
command and its exit status in `.agents/log/just.jsonl`.

`just check` runs the tools, release, lint, package, test and docs checks.
Run the prose checker separately, because this repository's `check` does not
include it. CI creates release tags after a merge to `main`; do not tag by hand.
Publish the docs only through the workflow or at the user's request.

- Read `.agents/skills/just/SKILL.md` for the command contract and recipe style.
- `jagt` renders and checks agent task packets.
  Read `.agents/skills/jagt-protocol/SKILL.md` before using them.
  If it is absent, use the agentic recipe rules in the just command contract.
- `cx` skips file stages that are still up to date.
  For expensive file stages, read `.agents/skills/cx/SKILL.md`.
  If it is absent, use ordinary recipe lines.
- For the docs site, read `.agents/skills/docs/SKILL.md`.
  If it is absent, use the docs recipes already in the `Justfile`.
- Use the installed `nossaifd` skill for Markdown, including its independent
  prose review. If it is absent, read its guide and checker in the source package.
- Use the installed `rex` skill for terminal sessions and panes.
  Pass explicit session and pane targets, because this background agent
  cannot infer its pane from `REX_BLOCK` or `rex whoami`.
- Use Roughdraft for a requested review of a Markdown file.
  Open the file with `roughdraft open <absolute-path>`, leave the command
  running, then read the file again after the user finishes reviewing.
- Use the installed `lanes` skill for a request that needs human attention.
  Check the project binding first. If none exists, keep the request in this
  conversation and report that publication was not confirmed.
- If a project uses Gest, read its installed workflow skills and saved
  variant before changing tasks, branches or worktrees. This source checkout
  has no installed tasker role or saved `.agents/stack.json`.
