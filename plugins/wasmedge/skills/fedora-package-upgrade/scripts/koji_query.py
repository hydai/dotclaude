#!/usr/bin/env python3
"""Read-only Koji queries over the public XML-RPC hub, for hosts without the koji CLI.

Usage (run with python3 -I so nothing in the cwd is imported):
  python3 -I koji_query.py latest <tag> <package>    # koji latest-build
  python3 -I koji_query.py task <task-id>            # koji taskinfo + arch children
  python3 -I koji_query.py build <nvr>               # build state, task id, completion
  python3 -I koji_query.py tags <nvr>                # tags the build carries
  python3 -I koji_query.py buildrpms <nvr> [substr]  # rpm names in a build
  python3 -I koji_query.py buildroot <nvra> [regex]  # koji rpminfo + list-buildroot

No credentials; every call is a read. `allow_none=True` is required because
getLatestBuilds takes an explicit None for the event argument.
"""
import re
import sys
import xmlrpc.client

HUB = "https://koji.fedoraproject.org/kojihub"
TASK_STATE = {
    0: "FREE",
    1: "OPEN",
    2: "CLOSED",
    3: "CANCELED",
    4: "ASSIGNED",
    5: "FAILED",
}
BUILD_STATE = {0: "BUILDING", 1: "COMPLETE", 2: "DELETED", 3: "FAILED", 4: "CANCELED"}


def main(argv):
    hub = xmlrpc.client.ServerProxy(HUB, allow_none=True)
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "latest":
        for b in hub.getLatestBuilds(argv[2], None, argv[3]):
            print(
                b["nvr"],
                f"build_id={b['build_id']}",
                f"completion={b['completion_time']}",
            )
    elif cmd == "task":
        task_id = int(argv[2])
        t = hub.getTaskInfo(task_id, True)
        print(
            "task",
            t["id"],
            f"state={TASK_STATE[t['state']]}",
            f"method={t['method']}",
            f"request={t['request'][:2]}",
        )
        for c in hub.getTaskChildren(task_id):
            print("  child", c["id"], TASK_STATE[c["state"]], c["method"], c["arch"])
    elif cmd == "build":
        b = hub.getBuild(argv[2])
        if not b:
            print("no build named", argv[2])
            return 1
        print(
            b["nvr"],
            f"state={BUILD_STATE[b['state']]}",
            f"task_id={b['task_id']}",
            f"completion={b['completion_time']}",
        )
    elif cmd == "tags":
        for t in hub.listTags(argv[2]):
            print(t["name"])
    elif cmd == "buildrpms":
        b = hub.getBuild(argv[2])
        names = sorted({r["name"] for r in hub.listBuildRPMs(b["id"])})
        print(" ".join(n for n in names if len(argv) < 4 or argv[3] in n))
    elif cmd == "buildroot":
        rpm = hub.getRPM(argv[2])
        if not rpm:
            print("no rpm named", argv[2])
            return 1
        pat = re.compile(argv[3]) if len(argv) > 3 else None
        print("buildroot", rpm["buildroot_id"], "of", argv[2])
        # listRPMs(buildID, buildrootID, imageID, componentBuildrootID) lists the rpms
        # installed in that buildroot, i.e. what `koji list-buildroot` prints
        comps = hub.listRPMs(None, None, None, rpm["buildroot_id"])
        for c in sorted(comps, key=lambda r: r["nvr"]):
            if pat is None or pat.search(c["name"]):
                print(c["nvr"], c["arch"])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
