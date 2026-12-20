#!/usr/bin/env python3
"""Make 100 * charge_counter / charge_full the single source of truth.

Everything (UPower, quickshell, btop, notifications, Hyprland widgets) reads
the qcom-battmgr battery. Overriding CAPACITY alone is not enough because
upowerd also consumes energy_now/charge_now, so all three are made consistent
with the raw counter.

Runs inside rpmbuild %prep, cwd = kernel source tree. Uses structural anchors
(case labels), so it survives unrelated patching of the file.
"""

import re
import sys

p = "drivers/power/supply/qcom_battmgr.c"
s = open(p).read()

MARK = "qcom_battmgr_raw_percent"
if MARK in s:
    print("raw capacity override already applied")
    sys.exit(0)

REQUIRED = ("battmgr->info.last_full_capacity", "battmgr->info.charge_count")
if not all(r in s for r in REQUIRED):
    print("WARNING: raw capacity fields unavailable; leaving battery as-is")
    sys.exit(0)

m = re.search(r"^static int qcom_battmgr_bat_get_property\(", s, re.M)
if not m:
    print("WARNING: qcom_battmgr_bat_get_property not found; leaving battery as-is")
    sys.exit(0)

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
s = s[:m.start()] + HELPER + s[m.start():]


def insert_after(prop, want_unit, code):
    """Insert code inside case PROP after the unit guard (or case label)."""
    global s
    label = f"case POWER_SUPPLY_PROP_{prop}:"
    start = s.index(label)
    end = s.find("case POWER_SUPPLY_PROP_", start + len(label))
    if end < 0:
        end = len(s)
    block = s[start:end]
    guard = f"if (unit != QCOM_BATTMGR_UNIT_{want_unit})"
    if guard in block:
        line_end = block.index("\n", block.index("return -ENODATA;", block.index(guard)))
        pos = line_end + 1
    else:
        pos = block.index("\n") + 1
    s = s[:start] + block[:pos] + code + block[pos:] + s[end:]


insert_after("CAPACITY", "", """\t\tif (qcom_battmgr_raw_percent(battmgr) >= 0) {
\t\t\tval->intval = qcom_battmgr_raw_percent(battmgr);
\t\t\tbreak;
\t\t}
""")

for prop, unit in (("CHARGE_NOW", "mAh"), ("ENERGY_NOW", "mWh")):
    insert_after(prop, unit, f"""\t\tif (qcom_battmgr_raw_percent(battmgr) >= 0) {{
\t\t\tval->intval = (u64)battmgr->info.last_full_capacity *
\t\t\t\t      qcom_battmgr_raw_percent(battmgr) / 100;
\t\t\tbreak;
\t\t}}
""")

open(p, "w").write(s)
print("raw capacity override applied (capacity, charge_now, energy_now)")
