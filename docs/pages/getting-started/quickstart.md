# Quickstart

This page runs one of the SDK's examples from start to finish against the exchange simulator, to check that everything is in place before writing anything of your own. It doesn't explain how the example works; that is what the rest of the guide is for, and the example itself is taken apart in [Examples > Walkthrough: configured_quote](../examples/example-configured-quote.md).

The example, `configured_quote`, has both halves of an HFB system. The host application waits for a valid book, sends the device strategy a handful of parameters (side, quantity, how far from the best price to quote, and so on), and starts it. The device strategy places a single passive order, waits a moment after the exchange acknowledges it, and then hands control back to the host, which cancels the order if it's still open.

!!! warning
    Only run the examples against a simulated exchange. They are meant to show how the SDK works, not to trade.

## 1. Prepare the Environment

Load the SDK's environment and pick a directory to work in (see [Getting Started > Installation](installation.md)):

```bash
source /opt/fibo/HFB_SDK/env.sh
mkdir -p ~/hfb && cd ~/hfb
export HFB_WORKDIR=~/hfb
```

The machine's network settings (the IP addresses, netmask and gateway of the card's network ports) are kept in `config/hfb.cfg` in the SDK's directory and are shared by every program. Check that they describe your machine; see [Building and Running > Configuration Files](../building-and-running/configuration-files.md).

## 2. Copy the Example

The installed SDK is read-only, so work on copies. The device strategy is copied with `create-strategy`, the host application with a plain copy:

```bash
create-strategy quote_fpga --template configured_quote
cp -r "$HFB_SDK_ROOT/cpu/examples/configured_quote" quote_cpu
```

The host application's session settings live in `quote_cpu/session_config.h`: the market data channels, the Order Entry server's address and port, the account and the risk limits. The values there describe the SDK developers' lab, so edit them to match your environment.

## 3. Build Both Halves

```bash
strategy-build quote_fpga
cpu-build quote_cpu
```

`strategy-build` compiles the device strategy and writes `quote_fpga/build/strategy.cfg`, the file that tells the host how to load it. `cpu-build` compiles the host application into `quote_cpu/build/application`. Both are described in [Building and Running > Building](../building-and-running/building.md).

The example has an offline self-test, which checks the parameters it would send without touching the card:

```bash
cpu-run quote_cpu/build/application --self-test
```

## 4. Start the Market Data and the Simulator

The card needs market data from the channels configured in `session_config.h`, and an Order Entry server to connect to. How market data reaches the card depends on your environment; in a lab it is usually a replay of recorded traffic.

The Order Entry server is `simulator/order-entry-sim`. It reads a JSON file with the address it listens on and the channels it learns the instruments from, plus a `users.json` with the sessions it accepts, from the directory it runs in. Copy both from the SDK, edit the addresses and interfaces in the first one to match your setup, and start it:

```bash
cp "$HFB_SDK_ROOT/simulator/market-data.b3.json" "$HFB_SDK_ROOT/simulator/users.json" .
"$HFB_SDK_ROOT/simulator/order-entry-sim" market-data.b3.json
```

The simulator writes its log to `hfboesim.log` in the same directory. The `users.json` that comes with the SDK accepts session 1 with the password `12345`, which is what the host application must send:

```bash
export HFB_OE_PASSWORD=12345
```

## 5. Run It

```bash
cpu-run quote_cpu/build/application 0 quote_fpga/build/strategy.cfg \
    --symbol WDOV26 --quantity 2 --min-qty 25 \
    --offset-ticks 1 --side buy --hold-us 100000
```

The `0` is the index of the FPGA card. The paths are relative to `HFB_WORKDIR`, which is where `cpu-run` runs the host application.

As it runs, the host application prints each state the device strategy goes through: `preparing` and `waiting_snapshot` while the host sets the device strategy up, `prepared` once it is ready, `running` when it starts, and finally `draining` and `paused` once the device strategy has handed control back. In between, it prints the reports for the order the device strategy sent. The device strategy also writes the parameters it received to `logs/strategy.log`.

If the Order Entry session isn't up yet when the book becomes valid, the host application prints `Waiting for OE session/runtime readiness...` and tries again every 100 ms. If nothing happens for 20 seconds after the device strategy starts, the host application pauses it anyway. Press Ctrl+C to stop it at any point.

!!! note
    Only one program can use the card at a time. Don't run a host application while another one, or the SDK's shell, is using the same card.
