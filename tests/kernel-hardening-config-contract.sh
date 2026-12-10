#!/usr/bin/env bash
# Check the resolved release configuration, not only the input fragment.
set -Eeuo pipefail
config=${1:?Pass the resolved kernel configuration}
for symbol in SYSTEM_TRUSTED_KEYRING SECURITY_DMESG_RESTRICT \
    SECURITY_LOCKDOWN_LSM SECURITY_LOCKDOWN_LSM_EARLY \
    SECURITY_YAMA SECURITY_SELINUX FORTIFY_SOURCE HARDENED_USERCOPY \
    RANDOMIZE_BASE STACKPROTECTOR_STRONG STRICT_KERNEL_RWX STRICT_MODULE_RWX; do
    grep -Fxq "CONFIG_${symbol}=y" "$config" || {
        printf 'Required release protection missing: %s\n' "$symbol" >&2; exit 1;
    }
done
# Uke is an unlocked development device: the owner loads self-built modules
# from userspace. Lockdown stays available, but integrity must not be forced.
grep -Fxq '# CONFIG_LOCK_DOWN_KERNEL_FORCE_INTEGRITY is not set' "$config" || {
    echo 'LOCK_DOWN_KERNEL_FORCE_INTEGRITY unexpectedly enabled' >&2
    exit 1
}
grep -Fxq '# CONFIG_MODULE_SIG_FORCE is not set' "$config" || {
    echo 'MODULE_SIG_FORCE unexpectedly enabled' >&2
    exit 1
}
grep -Fxq 'CONFIG_SYSTEM_TRUSTED_KEYS=""' "$config" || {
    echo 'SYSTEM_TRUSTED_KEYS unexpected; matching lines:' >&2
    grep -n 'SYSTEM_TRUSTED' "$config" >&2 || true
    exit 1
}
lsm=$(sed -n 's/^CONFIG_LSM="\([^"]*\)"$/\1/p' "$config")
for name in lockdown yama selinux; do
    case ,$lsm, in *,"$name",*) ;; *) printf 'Required LSM missing: %s\n' "$name" >&2; exit 1;; esac
done
echo 'Resolved kernel release protections passed'
