# Host-Side Status Checks Without the koji / bodhi CLIs

The assistant checks gates from the host, never from inside the packaging
container (the container holds the maintainer's credentials and every command in
it is theirs to run). A macOS or other host usually has neither `koji` nor
`bodhi` installed; both services have public, unauthenticated read APIs that
`curl` and the Python standard library cover. All of these are reads.

## Bodhi (REST, JSON)

```bash
# every update for the package: id, release, nvr, status, request, type, gating
curl -sS 'https://bodhi.fedoraproject.org/updates/?packages=wasmedge&rows_per_page=12' \
  -H 'Accept: application/json' | python3 -I -c '
import json,sys
for u in json.load(sys.stdin)["updates"]:
    print(u["updateid"], u["release"]["name"], u["builds"][0]["nvr"], u["status"],
          "request=%s" % u["request"], u["type"], "gating=%s" % u.get("test_gating_status"))'

# one build (before retrying a failed `fedpkg update`: empty list = nothing was created)
curl -sS 'https://bodhi.fedoraproject.org/updates/?builds=wasmedge-<x.y.z>-1.fc<NN>' -H 'Accept: application/json'

# live releases (which F<NN> / EPEL-N are current, frozen, pending)
curl -sS 'https://bodhi.fedoraproject.org/releases/?rows_per_page=100' -H 'Accept: application/json'
```

Fields worth reading: `status` (pending, testing, stable, obsolete, unpushed),
`request` (testing, stable, None), `type`, `date_stable`, `test_gating_status`
(`passed` is what autotime needs on gated Fedora releases; `ignored` on EPEL and
on packages without tests), `karma`.

## Koji (XML-RPC via the public hub)

`scripts/koji_query.py` wraps the calls the release needs; run it through the
interpreter from the skill directory:

```bash
python3 -I scripts/koji_query.py latest f<NN> wasmedge        # the Rawhide gate: new NVR = tagged = automatic update stable
python3 -I scripts/koji_query.py task <task-id>               # parent state plus buildSRPMFromSCM / buildArch / tagBuild children
python3 -I scripts/koji_query.py build wasmedge-<nvr>         # COMPLETE / FAILED, task id
python3 -I scripts/koji_query.py tags wasmedge-<nvr>          # f<NN>-updates-candidate until the update is pushed
python3 -I scripts/koji_query.py buildrpms llvm18-<ver> devel # does the pinned llvmNN-devel still exist in the tag
python3 -I scripts/koji_query.py buildroot wasmedge-<prev>-1.el8.x86_64 '^(llvm|lld|gcc-toolset)'   # koji rpminfo + list-buildroot: what Koji's real buildroot had
```

## dist-git (plain git)

```bash
git ls-remote https://src.fedoraproject.org/rpms/wasmedge.git rawhide f45 f44 f43 epel10 epel9 epel8   # did the push land
curl -sS https://src.fedoraproject.org/rpms/wasmedge/raw/rawhide/f/wasmedge.spec | head -5          # what is on the branch
```

An anonymous clone (`git clone https://src.fedoraproject.org/rpms/wasmedge.git`)
lets you run `git merge-base --is-ancestor origin/f<NN> origin/rawhide` before
telling the maintainer that `git merge rawhide` will fast-forward.

## Waiting for a gate

Poll once a minute and stop on a terminal state; the Rawhide automatic update
takes about five minutes from the Koji task closing to `status=stable`:

```bash
until python3 -I scripts/koji_query.py latest f<NN> wasmedge | grep -q 'wasmedge-<x.y.z>-1.fc<NN>'; do sleep 60; done
```

A Koji task that is `FREE` or `ASSIGNED` is queued, `OPEN` is building; only
`CLOSED`, `FAILED`, and `CANCELED` end the wait.
