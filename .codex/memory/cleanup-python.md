# Cleanup handoff for the Python profile

This note comes from the Projects survey of December 8, 2026.
The shared change adds basic workspace cleanup and the profile extension
contract. No cleanup has run against existing projects.

To include routine cache cleanup in `just clean`, declare
`"cleanup": ["clean-cache"]` in `profile.json` and supply that module recipe.
It must preview by default, accept `--apply` for removal and emit JSON lines
with `--json`. The dispatcher forwards those two flags only.
Keep build and dependency removal explicit. See
[the current contract](../../.agents/skills/just/references/cleanup.md).

## Findings

- The bounded survey found 18 `.venv/` folders measuring about 4.0 GiB.
  One separate `venv/` folder measured about 63 MiB.
- It found 129 `__pycache__/` folders measuring about 22 MiB.
- It found 17 pytest caches, 19 Ruff caches and two mypy caches.
  Their combined reported footprint was about 68 MiB.
- It found seven `.coverage` files outside skipped dependency folders.
  These measurements span projects, rather than installations of this profile only.
- The current profile already declares bytecode and `.venv/` disposable.
  Installed tools also declare pytest, Ruff, coverage and
  `.jnprofile-python/` outputs in `.worktreedisposable`.

## Decisions for the profile agent

Define a routine `clean-cache` part for bytecode and selected tool caches.
Check whether pytest's last-failure state should survive routine cleanup.
Retain coverage inputs until the related checks have finished.

Define an explicit `clean-build` part for packaging and generated API outputs.
Use configured output locations. A folder named `dist` or `build` can contain
retained deliverables, so its name alone does not prove it is disposable.

Define an explicit `clean-deps` part for reproducible environments.
Confirm that dependencies are recorded and explain the restore command.
An environment with manual installs or local edits needs separate treatment.

Account for nested packages and configured cache locations. Keep source,
lock files, credentials, datasets, notebook outputs and published artifacts
unless the project explicitly declares them disposable.

## Shared boundary

jnterfaces composes the cleanup commands. The workflow adapter handles
branches, worktrees and Git records. Registered scratch directories remain
a shared concern for future cleanup.
The Python profile should supply its file policy and rebuild instructions.
It should not implement Git branch cleanup or prune the global uv cache
as part of a project cleanup.

Preserve tracked files, unknown files and targets outside the selected
workspace. Check symbolic links before traversal. Preview first, require
`--apply`, and leave active environments intact during routine cleanup.
The full proposal is [the cleanup survey](cleanup-survey.md).
