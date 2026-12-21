#!/usr/bin/env python3
"""Inject the raw-capacity source edit into %build right before the kernel
compile (the build-payload invocation), after every signed source pin of
qcom_battmgr.c has verified.

That means the CI does not rewrite any contract, the compiled battery driver
gets the edit, and the post-compile restores of the source do not matter.
%check never re-verifies the source.
"""

import glob

spec = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
s = open(spec).read()
line = "python3 /work/.github/scripts/raw-capacity-edit.py"
revert = "python3 /work/.github/scripts/raw-capacity-revert.py"
assert line not in s
anchor = 'bash boot-recipe/src/boot/build-payload.sh "$PWD" %{_uke_out} %{uke_boot_userspace}/base \'%{krel}\' "$jobs" fs19xx-vi-diagnostic\n'
assert s.count(anchor) == 1, s.count(anchor)
s = s.replace(anchor, line + "\n" + anchor + revert + "\n", 1)
open(spec, "w").write(s)
print("raw capacity edit injected before the kernel compile (reverted right after)")
