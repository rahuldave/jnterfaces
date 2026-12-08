# Cleanup handoff for the TypeScript profile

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

- The bounded survey found ten `node_modules/` folders measuring about 3.1 GiB.
- It found two `.next/` folders measuring about 27 MiB.
  Framework cache cleanup needs the framework's own policy.
- Across all languages, `dist/` measured 1.9 GiB and `build/` about 334 MiB.
  Those figures include publication outputs and cannot all be assigned to TypeScript.
- The current profile ignores `node_modules/`, `dist/`, `.local/` and
  `*.tsbuildinfo`. It declares dependencies and TypeScript build information
  disposable, and its tools also declare `.jnprofile-typescript/` disposable.
- The file scan found no `.tsbuildinfo` outside skipped trees at the chosen
  depth. The bounded scan does not prove that projects produce none.

## Decisions for the profile agent

Identify which compiler, test and API outputs the installed tools create.
Decide which belong in routine `clean-cache` and which belong in explicit
`clean-build`. TypeScript build information speeds incremental compilation,
so state the cost before making its removal routine.

Use configured output directories and account for monorepos and workspaces.
Do not assume every `dist/`, `.next/` or `.local/` folder is disposable.
Add framework rules through the matching framework profile or project policy.

Keep `node_modules/` removal in explicit `clean-deps`.
Verify the package manager, lock file and restore command. Local patches,
linked packages and manual changes need protection.

## Shared boundary

jnterfaces composes the cleanup commands. The workflow adapter handles
branches, worktrees and Git records. Registered scratch directories remain
a shared concern for future cleanup.
The TypeScript profile should supply its output policy and restore commands.
It should not duplicate Git hygiene or clean a global npm, pnpm or Yarn
store during project cleanup.

Preserve source, lock files, configuration, credentials and retained releases.
Keep traversal inside the selected workspace and check symbolic links.
Preview first and require `--apply` before removing files.
The full proposal is [the cleanup survey](cleanup-survey.md).
