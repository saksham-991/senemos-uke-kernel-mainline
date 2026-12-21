#!/usr/bin/env python3
"""Inject the GENI I2C clock-override patch around the kernel build:
apply right after the native-profile prepares i2c-qcom-geni.c (so its
source checksum check passes first), and revert right before the
native-profile restores/verifies it again."""

import glob
import os

p = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
lines = open(p).read().splitlines(keepends=True)

out = []
done_patch = done_revert = False
for l in lines:
    if not done_revert and "prepare-feedback-geni.sh" in l and " restore " in l:
        out.append("python3 /work/.github/scripts/geni-i2c-speed-patch.py revert\n")
        done_revert = True
    out.append(l)
    if not done_patch and "prepare-feedback-geni.sh" in l and " prepare " in l:
        out.append("python3 /work/.github/scripts/geni-i2c-speed-patch.py patch\n")
        done_patch = True

assert done_patch and done_revert, "feedback-geni prepare/restore lines not found"
os.makedirs("/work/build", exist_ok=True)
open(p, "w").write("".join(out))
print("geni i2c speed override injected around the build")
