# MT6797 modem: patch split

Status: approved and patches created, 2026-12-22. Hardware-validated as an experimental bring-up
profile on one Gemini 4G (X25) on 2026-12-25; not release-ready and not enabled in the release
image. See the update at the end and [docs/MODEM_BRINGUP.md](../../MODEM_BRINGUP.md).

## Why

The kernel in this repository has no driver for the Gemini 4G's modem. The goal is mobile **data** on the
4G (X25) model. This design covers only how the existing driver enters this repository as patches. Getting a
network registration comes after, on hardware.

## Goals

- A kernel profile, `mt6797-a53-modem`: the release kernel plus the modem driver.
- The release and station kernels stay exactly as they are.
- Every patch applies and builds on its own, so a problem can be bisected.
- The modem stays off until someone starts it from userspace.

Not goals: voice, SMS, the CDMA modem (MD3), suspend with the modem on, and submission to Linux.
(2026-12-25 update: patches 1073 and 1077 add data wake and deep-resume preparation, but deep suspend
with the modem powered is still not supported in-tree; see [docs/MODEM_BRINGUP.md](../../MODEM_BRINGUP.md).)

## Source

The driver comes from [linux-gemini](https://github.com/georgewhewell/linux-gemini) by georgewhewell, as
carried in [PlanetGeminiPDALinux](https://github.com/hzykiss/PlanetGeminiPDALinux) by hzykiss (commit
`4c794b57`, patches for 7.3.10). Of its 55 patches, this takes the modem parts of 0001 and 0039, plus
the modem nodes from its device tree.

A trial of these parts on this repository's 7.3.8 tree built and linked, adding 84 KB to `Image.gz`. The
driver's unit tests passed in QEMU with fake hardware. New files are the same bytes as in linux-gemini
`b439364f`, except the trimmed Kconfig and Makefile and one test, which no longer built there.

## Approaches

1. **Five groups in dependency order, in a series of their own.** Reviewable, bisectable, and the release is
   untouched. It costs one more series file and profile. **Chosen.**
2. **One large patch.** Quickest, but 20,000 lines in one step can't be reviewed or bisected.
3. **Replay georgewhewell's own commits.** Keeps the full history, but they sit on a different 7.2.9 tree
   among unrelated work, and each would need its own port.

## The patches

They go in `patches/v7.3.8/`, after 1057.

| No. | Patch | Contents |
| --- | --- | --- |
| | **1. Shared fixes** | |
| 1058 | dt-bindings: reset | Two CLDMA reset IDs |
| 1059 | clk: mt6797 | The two resets, and the updated reset test |
| 1060 | pinctrl: mt6797 | Pull, Schmitt and input settings for the SIM pins |
| 1061 | mfd: mt6351 | Three modem supply registers |
| 1062 | net: wwan | Don't decrease a port's start count again when it is removed |
| | **2. Watchdog** | |
| 1063 | watchdog: mtk_wdt | Two read-only checks that the watchdog is armed to reset the phone |
| 1064 | arm64: dts: gemini | Remove the watchdog interrupt |
| | **3. Power-up and calibration service** | |
| 1065 | dt-bindings: soc | Cold owner and memory protection |
| 1066 | soc: mediatek | Read the modem images and layout that the bootloader left |
| 1067 | soc: mediatek | Read the modem's state and address remap; memory protection |
| 1068 | soc: mediatek | Power-up, handshake, and the calibration file service |
| | **4. Driver** | |
| 1069 | dt-bindings: net | The modem interface (CCCI) |
| 1070 | net: wwan | The driver: AT port and network links |
| 1071 | net: wwan | hzykiss 0039: watchdog register dump and `wdt_fatal`, without its unrelated camera line |
| | **5. Device tree** | |
| 1072 | arm64: dts: gemini | Modem nodes and SIM pins |

Each unit test goes in the patch with the code that it tests. No phone profile turns the tests on.

Outside the patches:

- `patches/series` gets all fifteen at its end, since it lists every patch.
- `patches/series-a53-modem` is `series-a53-station` plus the fifteen.
- `configs/gemini-a53-modem.fragment`, last in the profile, turns on `WWAN` and the driver and sets its own
  `LOCALVERSION`.
- `kernel/manifest.json` gets the `mt6797-a53-modem` profile.

`series-a53-station` and the existing fragments and profiles don't change. The `full` profile takes the whole
of `patches/series`, so it gets the device tree changes but not the driver. It is a check, not a build to boot.

## Left out

- MD3 power, mailbox and services code. The driver still needs the MD3 handoff file and three of its headers.
- The older driver in `drivers/net/wwan/mediatek/mt6797/`, the CLDMA preparation driver, and the bring-up
  fence and backend. The fence's header stays, because other files use it.
- hzykiss's rewrite of the watchdog driver.
- Kconfig and Makefile entries for anything left out.

The speech and IMS files stay. The driver calls them directly, and the speech code takes messages that the
modem sends at startup. Removing them would mean changing the driver before it has run here once.

## Consequences

- **Watchdog.** The modem refuses to start while the watchdog raises an interrupt before it resets. Without
  the interrupt, a hang resets the phone after about 31 s, with no early warning.
- **Battery.** `mt6797-spm-sleep` refuses SODI, the deep idle state, while the modem is on.
- **Built in.** The project wants new drivers as modules. Most of this one can't be a module yet, so this is an
  exception for bring-up. Testing a change means a new boot image.
- **One try per boot.** A failed modem start stays failed until a reboot.
- **Radio policy 12.** hzykiss's value, kept for the first tests. It includes CDMA, which has no driver here.
  If the modem waits for CDMA, the `requested_radio_policy` boot parameter can choose a smaller set.
- **Missing bindings.** Three of the modem's device tree nodes have no binding, so the schema check will
  report them. They need one before any submission to Linux.

## Authorship

Neither source signed off its commits. The patches name georgewhewell as author, or hzykiss for 0039, and link
to the source commit. A note says what changed for 7.3.8. The split is ours. The shared files take only the
lines that the modem needs.

They carry no `Signed-off-by`. Nobody's sign-off gets invented, and adding one is the contributor's own
decision. This repository asks for one on contributions, so that comes before any pull request.

## Checks

Before the patches count as done:

1. Each of the fifteen applies and builds in order.
2. The final tree equals the trial tree, apart from the tests and the removed Kconfig and Makefile entries.
3. The `mt6797-a53-modem` kernel links, and its size is recorded against the release kernel.
4. The release profile's patch list and resolved configuration are the same as before.
5. The unit tests pass in QEMU. The calibration service's own tmpfs test passes in User Mode Linux.
6. `checkpatch` and the device tree schema check run, and what they report is recorded. The trial had style
   warnings, which stay unless they show a real fault, to keep the code close to its source.
7. `./scripts/check-repository` passes.

## On the phone, later

This needs its own runbook, and approval before anything is flashed. The order:

1. Boot the modem kernel with the modem off, and check that the phone works as before.
2. Load copies of the calibration files into RAM, and start the modem with those. The real partitions are never
   mounted. hzykiss tested real partitions and an empty RAM copy, not a filled one.
3. Reach the AT port, then a ready SIM, then registration, then data through ModemManager.

Calibration files, identifiers and modem firmware never go into this repository. The script that starts the
modem, `md1-fs-register.py`, is userspace, so its place is gemini-pda-arch.

## Update, 2026-12-25

Hardware bring-up on one Gemini 4G (X25) succeeded with Rakuten Mobile and IIJmio SIMs when the
modem was configured manually from a root shell. Patches 1073–1077 were added for data wake,
closed-port URC caching, the left-port UART debug mux, mtu3 link suspend, and deep-resume CLDMA
ring preservation.

Limits that remain:

- The calibration loader must place the **contents** of `md/` at each drive root (`Z:/NVRAM/...`),
  not under an extra `md/` directory; the `gemini-pda-arch` loader was corrected accordingly.
- Userspace connection setup is still manual: the driver exposes `/dev/wwan0at0` and raw-IP links,
  but no ModemManager/NetworkManager integration for the vendor-specific `AT+EGTYPE=4`/`AT+CGAUTH`
  sequence is in the repository.
- Deep suspend with the modem powered is **not supported in-tree**. `mt6797-spm-sleep` refuses when
  MD1 is powered; the patch 1077 verification used an out-of-tree `allow_modem_suspend` test module
  and private vendor `pcm_suspend.bin`, neither of which is redistributed here.
- `mt6797_uart_mux=1` is a debug-only option that takes the left USB-C port away from USB gadget
  mode; normal images should not enable it by default.
- The profile remains experimental/bring-up only: no eSIM, no voice/SMS, no battery charge guard in
  the test DTB, one cold modem start per boot (failure latches until reboot), and no automatic
  recovery after a modem WDT/terminal failure. See [docs/MODEM_BRINGUP.md](../../MODEM_BRINGUP.md).
