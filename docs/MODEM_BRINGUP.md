# MT6797 modem (Gemini 4G / X25)

> **Status: integrated for the Gemini 4G (X25) in the release kernel and
> PDALinux distribution, with end-user validation still in progress.** It has
> been brought up on one Gemini 4G (X25) with Rakuten Mobile and IIJmio KDDI
> SIMs. Wi-Fi-only units run the same release image with the modem left off.

The `mt6797-a53-release` profile now includes the MT6797 MD1 CCCI/CLDMA driver
and its modem power/calibration components (patches 1058–1077). The modem stays
off until userspace registers this unit's own calibration files through
`/dev/mt6797-md1-fs-provider`. Without calibration registration the driver is
inert, so the release and Wi-Fi-only boot paths are unchanged.

The release kernel command line includes
`mtk_mt6797_ccci.requested_radio_policy=10` (the non-CDMA radio set used
during bring-up). `mt6797_uart_mux=1` is **debug-only** for the left USB-C port
and is not part of the release command line: it takes that port away from USB
gadget mode and keeps it on UART0.

## What is not included

This repository does not include, and must never include:

- modem firmware or vendor `pcm_suspend.bin` (proprietary, not redistributable)
- the device's NVRAM/calibration files (`nvdata`, `protect1`, `protect2` `md/`
  trees), which contain the unit's IMEI and RF calibration
- a shared calibration backup; each unit must use **its own** stock partitions
- voice, SMS, eSIM, CDMA (MD3) or SIM PIN unlock support

## End-user flow in PDALinux

1. Install the PDALinux release image on a Gemini 4G (X25) as usual.
2. On boot, `gemini-modem-calibration.service` reads the unit's stock `nvdata`,
   `protect1` and `protect2` partitions **read-only** (`ro,noload`), copies the
   contents of their `md/` directories into size-limited tmpfs (`md/NVRAM/...`
   becomes drive-root `Z:/NVRAM/...`) and registers them through
   `/dev/mt6797-md1-fs-provider`. Registration starts the modem once. It is
   attempted at most once per boot and never retries in the same boot.
   Status is written to `/run/gemini/modem-status` and the journal. Calibration
   contents and tree digests are not logged.
3. In Terminal, configure the APN and connect with the `gemini modem` command:

   ```sh
   # Rakuten Mobile (rakuten.jp, no authentication)
   sudo gemini modem connect --apn rakuten.jp

   # IIJmio KDDI (CHAP)
   sudo gemini modem connect --apn iijmio.jp --auth 2 \
     --user mio@iij --pass iij
   ```

   The profile is saved in `/etc/gemini/modem.json` (mode 0600, root only).
   `--password-stdin` reads the password from standard input instead of the
   command line. With a saved profile, `sudo gemini modem connect` reconnects
   and `sudo gemini modem disconnect` disconnects and disables automatic
   reconnection. `sudo gemini modem status` shows the profile (password
   redacted), registration/attach state, `wwan0` addresses, default route and
   DNS. On later boots `gemini-modem.service` connects the saved profile when
   automatic reconnection is enabled.

The command performs the verified sequence: `AT+CFUN=0`, APN/authentication
(`AT+CGDCONT`, `AT+EGDCONT`, `AT+CGAUTH`, `AT+EAPNSYNC`, `AT+ERAT`),
`AT+CFUN=1`, `AT+EGTYPE=4`, polling `AT+CEREG?`/`AT+CGATT?` (up to 90 s),
`AT+CGPADDR=0`/`AT+CGCONTRDP=0`, `AT+CGDATA="M-CCMNI",0,1`, then IPv4 `/32`,
default route and carrier DNS on `wwan0` (via systemd-resolved when active,
otherwise `/etc/resolv.conf`).

`AT+CGATT=1` is **not** the correct attach path for this modem; wait at least
60–90 seconds after `AT+EGTYPE=4` before declaring failure. Rakuten took about
10 s and IIJmio tens of seconds to reach `CEREG` stat 1 with `CGATT: 1`.

