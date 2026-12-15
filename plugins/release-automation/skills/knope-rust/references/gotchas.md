# Knope Release Automation — Gotchas

Hard-won pitfalls discovered through real-world setup. Check this list when debugging CI failures or reviewing workflow security.

## 1. knope-dev/action Requires Full Semver Tags and SHA Pinning

**Wrong:**
```yaml
- uses: knope-dev/action@v2  # Does NOT exist
```

**Better (full semver):**
```yaml
- uses: knope-dev/action@v2.1.0
```

**Best (SHA-pinned with version comment):**
```yaml
- uses: knope-dev/action@407e9ef7c272d2dd53a4e71e39a7839e29933c48 # v2.1.0
  with:
    version: 0.22.2
```

Unlike official GitHub Actions (e.g., `actions/checkout@v6`) which maintain floating major version tags, the `knope-dev/action` repository only publishes exact semver tags. There is no `v2` tag — only `v2.1.0`, `v2.0.0`, etc.

SHA pinning is the recommended approach for production workflows. It provides reproducibility and protection against tag mutation attacks. Add a version comment for human readability.

## 2. fetch-depth: 0 Is Required for Knope Commands

Knope parses the full git commit history to:
- Find commits since the last release tag
- Parse conventional commit prefixes (`feat:`, `fix:`, etc.)
- Determine the version bump and generate changelog entries

Without `fetch-depth: 0`, GitHub Actions performs a shallow clone (depth 1), and knope will either:
- Find no commits to include
- Produce an incomplete changelog
- Fail to determine the correct version bump

**Required in:** Any checkout step that precedes `knope prepare-release` or `knope release`.

**Not required in:** Build-only jobs that don't run knope commands.

## 3. Artifact Upload/Download Version Pairing

Use this combination:
- `actions/upload-artifact@v6` (upload) — SHA: `b7c566a772e6b6bfb58ed0dc250532a479d7789f`
- `actions/download-artifact@v7` (download) — SHA: `37930b1c2abaa49bbe596cd826c3c89aef350131`

The v6 upload API pairs with the v7 download API. Using `download-artifact@v5` or `@v6` with `upload-artifact@v6` can cause compatibility issues. The v6 upload + v7 download is the tested, safe pairing.

## 4. Version Source for Tauri Apps

A Tauri 2 app takes its version from `version` in `tauri.conf.json` if that field is set (a version, or the path to a `package.json` that has one). Only without the field does it use the Tauri crate's `Cargo.toml`. Check the config first.

Without the field, point `versioned_files` at the crate:

```toml
[package]
versioned_files = ["crates/lt-tauri/Cargo.toml", "Cargo.lock"]
```

With the field set, also list `crates/lt-tauri/tauri.conf.json` (or the `package.json`), or delete the field so that the crate's version is used. Knope requires all listed files to have the same version before the first run.

## 5. github.head_ref in if: Expressions Is Safe

Security scanners and hooks may flag `github.head_ref` as a risky input for GitHub Actions injection. However, the usage in release workflows:

```yaml
if: github.head_ref == 'release' && github.event.pull_request.merged == true
```

is **safe** because:
- It's evaluated in a GitHub Actions `if:` expression context
- It is NOT interpolated into a `run:` shell block
- GitHub Actions expressions are evaluated by the runner, not by bash
- There is no shell injection vector

The concern applies only when `github.head_ref` is used inside `run:` blocks like `run: echo "${{ github.head_ref }}"`, where a malicious branch name could inject shell commands.

## 6. Bootstrapping the First Release

After initial setup, the `prepare-release` workflow runs on the next push to main but won't create a release PR unless there are conventional commits (`feat:`, `fix:`) since the **last release tag**.

If the project has no release tags yet:
1. Create an initial tag: `git tag v0.1.0 && git push --tags`
2. Make a conventional commit: `git commit -m "feat: initial release"`
3. Push to main — knope will now create the first release PR

Without the bootstrap tag, knope may process the entire commit history or produce unexpected results.

## 7. Knope Binary Version Pinning

The `knope-dev/action` installs a specific knope binary version via the `version` parameter:

```yaml
- uses: knope-dev/action@407e9ef7c272d2dd53a4e71e39a7839e29933c48 # v2.1.0
  with:
    version: 0.22.2
```

The **action tag** (`v2.1.0`) and the **knope binary version** (`0.22.2`) are independent. The action tag controls the installer script; the version parameter controls which knope release gets downloaded. Pin both for reproducible CI.

## 8. Permissions Block

The `prepare-release` workflow needs both:
```yaml
permissions:
  contents: write
  pull-requests: write
```

Without `pull-requests: write`, knope cannot create the release PR. Without `contents: write`, it cannot push the changelog updates.

The `release` workflow only needs `contents: write` (to create the GitHub Release).

## 9. CreatePullRequest Needs Template Tables

`title` and `body` are tables with a required `template` key.

**Wrong — knope rejects the whole config:**
```toml
[[workflows.steps]]
type = "CreatePullRequest"
base = "main"
title = "chore: prepare release $version"
body = "$changelog"
```

**Right:**
```toml
[[workflows.steps]]
type = "CreatePullRequest"
base = "main"

[workflows.steps.title]
template = "chore: prepare release $version"

[workflows.steps.body]
template = "$changelog"
```

`$version` and `$changelog` are replaced by default, so no `variables` map is needed. Both only work with a single `[package]`. With `[packages.*]`, knope stops with "Too many packages defined".

## 10. A Second Release PR After a Merge

Merging the release PR pushes to main, which triggers `prepare-release` again. The new version has no tag yet, because `release.yml` has only just started, so knope prepares the same changes once more and opens another release PR.

**Required skip condition on the prepare-release job:**
```yaml
if: "!contains(github.event.head_commit.message, 'chore: prepare release')"
```

Depending on the merge method and the repository's squash settings, the commit that lands on main may carry only the commit message or only the PR title. Both must contain the text, so `knope.toml` uses it in the `git commit` command and in the title of `CreatePullRequest`. If you change one, change all three.

## 11. Git User Configuration

GitHub Actions runners have no git user identity by default. Knope's `Command` steps that run `git commit` will fail without configuring one.

**Required before any git commit steps:**
```yaml
- name: Configure git user
  run: |
    git config user.name 'github-actions[bot]'
    git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
```

The `41898282+` prefix is the numeric user ID for the `github-actions[bot]` account. Using this ID ensures commits are properly attributed to the bot in GitHub's UI.

## 12. Let Only "Nothing to Release" Pass

When there are no releasable commits since the last release, `knope prepare-release` exits with a non-zero status and the code `releases::no_release`. That is a valid outcome, so the step lets this one code pass:

```yaml
- name: Run knope prepare-release
  shell: bash
  run: |
    log="$RUNNER_TEMP/knope.log"
    knope prepare-release --verbose 2>&1 | tee "$log" || grep -q 'releases::no_release' "$log"
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

`shell: bash` is required. It turns on `pipefail`, and without that the pipe hides knope's exit status.

Don't use `continue-on-error: true` instead. It also hides real errors, such as a `knope.toml` that a newer knope no longer accepts, and the only symptom is a release PR that never appears.
