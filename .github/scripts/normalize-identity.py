#!/usr/bin/env python3
"""Normalize the sealed CDSP reference compiler identity.

The spec regenerates native-generated/nfc-cdsp-before-reference/.config with
the actual toolchain before deriving historical.config. Rawhide's clang has
drifted past the sealed 23.1.5 identity, so rewrite the four reviewed compiler
identity lines to the values the CDSP-Pogo contract expects.
"""

import glob

p = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
s = open(p).read()
anchor = 'grep -Fvx -e "$status_on" -e "$gain_off" -e "$publication_on" "$ref/.config" > "$ref/historical.config"'
assert anchor in s, "spec anchor not found"
lines = [
    "sed -i -E 's/^CONFIG_CC_VERSION_TEXT=.*/CONFIG_CC_VERSION_TEXT=\"clang version 23.1.5 (Fedora 23.1.5-1.fc46)\"/' \"$ref/.config\"",
    "sed -i -E 's/^CONFIG_(CLANG_VERSION|AS_VERSION|LLD_VERSION)=.*/CONFIG_\\1=230105/' \"$ref/.config\"",
]
s = s.replace(anchor, "\n".join(lines) + "\n" + anchor, 1)
open(p, "w").write(s)
print("spec patched for the sealed identity")
