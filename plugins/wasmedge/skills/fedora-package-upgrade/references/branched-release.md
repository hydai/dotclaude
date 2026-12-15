# Stable Branch Release (f4x)

Do this only after the Rawhide automatic Bodhi update is stable
(`koji latest-build f<NN> wasmedge` prints the new NVR). Repeat for each live
Fedora branch.

## Which branches are live

Ask Bodhi, not a hardcoded list and not the EOL wiki page:

```
bodhi releases list --rows 100
```

- Every `F<NN>` under `current` and `frozen` gets a build and a manual update
  (`frozen` is the branched, not-yet-released Fedora during its Final Freeze).
- `pending` holds Rawhide (already done) and the `F<NN>F` / `F<NN>C`
  Flatpak/Container variants, which are not dist-git branches — ignore them.
- Order newest → oldest, e.g. f45 → f44 → f43 in October 2026.

## The branch script

Each stable branch merges Rawhide, is `mock`-tested, then pushed, built, and given
a manual Bodhi update. Set `VERSION` and `BRANCH`, then:

```bash
#!/bin/bash
set -e
set -v

VERSION=<x.y.z>
BRANCH=45          # one of the live releases from `bodhi releases list`
TYPE=bugfix        # bugfix: fixes-only changelog section; security: security fixes; else enhancement
SEVERITY=unspecified   # with TYPE=security: low, medium, high, or urgent (the maintainer decides)

echo "Release $VERSION at f$BRANCH..."
fedpkg switch-branch f$BRANCH
git merge rawhide
git log --oneline -3                    # HEAD = the rawhide "Release $VERSION" commit
fedpkg mockbuild                        # builds the SRPM and mock-tests it in the branch's chroot
git status
git branch
read -p "Ready to push? <Ctrl-C> to cancel"   # human gate
fedpkg verrel                           # must print wasmedge-$VERSION-1.fc$BRANCH; -2/-3 = a commit after the bump
fedpkg push
fedpkg build
fedpkg update --type $TYPE --severity $SEVERITY --notes "Release $VERSION"
```

## Notes

- **`git merge rawhide`** brings the version bump, the hygiene commits, and the
  lookaside metadata from the Rawhide branch — no need to re-edit the spec on
  Fedora stable branches. It has always been a fast-forward for wasmedge (older
  branches also pick up mass-rebuild commits, harmless under `%autorelease`).
  Confirm first: `git merge-base --is-ancestor origin/f$BRANCH origin/rawhide`.
- **`fedpkg verrel` before the push** must print the same release number Rawhide
  shipped. If Rawhide already went out as `-2`/`-3`, keep that number here and in
  the gate commands; do not rewrite pushed dist-git history to get `-1`.
- **`fedpkg mockbuild`** builds the SRPM *and* mock-tests it in the branch's chroot
  in one step (auto-selecting `fedora-$BRANCH-<arch>`). It compiles both cmake
  configurations, so expect roughly twice the `fedpkg local` time (2.5 minutes on an
  Apple Silicon host for 0.18.0). Fix any failure before pushing; it is far cheaper
  than a failed Koji build.
- **mock inside a container** pulls a bootstrap image with podman by default. If it
  dies before compiling anything, re-run `fedpkg mockbuild -- --no-bootstrap-image`.
- **mock arch** is the builder's native arch — a valid smoke test, since Koji builds
  all arches anyway.
- **`fedpkg update`** is required: stable branches do NOT auto-open a Bodhi update.
  The `--type $TYPE --notes` form creates it without opening an editor and
  prints the `FEDORA-YYYY-...` ID. Type: `bugfix` for a fixes-only upstream
  release (0.18.1), `security` with `--severity` when it fixes security issues
  (0.18.2: `high`), `enhancement` otherwise. Notes are one line for this package
  (`Release <x.y.z>`, every update since 2023); the upstream changelog carries
  the detail. The first call logs in to Bodhi; later calls
  reuse the cached token. If it fails with `RemoteDisconnected`, check
  `bodhi updates query --builds wasmedge-$VERSION-1.fc$BRANCH` (nothing created →
  retry once); if the login hangs on a localhost callback, see the EPEL skill's
  gotchas (OIDC localhost callback).
- **The bodhi CLI is not a drop-in for `fedpkg update`.** `bodhi updates new` sends
  `autotime` and `autokarma` as False unless you pass `--autotime --autokarma`;
  `fedpkg update` (1.48) supports `--type security --severity` and leaves both on.
  An update without them does not go stable by itself. Check the output:
  `Autokarma: True  [-3, 3]` and `Autotime: True`. Fix it while it is in testing
  with `bodhi updates edit <ID> --autotime --autokarma`, which keeps the type,
  severity, and notes.
- If `fedpkg update` keeps failing, create the update on the Bodhi web UI:
  https://bodhi.fedoraproject.org/updates/new

## What to expect afterwards

- `current` releases: the update sits in `testing` and reaches stable on autotime
  after 7 days with karma 0 (every wasmedge update since 2025 went this way), or
  earlier with +3 karma. `CI Status: ... 1 result missing` / `gating: waiting`
  right after submission is Fedora CI still running; it passes within the hour.
- `frozen` release: the update stays in `testing` until the Final Freeze lifts, then
  lands with no action from you. If the previous version's update is still in
  `testing` there with `request=stable` (its autotime fired during the freeze),
  submitting the new one does **not** obsolete it: Bodhi skips updates that
  already request stable. Expected; after the freeze the old one goes stable
  first and the new one follows after its own testing time (F45, 0.18.0 →
  0.18.1, 2026-10-23).

## After all branches

Stable branches done. For RHEL/CentOS, continue with the
`wasmedge:epel-package-upgrade` skill (EPEL 8/9/10), from the same container.
