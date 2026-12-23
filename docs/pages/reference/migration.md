# Migrating from 0.0.14

Version 0.0.15 changes how device strategies are run more than how they are written. Code written against the 0.0.14 device strategy API still compiles; what changes is everything around it. This page lists the changes, then the steps to bring a 0.0.14 device strategy over.

## What Changed

### Strategies Are Run by a Host Application

In 0.0.14, a device strategy carried its own session configuration and was run with the SDK's shell. In 0.0.15, a C++ host application, built on a new API, owns the session and runs the device strategy (see [Host Applications > Introduction](../host-applications/intro.md) and [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md)). As a consequence:

- device strategies declare `HFB_HOST_CONFIGURED()` instead of `HFB_STRATEGY_CONFIG`, and every example device strategy in the SDK has been converted;
- the host application refuses device strategies that still use `HFB_STRATEGY_CONFIG`, and the shell refuses those that use `HFB_HOST_CONFIGURED()` (see [Reference > Legacy: Compiled Configuration](configuration.md));
- which instruments the device strategy trades is chosen by the host application each time it runs the device strategy, not compiled in;
- the host application can also trade by itself, without running the device strategy at all.

### Executions

A device strategy now runs in executions (see [FPGA Strategies > Introduction > Executions](../fpga-strategies/strategy.md#executions)):

- every execution starts from the beginning of `main()`, with its global variables reset;
- an execution can't be resumed once paused; the next one starts over;
- returning from `main()` hands control back to the host, which can then run the device strategy again;
- the upper 32 bits of client IDs identify the execution, and `hfb_next_client_id()` returns 0 when the execution runs out of IDs;
- the host only starts an execution with no position and no open orders.

### New in the Strategy API

- `HFB_IOC` and `HFB_FOK` time-in-force values, alongside `HFB_DAY` (see [FPGA Strategies > Sending Orders > Time-in-Force](../fpga-strategies/sending-orders.md#time-in-force)).
- Execution parameters, sent by the host at the start of each execution: `HFB_EXECUTION_PARAMETERS()`, `hfb_execution_read()` and `hfb_execution_generation()` (see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md)).
- `hfb_poll_event()` and `hfb_event_done()` are now inlined into the device strategy, and a few common order masks take a shorter path through the hardware. Nothing changes in how they are used.
- The instrument ticks, permissions and limits can change from one execution to the next; they stay fixed during one.

### SDK Layout and Tools

| 0.0.14 | 0.0.15 |
|---|---|
| `sdk/include` | `fpga/include` |
| `examples/` | `fpga/examples/` |
| `hardware/hfb.xclbin` | `fpga/hardware/hfb.xclbin` |
| | `cpu/include`, `cpu/lib`, `cpu/examples`: the host application API and its examples |
| | `bin/cpu-build`, `bin/cpu-run`: build and run host applications |
| | `install.sh`, `env.sh`, `HFB_WORKDIR`: see [Getting Started > Installation](../getting-started/installation.md) |
| `simulator/hfboesimSample` | `simulator/order-entry-sim` (see [Building and Running > Running > The Exchange Simulator](../building-and-running/running.md#the-exchange-simulator)) |
| `config/hfb.cfg`: network, market data channels, logs, the bitstream to load and the startup steps, for the shell | `config/hfb.cfg`: only the machine's network settings; `config/session.example.cfg`: an example of a whole session in a file |

`create-strategy` has new templates: `quote`, `configured_quote`, `minimal_nic` and `lh_oe_probe` (see [Examples > Example Catalog](../examples/examples-catalog.md)).

### Hardware and Protocols

- A new bitstream, with a device strategy CPU clock of 235 MHz instead of 252 MHz (see [Reference > Hardware and Protocols](hardware.md)). Device strategies have to be rebuilt.
- Order Entry moves to version 8.4.2 of the protocol, and market data to 2.3.1. The `schemaVersion` Order Entry setting is gone: the version is fixed.
- The Order Entry session can reconnect by itself, in safe conditions (see [Host Applications > Host Application Setup > Reconnection](../host-applications/setup.md#reconnection)).
- The keepalive interval is now limited to 60000 ms, and the client application's name and version to 32 characters.

## Moving a 0.0.14 Strategy

1. Install the new SDK and rebuild nothing yet; check it with `check-environment` (see [Getting Started > Installation](../getting-started/installation.md)).
2. In the device strategy's source, replace the `HFB_STRATEGY_CONFIG({...})` block with `HFB_HOST_CONFIGURED();`. The table in [Reference > Legacy: Compiled Configuration > Moving a Strategy to `HFB_HOST_CONFIGURED()`](configuration.md#moving-a-strategy-to-hfb_host_configured) shows where each of its values goes.
3. Review the device strategy's assumptions about its startup: it now starts every execution flat and with fresh globals, and it should check the instruments and limits the host gave it (see [FPGA Strategies > Introduction > Instruments](../fpga-strategies/strategy.md#instruments)).
4. Write a host application to run it, starting from one of the SDK's examples. The commented example (see [Examples > Commented Example: A Bid-Joining Quoter > Running It](../examples/example-bid-join.md#running-it)) has one for a single instrument, and `selector` one for two (see [Examples > Walkthrough: selector and longshort](../examples/example-selector.md)).
5. If the device strategy has constants you change often, consider turning them into execution parameters (see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md)).
6. Build both with the new SDK and try them against the simulator.
