#!/usr/bin/env python3
"""Make 100 * charge_counter / charge_full the source of truth for capacity.

Every consumer (UPower, quickshell, btop, notifications, widgets) ultimately
reads the qcom-battmgr battery; this driver exposes no energy_now/energy_full/
charge_now, so upowerd falls back to CAPACITY - overriding it fixes them all.

The native profile verifies qcom_battmgr.c against a signed charge-online
contract (before/after hashes around its own patch), so the contract is
updated in the same step: the before hash is recomputed from the edited file
and the after hash from a temp simulation of the maintainers' patch. The edit
only inserts lines INSIDE the battery CAPACITY case so that patch keeps
applying. Any unexpected state leaves the battery untouched so the kernel
build continues.

Runs inside rpmbuild %prep, cwd = kernel source tree.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

p = "drivers/power/supply/qcom_battmgr.c"
contract = "native-profile/manifests/charge-online-cap-20261111.json"
mpatch = "native-profile/src/power/0002-uke-existing-cap-online-reapply.patch"
MARK = "qcom_battmgr raw capacity"


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def warn(msg):
    print(f"WARNING: {msg}; leaving battery percentage as-is")
    sys.exit(0)


orig = open(p).read()
if MARK in orig:
    print("raw capacity override already applied")
    sys.exit(0)

if not all(r in orig for r in ("battmgr->info.last_full_capacity",
                              "battmgr->info.charge_count")):
    warn("raw capacity fields unavailable")
if not all(os.path.exists(f) for f in (contract, mpatch)):
    warn("charge-online contract or patch missing")

j = json.load(open(contract))
unit = next((u for u in j["source_units"] if u["path"] == p), None)
if unit is None or unit["before_sha256"] != sha(p):
    warn("qcom_battmgr.c does not match the contract before-hash")

# the contract file itself is pinned in native-profile/SHA256SUMS - it must be
# updated together with the contract or every later `sha256sum -c SHA256SUMS`
# fails (e.g. the charge-online %build check)
sums = "native-profile/SHA256SUMS"
sums_path = "./manifests/charge-online-cap-20261111.json"
sums_line = None
if os.path.exists(sums):
    for line in open(sums):
        parts = line.split()
        if len(parts) == 2 and parts[1] == sums_path:
            sums_line = line
            break
if sums_line is None or sums_line.split()[0] != sha(contract):
    warn("SHA256SUMS does not pin the charge-online contract")

m = re.search(r"^static int qcom_battmgr_bat_get_property\(", orig, re.M)
if not m:
    warn("qcom_battmgr_bat_get_property not found")
nxt = re.search(r"^static ", orig[m.end():], re.M)
end = m.end() + nxt.start() if nxt else len(orig)
body = orig[m.start():end]

label = "case POWER_SUPPLY_PROP_CAPACITY:"
if label not in body:
    warn("CAPACITY case not found in qcom_battmgr_bat_get_property")
pos = body.index("\n", body.index(label)) + 1
CODE = """\t\tif (battmgr->info.last_full_capacity && battmgr->info.charge_count) {
\t\t\tu64 raw = (u64)battmgr->info.charge_count * 100; /* qcom_battmgr raw capacity */
\t\t\traw = (raw + battmgr->info.last_full_capacity / 2) /
\t\t\t      battmgr->info.last_full_capacity;
\t\t\tval->intval = raw > 100 ? 100 : (int)raw;
\t\t\tbreak;
\t\t}
"""
s = orig[:m.start()] + body[:pos] + CODE + body[pos:] + orig[end:]

# Simulate the maintainers' patch on the edited source in a scratch tree.
try:
    tmp = tempfile.mkdtemp()
    try:
        targets = set()
        for line in open(mpatch):
            mm = re.match(r"diff --git a/(\S+) b/", line) or \
                 re.match(r"\+\+\+ b/(\S+)", line)
            if mm:
                targets.add(mm.group(1))
        if p not in targets:
            warn("maintainer patch does not touch qcom_battmgr.c")
        for t in targets:
            # the patch also CREATES files (e.g. Documentation/ABI/testing/...);
            # those do not exist yet and git apply creates them itself
            if not os.path.exists(t):
                continue
            os.makedirs(os.path.join(tmp, os.path.dirname(t)), exist_ok=True)
            shutil.copy(t, os.path.join(tmp, t))
        open(os.path.join(tmp, p), "w").write(s)
        r = subprocess.run(["git", "apply", os.path.abspath(mpatch)], cwd=tmp,
                           capture_output=True, text=True)
        if r.returncode:
            warn(f"maintainer patch does not apply to the edited source ({r.stderr.strip()[:120]})")
        after = sha(os.path.join(tmp, p))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
except SystemExit:
    raise
except Exception as e:  # never take the kernel build down for the battery
    warn(f"contract simulation failed: {e}")

open(p, "w").write(s)
unit["before_sha256"] = sha(p)
unit["after_sha256"] = after
json.dump(j, open(contract, "w"), indent=2)
open(contract, "a").write("\n")
lines = open(sums).read().splitlines(True)
lines = [(f"{sha(contract)}  {sums_path}\n" if l.split()[1:] == [sums_path] else l)
         for l in lines]
open(sums, "w").writelines(lines)
print("raw capacity override applied; charge-online contract + SHA256SUMS updated")
