#!/usr/bin/env python3
"""Inject the GENI I2C clock-override patch right after the native-profile
finishes preparing i2c-qcom-geni.c (so its source checksum check passes
first), and before the kernel build compiles the module."""

import glob

p = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
lines = open(p).read().splitlines(keepends=True)

for idx, l in enumerate(lines):
    if "prepare-feedback-geni.sh" in l and " prepare " in l:
        lines.insert(idx + 1, "python3 /work/.github/scripts/geni-i2c-speed-patch.py\n")
        break
else:
    raise SystemExit("feedback-geni prepare line not found in spec")

open(p, "w").write("".join(lines))
print("geni i2c speed override injected after feedback-geni prepare")
