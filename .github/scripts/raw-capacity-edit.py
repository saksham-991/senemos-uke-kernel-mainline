#!/usr/bin/env python3
"""Force battery CAPACITY to the raw mAh ratio: charge_counter / charge_full * 100.

Every consumer (UPower, btop, Hyprland bar, notifications) reads CAPACITY from
the qcom-battmgr battery, so overriding it in the driver changes them all at
once. Runs inside rpmbuild %prep with cwd = kernel source tree.
"""

p = "drivers/power/supply/qcom_battmgr.c"
s = open(p).read()
if "u64 raw = (u64)battmgr->info.charge_count" in s:
    print("raw capacity override already applied")
    raise SystemExit(0)
anchor = "case POWER_SUPPLY_PROP_CAPACITY:"
assert s.count(anchor) == 1, s.count(anchor)
inject = anchor + """
		if (battmgr->info.last_full_capacity && battmgr->info.charge_count) {
			u64 raw = (u64)battmgr->info.charge_count * 100;

			val->intval = (raw + battmgr->info.last_full_capacity / 2) /
				      battmgr->info.last_full_capacity;
			if (val->intval > 100)
				val->intval = 100;
			break;
		}"""
open(p, "w").write(s.replace(anchor, inject, 1))
print("raw capacity override applied")
