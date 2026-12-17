# Release kit

Reusable `workflow_call` workflows for the organisation's repos. A repo's own `release.yml` stays short and calls them
by full commit SHA (`uses: evocaslab/.github/.github/workflows/<name>.yml@<sha>`). Every workflow sets
`permissions: {}` at the top and gives each job only what it uses.

| Workflow | What it does |
| --- | --- |
| `rust-cli-binaries.yml` | One archive per target (Linux gnu and musl, macOS, Windows MSVC), cross-built on one Linux runner, `SHA256SUMS-binaries` and build-provenance attestations. Uploads `binaries-*` artifacts for the caller's release job. |
| `binstall-check.yml` | After the crate and the GitHub release exist: `cargo binstall --disable-strategies compile,quick-install` installs the crate and runs `--version`. |

## Rust CLI

Caller, after its own verify job:

```yaml
binaries:
  needs: verify
  permissions: { contents: read, id-token: write, attestations: write }
  uses: evocaslab/.github/.github/workflows/rust-cli-binaries.yml@<sha>
  with: { binary: tierline, package: evocaslab-tierline }
```

The release job downloads `binaries-*` and attaches the archives and `SHA256SUMS-binaries` to the GitHub release.

Archives are `<bin>-<target>-v<version>.tar.gz` (`.zip` for Windows) with the binary at the root. A crate whose name
differs from its binary tells `cargo binstall` so in its `Cargo.toml`:

```toml
[package.metadata.binstall]
pkg-url = "{ repo }/releases/download/v{ version }/<bin>-{ target }-v{ version }.{ archive-format }"
bin-dir = "{ bin }{ binary-ext }"
pkg-fmt = "tgz"

[package.metadata.binstall.overrides.x86_64-pc-windows-msvc]
pkg-fmt = "zip"
```

A README names `cargo binstall` only after `binstall-check` passed for a release.

Private repos pass `runner: ${{ vars.RUNNER || 'ubuntu-latest' }}` so the jobs run on HQ's runners. No job needs a
paid macOS or Windows host; signing and notarising come with the cross image once keys exist.
