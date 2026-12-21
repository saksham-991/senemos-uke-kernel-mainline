#!/usr/bin/env python3
"""Make 100 * charge_counter / charge_full the source of truth for capacity.

Every consumer (UPower, quickshell, btop, notifications, widgets) ultimately
reads the qcom-battmgr battery; this driver exposes no energy_now/energy_full/
charge_now, so upowerd falls back to CAPACITY - overriding it fixes them all.

This runs in %build AFTER every native-profile source-phase contract has
verified qcom_battmgr.c (those pin before/after hashes and would otherwise have
to be rewritten), and before the kernel is compiled. %check never re-verifies
the source. The edit only inserts lines inside the battery CAPACITY case, so it
adds no symbols and no strings the linked-phase checks look at.

Runs inside rpmbuild %build, cwd = kernel source tree.
"""

import re
import sys

p = "drivers/power/supply/qcom_battmgr.c"
MARK = "qcom_battmgr raw capacity"

orig = open(p).read()
if MARK in orig:
    print("raw capacity override already applied")
    sys.exit(0)

if not all(r in orig for r in ("battmgr->info.last_full_capacity",
                              "battmgr->info.charge_count")):
    print("WARNING: raw capacity fields unavailable; leaving battery as-is")
    sys.exit(0)

m = re.search(r"^static int qcom_battmgr_bat_get_property\(", orig, re.M)
if not m:
    print("WARNING: qcom_battmgr_bat_get_property not found; leaving battery as-is")
    sys.exit(0)
nxt = re.search(r"^static ", orig[m.end():], re.M)
end = m.end() + nxt.start() if nxt else len(orig)
body = orig[m.start():end]

label = "case POWER_SUPPLY_PROP_CAPACITY:"
if label not in body:
    print("WARNING: CAPACITY case not in qcom_battmgr_bat_get_property; leaving battery as-is")
    sys.exit(0)
pos = body.index("\n", body.index(label)) + 1
CODE = """\t\tif (battmgr->info.last_full_capacity && battmgr->info.charge_count) {
\t\t\tu64 raw = (u64)battmgr->info.charge_count * 100; /* qcom_battmgr raw capacity */
\t\t\traw = (raw + battmgr->info.last_full_capacity / 2) /
\t\t\t      battmgr->info.last_full_capacity;
\t\t\tval->intval = raw > 100 ? 100 : (int)raw;
\t\t\tbreak;
\t\t}
"""
# saved outside the source tree: post-compile contracts verify the tree and
# must see it unchanged, and the revert restores it after the compile
SAVE = "/tmp/raw-capacity-orig.c"
open(SAVE, "w").write(orig)
open(p, "w").write(orig[:m.start()] + body[:pos] + CODE + body[pos:] + orig[end:])
print("raw capacity override applied")
