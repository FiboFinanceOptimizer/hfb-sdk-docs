# Running

## Running a Host Application

Host applications are run through `cpu-run`, followed by the host application and its own arguments:

```bash
cpu-run my_application/build/application 0 my_strategy/build/strategy.cfg
```

`cpu-run` checks that the machine matches what the SDK expects (operating system, XRT version and the SDK's files), and that the host application was built with this release of the SDK. It then sets up the libraries the host application needs and runs it from the working directory: `HFB_WORKDIR` if it is set, or the SDK's own directory otherwise (see [Getting Started > Installation > Working Directory](../getting-started/installation.md#working-directory)). Relative paths given to the host application, like the device strategy above, are relative to that directory.

What arguments the host application takes is up to the host application. The SDK's examples all take the index of the FPGA card first, then the path to the built device strategy's `strategy.cfg`.

!!! note
    Only one program can use the card at a time. Don't run two host applications, or a host application and the SDK's shell, on the same card.

While it runs, the host application writes three log files in its log directory, `logs/` under the working directory unless the session says otherwise (see [Host Applications > Host Application Setup > Runtime](../host-applications/setup.md#runtime)):

| File | Contents |
|---|---|
| `aat.log` | the host's own events: the session, the market data, and every state the device strategy goes through |
| `orderentry.log` | every message sent to and received from the exchange |
| `strategy.log` | the device strategy's messages, printed with `hfb_printf()` (see [FPGA Strategies > Telemetry](../fpga-strategies/telemetry.md)) |

## The Exchange Simulator

The SDK comes with an Order Entry simulator, `simulator/order-entry-sim`, which stands in for the exchange's Order Entry server. It takes a JSON file as its only argument:

```bash
order-entry-sim market-data.b3.json
```

The file has two parts. `server` is the address, port and network interface the simulator listens on; the host application's Order Entry settings must point to it (see [Host Applications > Host Application Setup > Order Entry](../host-applications/setup.md#order-entry)). `channels` lists the same market data channels the host application uses, with the address, port and interface of each feed. The simulator listens to their definition feeds to learn which instruments exist; it doesn't publish market data itself, so the market data has to come from elsewhere, for example a replay of recorded traffic.

The sessions the simulator accepts, with their passwords, are in `users.json`, which it reads from the directory it runs in. The one that comes with the SDK accepts session 1 with the password `12345`. The simulator's log goes to `hfboesim.log`, in the same directory.

`simulator/market-data.b3.json` and `simulator/users.json` are examples for one specific lab. Copy them to your own directory and edit them before use.

## When Something Goes Wrong

Most problems show up in one of three places: an exception from `start()`, a `Rejected` state with a `reason` (see [Host Applications > Running a Device Strategy > States](../host-applications/fpga-control.md#states)), or a fault returned by `app.fault()`. The messages are short, and the most common ones are:

| Message | What it means |
|---|---|
| `CPU application belongs to a different SDK; rebuild with bin/cpu-build` | the host application was built with another release of the SDK |
| `Pacote pertence a outro HFB_SDK ou nao possui sdk.contract` | the device strategy was built with another release of the SDK; rebuild it |
| `Recompile firmware with HFB_HOST_CONFIGURED()` | the device strategy declares its own configuration; see [Reference > Legacy: Compiled Configuration](../reference/configuration.md) |
| `HFB input file missing` | the bitstream or the device strategy given to `start()` doesn't exist; remember that relative paths are relative to the working directory |
| `create a CPU worker before start` | `start()` was called before any worker was created |
| `Use ApplicationConfig or RuntimeOptions.config, not both` | the session was configured twice; see [Building and Running > Configuration Files > Reading a Session from a File](configuration-files.md#reading-a-session-from-a-file) |
| `HFB device index unavailable` | there is no FPGA card with that index |
| `waiting for all Definition channels`, `symbol absent from CPU universe` | an instrument of the execution hasn't been found in the definition feeds, at least not yet |
| `FPGA binding lacks session instrument/trade permission` | an instrument of the execution isn't in the session, or isn't tradable there |
| `FPGA book requires incremental fpga:0` | an instrument with `FpgaBook` gets its incremental feed on a host interface |
| `positions not flat`, `orders not resolved` | the host still has a position or open orders; close them before the next execution |
| `invalid or changed FPGA session reservation` | the command budget is too large, or differs from the one used for earlier executions |
| `firmware lacks declared parameter schema; recompile` | parameters were sent to a device strategy that doesn't declare any |
| `parameter schema/size differs from loaded firmware contract` | the parameters' schema or size isn't the one the device strategy declares |
| `CPU snapshot requires fresh FH/DMA counter origin; use NIC or reset` | `FpgaSnapshotSource::Cpu` isn't possible right now; use `Nic` |
| `pause the current execution before configuring` | the device strategy is still running |
| `executor belongs to another worker` | only the worker that configured the device strategy can start or pause it |
