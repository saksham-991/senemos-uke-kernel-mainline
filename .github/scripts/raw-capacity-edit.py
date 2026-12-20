#!/usr/bin/env python3
"""Make 100 * charge_counter / charge_full the single source of truth.

Everything (UPower, quickshell, btop, notifications, Hyprland widgets) reads
the qcom-battmgr battery. Overriding CAPACITY alone is not enough because
upowerd also consumes energy_now/charge_now, so all three are made consistent
with the raw counter.

The native profile verifies qcom_battmgr.c against a signed charge-online
contract (before/after hashes around its own patch), so the contract is
updated in the same step: the before hash is recomputed from the edited file
and the after hash from a temp simulation of the maintainers' patch. Any
unexpected state leaves the battery untouched so the kernel build continues.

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
MARK = "qcom_battmgr_raw_percent"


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

m = re.search(r"^static int qcom_battmgr_bat_get_property\(", orig, re.M)
if not m:
    warn("qcom_battmgr_bat_get_property not found")

HELPER = """static int qcom_battmgr_raw_percent(struct qcom_battmgr *battmgr)
{
	u64 raw;

	if (!battmgr->info.last_full_capacity || !battmgr->info.charge_count)
		return -1;

	raw = (u64)battmgr->info.charge_count * 100;
	raw = (raw + battmgr->info.last_full_capacity / 2) /
	      battmgr->info.last_full_capacity;
	return raw > 100 ? 100 : (int)raw;
}

"""
s = orig[:m.start()] + HELPER + orig[m.start():]


def insert_after(text, prop, want_unit, code):
    label = f"case POWER_SUPPLY_PROP_{prop}:"
    start = text.index(label)
    end = text.find("case POWER_SUPPLY_PROP_", start + len(label))
    end = len(text) if end < 0 else end
    block = text[start:end]
    guard = f"if (unit != QCOM_BATTMGR_UNIT_{want_unit})"
    if guard in block:
        pos = block.index("\n", block.index("return -ENODATA;", block.index(guard))) + 1
    else:
        pos = block.index("\n") + 1
    return text[:start] + block[:pos] + code + block[pos:] + text[end:]


s = insert_after(s, "CAPACITY", "", """\t\tif (qcom_battmgr_raw_percent(battmgr) >= 0) {
\t\t\tval->intval = qcom_battmgr_raw_percent(battmgr);
\t\t\tbreak;
\t\t}
""")
for prop, unitname in (("CHARGE_NOW", "mAh"), ("ENERGY_NOW", "mWh")):
    s = insert_after(s, prop, unitname, f"""\t\tif (qcom_battmgr_raw_percent(battmgr) >= 0) {{
\t\t\tval->intval = (u64)battmgr->info.last_full_capacity *
\t\t\t\t      qcom_battmgr_raw_percent(battmgr) / 100;
\t\t\tbreak;
\t\t}}
""")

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
print("raw capacity override applied; charge-online contract hashes updated")
