#!/usr/bin/env python3
"""Inject the raw-capacity source edit at the end of the spec's %prep."""

import glob

spec = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
s = open(spec).read()
line = "python3 /work/.github/scripts/raw-capacity-edit.py"
assert line not in s
marker = "\n%build\n"
assert s.count(marker) >= 1
open(spec, "w").write(s.replace(marker, "\n" + line + "\n" + marker, 1))
print("raw capacity edit injected into %prep")
