# Instructions for AI agents

This is the organisation's root repo (`evocaslab/.github`). It is **public** and must stay public: GitHub shows
`profile/README.md` on the organisation page and gives `SECURITY.md` and `CONTRIBUTING.md` to every repo without its own
copy. Read `README.md` for what it holds.

## Rules

- Everything here is public. Never add a private repo name, a person's or client's name, a host, a path on a machine,
  a personal e-mail address or a secret.
- Commit with a GitHub noreply or an `@evocaslab.com` address, never a personal one.
- Keep each file short and in plain English. Text is CC BY 4.0, workflows and configuration `MIT OR Apache-2.0`
  (`README.md`, License).
- Pin every GitHub Action to a full commit SHA with the tag in a comment; the repo setting requires it.
- Gate: `prek run --all-files` must pass before a commit (the `gate` CI job runs the same). Never skip or weaken a hook.
- `main` takes a change by a pull request with the required `gate` check; its ruleset blocks force-pushes and
  deletion.
- In `profile/README.md`, the text between the `projects:` markers is generated (`scripts/org_profile.py` from the
  public `tools.json` of docs.evocaslab.com); change the source, not the block. `profile.yml` only pushes the branch
  `bot/profile-readme`; it lands by a pull request like any other change.

## Development flow

This repo follows the maintainer's `practices/dev-flow.md`. What runs at each step today is the Atlas model
`docs/architecture/dev-flow/`; update it in the commit that changes a step.

- T0 commit: the `prek` commit hooks. T1 push: `prek run --all-files`, advisory. T2 landing: a pull request with the
  required check `gate`. T3 after merge: `check.yml` on `main`. T4 nightly: `nightly.yml`,
  daily at 03:17 UTC and by hand (the hooks on all files, and a secret scan of the whole history). A red T3 or T4 blocks
  a deploy and a release tag, never a landing.
- A refusal at commit or landing is fixed at its cause on the branch, then run again. Never `--no-verify` or `SKIP=`,
  never a hand-written push to main; a weakened gate needs a `Gate-change:` line.
- WIP is committed and pushed to the work branch too. An unlanded or WIP branch merges `origin/main` first, then
  continues, and lands only by the dev flow.
- Conformance: dev-flow

- Changelog: a user-visible change names itself with a `changelog:` line in its commit message
  (`changelog: none` for an internal change).
