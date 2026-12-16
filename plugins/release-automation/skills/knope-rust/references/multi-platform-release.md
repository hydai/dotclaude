# Multi-Platform Release Workflow

Complete workflow template for building Rust CLI binaries across Linux, macOS, and Windows, publishing to GitHub Releases and crates.io. Based on production patterns from wasmedgeup. Fill the `<sha>`, `<tag>` and `<knope-version>` slots from the lookup in SKILL.md Step 2.

## 1. Multi-Platform Build Matrix

Build binaries for 7 targets using a matrix strategy with cross-compilation.

```yaml
name: Release

on:
  pull_request:
    types: [closed]
  workflow_dispatch:

permissions: {}

jobs:
  build:
    if: |
      (github.head_ref == 'release' && github.event.pull_request.merged == true)
      || github.event_name == 'workflow_dispatch'
    strategy:
      fail-fast: true
      matrix:
        include:
          - target: x86_64-unknown-linux-gnu
            os: ubuntu-latest
          - target: x86_64-unknown-linux-musl
            os: ubuntu-latest
          - target: aarch64-unknown-linux-gnu
            os: ubuntu-latest
          - target: aarch64-unknown-linux-musl
            os: ubuntu-latest
          - target: x86_64-apple-darwin
            os: macos-latest
          - target: aarch64-apple-darwin
            os: macos-latest
          - target: x86_64-pc-windows-msvc
            os: windows-latest
    runs-on: ${{ matrix.os }}
    permissions:
      contents: read
    steps:
      - name: Harden runner
        uses: step-security/harden-runner@<sha> # <tag>
        with:
          egress-policy: audit

      - uses: actions/checkout@<sha> # <tag>

      - name: Setup cross-compilation toolchain
        uses: taiki-e/setup-cross-toolchain-action@<sha> # <tag>
        with:
          target: ${{ matrix.target }}

      - name: Install Rust toolchain
        uses: dtolnay/rust-toolchain@stable
        with:
          targets: ${{ matrix.target }}

      - name: Rust cache
        uses: Swatinem/rust-cache@v2

      - name: Build release binary
        run: cargo build --release --target ${{ matrix.target }}

      - name: Package artifact (Unix)
        if: runner.os != 'Windows'
        run: |
          BINARY_NAME=my-app
          tar -czf ${BINARY_NAME}-${{ matrix.target }}.tgz -C target/${{ matrix.target }}/release ${BINARY_NAME}

      - name: Package artifact (Windows)
        if: runner.os == 'Windows'
        shell: pwsh
        run: |
          $BINARY_NAME = "my-app"
          Compress-Archive -Path "target/${{ matrix.target }}/release/${BINARY_NAME}.exe" -DestinationPath "${BINARY_NAME}-${{ matrix.target }}.zip"

      - name: Upload artifact
        uses: actions/upload-artifact@<sha> # <tag>
        with:
          name: ${{ matrix.target }}
          path: |
            *.tgz
            *.zip
          if-no-files-found: error
```

**Customization:**
- Replace `my-app` with your binary name (the `[[bin]]` name from `Cargo.toml`)
- Adjust the matrix targets for your supported platforms
- Add cross-compilation dependencies if needed for specific targets

## 2. Release Job

Downloads all build artifacts and runs `knope release` to create the GitHub Release with attached binaries.

```yaml
  release:
    needs: build
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - name: Harden runner
        uses: step-security/harden-runner@<sha> # <tag>
        with:
          egress-policy: audit

      - uses: actions/checkout@<sha> # <tag>
        with:
          fetch-depth: 0

      - uses: actions/download-artifact@<sha> # <tag>
        with:
          path: artifacts/
          merge-multiple: true

      - uses: knope-dev/action@<sha> # <tag>
        with:
          version: <knope-version>

      - name: Run knope release
        run: knope release --verbose
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

**Key points:**
- `merge-multiple: true` on download-artifact flattens all matrix artifacts into a single `artifacts/` directory
- `fetch-depth: 0` is required for knope to parse the full git history
- The `assets = "artifacts/*"` in `knope.toml` tells knope to attach all files in that directory to the GitHub Release

## 3. Crates.io Publishing

Optional job to publish the crate to crates.io using OIDC token authentication (no long-lived API token needed).

```yaml
  publish-crate:
    needs: release
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write
    steps:
      - name: Harden runner
        uses: step-security/harden-runner@<sha> # <tag>
        with:
          egress-policy: audit

      - uses: actions/checkout@<sha> # <tag>

      - name: Install Rust toolchain
        uses: dtolnay/rust-toolchain@stable

      - name: Authenticate with crates.io
        id: auth
        uses: rust-lang/crates-io-auth-action@<sha> # <tag>

      - name: Publish to crates.io
        run: cargo publish
        env:
          CARGO_REGISTRY_TOKEN: ${{ steps.auth.outputs.token }}
```

**Requirements:**
- `id-token: write` permission is required for OIDC authentication
- The crate must be configured for trusted publishing on crates.io (see the [crates.io trusted publishing docs](https://crates.io/docs/trusted-publishing))
- `rust-lang/crates-io-auth-action` returns a short-lived token as its `token` output, and `cargo publish` reads it from `CARGO_REGISTRY_TOKEN` — no long-lived secret needed

## 4. Security Hardening

Every job in the workflow should include `step-security/harden-runner`:

```yaml
- name: Harden runner
  uses: step-security/harden-runner@<sha> # <tag>
  with:
    egress-policy: audit
```

This must be the **first step** in every job. It monitors network egress during the job and can be configured to block unauthorized outbound connections, providing defense against supply-chain attacks where compromised dependencies attempt to exfiltrate data.

**Egress policies:**
- `audit` — Logs all outbound connections (recommended starting point)
- `block` — Blocks all outbound connections not in an allow list (strict mode)
