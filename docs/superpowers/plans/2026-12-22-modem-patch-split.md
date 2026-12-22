# MT6797 Modem Patch Split Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the MT6797 modem driver to this repository as fifteen patches and a `mt6797-a53-modem` profile.

**Architecture:** Make fifteen commits in a disposable Linux 7.3.8 clone that already has `series-a53-station`
applied. Export them with `git format-patch`, then add a series, a config fragment and a profile that use them.
New files come byte for byte from linux-gemini; shared files get only the lines that the modem needs.

**Tech Stack:** Linux 7.3.8, arm64 GCC 13, KUnit in QEMU and User Mode Linux, this repository's Python checks.

**Spec:** [the approved design](../specs/2026-12-22-modem-patch-split-design.md)

## Global Constraints

- Source: `georgewhewell/linux-gemini` commit `b439364f5a654abd76cff1e134bd5f778cfbcfe1` (called GG below), and
  hzykiss patch 0039 at `4c794b57`.
- `From:` is georgewhewell, and hzykiss for 1071. No `Signed-off-by`. Each message links its source and has a
  bracketed note that says what changed for 7.3.8.
- `patches/series-a53-station`, the existing fragments and the existing profiles don't change.
- Every commit builds `Image` and the Gemini DTB with the modem configuration.
- No firmware, calibration data, identifiers or personal paths in the repository.
- Nothing is flashed, committed here or pushed without the owner's word.

## Review Focus

1. **The release kernel changes by accident.** Its series file and resolved configuration must stay identical.
   Task 6, step 4.
2. **The modem configuration is quietly dropped.** `olddefconfig` removes an option whose dependency is missing.
   Every line of the fragment must survive. Task 6, step 3.
3. **A kernel has the modem patches but not the modem options**, like the `full` profile. It must still build.
   Task 6, step 5.
4. **The calibration files are in a RAM copy** and the modem creates, renames and deletes some. Task 5, step 2.
5. **A patch only builds with a later one**, which breaks bisecting. Task 4, step 3.

## Files

| File | Purpose |
| --- | --- |
| `patches/v7.3.8/1058-*.patch` to `1072-*.patch` | The fifteen patches |
| `patches/series` | Gets the fifteen at its end |
| `patches/series-a53-modem` | `series-a53-station`, then the fifteen |
| `configs/gemini-a53-modem.fragment` | The modem options |
| `kernel/manifest.json` | The `mt6797-a53-modem` profile |

---

### Task 1: Shared fixes and watchdog (1058 to 1064)

**Interfaces:** Produces `MT6797_INFRA_CLDMA_RST` (2), `MT6797_INFRA_CLDMA_AO_RST` (3),
`MT6351_BUCK_{VMODEM,VMD1,VSRAM_MD}_CON9`, and
`int mtk_wdt_require_boot_running(struct device *)` / `int mtk_wdt_require_boot_recovery(struct device *)` in
`<linux/mediatek-wdt.h>`.

- [x] **Step 1: Commit each patch with exactly these changes**

| No. | Subject | Files |
| --- | --- | --- |
| 1058 | dt-bindings: reset: mediatek: add the MT6797 CLDMA resets | `include/dt-bindings/reset/mt6797-resets.h` |
| 1059 | clk: mediatek: mt6797: map the CLDMA resets | `clk-mt6797-reset.h` (bank 0 bit 13, bank 1 bit 4), `clk-mt6797-reset-test.c` |
| 1060 | pinctrl: mediatek: mt6797: describe the SIM pads | `pinctrl-mt6797.c`, pins 126 to 128 and 155 to 157 |
| 1061 | mfd: mt6351: add the modem buck sleep registers | `mt6351/registers.h`: `0x063a`, `0x064e`, `0x0662` |
| 1062 | net: wwan: don't stop a removed port again | `wwan_core.c`, `wwan_port_op_stop()` |
| 1063 | watchdog: mtk_wdt: let a driver check the boot watchdog | `mtk_wdt.c`, `include/linux/mediatek-wdt.h` |
| 1064 | arm64: dts: mediatek: gemini: drop the watchdog interrupt | `mt6797-gemini-pda.dts`, the `&watchdog` block |

- [x] **Step 2: Run the reset test in QEMU.** Suite `mt6797-infracfg-reset-translation`: 8 of 8 pass.

### Task 2: Power-up and calibration service (1065 to 1068)

**Interfaces:** Consumes Task 1. Produces the `MTK_MT6797_MD1_*` options and headers that the driver uses. A file's
Kconfig entry, Makefile line and KUnit test go in the same patch as the file.

- [x] **Step 1: Commit each patch.** Paths are under `drivers/soc/mediatek/`, `mt6797-` left out, with the
  matching headers from `include/linux/soc/mediatek/`.

| No. | Subject | Files |
| --- | --- | --- |
| 1065 | dt-bindings: soc: mediatek: add the MT6797 modem owner | The `md1-cold-owner` and `md1-emi-mpu` bindings |
| 1066 | soc: mediatek: mt6797: read the bootloader's modem hand-off | `md1-firmware.c`, `md1-mpu-remap-plan.c`, `md1-lk-handoff.c`, `md3-lk-handoff.c`, `md1-lk-handoff-probe.c`; new `Kconfig.cellular` and `Makefile.cellular` |
| 1067 | soc: mediatek: mt6797: observe and protect the modem | `md1-boot-status-observe.c`, `md1-remap-attest-core.c`, `md1-remap-observe{,-core}.c`, `md1-emi-mpu{,-core}.c`; the `md1-bringup-fence.h` header |
| 1068 | soc: mediatek: mt6797: start the modem | `md1-prerelease{,-core}.c`, `md1-prepower.c`, `md1-wdt-gate-core.c`, `md1-cldma-core.c`, `md1-hs-core.c`, `md1-firmware-loader.c`, `md1-cold-owner{,-core}.c`, `md1-fs-provider.c`, `md1-fs-{archive,state}.h`, `md1-fs-vfs-kunit.c`, `md3-data-root.h`; `md3-power.h`; `include/uapi/linux/mt6797_md1_fs.h` |

