# Sweep checkpoint writes vs worktree-write-confinement (#615)

Private working note. Guard telemetry showed a denied sweep command
`mkdir -p .loom/sweep-checkpoint && ./.loom/scripts/check-main-clean.sh --snapshot <file>`.
No circuit or product failure is involved.

## Decision

The denial is **intended behavior**. A raw checkpoint directory creation in
the main checkout is subject to the same confinement rule as other writes.

Loom v0.20.192 defaults to a Rust guard that only logs this rule. The
repository selects the Bash engine in `.loom-project/project.json` to keep
enforcing the denial.

## Evidence

Reproduced with `.loom/hooks/tests/test-guard-sweep-checkpoint-confinement.sh -v`
(isolated `mktemp` git fixture, one `.loom-managed` worktree, payload fed to the
real `guard-destructive.sh` dispatcher from the main-checkout `cwd`, no
`LOOM_ROLE`/`LOOM_WORKTREE_PATH`).

| Command (cwd = main checkout)                          | Decision | Tag |
|--------------------------------------------------------|----------|-----|
| `mkdir -p .loom/sweep-checkpoint && ...--snapshot ...` | deny     | `worktree-write-confinement` |
| `mkdir -p .loom/sweep-checkpoint` alone                | deny     | `worktree-write-confinement` |
| `check-main-clean.sh --snapshot .loom/sweep-checkpoint/...` alone | allow | none |
| `sweep-checkpoint.sh write\|begin ...`                 | allow    | none |
| `mkdir -p .loom/sweep-checkpoint` from the issue worktree | allow (resolves inside it) | none |

- The rejected extracted target is the **literal `mkdir -p` directory**
  (`<main>/.loom/sweep-checkpoint`), not the snapshot output or the helper
  output: scripts perform their own writes, so the hook sees only the script
  path.
- `LOOM_ROLE` in {curator, judge, auditor, builder} and a `LOOM_WORKTREE_PATH`
  pin do not change the outcome. The only role carve-out is `dist/`.
- The hook cannot identify the caller (#4245), so a coordinator-only exemption
  has no trustworthy signal to key on; a path-only or role-only exemption was
  rejected by the issue. Other primitives (`>`, `tee`, `cp`, `mv`) reach the same
  path, so keying on `mkdir` spelling would be bypassable.

## Correct coordinator path

Do not issue a raw `mkdir -p .loom/sweep-checkpoint`. Both helpers create the
directory themselves. The suite executes them for real in the fixture (copies
of the repo's `check-main-clean.sh` and `sweep-checkpoint.sh`, run from the main
checkout with no pre-existing `.loom/sweep-checkpoint/` and a scrubbed
environment) and asserts that `main-clean-baseline-<RUN>.txt` and
`issue-615.json` (phase/task_id) are written, that `phase` reads the checkpoint
back, and that HEAD, index, tracked content and the non-ignored tree are
unchanged. `sweep-checkpoint.sh` needs a resolvable `loom-daemon`; without one
those assertions FAIL rather than pass. The lifecycle doc
(`.claude/commands/loom/sweep-wave-lifecycle.md`, step 0) already prescribes only
the two script calls and contains no `mkdir`; the denied command was an
improvised addition. That file is Loom-managed, so no local edit was made.

## Dispatcher / implementation notes

- Run the suite with the release `loom-daemon` on `PATH`. The fixture checks
  that the daemon can decide a read-only hook event. It then exercises the
  dispatcher with copies of the repository configuration and a clean environment.
- The vendored Bash guard handled the original reproduction. The installed
  Repo Skills guard lacked the `--comment|--search`, `--arg|--argjson`, and
  `gh-comment-body-literal-at` markers required by the dispatcher.
- Invoked directly, that Repo Skills guard allowed `mkdir` while denying
  writes via `>`, `tee`, `sed -i`, `cp`, and `mv`. The optional standalone
  test reports this as a `NOTE`. The dispatcher test requires the denial
  with whichever guard it selects.