## Suspend and wake

- With the modem active in the current boot, PDALinux's systemd-sleep hook
  selects **s2idle** for that sleep cycle (the verified modem-on suspend path)
  and restores the previous choice afterwards. Wi-Fi-only units and boots
  without a modem attempt keep the normal deep (`mem`) path.
- In-tree deep suspend (`mem`) with the modem powered is **not** supported:
  `mt6797-spm-sleep` refuses while `MD1_PWR_CON` is on. Patch 1077 preserves
  CLDMA rings across a future deep resume, but modem-on deep validation used an
  out-of-tree test module with `allow_modem_suspend=1` and private vendor
  `pcm_suspend.bin`; neither is part of this repository.
- `s2idle` supports RTC wake and LTE inbound data wake with the modem on.

## Failure model and safety

- The modem cold start is allowed once per boot; a failure latches until
  reboot. The driver also latches on modem WDT, CLDMA error or CCCI protocol
  failure; `wwan0at0` disappears until a platform reboot. There is no automatic
  in-boot recovery or retry loop.
- On Wi-Fi-only units, or when a partition/`md/` tree is absent, the
  calibration service records `modem=unsupported` and exits without starting
  the modem or blocking boot.
- `wdt_fatal` defaults to treating a modem watchdog interrupt as terminal.
  Do not loop CFUN or cold starts.
- Release images use the normal charging guard and DTB. Bring-up test DTBs
  without the guard must stay out of distribution images; keep tests short and
  watch temperature, battery and kernel anomalies (`MD1 WDT irq`,
  `MT6797_CCCI_TERMINAL_FAILURE`, Oops, WARNING, BUG, panic).
- Direct raw writes to an active boot partition did not reliably update it;
  any boot-image update should use a recovery/installer path and verify the
  readback hash.

## Scope and validation status

- In scope: LTE data with a single APN, Rakuten Mobile (`rakuten.jp`, auth 0)
  and IIJmio KDDI (`iijmio.jp`, CHAP), IPv4 with IPv6 best effort.
- Out of scope: voice/SMS/eSIM/CDMA (MD3), SIM PIN, roaming and multiple APNs.
- Only Rakuten Mobile and IIJmio KDDI SIMs were tested on the bring-up image.
  Fresh-install validation of the integrated release image (automatic
  calibration, `gemini modem`, suspend hook, Wi-Fi-only regression) is still
  required before declaring end-user support complete.
- New DT nodes still need binding cleanup for `dtbs_check`; commits need
  `Signed-off-by` before a PR.

## Manual bring-up reference (developers only)

The calibration loader used by the service is
[`gemini-pda-arch/image/tools/md1-fs-register.py`](https://github.com/ixoo/gemini-pda-arch/blob/main/image/tools/md1-fs-register.py).
It copies the **contents** of each `md/` directory to the drive root (for
example `nvdata/md/NVRAM/...` becomes `Z:/NVRAM/...`), not below an extra `md/`
directory. For a developer dry run:

```sh
sudo python3 md1-fs-register.py /path/to/nvdata-copy \
  /path/to/protect1-copy /path/to/protect2-copy
sudo python3 md1-fs-register.py /path/to/nvdata-copy \
  /path/to/protect1-copy /path/to/protect2-copy \
  --register --confirm-modem-start
```

Expected results: `root=Z ... files=1097 ...`, `root=X ... files=3 ...`,
`root=Y ... files=2 ...`, `registered=Z,X,Y provider=/dev/mt6797-md1-fs-provider`,
and dmesg shows `MD1 accepted CCCI HS1 v2`, `MD1 completed CCCI HS2`, and
`/dev/wwan0at0`. If the cold start fails, reboot before trying again. Do not
retry the cold start in the same boot.

A reference standalone AT helper remains in
[`docs/examples/mt6797-modem-connect.py`](examples/mt6797-modem-connect.py) for
development and comparison; the installed end-user path is `gemini modem`.
