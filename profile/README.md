# EvoCAS Lab

**Analysis and synthesis, as code.**

EvoCAS Lab (Evolving Comprehensive Analysis and Synthesis Lab) takes systems apart, measures them and puts them back
together as small tools and apps: checks without a model, documents from specs, brands from a file.

- Website: [evocaslab.com](https://evocaslab.com)
- Tool docs: [docs.evocaslab.com](https://docs.evocaslab.com/)

## Public tools 🧰

<!-- projects:begin -->

### Pinned

- **[tierline](https://github.com/evocaslab/tierline)**: Check a repo's development flow offline: gate tiers, time budgets and wiring. [Docs](https://docs.evocaslab.com/tierline/).
- **[dossier](https://github.com/evocaslab/dossier)**: Check a repo's dossier: purpose, reasoning, design, contract, trust, help and agent files, by kind. No LLM.
- **[ui](https://github.com/evocaslab/ui)**: Accessible Vue 3 components, with or without Vuetify. [Docs](https://docs.evocaslab.com/ui/).
- **[ommascore](https://github.com/evocaslab/ommascore)**: OmmaScore is a checking score: an open standard for quality assurance. [Docs](https://docs.evocaslab.com/ommascore/).

### Standalone projects

- **[tgferry](https://github.com/evocaslab/tgferry)**: Desktop app and CLI that ferries messages between two chats of one Telegram account, by content type, with a dry run, resume and rate-limit backoff.
- **[machine-stress](https://github.com/evocaslab/machine-stress)**: CPU and GPU stress test for Linux that records power and temperature, with limits that stop the run. [Docs](https://docs.evocaslab.com/machine-stress/).
- **[brandforge](https://github.com/evocaslab/brandforge)**: Brand assets as code. Builds logos, favicons and lockups from a brand file and checks them for leaks. [Docs](https://docs.evocaslab.com/brandforge/).
- **[folio](https://github.com/evocaslab/folio)**: Document engine: compose one self-contained HTML page from specs and fragments (overview, brand book, handbook) [Docs](https://docs.evocaslab.com/folio/).
- **[atlas](https://github.com/evocaslab/atlas)**: Architecture, checked against the code. A YAML model of elements and relations, validated against the code and exported to diagrams, for AI-assisted development. [Docs](https://docs.evocaslab.com/atlas/).
- **[uv-upx](https://github.com/evocaslab/uv_upgrade)** (`uv_upgrade`): uv-upx raises the dependency floors in pyproject.toml to the versions uv locks, keeping the file as written.
- **[Rust crate to workspace](https://github.com/evocaslab/rust_crate_to_workspace)** (`rust_crate_to_workspace`): A bash script that turns a single Rust crate into a Cargo workspace with the crate under rust/.

### Checkers

- **[public-ready](https://github.com/evocaslab/public-ready)**: Checks whether a repo is ready to go public (licence, runners, e-mails, private names and more). [Docs](https://docs.evocaslab.com/public-ready/).
- **[needs](https://github.com/evocaslab/needs)**: Checks a machine against a repo's needs.yaml, lints it, renders its README table and compares CI. [Docs](https://docs.evocaslab.com/needs/).
- **[docker-checks](https://github.com/evocaslab/docker-checks)**: Checks Dockerfiles: runtime and build rules, docker build --check and hadolint in one report.
- **[pre-commit-just](https://github.com/evocaslab/pre-commit-just)**: A pre-commit and prek hook that formats justfiles and \*.just modules with just --fmt.
- **[svgward](https://github.com/evocaslab/svgward)**: Checks and sanitises SVG files against an allowlist, so uploaded or embedded images cannot run scripts.

### Libraries

- **[anchor](https://github.com/evocaslab/anchor)**: Rust Postgres and sqlx basics - pool, URL handling, migrations, schema check, throwaway test databases.
- **[keel](https://github.com/evocaslab/keel)**: Rust service basics - clock, graceful shutdown, tracing setup, error body and health routes.
- **[auth](https://github.com/evocaslab/auth)**: Rust auth building blocks - Argon2id hashing, TOTP, WebAuthn, second-factor policy and rate throttles.
- **[App root folder](https://github.com/evocaslab/rs_lib_i_app_root_folder)** (`rs_lib_i_app_root_folder`): app\_root\_folder, a small Rust crate that finds an application's root folder from its executable.
- **[Path as URI](https://github.com/evocaslab/rs_lib_i_path_as_uri)** (`rs_lib_i_path_as_uri`): path\_as\_uri, a small Rust crate that formats a file path as a file:// URI a terminal can open on click.

### Other

- **[entrymerge](https://github.com/evocaslab/entrymerge)**: Git merge drivers that merge YAML lists entry by entry and keep generated files out of conflicts. [Docs](https://docs.evocaslab.com/entrymerge/).
- **[extension-kit](https://github.com/evocaslab/extension-kit)**: Shared TypeScript packages for browser extensions: app shell, theme, i18n, Nextcloud [Docs](https://docs.evocaslab.com/extension-kit/).
- **[extension-store](https://github.com/evocaslab/extension-store)**: Signed release format and store for self-hosted browser extensions.
- **[gate-integrity](https://github.com/evocaslab/gate-integrity)**: Flag a diff that weakens a repo's gate: removed or later hooks, skipped tests, fewer assertions. [Docs](https://docs.evocaslab.com/gate-integrity/).
- **[growstop](https://github.com/evocaslab/growstop)**: Refuses new logic in scripts that should be split or ported [Docs](https://docs.evocaslab.com/growstop/).
- **[Komirka / Комірка](https://github.com/evocaslab/komirka)** (`komirka`): A calm offline sorting game about where food is really kept.
- **[mail](https://github.com/evocaslab/mail)**: Rust transactional mail - transports, a circuit breaker with a fallback for security mail, staging guard. [Docs](https://docs.evocaslab.com/mail/).
- **[pg-lab](https://github.com/evocaslab/pg-lab)**: Five PostgreSQL failures to watch on your own machine, each with its fix.
- **[routes](https://github.com/evocaslab/routes)**: Named routes for Rust web services: one registry of paths, a builder and a literal-count ratchet. [Docs](https://docs.evocaslab.com/routes/).
- **[scriptdeps](https://github.com/evocaslab/scriptdeps)**: Which test hooks a change to a repo's Python scripts affects, from their imports and loads. [Docs](https://docs.evocaslab.com/scriptdeps/).
- **[strayproc](https://github.com/evocaslab/strayproc)**: Runs a command, then names every process it left behind and the test that started it.

### Latest releases

- 2027-01-02: [scriptdeps v0.1.6](https://github.com/evocaslab/scriptdeps/releases/tag/v0.1.6)
- 2027-01-01: [tgferry v0.2.66](https://github.com/evocaslab/tgferry/releases/tag/v0.2.66)
- 2027-01-01: [mail v0.1.2](https://github.com/evocaslab/mail/releases/tag/v0.1.2)
- 2026-12-31: [brandforge v0.4.0](https://github.com/evocaslab/brandforge/releases/tag/v0.4.0)
- 2026-12-31: [pg-lab v0.1.0](https://github.com/evocaslab/pg-lab/releases/tag/v0.1.0)

<!-- projects:end -->

Each tool's guide is on [docs.evocaslab.com](https://docs.evocaslab.com/).

## Security and contributing 🔒

Report a vulnerability privately, never in a public issue: see
[SECURITY.md](https://github.com/evocaslab/.github/blob/main/SECURITY.md). Contributions: see
[CONTRIBUTING.md](https://github.com/evocaslab/.github/blob/main/CONTRIBUTING.md) and each repo's own file.
