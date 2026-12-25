# gemini-pda-linux

> **This is unfinished software. You use it at your own risk.** It has been tested on one Gemini. It
> can lose your data, stop working or damage your device, and it comes with no warranty and no promise
> of support.

The mainline Linux kernel for the Gemini PDA, a 2018 pocket computer with a keyboard and a MediaTek
MT6797 chip: Linux 7.3.8, and the patches and settings that it needs on this device. There is no copy of
Linux here. The build downloads it from kernel.org and checks it.

**See it** at [pdalinux.com](https://pdalinux.com).

**To use it, you don't need this repository.** The installer in
[gemini-pda-arch](https://github.com/ixoo/gemini-pda-arch) brings a built kernel with its Arch Linux
system. What works and what doesn't, the device facts and the safety rules are in
[gemini-pda-mainline](https://github.com/ixoo/gemini-pda-mainline).

## What is here

| Path | What it is |
| --- | --- |
| [patches/](patches) | The patches. `series` is their order; `series-a53-station` is the station/release base and `series-a53-release` adds the MT6797 modem set for the release kernel |
| [configs/](configs) | Kernel settings, as fragments |
| [kernel/manifest.json](kernel/manifest.json) | The pinned Linux version, and the profiles: which patches and fragments make which kernel |
| [scripts/](scripts) | The build and its checks |

Most profiles belong to finished experiments. The current ones are `mt6797-a53-release`, the released
kernel, and `mt6797-a53-station-dvfs`, the same with debugging on.

`mt6797-a53-release` now carries the MT6797 MD1 modem support for the Gemini 4G (X25); the modem stays
off until PDALinux registers the unit's own calibration through `/dev/mt6797-md1-fs-provider`, so
Wi-Fi-only units run the same image unchanged. `mt6797-a53-modem` remains as the equivalent bring-up
profile. End-user setup is `gemini modem connect` in PDALinux; deep suspend with the modem powered is
still not supported in-tree (modem-active suspend uses s2idle), and end-user fresh-install validation is
in progress. See [the modem notes](docs/MODEM_BRINGUP.md).

## Build it

On an arm64 or x86-64 Linux machine, the latter with the `aarch64-linux-gnu-` toolchain:

```sh
KERNEL_PROFILE=mt6797-a53-release BUILD_MODULES=1 ./scripts/kernel build
```

[The kernel workflow](docs/KERNEL_WORKFLOW.md) has the details, and
[Buildbox kernel builds](docs/BUILDBOX.md) the project's own builds on a server.
`image/compose-station.py` in gemini-pda-arch makes a boot image from the result.

## Upstream

Nothing has been submitted to Linux yet. The patches are meant to go there, one subsystem at a time, and
to leave this repository when they are merged.

## History

The files and their history come from gemini-pda-mainline, where they were until December 2026. Commits
kept only these files, so they have new hashes. A path under `docs/` or `experiments/` that is not here,
or a commit that is not here, means gemini-pda-mainline or
[gemini-pda-experiments](https://github.com/ixoo/gemini-pda-experiments), which holds the test records.
"The owner" is the project's author, and "the station" is their Gemini.

## Contributing

There is no agreement to sign. A patch has the license of the code it changes. Sign off every commit and
every patch with your own name (`git commit -s`): it certifies that you may submit the work under that
license ([Developer Certificate of Origin](https://developercertificate.org/)). Run
`./scripts/check-repository` first.

## License

[MIT](LICENSE), with two exceptions:

- a file that states another license has that one;
- a patch has the license of the code it changes, which is GPL-2.0 for Linux.

No firmware is included. This project is not affiliated with Planet Computers, MediaTek or Google.
