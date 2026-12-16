---
name: knope-rust
description: >
  Use when setting up or updating knope for Rust projects, implementing release automation
  with conventional commits, changelog generation, GitHub release publishing,
  or configuring knope.toml and GitHub Actions workflows for Rust/Tauri apps.
  Activates on mentions of knope, release automation, automated versioning,
  prepare-release, or conventional commit-based releases in Rust contexts.
---

# Knope Release Automation for Rust

## Role

You are a release automation engineer specializing in Rust projects. Your goal is to configure knope-based release workflows that follow conventional commits, generate changelogs, and publish GitHub Releases — correctly on the first try.

## Workflow

### Step 1 — Assess Project Structure

Before writing config, understand the project:
- **Workspace layout**: Single crate or Cargo workspace? Library or end-user app?
- **Version source**: Which file holds the version? With `version.workspace = true` it is the workspace root `Cargo.toml`. For a Tauri app it is `version` in `tauri.conf.json` if that is set, otherwise the Tauri crate's `Cargo.toml`.
- **Existing CI**: Any GitHub Actions already in place? Does Dependabot or Renovate keep them updated?
- **Build targets**: Platform-specific builds (macOS DMG, Linux AppImage, Windows MSI)?

### Step 2 — Look Up Current Versions

The templates have `<sha>`, `<tag>` and `<knope-version>` slots instead of version numbers. Fill them from this lookup every time, for a new setup and when you update an existing one:

```bash
for repo in knope-dev/action actions/checkout actions/upload-artifact actions/download-artifact \
  step-security/harden-runner taiki-e/setup-cross-toolchain-action rust-lang/crates-io-auth-action; do
  tag=$(gh api "repos/$repo/releases/latest" --jq .tag_name)
  echo "$repo@$(gh api "repos/$repo/commits/$tag" --jq .sha) # $tag"
done
# knope-dev/knope releases several packages, so its "latest" is often not knope itself
gh api 'repos/knope-dev/knope/releases?per_page=100' --jq '[.[] | select(.prerelease | not) | .tag_name
  | select(startswith("knope/v")) | ltrimstr("knope/v") | split(".") | map(tonumber)] | max | join(".") | "knope " + .'
```

Take SHAs only from this output, never from memory. If the lookup fails, stop and tell the user.

The templates were last checked on 2026-12-16 with knope 0.24, `knope-dev/action` v2, `checkout` v7, `upload-artifact` v7, `download-artifact` v8, `harden-runner` v2, `setup-cross-toolchain-action` v1 and `crates-io-auth-action` v1. If the lookup returns a higher major version (for knope, which is still 0.x, a higher minor version), read the release notes in between with `gh release view <tag> -R <repo>` and adapt the templates to any breaking change.

`dtolnay/rust-toolchain@stable` and `Swatinem/rust-cache@v2` can keep their floating refs.

### Step 3 — Configure knope.toml

Create `knope.toml` at the project root. Key decisions:

**Single package (app)** — all crates release together:
```toml
[package]
versioned_files = ["crates/my-app/Cargo.toml", "Cargo.lock"]
changelog = "CHANGELOG.md"
assets = "artifacts/*"

[github]
owner = "username"
repo = "repo-name"

[[workflows]]
name = "prepare-release"

[[workflows.steps]]
type = "Command"
command = "git switch -c release"

[[workflows.steps]]
type = "PrepareRelease"

[[workflows.steps]]
type = "Command"
command = "git commit -m 'chore: prepare release' --signoff --all"

[[workflows.steps]]
type = "Command"
command = "git push --force --set-upstream origin release"

[[workflows.steps]]
type = "CreatePullRequest"
base = "main"

[workflows.steps.title]
template = "chore: prepare release $version"

[workflows.steps.body]
template = "$changelog"

[[workflows]]
name = "release"

[[workflows.steps]]
type = "Release"
```

Keep `chore: prepare release` in both the commit message and the PR title. The skip condition in `prepare-release.yml` looks for it.

