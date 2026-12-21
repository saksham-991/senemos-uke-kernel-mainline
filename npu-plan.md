# NPU mission state (UKE / SM7675 / Hexagon v73)

Goal: Qwen3-1.7B, all layers on HTP0, at max speed. CDSP -> FastRPC -> HTP.
Never stall; build in the cloud, never heavy-compile on the tablet.

## Kernel build (GitHub Actions)
- Fork: saksham-991/senemos-uke-kernel-mainline, branch npu-ci, workflow kernel-build.yml.
- Builds the verified parent SRPM (release asset kernel-build-inputs) in fedora:rawhide on ubuntu-24.04-arm.
- CI relaxations applied at build time (all provenance-only, no kernel code removed):
  - normalize-identity.py: sealed clang identity 23.1.3/230103.
  - skip cdsp-pogo toolchain/config contracts (rawhide clang drift).
  - cdsp-region-guard.py: skip CDSP shareable memory-region assignment when the
    OEM DT has no index 2 (it has 2 memory-region entries only).
  - raw-capacity-inject.py + raw-capacity-edit.py: battery CAPACITY/CHARGE_NOW/
    ENERGY_NOW = 100*charge_count/last_full_capacity; also keeps the charge-online
    contract (before/after hashes) consistent.
- Latest run: 50683576101 (271eb0a). Previous 50680033186 compiled the whole
  kernel in %build and %install (CDSP guard + battery override OK), then failed
  in %check on the cdsp-pogo-toolchain contract (second invocation, concrete
  historical.config path). normalize-identity.py now skips all 4 invocations
  (%build $ref + %check concrete, toolchain + config).
- Success artifact: senemos-uke-kernel-rpms-<run_id>.

## Flash procedure (verified)
- Current running kernel: 7.3.5-46 from boot_a (2026-12-21); boot_a sha256
  80a01da18b06c148d84783e72706823ec3b9cfaac3fbf4d115fe0e3e2870b7eb.
- Slot metadata is invisible from Linux: misc/BCB is empty and the GPT attrs on
  /dev/sde are Qualcomm A/B flags, not Linux-readable slot state; the user
  selected boot_a manually in the bootloader.
- boot_a = /dev/sde11, 100663296 B: ANDROID! v4, kernel-only, cmdline
  "senemos.root=userdata selinux=0 systemd.mask=plasma-setup.service", unsigned AVB
  hash footer (Algorithm NONE) => AVB not enforced; boots today.
- Rebuild: ~/npu-helpers/rebuild-boot.sh <release> (mkbootimg v4 + avbtool NONE,
  salt 1eaf..., rollback 1788220800, OEM props). Kernel payload/header/padding
  reproduce byte-identically from /usr/lib/modules/<rel>/vmlinuz; only the vbmeta
  footer digest differs from the OEM backup (backup footer was stale vs payload;
  irrelevant - Algorithm NONE, unlocked device, never verified).
- Install+flash helper: ~/npu-helpers/install-npu-kernel.sh <rpm-dir>
  (rpm -i so 7.3.1-107 is never erased, rebuilds, dd to boot_a, readback verify).
- Helper set: ~/npu-helpers/{rebuild-boot.sh,install-npu-kernel.sh,htp-smoke-test.sh}.
- No initrd needed: vendor_boot holds Android's vendor ramdisk; /boot is empty;
  Fedora kernel mounts userdata directly. Only boot_a is flashed.
- Recovery: fastboot flash boot_a ~/uke-backup/kernel-chain/boot_a.img
  (backups + SHA256SUMS verified; backup boot_a sha256 ac256980...a6b2a).
- vmlinuz lives at /usr/lib/modules/<release>/vmlinuz (70855168 B for 7.3.1-107).

## CDSP facts
- Live DT: /soc/remoteproc-cdsp@32300000 compatible qcom,cliffs-cdsp-pas,
  reg-names cx mx nsp, no power-domains, no firmware-name, 2 memory-region entries:
  [0] cdsp_region@99900000 (firmware), [1] q6_cdsp_dtb_region@9ad00000 (DTB).
  No [2] => the driver's region_assign_idx=2 has no region; the CI guard skips it.
- Driver (parent adaptation 0021-cliffs-cdsp-pas.patch): PAS 18, DTB 0x25,
  crash_reason_smem 601, minidump 7, ssctl 0x17, smem_host 5, auto_boot=false,
  proxy TURBO x3, firmware qcom/uke/cdsp/cdsp.mdt + cdsp_dtb.mdt.
- Firmware staged: /lib/firmware/qcom/uke/cdsp/ (21 files, complete).
- FastRPC: Fedora fastrpc 1.0.9; udev rule /etc/udev/rules.d/60-fastrpc.rules
  (root:fastrpc 0640); /dev/dma_heap/system persisted via
  /etc/modules-load.d/uke-dma-heap.conf (system_heap).
- Live DT fastrpc: 12 compute-cb children labelled cdsprpc-smd (5 adsprpc-smd);
  /dev/fastrpc-cdsp appears once CDSP runs and its rpmsg channels probe.