- [x] **Step 2: Check what is left out.** `Kconfig.cellular` has no `MD3_`, `CLDMA_PREPARE`, `BRINGUP_FENCE` or
  `BRINGUP_BACKEND` option, and `MTK_MT6797_MD1_COLD_OWNER` doesn't depend on `MTK_MT6797_MD1` or
  `MTK_MT6797_MD1_CLOCKED_OBSERVER`, which don't exist here.

### Task 3: Driver and device tree (1069 to 1072)

**Interfaces:** Consumes Task 2. Produces `MTK_MT6797_CCCI`, `MTK_MT6797_MD1_SUPPORT`, the `wdt_fatal` parameter and
the modem nodes.

- [x] **Step 1: Commit each patch**

| No. | Subject | Files |
| --- | --- | --- |
| 1069 | dt-bindings: net: add the MT6797 modem interface | `net/mediatek,mt6797-ccci.yaml` |
| 1070 | net: wwan: mediatek: add the MT6797 modem driver | `drivers/net/wwan/mediatek/`, its two hooks in `drivers/net/wwan/`, `mt6797-ccci.rst` and its index line |
| 1071 | net: wwan: mt6797-ccci: report the modem watchdog | The driver part of hzykiss 0039; its camera line is unrelated |
| 1072 | arm64: dts: mediatek: gemini: add the modem | The six modem nodes, `md1_sim_pins`, the `md1_shared_memory` label |

- [x] **Step 2: Compare with the source.** Every new file at 1070 has GG's blob hash, except `Kconfig.cellular` and
  `Makefile.cellular`. After 1071, `mtk_mt6797_ccci.c` equals the trial tree's.

### Task 4: Export and prove the patches

- [x] **Step 1: Export** with `git format-patch --zero-commit --start-number 1058` into `patches/v7.3.8/`, with a plain
  `[PATCH]` prefix like the existing patches.
- [x] **Step 2: Apply them to a second clean tree** that has only `series-a53-station`. The resulting tree hash
  equals the clone's.
- [x] **Step 3: Build `Image` and the Gemini DTB after each of the fifteen**, with the modem configuration. Fifteen
  successes, no new compiler warnings.

### Task 5: Unit tests

- [x] **Step 1: QEMU.** Build arm64 with every modem suite except the bring-up fence and backend. All pass.
- [x] **Step 2: User Mode Linux.** Run `mt6797-md1-fs-vfs*` with GG's `cellular-fs-vfs.kunitconfig`. It passes.

### Task 6: Profile and repository checks

- [x] **Step 1: Add the series, fragment and profile.** The fragment has `CONFIG_LOCALVERSION="-gemini-a53-modem"`,
  `WWAN`, `MTK_MT6797_CCCI`, `MTK_MT6797_MD1_SUPPORT=12`, and `MTK_MT6797_MD1_{LK_HANDOFF,LK_HANDOFF_PROBE,
  FIRMWARE_PREFLIGHT,MPU_REMAP_PLAN,BOOT_STATUS_OBSERVE,PRERELEASE,COLD_OWNER,FS_PROVIDER}`. The profile is
  `mt6797-a53-release`'s fragment list plus this one.
- [x] **Step 2: `./scripts/validate-manifest-series` and `./scripts/check-repository` pass.**
- [x] **Step 3: Resolve the modem profile's configuration.** Every line of the fragment is in the result.
- [x] **Step 4: Resolve the release profile's configuration** before and after. No difference, and
  `git diff --exit-code patches/series-a53-station` is clean.
- [x] **Step 5: Build the modem series with the release configuration.** It links, with no modem symbol in
  `System.map`. Then build the modem profile and record both `Image.gz` sizes.
- [x] **Step 6: Run `checkpatch` on the fifteen and `dtbs_check` on the Gemini DTB.** Record the counts. Fix errors
  that are real faults, and leave style as it is in the source.

## Result, 2026-12-22

- The fifteen patches apply to `series-a53-station`, and each builds `Image` and the DTB with no compiler warning.
- `Image.gz` is 7,697,072 bytes, against 7,613,194 for the release: 84 KB more. All 308 modules build.
- QEMU: 106 of 106. User Mode Linux: 1 of 1.
- The release configuration is unchanged. The modem patches also build with it, and leave no modem symbol.
- `checkpatch`: no error but the missing sign-offs. Its warnings are style.
- Schemas: the three modem bindings pass. The DTB check adds reports for three modem nodes without a binding, and for
  `output-enable` on the SIM pins.

Found on the way:

- The tmpfs test in linux-gemini checks an `enable` parameter that the service lost in October. 1068 drops that line.
- User Mode Linux doesn't link this repository's CPU rollback patches, which define two functions for arm64 only. The
  test ran with empty stand-ins, which are not in any patch.
- `WWAN=y` turns on two modules for PCIe modems. The fragment turns them off.
- 0039 also changes a camera node. 1071 leaves that out.
