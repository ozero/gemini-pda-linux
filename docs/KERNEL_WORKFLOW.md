# Pinned kernel patch workflow

This repository stores the ordered inputs needed to build an upstream-derived Gemini kernel. It does
not store a Linux source tree or build output. What each experiment built, and what happened on the
device, is in [gemini-pda-experiments](https://github.com/ixoo/gemini-pda-experiments).

Read the [safety rules](https://github.com/ixoo/gemini-pda-mainline/blob/main/docs/SAFETY.md) before you put a kernel on a device.

## One-command build

On an arm64 or x86-64 Linux machine:

```sh
KERNEL_PROFILE=mt6797-a53-release BUILD_MODULES=1 ./scripts/kernel build
```

An x86-64 one needs the `aarch64-linux-gnu-` cross-toolchain. The release
profile includes the MT6797 modem driver for the Gemini 4G (X25) with
`mtk_mt6797_ccci.requested_radio_policy=10` in its built-in command line;
`mt6797-a53-modem` remains as the matching bring-up profile. Read
[the modem notes](MODEM_BRINGUP.md) for the calibration and connection flow.
The project's own builds run on an x86-64
server over SSH, from a clean, pushed commit:

```sh
KERNEL_PROFILE=mt6797-a53-release BUILD_MODULES=1 ./scripts/build-kernel
KERNEL_PROFILE=mt6797-a53-release BUILD_MODULES=1 ./scripts/buildbox fetch-package
```

See [Buildbox kernel builds](BUILDBOX.md).

Both do the same:

1. read `kernel/manifest.json`;
2. resolve the selected profile's complete source tuple and download its pinned
   HTTPS archive into the backend cache;
3. verify the source SHA-256, compression, root and complete member inventory
   before extraction;
4. reuse or prepare a backend source tree whose recorded source and effective
   patch inputs match;
5. apply the selected patches in canonical order;
6. start from the profile's arm64 base configuration and merge its fragments;
7. build `Image`, LK-compatible `Image.gz`, and arm64 DTBs out of tree;
8. package kernel forms, MediaTek DTBs, configuration, provenance, and
   checksums under `~/artifacts/gemini-pda/`.

The download, source, build and package directories are outside the checkout. Print them with
`./scripts/kernel paths`.

## Pinned inputs

`kernel/manifest.json` is the build authority for:

- kernel version, release date, source URL, SHA-256 and archive format/root;
- default configuration profile;
- each profile's base configuration and ordered fragments;
- an optional named patch-series subsequence for an experiment.

The global `kernel` object remains the fallback. A profile may select a different
source with its own complete `kernel` object containing `version`, `released`,
`source_url`, `sha256`, `archive_format` and `archive_root`. An override is never
partially merged with global fields; missing, null or malformed values refuse.
Supported archives are `tar.xz` and `tar.gz`, with one declared `linux-*` root.
An existing four-field global tuple retains its `tar.xz` / `linux-VERSION`
defaults. Pin a snapshot's `git_commit` and immutable commit URL when admitting
that source, and verify its archive against the reviewed upstream inputs.

The builder and package validator share
[`kernel_source_contract.py`](../scripts/kernel_source_contract.py). New packages
record the complete effective tuple. Profile overrides require that exact tuple
in provenance; historical global-source packages retain their earlier checksum
contract. These source checks supplement the existing package, configuration,
patch and compiler checks. See the [Buildbox cache contract](BUILDBOX.md#source-selection-and-cache).

The manifest stays pinned until reviewed and changed in Git. Checking for a
newer kernel never changes build inputs:

```sh
./scripts/kernel check-latest
```

In this project, “latest kernel” means the candidate explicitly selected for
the active experiment after source, patch, configuration, package, checksum,
LK-container, and experiment-specific validation. It never means the newest
file by timestamp or a compile-only package.

## Patch series

Author logical commits in a disposable Linux clone and export them with
`git format-patch`. Store patches below the pinned baseline:

```text
patches/
  series
  series-<named-experiment>
  v7.3.8/
    0001-arm64-dts-mediatek-add-gemini-pda.patch
    0002-clk-mediatek-add-required-clock.patch
```

`patches/series` is the canonical superset and ordering authority:

```text
v7.3.8/0001-arm64-dts-mediatek-add-gemini-pda.patch
v7.3.8/0002-clk-mediatek-add-required-clock.patch
```

The 7.1.3 patches stay under `patches/v7.1.3/` and `patches/proposals/` as
history for the experiments that link to them; `patches/series-v7.1.3` keeps
their canonical order from before the 7.3.8 rebase.

Blank lines and lines beginning with `#` are ignored. The build rejects:

- missing or symlinked patch files;
- absolute, empty, `.` or `..` path components;
- whitespace in patch paths;
- a patch that does not apply cleanly.

A manifest profile may select a named canonical-order subsequence through
`patch_series`. This isolates an experiment without creating a second patch
history. Every selected patch must also appear in `patches/series` in the same
relative order.

Every manifest profile must be checked against this invariant, not merely
checked for an existing series file and applicable patches.
`./scripts/validate-manifest-series` does that, and `check-repository` runs it.

When the effective series changes, the next preparation replaces only its
generated source tree. Never make unique edits there. Export reviewable
patches from a separate clone and add them to this repository.

The source-state marker is the reuse contract. If it matches, use that prepared
tree for every compatible profile and build; do not copy it into a dated or
experiment-named source root. If a clean-room claim specifically includes
source extraction, create the extra tree explicitly, record why it is needed,
and remove it after the comparison.

## Kernel configuration

The default `full` profile uses `configs/gemini.fragment`. Put reusable board
options there with the patch that requires them.

`full` is the manifest's default and its invariant test requires it, but it is the
whole canonical `patches/series`, about 1,050 patches, and no recent image comes from
it. It stays as the canonical-series check, not a build to boot. The station's live
profile is `mt6797-a53-station-dvfs`, and the release's is `mt6797-a53-release`; name
one with `KERNEL_PROFILE` for any real build.

Patch numbers under `patches/proposals/` are not unique. The early stacks each counted
from `0001`, so `0001` to `0013` have a power-domain and a Wi-Fi set, and a few later
numbers (0088, 0092, 0096, 0099, 0109, 0112, 0577) were reused. Series files, receipts
and evidence name these files, so they keep their names. A new proposal takes the next
number above the highest in use.

Experiment-only policy belongs in a focused fragment and a named manifest
profile. Examples include probe-minimal handoff, USB gadget diagnostics,
observability, framebuffer rotation, keyboard, SMP-8, DVFSP/I2C6 ownership,
and the fixed board-contract diagnostic. A successful experiment profile does
not silently become the default profile.

Fragments are merged in listed order. A later fragment may intentionally
override an earlier diagnostic baseline, but the reason must be documented in
the experiment. `merge_config.sh` reports redundant or overridden values;
`olddefconfig` resolves dependencies; the repository validator checks the
requested values in the final resolved configuration.

The Gemini profiles intentionally omit unrelated host-oriented stacks when
needed to stay within the retained LK platform's fixed decompression budget.
That is a packaging constraint, not an arm64 upstream default.

Select a non-default profile explicitly:

```sh
KERNEL_PROFILE=PROFILE_NAME ./scripts/build-kernel --backend buildbox
```

Use the exact profile recorded by the experiment. Do not guess a similarly
named profile or edit a built package in place.

## Storage lifecycle

A builder is a reusable tool, not an artifact archive. Keep it provisioned, along
with the verified download cache and prepared source states that are still in
active use. Before a large build or reproduction run, inspect free space and
the sizes of `~/src`, `~/build`, and `~/artifacts`.

Use these retention rules:

- reuse the prepared source selected by `./scripts/kernel paths`;
- use an out-of-tree build directory for profile isolation or an independent
  build, rather than another source extraction;
- retain only build directories that are active, needed for a near-term
  incremental rebuild, or required by an unfinished comparison;
- retain the exact validated package and boot candidate named by each open
  experiment, not every intermediate or superseded timestamped directory;
- after recording provenance, checksums, and the comparison result, remove
  disposable reproduction trees, failed staging directories, superseded
  packages, and redundant exports; and
- keep the single verified source archive cache while its pinned version is in
  use, because redownloading it saves little space relative to repeated source
  extractions.

Independent builds require independent build outputs. They do not require
independent source copies unless the experiment explicitly tests extraction or
source preparation. Evidence needed to reproduce a result is normally the
pinned manifest, patch series, configuration, toolchain identity, provenance,
checksums, and focused runtime output—not a permanent copy of every generated
file.

Temporary paths created by kernel or candidate tooling must be cleaned on
success and failure. Install the cleanup trap immediately after creating the
path, reject unsafe cleanup targets, remove stale partial downloads or staging
directories on the next invocation, and never use a broad home, workspace, or
artifact root as a cleanup target.

Private device backups and unique hardware evidence follow a different
retention policy. Do not delete partition captures, credentials,
calibration-bearing data, or the only copy of runtime evidence as routine
space reclamation. Review their identity and backup status separately.

Set `BUILD_MODULES=1` when an experiment requires modules, which is the normal
case on the station. The package then stores them below
`modules/lib/modules/<release>/` and records `modules_built=true` in
`provenance/build.json`.

Linux builds both:

- `Image`, retained for inspection and standard loaders;
- `Image.gz`, required by the retained Planet LK 64-bit path.

The retained LK selects its 64-bit path from `bootopt`, scans the compressed
kernel payload for the appended DTB, decompresses the kernel, applies its DT
fixups, and enters Linux. A raw `Image` is not a valid payload for this
development LK contract.

## Package validation

Buildbox validates the selected package before publication. Fetch only its
validated package with the same explicit profile:

```sh
KERNEL_PROFILE=PROFILE_NAME ./scripts/buildbox fetch-package
```

For an explicit package inspection on a supported Linux builder, use
`./scripts/validate-kernel-artifact PATH` with the appropriate artifact root.
On macOS, the Buildbox fetch helper verifies the transferred inventory and
provenance; it does not run the Linux-only validator locally.

The validator checks:

- the complete `SHA256SUMS` inventory;
- required `Image`, `Image.gz`, DTBs, configuration, and provenance files;
- the manifest-selected effective series and exact patch inventory;
- source, patchset, profile, fragment, and resolved-configuration identities.

This is an integrity check. It does not prove that Linux boots or that hardware
works.

For high-risk or decision-critical candidates, the experiment must add:

- two independent builds or an equivalent reproducibility oracle;
- focused source, configuration, DTB, binary, and container checks;
- negative mutation tests for the safety boundary;
- a classifier for the exact runtime result;
- a pre-boot statement of hypothesis, unique evidence, and decision branches.

Timestamp-bearing provenance may differ only where the experiment explicitly
normalizes it. Substantive package, binary, DTB, initramfs, and container
content must match the experiment's declared reproducibility contract.

## Patch review

Run the pinned tree's `scripts/checkpatch.pl` before treating patches as submission-ready.

This is a review gate, not a build or hardware gate. Resolve Checkpatch, binding, provenance, authorship and sign-off issues in the
coherent upstream preparation series. Preserve historical experiment patch bytes
and their receipts; do not rewrite old evidence or mechanically replace an
author identity. Before upstream submission, author metadata must identify
the actual author and every sign-off must be a truthful DCO certification.
Never fabricate a certifying identity or sign-off. A clearly synthetic
`From:` identity is acceptable only for an unsigned internal experiment
archive that remains explicitly not submission-ready. The
[patch-quality experiment](https://github.com/ixoo/gemini-pda-experiments/tree/main/2026-07-14-patch-quality-audit)
contains detailed audit results.

## Local validation dependencies

The common gate requires Python 3, Git, Bash, jq, ShellCheck and PyYAML. Use an
ignored reusable environment rather than changing the system Python:

```sh
python3 -m venv artifacts/tooling/repository-checks
artifacts/tooling/repository-checks/bin/python3 -m pip install PyYAML==6.0.3
artifacts/tooling/repository-checks/bin/python3 scripts/check-repository
```

With those dependencies already installed, `./scripts/check-repository` is
equivalent. Linux CI supplies its own environment and runs the Linux-only
artifact-provenance fixtures. The gate reports any local skips explicitly.
A clean checkout can check a complete integration range with
`./scripts/check-repository --base BASE_COMMIT`. CI runs only when a version
tag such as `v1` is pushed, and then checks every change since the previous
version tag. The manual CI workflow accepts the same optional `base` revision.

## Repository publication gate

Before committing or pushing any repository change, including documentation:

Run `./scripts/check-repository` for the common offline gate; Linux CI also
executes the provenance fixtures that cannot run on macOS. This does not replace
experiment-specific tests, kernel/DT checks, Buildbox compilation or hardware
acceptance. Documentation-only changes do not need a kernel rebuild.

1. stage the intended scope and inspect the complete staged name/status and
   diffstat, including newly added files;
2. run `git diff --cached --check`;
3. validate every manifest-selected series as a canonical-order subsequence of
   `patches/series` with `./scripts/validate-manifest-series`, then run its
   focused mutation test with `./scripts/test-manifest-series-invariant`;
4. run Bash syntax and ShellCheck for every staged shell script, plus the
   applicable Python, C, binding, Device Tree, patch, link, and experiment
   contract checks;
5. scan staged text for credentials, private identifiers, proprietary material,
   and personal absolute host paths; use repository-relative paths or neutral
   role placeholders in published instructions; and
6. verify that no generated kernel package, boot image, partition capture,
   firmware, or path below `artifacts/` is staged.

Point-in-time validation output belongs in the associated experiment. Durable
documents retain only the current conclusion or invariant and link to that
record; ordered follow-up remains in the roadmap.