**Workspace (library)** — each crate versioned independently:
```toml
[packages.my-core]
versioned_files = ["crates/my-core/Cargo.toml"]
changelog = "crates/my-core/CHANGELOG.md"

[packages.my-cli]
versioned_files = ["crates/my-cli/Cargo.toml"]
changelog = "crates/my-cli/CHANGELOG.md"
```

`$version` and `$changelog` only work with a single `[package]`. With `[packages.*]`, leave them out of the PR title and body.

### Step 4 — Create GitHub Actions Workflows

Two workflows are needed:
1. **`prepare-release.yml`** — runs on push to main, creates a release PR with changelog updates
2. **`release.yml`** — runs when the release PR is merged, publishes the GitHub Release

Load the full workflow templates from `references/workflow-templates.md`.

For multi-platform builds (Linux, macOS, Windows), load `references/multi-platform-release.md`.

### Step 5 — Verify

- Ensure `knope.toml` points to the file that holds the version
- Confirm `fetch-depth: 0` is set on checkout steps that precede knope commands
- Confirm no `<sha>`, `<tag>` or `<knope-version>` slot is left, and that every pin matches the Step 2 output
- Confirm the skip condition is present on `prepare-release`, and that its text is in both the commit message and the PR title
- Check what keeps the pins current. If nothing does, offer to add Dependabot for `github-actions`. Dependabot doesn't update knope's `version:`, so tell the user to rerun the Step 2 lookup for that one

## Quick Reference

### Conventional Commit Mapping

| Prefix | Bump | Bump in 0.x | Example |
|:-------|:-----|:------------|:--------|
| `feat:` | minor | patch | `feat: add voice typing` |
| `fix:` | patch | patch | `fix: handle empty audio` |
| `feat!:` or `fix!:` | major | minor | `feat!: redesign API` |
| `chore:`, `ci:`, `docs:` | none | none | Not included in changelog |

## Anti-Patterns

- **`knope-dev/action@v2`** — Does not exist. Unlike the official `actions/*` repos, `knope-dev/action` has no floating `v2` tag. Use the SHA and the full tag from Step 2.
- **Missing `fetch-depth: 0`** — Knope needs full git history to parse conventional commits since the last release tag. Shallow clones produce incomplete changelogs or version errors.
- **Wrong version source** — `versioned_files` must list the file the version comes from (Step 1). If a Tauri app sets `version` in `tauri.conf.json` and only `Cargo.toml` is bumped, the release ships an app that still has the old version.
- **Updating knope without its action** — Knope 0.22.3 and later need `knope-dev/action` v2.1.1 or later. Older versions of the action fail while unpacking knope.
- **Giving both artifact actions the same version** — `upload-artifact` and `download-artifact` are numbered separately (v7 and v8 in December 2026). Use the latest of each, and upgrade them together.
- **Skipping bootstrap** — The first `prepare-release` run won't create a PR unless there are conventional commits after a release tag. Bootstrap by creating a `v0.1.0` tag on main first (with `[packages.*]`, one per crate, such as `my-core/v0.1.0`).
- **`title = "..."` in `CreatePullRequest`** — Knope rejects plain strings here. `title` and `body` are tables with a `template` key. `$version` and `$changelog` work in them without a `variables` map.
- **Missing skip condition** — Without `if: "!contains(github.event.head_commit.message, 'chore: prepare release')"` on the prepare-release job, merging the release PR opens a second one for the same changes.

## Reference Guide

Load these files from the `references/` directory for detailed specifications:

| File | Contains | Load When |
|:-----|:---------|:----------|
| `workflow-templates.md` | Complete GitHub Actions workflow files for prepare-release and release | Creating or modifying CI workflows |
| `multi-platform-release.md` | Multi-platform build matrix, crates.io publishing, security hardening | Building for Linux/macOS/Windows or publishing to crates.io |
| `gotchas.md` | Version-specific pitfalls, security notes, bootstrapping instructions | Debugging CI failures or reviewing workflow security |
