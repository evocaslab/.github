# .github

The organisation's root repo. It holds:

- `profile/README.md`: the text on the organisation page at github.com/evocaslab. GitHub shows it only while this repo
  is **public**. The tool list between its `projects:` markers is generated from
  [docs.evocaslab.com](https://docs.evocaslab.com/) by `.github/workflows/profile.yml`, every six hours and by hand
  (`gh workflow run profile.yml`). The workflow pushes a change to `bot/profile-readme`; open the pull request from it
  (`gh pr create --head bot/profile-readme --fill`).
- Default community health files that every repo without its own copy inherits: `SECURITY.md`, `CONTRIBUTING.md`,
  `SUPPORT.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant 3.0), issue forms (`.github/ISSUE_TEMPLATE/`: bug, feature; blank issues off) and the pull request template
  (`.github/pull_request_template.md`).

This repo must stay public: making it private removes the profile page and the defaults. `workflow-templates/` come
when needed.

Keep it short and free of anything private: no repo names that are not public yet, no names of people or clients.

Checks: `prek run --all-files` (whitespace, YAML, TOML, markdownlint, gitleaks, zizmor, needs.yaml); the `gate` job
runs the same on every push and pull request
([![check](https://github.com/evocaslab/.github/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/evocaslab/.github/actions/workflows/check.yml)).
Dependabot keeps the action pins and hook revisions current (7-day cooldown).

## Shared gate

The composite action [actions/gate](actions/gate/action.yml) checks out the triggering commit, installs `just`, `prek`
when required for `ci` in `needs.yaml`, and (on GitHub-hosted runners) the `apt` packages `needs.yaml` asks for, runs
the repo's own `just ci-setup` when that recipe exists, checks `needs check --context ci`, then runs `just q-check`, and
writes `ci-summary.json` (stage times, cache hits, JUnit totals and each test's name, time and result, without messages
or output).
The caller pins it by full commit SHA. With `sensitive: true` it refuses GitHub-hosted runners, keeps every log and
report in the runner's `/cache` mount and prints counts only.

[workflow-templates/gate.yml](workflow-templates/gate.yml) is the caller to copy. It runs public repos on
`ubuntu-latest` and private ones, always sensitive, on the runners named by the repository variable `RUNNER` (valid
JSON, e.g. `["self-hosted", "linux"]` or `"my-runner"`).

## Security check

[security.yml](.github/workflows/security.yml) is a reusable workflow for public repos: pinned osv-scanner, zizmor and
gitleaks ([versions and checksums](scripts/security-tools.toml)) over the lockfiles, the workflows and the whole
history. Findings appear under the repo's Security tab, the log holds counts only, and known exploited advisories (CISA
KEV) are raised to the top. Each run first proves that every scanner still finds a known-bad sample; a scanner that did
not run fails the run.

[workflow-templates/security.yml](workflow-templates/security.yml) is the caller to copy. An accepted OSV advisory goes
into a root `osv-scanner.toml`, with a reason and an `ignoreUntil` date at most 90 days ahead; secrets are never
accepted.

## Mutation tests

[rust-mutants.yml](.github/workflows/rust-mutants.yml) is a reusable workflow for public Rust repos: `cargo mutants`
changes the code in small steps and runs the tests, split over parallel hosted runners. A change that no test notices is
a missing test; the run's summary lists them. It uses no secret and a read-only token. Run it nightly on the changed
lines, or by hand on all code; never as a required check of a merge. Pin the full commit SHA of this repo:

```yaml
name: mutants
on:
  schedule: [{ cron: "17 2 * * *" }]
permissions: {}
jobs:
  mutants:
    uses: evocaslab/.github/.github/workflows/rust-mutants.yml@<sha> # main
    permissions: { contents: read }
    with: { since: "26 hours ago", shards: 2 } # no `since`: all code
```

## Release kit

Reusable workflows (`workflow_call`) that publish a tool from a pushed version tag. Each verifies that the tag equals
the package version and that the commit is on `main`, builds without a cache, attests or publishes by trusted
publishing (OIDC, no token) and creates the GitHub release. The runner is the input `runs-on`, else the caller's
repository variable `RUNNER`, else `ubuntu-latest`. A re-run never replaces a file already on a release; after a failed
publish use "Re-run failed jobs", which keeps the first build.

| Workflow | For | Main inputs |
| --- | --- | --- |
| `rust-cli-release.yml` | Rust CLI: per-target archives, `SHA256SUMS`, attestations (for `cargo binstall`) | `bin`, `package`, `targets`, `binstall-check`, `attest`, `dry-run` |
| `python-cli-release.yml` | Python package: `uv build`, attestations, GitHub release (the caller publishes) | `package-dir`, `attest` |
| `rust-lib-release.yml` | Rust library: checks, GitHub release (notes = the tag's `CHANGELOG.md` section; no section fails before publishing), crates.io | `package`, `publish`, `environment`, `test-command`, `changelog` |
| `npm-release.yml` | npm package: build, pack, publish with provenance | `node-version`, `package-dir`, `environment` |

Each caller is a short `.github/workflows/release.yml` in the tool repo. It starts on a `v*` tag and grants the
permissions the called jobs ask for. The examples use `@main`; after this lands, pin the full commit SHA of this repo
(`@<sha> # main`). The trusted publisher on the registry names the caller's file name.

Notes:

- Protect the environments `pypi`, `testpypi`, `crates-io` and `npm` of the tool repo: deployment tags `v*`, and
  optional required reviewers. The trusted publisher names the same environment.
- Attestations need a public repo (a private one needs GitHub Enterprise): pass `attest: false` there; the release then
  has no attestations.
- `rust-cli-release.yml` builds the macOS targets on Linux without an Apple SDK: a binary that links an Apple
  framework needs its own macOS job. `dry-run: true` builds the archives only, to test a change to the workflow from
  a pull request (the caller still grants the permissions of the skipped jobs).
  zig is installed by hash (`zig-version` with `zig-sha256`), and a macOS binary with another minimum version, or
  an arm64 one without an ad-hoc signature, fails the build.
- `rust-cli-release.yml` names each archive `<package>-<target>-v<version>.tar.gz` (`.zip` for Windows) with the binary
  `<bin>` inside a folder of the same name, which is cargo-binstall's default layout. If your names differ, set
  `[package.metadata.binstall] pkg-url` and `bin-dir` in `Cargo.toml`.
- `binstall-check: true` installs the version with `cargo binstall` after the release, so that version must already be
  on crates.io: publish the crate first.
- `npm-release.yml` publishes from a GitHub-hosted runner always (trusted publishing needs it) and adds provenance only
  for a public repo; a version already on npm is skipped.
- A repo whose own `release.yml` already makes the GitHub release (wheels, crates) adds a job that `needs` that job and
  calls `rust-cli-release.yml`: the archives are added to the release, and its `SHA256SUMS` keeps the earlier lines.
  The merged `SHA256SUMS` itself has no attestation; each archive has one.
- Known limits: one unique runner label (a label shared by several runners may run jobs on different machines).
  Trusted publishing to crates.io and npm from a reusable workflow is not proven yet. With immutable releases on, files
  cannot be added to an existing release, so call one workflow per release. `npm-release.yml` publishes with
  `--access public`.
- PyPI [does not support a reusable workflow as a trusted publisher](https://docs.pypi.org/trusted-publishers/troubleshooting/):
  the Python caller has its own `publish` job, as below.

```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions: {}
jobs:
  release:
    uses: evocaslab/.github/.github/workflows/rust-cli-release.yml@main
    permissions: { contents: write, id-token: write, attestations: write }
    with: { bin: mytool, package: my-crate-name, binstall-check: true }
```

```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions: {}
jobs:
  release:
    uses: evocaslab/.github/.github/workflows/python-cli-release.yml@main
    permissions: { contents: write, id-token: write, attestations: write }
  publish:
    needs: release
    runs-on: ubuntu-latest
    environment: pypi
    permissions: { id-token: write }
    steps:
      - uses: actions/download-artifact@<commit-sha> # v8, pinned by you
        with: { name: dist, path: dist }
      - uses: pypa/gh-action-pypi-publish@<commit-sha> # v1, pinned by you
        with: { skip-existing: true }
```

```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions: {}
jobs:
  release:
    uses: evocaslab/.github/.github/workflows/rust-lib-release.yml@main
    permissions: { contents: write, id-token: write }
    with: { package: my-crate-name } # publishes only with `publish: true` or the variable PUBLISH_CRATES=true
```

```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions: {}
jobs:
  release:
    uses: evocaslab/.github/.github/workflows/npm-release.yml@main
    permissions: { contents: write, id-token: write }
    with: { node-version: "24" }
```

## Needs

What this repo needs is declared in [needs.yaml](needs.yaml); the table below is generated by `needs render` (`uvx --from evocaslab-needs==0.1.2 needs render`).

<!-- needs:begin -->
| Need | Contexts | Level | Why |
| --- | --- | --- | --- |
| `git` (tool) | develop, ci | required | version control and worktrees |
| `prek` (tool) | develop, ci | required | runs the gate hooks (CI pins the same version) |
| `uv` (tool) | develop, ci | required | runs the profile generator and its tests |
| `node` (tool) | develop, ci | required | prek runs the markdownlint hook on Node |
| `gh` (tool) | develop | optional | issues and pull requests |
<!-- needs:end -->

## License

Documentation and text (every `*.md` file): CC BY 4.0 (`LICENSES/CC-BY-4.0.txt`), except `CODE_OF_CONDUCT.md`,
adapted from the Contributor Covenant 3.0 under CC BY-SA 4.0 (`LICENSES/CC-BY-SA-4.0.txt`). Workflows and configuration: licensed
under either of the Apache License 2.0 (`LICENSE-APACHE`) or the MIT license (`LICENSE-MIT`), at your option. The
EvoCAS Lab name and logo are not licensed by these terms.

Unless you explicitly state otherwise, any contribution intentionally submitted for inclusion in the work by you, as
defined in the Apache-2.0 license, shall be licensed as above, without any additional terms or conditions.
