# Building

The two halves of an HFB system are built with two different tools: `strategy-build` for the device strategy and `cpu-build` for the host application. Both are in the SDK's `bin/` directory.

## Starting a New Strategy

A device strategy lives in its own directory, with its entry point in `strategy.c` (see [FPGA Strategies > Introduction](../fpga-strategies/strategy.md)). To start from one of the SDK's example device strategies instead of an empty file, copy it with `create-strategy`:

```bash
create-strategy my_strategy --template minimal_events
```

The destination must not exist yet; nothing is ever overwritten. The available templates are the device strategies in `fpga/examples`, described in [Examples > Example Catalog](../examples/examples-catalog.md): `minimal_polling` (the default), `minimal_events`, `minimal_nic`, `quote`, `configured_quote`, `longshort_polling`, `longshort_events` and `lh_oe_probe`.

There is no equivalent for host applications. Copy one of the directories in `cpu/examples` instead.

## Building a Strategy

```console
$ strategy-build my_strategy
HFB_SDK [1/6] Verificando integridade do SDK e da toolchain... (0.0s)
HFB_SDK [2/6] Compilando e linkando a estrategia RV32IM... (0.9s)
HFB_SDK [3/6] Gerando imagens e configuracao do firmware... (1.3s)
PASS strategy image: 328 code words, 72 data words, entry=0
HFB_SDK [4/6] Gerando o disassembly... (1.3s)
HFB_SDK [5/6] Publicando o pacote... (1.3s)
HFB_SDK [6/6] Build concluido (1.3s)
HFB_SDK package: /home/user/hfb/my_strategy/build/strategy.cfg
```

This compiles every `.c` and `.S` file in the directory for the softcore CPU, with the SDK's own RISC-V toolchain, and writes the result to the device strategy's `build/` directory. The last line shows the path of the built device strategy's `strategy.cfg`, which is what the host application loads. The compiler treats warnings as errors.

`strategy-build` accepts a few options:

| Option | Meaning |
|---|---|
| `-o DIR`, `--output DIR` | write the result to `DIR` instead of the device strategy's `build/` directory |
| `-D NAME[=VALUE]` | define a preprocessor macro, as with `gcc -D`; can be repeated |
| `--validate-host` | add a step that checks the generated `strategy.cfg` with the SDK's host shell, offline and without touching the FPGA. It needs XRT, so it only works on the deployment machine |

`-D` is a convenient way to try different values of constants in the device strategy's code without editing it, provided they are wrapped in `#ifndef`:

```c
#ifndef ORDER_QTY
#define ORDER_QTY 1u
#endif
```

```bash
strategy-build my_strategy -D ORDER_QTY=2
```

For values that change often, execution parameters avoid rebuilding altogether (see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md)).

A failed build removes the previous `strategy.cfg` from the output directory, so a stale device strategy can't be loaded by mistake.

### What the Build Produces

| File | Contents |
|---|---|
| `strategy.cfg` | the file the host loads; it lists the other files below |
| `imem.hex`, `dmem.hex` | the device strategy's code and initial data, as loaded into the CPU's memories |
| `runtime.layout` | where, in the device strategy's data memory, the host writes what it fills in for each execution |
| `sdk.contract` | the SDK release the device strategy was built with |
| `strategy.elf`, `strategy.map`, `strategy.dis` | the linked program, its memory map and its disassembly, for debugging |
| `build.json`, `manifest.json` | details about the build |

`strategy.cfg` is written in the same command language as the SDK's other configuration files (see [Building and Running > Configuration Files](configuration-files.md)). For a device strategy configured by the host, it has nothing but the files above:

```text
config set version 1
config set profile strategy
config set host_configured yes
config set imem_file imem.hex
config set dmem_file dmem.hex
config set firmware_layout runtime.layout
config set book_vector 0
config set report_vector 0
```

`host_configured yes` is what `HFB_HOST_CONFIGURED()` turns into: it tells the host that everything about the session will come from the host application.

`runtime.layout` is a small table of named regions of the device strategy's data memory, each with its position and size. Among them are the regions for `hfb_config`, the instrument tables, the parameters the device strategy declared with `HFB_EXECUTION_PARAMETERS()`, and the place where the host writes the parameters it sends. Their addresses change from one build to the next, which is why the host reads them from this file rather than assuming them.

## Building a Host Application

A host application also lives in its own directory, and its entry point must be in `main.cpp`:

```console
$ cpu-build my_application
HFB_SDK CPU: compiling C++14 with libhfb (no device access)
CPU application: /home/user/hfb/my_application/build/application
```

This compiles every `.cpp` file in the directory with the machine's `g++` (`--cxx` selects another compiler), as C++14, with warnings treated as errors, and links it against `libhfb.so`. The result is `build/application`, along with its `sdk.contract`. Linking needs XRT installed, since `libhfb.so` depends on it.

The host application is only built, not run. To run it, see [Building and Running > Running](running.md).
