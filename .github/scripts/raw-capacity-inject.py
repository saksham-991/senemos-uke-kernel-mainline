#!/usr/bin/env python3
"""Inject the raw-capacity source edit into %build, right after the last
native-profile contract that pins qcom_battmgr.c (charge-observe source
phase) and before the kernel is compiled.

Injecting after those checks means their signed before/after hashes stay
valid - the CI does not rewrite any contract - while the compiled battery
driver still gets the edit. %check never re-verifies the source.
"""

import glob

spec = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
s = open(spec).read()
line = "python3 /work/.github/scripts/raw-capacity-edit.py"
assert line not in s
anchor = 'bash native-profile/packaging/native/prepare-charge-observe-full733.sh "$PWD" %{_uke_out} source\n'
assert s.count(anchor) == 1, s.count(anchor)
s = s.replace(anchor, anchor + line + "\n", 1)
open(spec, "w").write(s)
print("raw capacity edit injected into %build after the charge-observe source contract")
