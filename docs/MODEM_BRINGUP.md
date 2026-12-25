# MT6797 modem bring-up notes (experimental)

> **Status: experimental bring-up for the Gemini 4G (X25) only. Not ready for
> end-user installation and not part of the release image.**

The `mt6797-a53-modem` profile builds the release kernel plus the MT6797 MD1
CCCI/CLDMA driver and its modem power/calibration components.  It was brought up
on one Gemini 4G (X25) on 2026-12-25 with Rakuten Mobile and IIJmio KDDI SIMs,
using manual root commands.  It is a bring-up target for developers who can
recover their device, not a finished phone modem solution.

## What is not included

This repository does not include, and must never include:

- modem firmware or vendor `pcm_suspend.bin` (proprietary, not redistributable)
- the device's NVRAM/calibration files (`nvdata`, `protect1`, `protect2` `md/`
  trees), which contain the unit's IMEI and RF calibration
- a ready-to-flash installer, initramfs, or recovery workflow
- ModemManager/NetworkManager integration or an APN settings UI

Each unit must use its **own** calibration data from its own stock partitions.
Do not upload or share calibration backups.

## Prerequisites

- Gemini 4G (X25) with the vendor LK/partition layout intact.  The kernel
  modem owner validates the bootloader handoff and the LK-loaded modem image;
  booting recovery mode does not provide a valid handoff and cannot cold-start
  the modem.
- Kernel built with `KERNEL_PROFILE=mt6797-a53-modem` and the required modules
  from that package.  The release and station profiles are unaffected.
- Backups/copies of the `md/` trees from this device's `nvdata` (drive Z),
  `protect1` (drive X) and `protect2` (drive Y).  The loader never mounts or
  writes the real partitions; it copies the trees into three size-limited tmpfs
  roots.
- Root access on the device for calibration registration and modem setup.

### Kernel command line notes

The tested bring-up image used:

```text
mtk_mt6797_ccci.requested_radio_policy=<policy>
```

`requested_radio_policy=10` selects the non-CDMA policy used during the tests;
without an override the bootloader/board policy (12) is used.  This parameter
must be placed in the kernel command line by the boot-image tooling (or passed
by the bootloader); the profile does not silently patch the built-in cmdline.
Verify the selected policy in dmesg:

```sh
dmesg | grep 'MD1 runtime policy'
```

`mt6797_uart_mux=1` is a **debug-only** option for the left USB-C port.  It
keeps that port muxed to UART0 and intentionally takes it away from USB gadget
mode.  Do not enable it on a normal device; use it only when you have a UART
adapter and understand that USB data on that port will not enumerate.

## 1. Register the unit's calibration files (once per boot)

The modem stays off until userspace registers the calibration files through
`/dev/mt6797-md1-fs-provider`.  Registration triggers the cold modem start:
**one attempt per boot; a failed start stays latched until reboot**.

Use the userspace loader in
[`gemini-pda-arch/image/tools/md1-fs-register.py`](https://github.com/ixoo/gemini-pda-arch/blob/main/image/tools/md1-fs-register.py).
It copies the **contents** of each `md/` directory to the drive root, which is
the modem's view (for example `nvdata/md/NVRAM/...` becomes
`Z:/NVRAM/...`), not below an extra `md/` directory:

```sh
sudo python3 md1-fs-register.py /path/to/nvdata-copy \
  /path/to/protect1-copy /path/to/protect2-copy
sudo python3 md1-fs-register.py /path/to/nvdata-copy \
  /path/to/protect1-copy /path/to/protect2-copy \
  --register --confirm-modem-start
```

Expected results:

- `source=Z ... files=1097 ...`, `source=X ... files=3 ...`,
  `source=Y ... files=2 ...`
- `root=Z ...`, `root=X ...`, `root=Y ...` with tmpfs limits
- `registered=Z,X,Y provider=/dev/mt6797-md1-fs-provider`
- dmesg shows `MD1 accepted CCCI HS1 v2`, `MD1 completed CCCI HS2`, and
  `/dev/wwan0at0` appears.

If the cold start fails, reboot before trying again.  Do not retry the cold
start in the same boot.

## 2. Configure and connect LTE manually

The driver exposes `/dev/wwan0at0` (`WWAN_PORT_AT`) and raw-IP WWAN links via
rtnetlink.  **There is no ModemManager/NetworkManager integration yet**: the
MTK firmware needs the vendor-specific `AT+EGTYPE=4` attach and manual
`AT+CGAUTH` when the upstream RIL/connection manager does not supply the
authentication profile.  Using `AT+CGATT=1` alone was tested and fails to
attach on these networks.

