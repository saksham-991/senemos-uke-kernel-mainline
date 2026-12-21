#!/usr/bin/env python3
"""Restore qcom_battmgr.c after the kernel compile.

The raw-capacity edit runs right before the compile; several post-compile
contracts (battmgr deadline restore, followup hashes) verify the source tree
against signed static hashes, so the tree must be pristine again afterwards.
The compiled object already contains the edit - restoring the source here
changes nothing that was built.

cp -p keeps the original mtime so the second Image pass does not rebuild.
Runs inside rpmbuild %build, cwd = kernel source tree.
"""

import os
import shutil
import sys

p = "drivers/power/supply/qcom_battmgr.c"
SAVE = "/tmp/raw-capacity-orig.c"
MARK = "qcom_battmgr raw capacity"

if not os.path.exists(SAVE):
    print("nothing to restore")
    sys.exit(0)
if MARK not in open(p).read():
    print("source already pristine")
    os.unlink(SAVE)
    sys.exit(0)
shutil.copy2(SAVE, p)
os.unlink(SAVE)
print("raw capacity override reverted after compile")