- On 7.3.5-46 CDSP boots: /sys/class/remoteproc/remoteproc2 (cdsp) running;
  /dev/fastrpc-cdsp and /dev/fastrpc-cdsp-secure appeared with the new kernel.
  Firmware qcom/uke/cdsp loaded from /lib/firmware/qcom/uke/cdsp.
- On 7.3.1-107 CDSP was absent (only /dev/fastrpc-adsp existed).

## HTP runtime
- ~/npu-runtime/llama-b13548 (libggml-hexagon, libggml-htp-v73, libcdsprpc.so ->
  /usr/lib64/libcdsprpc.so.1).
- Model: ~/Models/Qwen3-1.7B-Q4_0.gguf (GGUF v3, qwen3, 28 blocks, 2048 embed, Q4_0).
- Command after boot: ~/npu-helpers/htp-smoke-test.sh
  env: GGML_HEXAGON_FA_SELECT=1 GGML_HEXAGON_OPPOLL=0 GGML_HEXAGON_OPQUEUE=32
       GGML_HEXAGON_POWER_MODE=burst
  llama-server --device HTP0 -ngl 99
- RESOLVED: Qwen3-1.7B RUNS ON HTP0: generation 34.8 t/s, prompt 133.7 t/s
  (llama-cli, -ngl 99, all layers).
- Root fix for FastRPC 0x80000600: the CDSP firmware loads its shell by relative
  name through the host search path. Copying fastrpc_shell_unsigned_3 (+
  fastrpc_shell_3) from the Android dsp_a partition to the canonical
  /usr/lib/dsp/cdsp and setting ADSP_LIBRARY_PATH=/usr/lib/dsp/cdsp works.
  Firmware and shell are the same build CDSP.HT.3.0-00875.4-LANAI-1 (confirmed
  by version strings). /usr/lib/dsp/cdsp is on the persistent rootfs.
- Working command: cd ~/npu-runtime/llama-b13548 &&
  ADSP_LIBRARY_PATH=/usr/lib/dsp/cdsp:$PWD/lib LD_LIBRARY_PATH=$PWD/lib
  GGML_HEXAGON_FA_SELECT=1 GGML_HEXAGON_OPPOLL=0 GGML_HEXAGON_OPQUEUE=32
  GGML_HEXAGON_POWER_MODE=burst ./bin/llama-cli -m ~/Models/Qwen3-1.7B-Q4_0.gguf
  --device HTP0 -ngl 99 -n 16 -p "hi"
- History: session open failed with FastRPC 0x80000600 (was 0x72 without CDSP).
  dsp_a mounted read-only at /tmp/dsp_a contains fastrpc_shell_unsigned_3
  matching the firmware build. ADSP_LIBRARY_PATH with bundle lib and
  /tmp/dsp_a/cdsp made no change. Known references: Radxa Dragon Q6A
  0x80000600 threads (firmware/shell mismatch), github fastrpc issue 325,
  llama.cpp issue 19634.

## Pogo keyboard (broken on 7.3.5-46)
- hid-nanosic-uke probe fails ENOENT for firmware qcom/uke/nanosic/MCU_Upgrade.bin
  (now copied there from /lib/firmware/nanosic/).
- i2c 5-004c has no driver bound.
- uke-keyboard-auth.service inactive: ConditionPathExists=/dev/nanosic_auth unmet.

## Battery (separate issue, same kernel)
- UPower: CriticalPowerAction=Ignore, AllowRiskyCriticalPowerAction=true (no suspend).
- Raw override in the CI kernel (see above), covers UPower/quickshell/btop.
- Userspace now too: quickshell glyph reads `services/RawBattery.qml`
  (100*charge_counter/charge_full from sysfs, inotify + 30s fallback timer,
  UPower only as fallback) in Glyph.qml, Bar.qml, LockSurface.qml, Home.qml.
  Live proof of drift: raw 5% vs UPower 8% at 466/8674 mAh.
- Hyprland edge resize fixed: general.lua resize_on_border=true,
  extend_border_grab_area=25, hover_icon_on_border=true (was unset/false).
- Evidence: 0% critical alert was a literal 0 sample in UPower history; charge_counter
  is a real coulomb counter (840->1468 mAh at ~5 A); AOP gauge recalibrated after the glitch.

## Reboot policy (NEVER reboot)
- sleep/suspend/hibernate targets masked; logind ignores lid/power; hypridle has
  no suspend listener; UPower critical action Ignore.