A reference helper implementing the verified sequence is in
[`docs/examples/mt6797-modem-connect.py`](examples/mt6797-modem-connect.py).
It is an experimental reference script, not an installed daemon; review it and
run it as root on a bring-up device only.

```sh
# Rakuten Mobile (APN rakuten.jp, no authentication)
sudo python3 docs/examples/mt6797-modem-connect.py --apn rakuten.jp

# IIJmio KDDI (CHAP)
sudo python3 docs/examples/mt6797-modem-connect.py \
  --apn iijmio.jp --auth 2 --user mio@iij --pass iij \
  --resolv-conf /etc/resolv.conf
```

The helper runs the equivalent of:

```sh
AT+CMEE=2
AT+CEREG=3
AT+CGDCONT=0,"IPV4V6","<APN>",,0,0,0,0,0,0
AT+CGDCONT=1,"IPV4V6","<APN>",,0,0,0,0,0,0
AT+EGDCONT=0,"IPV4V6"
AT+CGAUTH=0,<auth>,"<user>","<pass>"
AT+CGAUTH=1,<auth>,"<user>","<pass>"
AT+EAPNSYNC
AT+ERAT=3,4
AT+EGTYPE=0
AT+CFUN=1
# wait 2 seconds
AT+EGTYPE=4
# poll AT+CEREG? and AT+CGATT? until stat 1/5 and CGATT 1 (up to 90 s;
# registration took about 10 s on Rakuten and tens of seconds on IIJmio)
AT+CGPADDR=0
AT+CGCONTRDP=0
AT+CGDATA="M-CCMNI",0,1
```

Then configure the raw-IP interface from `AT+CGPADDR=0` / `AT+CGCONTRDP=0`:

```sh
ip link set wwan0 up
ip addr add <IPv4>/32 dev wwan0
ip route replace default dev wwan0
# Write the carrier DNS servers from AT+CGCONTRDP=0 to /etc/resolv.conf
```

Notes:

- `AT+CGATT=1` is not the correct attach path for this modem; wait at least
  60–90 seconds after `AT+EGTYPE=4` before declaring failure.
- The driver only exposes the AT port and raw-IP links; it does not choose an
  APN, authenticate, configure addresses/routes or select DNS automatically.
- SIM PIN unlock, eSIM, voice/SMS and CDMA/MD3 are not supported.
- Only Rakuten Mobile and IIJmio KDDI SIMs were tested.  Other operators,
  APN types and IPv6-only setups need separate validation.

## Suspend/resume status

- **s2idle with the modem on** is supported by the driver's system PM callbacks;
  data queues can wake the AP and closed-port status URCs are cached.
- **Deep suspend (`mem`) with the modem powered is not supported in-tree.**
  `mt6797-spm-sleep` refuses suspend while `MD1_PWR_CON` is on.  Patch 1077
  preserves CLDMA rings across a future deep resume, but the validation used an
  out-of-tree test module with `allow_modem_suspend=1` and private vendor
  `pcm_suspend.bin`; neither is part of this repository.
- Do not expect end-user deep suspend with LTE wake yet.  The s2idle path is the
  supported one.

## Failure model and safety

- The modem cold start is allowed once per boot; a failure latches until
  reboot.  The driver also latches on modem WDT, CLDMA error or CCCI protocol
  failure; `wwan0at0` disappears until a platform reboot.  There is no automatic
  in-boot recovery.
- `wdt_fatal` defaults to treating a modem watchdog interrupt as terminal.
  Keep tests short; do not loop CFUN or cold starts.
- Test images made with the raw station DTB may lack the battery charge guard
  (`charge-guard=MISSING`).  Watch temperature and battery, and stop on heat,
  power or kernel anomalies (WDT, terminal failure, Oops, WARNING, BUG, panic).
- Direct raw writes to an active boot partition did not reliably update it;
  any boot-image update should use a recovery/installer path and verify the
  readback hash.

## Remaining work before end-user support

- integrate MTK attach/APN/authentication with ModemManager/NetworkManager
- provide a packaged calibration loader/service and documented extraction of
  the owner's own backups
- productize deep modem suspend, firmware handling and automatic recovery
- validate more SIMs/APNs and add upstream DT bindings, sign-offs and CI checks
