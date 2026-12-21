#!/usr/bin/env python3
"""Inject the GENI I2C clock-override patch into the build's %build section.

Mirrors keyboard-driver-inject.py: edits the spec generated from the parent
SRPM so geni-i2c-speed-patch.py runs against the extracted kernel tree."""

import glob

p = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
s = open(p).read()
marker = "\n%build\n"
block = (
    "\n# bring-up: allow overriding the I2C bus clock at module load\n"
    "python3 /work/.github/scripts/geni-i2c-speed-patch.py\n"
)
assert marker in s, "%build not found"
i = s.index(marker)
s = s[:i] + block + s[i:]
open(p, "w").write(s)
print("geni i2c speed override injected into %build")