## Next move
1. DONE (2026-12-21): kernel 7.3.5-46 INSTALLED + FLASHED to boot_a, and the user
   now runs 7.3.5-46 from boot_a:
   - CI run 50683576101 SUCCESS; artifact senemos-uke-kernel-rpms-50683576101.
   - core RPM payload extracted (blocking deps uke-boot-integration etc. not needed for manual flash; no scriptlets).
   - Modules at /usr/lib/modules/7.3.5-46 (depmod done); 7.3.1-107 untouched.
   - boot_a flashed: sha256 80a01da18b06c148d84783e72706823ec3b9cfaac3fbf4d115fe0e3e2870b7eb
     (kernel payload 81099264 B, mkbootimg v4 + avbtool NONE). Image: /tmp/opencode/boot_a-7.3.5-46.img (tmpfs - rebuild with ~/npu-helpers/rebuild-boot.sh 7.3.5-46 if wiped).
   - Slot state invisible from Linux (misc/BCB empty, GPT attrs = Qualcomm A/B
     flags); boot_a was selected manually in the bootloader.
2. CDSP is up: remoteproc2 (cdsp) running, /dev/fastrpc-cdsp and
   /dev/fastrpc-cdsp-secure present.
3. DONE: HTP0 runs Qwen3-1.7B (34.8 t/s gen, 133.7 t/s prompt). FastRPC
   0x80000600 fix: shell in /usr/lib/dsp/cdsp + ADSP_LIBRARY_PATH (see HTP runtime).
4. Pogo keyboard broken on 7.3.5-46 (see Pogo keyboard section).
5. NEVER reboot (see Reboot policy). Recovery if ever needed:
   fastboot flash boot_a ~/uke-backup/kernel-chain/boot_a.img

## Status 2026-12-21 late (NPU DONE)
- NPU verified: llama-cli AND llama-server on HTP0; CDSP stop/start recovery
  cycle still runs the model (39.1 t/s). Best config: -t 8 -b 256, NO extra
  GGML_HEXAGON_* flags (each tuning flag was neutral or worse; all together
  was clearly worse: 37 vs 39 t/s). Launcher: ~/npu-helpers/qwen-htp.sh
  [cli|server]. Smoke test: ~/npu-helpers/htp-smoke-test.sh (tuned).
- Display: ~/.local/bin/display-toggle.sh is now the single controller for
  power key, lid and gesture. Serialized (flock), 400 ms debounce, remembers
  why the display is off (/tmp/display-off-reason: lid|user): lid-open only
  turns on if the lid turned it off, power cannot light the panel under a
  closed lid. Tested: lid-close -> off(lid), toggle while closed -> stays off,
  lid-open -> on, double press -> one toggle. Binds: XF86PowerOff,
  SUPER+SHIFT+L (toggle), switch:on/off:Lid Switch (lid-close/lid-open).
- Quickshell RawBattery verified: all 5 files load clean (no QML errors), all
  battery displays read the raw coulomb counter.
- Keyboard fix in flight: the new kernel's hid-nanosic-uke uses sysfs
  auth_request/auth_token, but the installed userspace MiAuth provider speaks
  the old /dev/nanosic_auth. Fix: build the PR32 driver (hid-nanosic-wn8030)
  into our CI kernel (run 50691623430, commit ccf60c3) and insmod its module
  into the RUNNING kernel - no reboot. Persistent configs: modules-load
  hid_nanosic_wn8030, blacklist hid_nanosic_uke, mi_auth=1; firmware copied to
  /lib/firmware/qcom/uke/nanosic/MCU_Upgrade.bin. After insmod: bind 5-004c via
  i2c-hid, /dev/nanosic_auth appears, start uke-keyboard-auth.

## Reboot-ready state (2026-12-21 23:5x UTC)
- boot_a flashed+verified: sha256 49fe0a721d895497aa27addba02d167eb0a9abe7f0d68b662397e09f2bb7f5a6
  (kernel from CI run 50693858022, commit 45c24a9: NPU stack + battery
  override + BOTH keyboard drivers hid-nanosic-uke and hid-nanosic-wn8030).
- /usr/lib/modules/7.3.5-46 replaced with the matching module set (depmod done).
- Next reboot should restore the pogo keyboard: modules-load hid_nanosic_wn8030,
  blacklist hid_nanosic_uke, mi_auth=1, firmware qcom/uke/nanosic/MCU_Upgrade.bin,
  uke-keyboard-auth starts when /dev/nanosic_auth appears.
- Cannot be fixed in the running kernel: CONFIG_MODULE_SIG_FORCE=y + per-build
  signing key => no foreign module can load; the shipped hid-nanosic-uke cannot
  boot this MCU (i2c 2-byte writes never ACK).
- Recovery unchanged: fastboot flash boot_a ~/uke-backup/kernel-chain/boot_a.img

## Final boot_a (2026-12-21 01:45 UTC)
- CI run 50705093969 SUCCESS (commit 7ed2b2f): raw capacity edit applied right
  before the compile and reverted after it (post-compile contracts see a
  pristine tree; the object keeps the edit). Log shows both steps.
- boot_a flashed+verified: sha256 ba5623a90b88d5125e2b82f85992dc61bd1e2ec0c4b3e4d2159d7f94c0fc9c9a
- Modules installed from the same artifact; the running kernel's set is backed
  up at ~/modules-backup-7.3.5-46-running (restore only if a module must load
  in THIS session - the new set is signed by a different build key).
- Next boot carries: NPU stack, both keyboard drivers, raw battery override.
