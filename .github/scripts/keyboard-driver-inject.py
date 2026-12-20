#!/usr/bin/env python3
"""Build the pogo keyboard driver from linuxgamer/uke-fedora PR 32
(hid-nanosic-wn8030) alongside the parent kernel.

Why: the parent kernel ships hid-nanosic-uke, whose MiAuth handshake is
exposed through sysfs (auth_request/auth_token), but the installed userspace
token provider still speaks the older /dev/nanosic_auth misc interface. The
PR-32 driver provides /dev/nanosic_auth and has the mi_auth parameter the
userspace expects. Shipping both modules lets the running kernel load the
PR-32 one immediately - no reboot or boot_a reflash needed.

Runs inside rpmbuild %prep (before %%build), cwd independent.
"""

import glob

p = glob.glob("/work/build/rpmbuild/SPECS/*.spec")[0]
s = open(p).read()
marker = "\n%build\n"
block = (
    "\n# pogo keyboard driver from linuxgamer/uke-fedora PR 32: the installed\n"
    "# userspace MiAuth provider speaks /dev/nanosic_auth, not the sysfs\n"
    "# interface of hid-nanosic-uke\n"
    "cp /work/.github/scripts/hid-nanosic-wn8030.c drivers/hid/\n"
    "echo 'obj-m += hid-nanosic-wn8030.o' >> drivers/hid/Makefile\n"
)
assert marker in s, "%build not found"
i = s.index(marker)
s = s[:i] + block + s[i:]
open(p, "w").write(s)
print("keyboard driver injected into %prep")
