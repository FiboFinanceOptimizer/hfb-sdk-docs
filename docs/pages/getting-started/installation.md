# Installation

## Requirements

The SDK targets one specific setup, and the tools check for it before doing anything that touches the hardware:

- Ubuntu 22.04 on x86_64, with Python 3.10 or newer;
- an Alveo U250 card with the `xilinx_u250_gen3x16_xdma_4_1_202210_1` platform;
- XRT 2.13 installed in `/opt/xilinx/xrt` (the SDK needs that version, not just any XRT);
- `g++`, to build host applications.

Device strategies are compiled with a RISC-V toolchain that ships inside the SDK, so nothing else is needed for them. Vitis and Vivado are not needed either.

Building a device strategy works on any machine. Building and running a host application needs XRT, since `libhfb.so` depends on it, so in practice host applications are built on the machine with the card.

## Installing the SDK

From a copy of the SDK, run the installer:

```bash
./install.sh
```

It checks the integrity of every file in the SDK, then copies it to `/opt/fibo/HFB_SDK`, using `sudo` for the copy. To install somewhere you own instead, give it a prefix; the SDK goes into an `HFB_SDK` directory under it:

```bash
./install.sh --prefix "$HOME/opt"
```

The installer never overwrites anything. If the destination already exists, it stops.

## Setting Up the Environment

Each shell that uses the SDK needs to load its environment first:

```bash
source /opt/fibo/HFB_SDK/env.sh
```

This sets `HFB_SDK_ROOT` to the SDK's directory and puts its `bin/` and `scripts/` directories on the `PATH`, so the tools can be called by name.

A few other environment variables are used by the SDK and its examples:

| Variable | Used for |
|---|---|
| `HFB_SDK_ROOT` | where the SDK is installed; set by `env.sh` |
| `HFB_WORKDIR` | the directory host programs run in; see below |
| `HFB_OE_PASSWORD` | the Order Entry password used by the SDK's examples |

## Working Directory

The SDK's launchers always run host programs from a fixed working directory: the SDK's own directory, unless `HFB_WORKDIR` says otherwise. Relative paths in configuration files and the log files written while running (see [FPGA Strategies > Telemetry](../fpga-strategies/telemetry.md)) are relative to that directory.

An SDK installed in `/opt/fibo` is read-only for normal users, so set `HFB_WORKDIR` to a directory of your own, usually the project you're working on, before running anything:

```bash
export HFB_WORKDIR="$HOME/my_project"
```

## Directory Layout

The SDK distribution contains the following directories:

| Path | Contents |
|---|---|
| `fpga/include` | headers for device strategies: `hfb.h` and `hfb_host.h` |
| `fpga/examples` | example device strategies, one directory each |
| `fpga/hardware` | the *bitstream*, `hfb.xclbin`: the hardware design that is loaded onto the FPGA card |
| `cpu/include`, `cpu/lib` | the host application API: `hfb.h` and `libhfb.so` |
| `cpu/examples` | example host applications |
| `bin` | the build and run tools |
| `scripts` | `create-strategy`, `check-environment` and the SDK's self-tests |
| `config` | the machine's network settings and an example session |
| `simulator` | an exchange simulator for testing |

## Checking the Installation

`check-environment` verifies the SDK without touching the card:

```bash
./scripts/check-environment
```

It checks the compiler, the hardware interface versions the SDK was built for, the integrity of its files and, on the deployment machine, the installed XRT. `--compiler-only` leaves XRT out, for machines that only build device strategies, and `--verify` checks the hash of every file instead of only the main ones:

```console
$ ./scripts/check-environment --compiler-only
PASS HFB_SDK 0.0.15; compiler; ABI; payload (core hashes)
XRT/device not checked
```

With `--device` followed by a card index, it also reads the card's platform, without loading anything onto it.

!!! note
    Everything in the SDK belongs to the same release: the headers, the libraries, the tools, the device strategy runtime and the bitstream. Device strategies and host applications built with one release are refused by another, so rebuild both after updating the SDK.
