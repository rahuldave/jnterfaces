# Cleanup handoff for the Rust profile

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

- The bounded survey found nine `target/` folders measuring about 15.5 GiB.
  `gest/target` measured about 9.8 GiB, `jagt/target` about 1.4 GiB,
  `jlog/target` about 1.3 GiB and `gossil/target` about 1.1 GiB.
- Within Gest, separate measurements reported about 5.2 GiB in debug
  dependencies and 4.5 GiB in incremental artifacts. Do not add those figures,
  because separate measurements can count shared files more than once.
- The scan found 369 `.profraw` fragments outside skipped target trees.
  Gossil has many in its repository root, where Git ignores them.
- Existing targets contain normal builds, coverage builds, generated docs,
  cross-compilation outputs and release staging folders.
- The current profile ignores `*.profraw`, but its base
  `.worktreedisposable` declares `/target/` only. Root coverage fragments
  therefore deserve attention when aligning workspace and file cleanup.

## Decisions for the profile agent

The user explicitly wants to keep compiled artifacts that make builds fast.
Identify which outputs are obsolete and which should survive routine cleanup.
Do not make a blanket `cargo clean` the routine policy.

Investigate completed coverage fragments, duplicate instrumentation builds,
old package staging files and superseded target or toolchain outputs.
Keep coverage inputs until their checks finish. Preserve current dependencies,
build scripts and useful incremental artifacts unless an explicit policy
selects them for removal.

Define routine `clean-cache` and explicit `clean-build` behavior.
Use Cargo's resolved target locations, including workspace configuration and
`CARGO_TARGET_DIR`. A shared or external target needs a separate policy,
because one project's cleanup can break another project's warm build.

Report the expected rebuild cost, and use a justified age policy if needed.
The old proposal suggested seven days, but the audit did not validate that
threshold. Do not treat a timestamp alone as proof that an artifact is unused.

## Shared boundary

jnterfaces composes cleanup. Workflow adapters remove owned,
completed worktrees and branches. The Rust profile should identify their
disposable contents and define retention in workspaces that remain.
It should not duplicate Git cleanup or sweep global Cargo and sccache data.

Preserve source, `Cargo.lock`, toolchains and release deliverables.
Preview first and require `--apply`. Keep configured paths outside the
selected workspace intact unless a separate policy explicitly covers them.
The full proposal is [the cleanup survey](cleanup-survey.md).
