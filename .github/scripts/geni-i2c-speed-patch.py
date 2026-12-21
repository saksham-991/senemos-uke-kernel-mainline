#!/usr/bin/env python3
"""Patch the GENI I2C driver so the bus clock can be overridden at module
load time (uke_i2c_khz=400), for pogo keyboard bring-up testing.

Modes:
  patch   - save the pristine file and add the module parameter
  revert  - restore the pristine file (the native-profile re-checks it)

Runs inside rpmbuild %build (cwd = kernel source tree)."""

import hashlib
import shutil
import sys

p = "drivers/i2c/busses/i2c-qcom-geni.c"
backup = "/work/build/geni-i2c-pristine.c"
mode = sys.argv[1] if len(sys.argv) > 1 else "patch"

if mode == "revert":
    shutil.copyfile(backup, p)
    print("geni i2c source restored")
    raise SystemExit(0)

shutil.copyfile(p, backup)
s = open(p).read()
print("geni source sha256 before patch:", hashlib.sha256(s.encode()).hexdigest())

anchor = "static int geni_i2c_probe(struct platform_device *pdev)\n{"
assert anchor in s, "geni_i2c_probe not found"
s = s.replace(
    anchor,
    "static unsigned int uke_i2c_khz;\n"
    "module_param(uke_i2c_khz, uint, 0644);\n"
    "MODULE_PARM_DESC(uke_i2c_khz, \"Override the I2C output clock in kHz\");\n\n" + anchor,
    1,
)

anchor2 = (
    "\tif (ret) {\n"
    "\t\tdev_info(dev, \"Bus frequency not specified, default to 100kHz.\\n\");\n"
    "\t\tgi2c->clk_freq_out = I2C_MAX_STANDARD_MODE_FREQ;\n"
    "\t}\n"
)
assert anchor2 in s, "clock-frequency block not found"
s = s.replace(
    anchor2,
    anchor2 + "\n\tif (uke_i2c_khz)\n\t\tgi2c->clk_freq_out = uke_i2c_khz * 1000;\n",
    1,
)

open(p, "w").write(s)
print("geni i2c clock override patched")
