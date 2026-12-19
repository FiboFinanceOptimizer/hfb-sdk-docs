# Introduction

An HFB host application is an ordinary C++ program which runs on the machine that hosts the FPGA card. It includes the `<hfb.h>` header from the SDK's `cpu/include` directory, and links against `libhfb.so` from `cpu/lib`; [Building](../building-and-running/building.md) shows how. Everything in the API lives in the `hfb` namespace.

!!! note
    The host and the device strategy each have a header called `hfb.h`, but they are different files. The device strategy's is in `fpga/include` and is C; the host's is in `cpu/include` and is C++.

At the center of the API is `hfb::Application`. It owns the FPGA card for as long as the program runs, and everything else is created through it. Its lifecycle will look something like the following:

1. Construct it. This doesn't touch the card.
2. Give it the session's configuration with `configure()`.
3. Create one or more *workers* and register their callbacks (see [Workers](workers.md) below).
4. Call `start()`, which loads the bitstream and the strategy onto the card and connects to the exchange.
5. Let the workers do their job, while `main()` waits.
6. Call `stop()`.

There can only be one `Application` per card, and it can only be started once. To start again, for instance after an error, create a new one.

## The Shape of an Application

Before going through each step in detail, here is a complete application with all six of them in place. It follows the book of one instrument, prints every change to it and every report it receives, and loads a strategy without ever running it. The numbers in the comments are the steps above.

```cpp
#include <hfb.h>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <string>
#include <thread>

// Set by Ctrl+C. A signal handler must do nothing but set a flag.
static std::atomic<bool> stopping{false};
static void request_stop(int) { stopping = true; }

// Read a required environment variable.
static std::string env(const char *name)
{
    const char *value = std::getenv(name);
    if (!value || !*value)
        throw std::runtime_error(std::string("set ") + name);
    return value;
}

// (2) The session: everything that stays the same while the application runs.
static hfb::ApplicationConfig make_session()
{
    hfb::ApplicationConfig config;
    config.network = hfb::load_network_config(env("HFB_SDK_ROOT") + "/config/hfb.cfg");

    hfb::MarketChannel channel;
    channel.definition  = {"233.252.8.21", 10078, "lo"};
    channel.snapshot    = {"233.252.8.19", 30078, "lo"};
    channel.incremental = {"233.252.8.20", 20078, "fpga:0"};
    config.marketdata[78] = channel;

    config.orderentry.address         = "10.245.68.66";
    config.orderentry.port            = 8090;
    config.orderentry.account         = 999;
    config.orderentry.session_id      = 1;
    config.orderentry.session_version = 1;
    config.orderentry.password        = env("HFB_OE_PASSWORD");
    config.orderentry.sender_location = "DMAHFBIC";
    config.orderentry.entering_trader = "FIBO";

    config.instruments = {{"WDOV26", true}};

    config.risk.max_quantity = 25;
    config.risk.max_commands = 1000;
    config.risk.min_price    = 1;
    config.risk.max_price    = 100000000;
    config.risk.max_notional = 2500000000ULL;
    return config;
}

int main(int argc, char **argv)
{
    if (argc != 3) {
        std::cerr << "usage: application <device-index> <strategy.cfg>\n";
        return 2;
    }
    try {
        // (1) The application. Constructing it doesn't touch the card.
        hfb::Application app;
        app.configure(make_session());

        // (3) A worker, with its callbacks and timers, all before start().
        hfb::CpuWorkerOptions options;
        options.name        = "main";
        options.instruments = {"WDOV26"};
        options.risk        = {5, 100, 1, 61680000};
        auto worker = app.create_cpu_worker(options);

        worker->on_book([&](const hfb::BookView &book) {
            if (book.valid && book.depth)
                std::cout << book.symbol << ' ' << book.levels[0].bid
                          << " / " << book.levels[0].ask << '\n';
        });
        worker->on_report([&](const hfb::ExecutionReport &report) {
            std::cout << "report " << report.order_id << ' ' << report.template_id << '\n';
        });
        worker->on_timer([&](const hfb::TimerEvent &) {
            // periodic decisions go here
        });
        worker->schedule_every(std::chrono::milliseconds(100));

        // (4) Load the card and connect. Market data and the Order Entry
        // session become ready in the background, after start() returns.
        hfb::RuntimeOptions runtime;
        runtime.device_index = std::stoul(argv[1]);
        runtime.xclbin       = env("HFB_SDK_ROOT") + "/fpga/hardware/hfb.xclbin";
        runtime.strategy     = argv[2];
        app.start(runtime);

        // Install the handlers after start(): setting up the card may replace them.
        std::signal(SIGINT, request_stop);
        std::signal(SIGTERM, request_stop);

        // (5) The workers do the work; main() only waits.
        while (!stopping && app.fault().empty())
            std::this_thread::sleep_for(std::chrono::milliseconds(100));

        // (6) Stop, and say what went wrong, if anything.
        const auto fault = app.fault();
        const bool clean = app.stop();
        if (!fault.empty())
            std::cerr << fault << '\n';
        return clean && fault.empty() ? 0 : 1;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
```

Everything else in this section belongs somewhere in this program:

- The session's settings, described in the rest of this page, go in `make_session()`.
- Callbacks, timers and the worker's own orders, described in [Workers](workers.md), are set up between creating the worker and calling `start()`. The callbacks' bodies only run later, on the worker's thread, once the application has started.
- Running the strategy, described in [Running a Strategy](fpga-control.md), adds to the timer callback and needs an `on_fpga()` callback too. That page ends with this same program, extended to run the strategy and clean up after it.

The program is built with `cpu-build` and run with `cpu-run`, like any host application (see [Building](../building-and-running/building.md) and [Running](../building-and-running/running.md)).

## The Session

The session is everything that stays the same while the application runs: how the card is connected to the network, which market data channels it listens to, how it reaches the exchange, which instruments it may trade, and the limits no order may exceed. It is described by an `hfb::ApplicationConfig`, which has one member for each of these:

```cpp
struct ApplicationConfig {
    NetworkConfig network;                       // the card's network ports
    MarketChannels marketdata;                   // market data channels
    OrderEntryConfig orderentry;                 // the Order Entry session
    std::vector<SessionInstrument> instruments;  // instruments of the session
    CpuRisk risk;                                // session-wide risk limits
    RuntimeConfig runtime;                       // logs, timeouts and the like
};
```

`configure()` checks the whole configuration and keeps a copy of it. It doesn't open any files, sockets or devices. If anything is wrong it throws `std::invalid_argument`, naming the field at fault (but never showing the password), and keeps the configuration it had before. It can be called more than once before `start()`, each call replacing the whole configuration.

The following sections go through each member. The values in the examples describe one specific lab, so don't reuse them without checking them against your environment.

### Network

The network settings describe the card's own network ports: their IP addresses, netmask and gateway. They belong to the machine rather than to any one application, so they are normally kept in a shared file, `config/hfb.cfg` in the SDK's directory, and read with `hfb::load_network_config()`:

```cpp
hfb::ApplicationConfig config;
config.network = hfb::load_network_config(std::string(std::getenv("HFB_SDK_ROOT")) +
                                          "/config/hfb.cfg");
```

The file's format is described in [Configuration Files](../building-and-running/configuration-files.md). Its fields can also be set by hand on `config.network`; their names match the file's.

### Market Data

The card follows the exchange's market data through *channels*. Each channel is identified by a number from 0 to 255 and carries three feeds:

- the instrument **definition** feed, which describes each instrument: its symbol, security ID, tick and so on;
- the **snapshot** feed, which periodically sends the complete state of each book;
- the **incremental** feed, which sends every change to the books as it happens.

Each feed is a multicast group, a port and the network interface it arrives on:

```cpp
hfb::MarketChannel channel;
channel.definition  = {"233.252.8.21", 10078, "lo"};
channel.snapshot    = {"233.252.8.19", 30078, "lo"};
channel.incremental = {"233.252.8.20", 20078, "fpga:0"};
config.marketdata[78] = channel;
```

The definition and snapshot feeds always arrive on one of the host's network interfaces, named as the operating system names them (`lo`, `eno1` and so on). The incremental feed is the one that matters for speed. With the interface `fpga:0`, it goes straight into the card, which keeps its books up to date from it; up to four channels can be received this way. It can also arrive on a host interface instead, in which case only the host sees it.

A strategy running on the FPGA can only follow the books of instruments whose incremental feed arrives on `fpga:0`. Channels received by the host are useful for instruments the host application only watches.

Channels can also be added outside the configuration, with `app.add_market_channel(id, channel)`, as long as it's before `start()`. A channel added this way must not conflict with one of the same number in the configuration.

!!! note
    The SDK is C++14, which doesn't allow designated initializers like `.definition = {...}`. Assign the members one by one, as above.

### Order Entry

`orderentry` holds the connection to the exchange's Order Entry server and the identity the session uses. The connection is shared: the host application's orders and the strategy's orders go out through the same session.

```cpp
config.orderentry.address            = "10.245.68.66";
config.orderentry.port               = 8090;
config.orderentry.account            = 999;
config.orderentry.session_id         = 1;
config.orderentry.session_version    = 1;
config.orderentry.password           = password;    // read it from the environment
config.orderentry.sender_location    = "DMAHFBIC";
config.orderentry.entering_trader    = "FIBO";
config.orderentry.entering_firm      = 1;
config.orderentry.client_app_name    = "HFB_SDK";
config.orderentry.client_app_version = "v1.0";
```

| Field | Meaning |
|---|---|
| `address`, `port` | the Order Entry server's IPv4 address and TCP port |
| `account` | trading account |
| `session_id`, `session_version` | the Order Entry session's identifier and version |
| `password` | the session's password |
| `sender_location`, `entering_trader`, `entering_firm` | the identity every order carries |
| `client_app_name`, `client_app_version` | the client application reported to the exchange |
| `keepalive_ms` | keepalive interval, 1 to 60000 ms (default 60000) |
| `cancel_on_disconnect_type`, `cod_timeout_window_ms` | what the exchange does with open orders if the connection drops, 0 to 3, and how long it waits (defaults 3 and 10000 ms) |
| `reconnect_attempts`, `reconnect_backoff_ms` | automatic reconnection; see below |

String fields have fixed maximum lengths (`sender_location` 10 characters, `entering_trader` 5, `client_app_name` and `client_app_version` 32) and must be printable ASCII without spaces, quotes or `#`.

Keep the password out of the source code. The SDK's examples read it from the `HFB_OE_PASSWORD` environment variable.

#### Reconnection

If the connection to the exchange drops, the application normally stops trading and reports a fault. It can instead try to reconnect by itself, but only when that is known to be safe: the strategy isn't running, every position is zero, and no order is open or waiting for an answer. Reconnecting then picks up the same session where it left off. It never resends an order.

Reconnection is off by default. To turn it on, set the number of attempts (up to 10) and the wait between them (10 to 60000 ms):

```cpp
config.orderentry.reconnect_attempts   = 3;
config.orderentry.reconnect_backoff_ms = 500;
```

In any other situation, a dropped connection still requires someone to compare the application's view of its orders and positions with the exchange's before trading again.

### Instruments

`instruments` lists every instrument the session deals with, between 1 and 1024 of them, and whether each may be traded:

```cpp
config.instruments = {{"DOLV26", true}, {"WDOV26", true}, {"INDV26", false}};
```

Instruments are named by symbol only. The application finds each one in the definition feeds when it starts, and learns its security ID, tick and market segment from there. Instruments with `false` can be watched but never traded, by the host or by the strategy.

This list doesn't say anything about the strategy. Which instruments the strategy works with is chosen separately, every time it runs (see [Running a Strategy](fpga-control.md)), but they have to be in this list, and they have to be tradable here to be tradable there.

### Risk

`risk` holds the limits for the whole session. No order, whether sent by the host application or by the strategy, can go beyond them:

```cpp
config.risk.max_quantity = 25;            // largest quantity in one order
config.risk.max_commands = 1000;          // order commands in the whole session
config.risk.min_price    = 1;             // range of allowed prices
config.risk.max_price    = 100000000;
config.risk.max_notional = 2500000000ULL; // largest quantity x price in one order
```

All five are mandatory, and they must be consistent: `min_price` must be positive and no greater than `max_price`, and `max_notional` must be at least `max_quantity` times `max_price`. Prices are integers in the same scale the books use, not decimal currency amounts. Each worker has its own, narrower limits within these (see [Workers](workers.md#risk-limits)).

### Runtime

`runtime` has a few settings that change how the application itself behaves. Most can be left at their defaults; the ones you are most likely to change are:

| Field | Default | Meaning |
|---|---|---|
| `log_directory` | `logs` | where the log files go, relative to the working directory |
| `log_level` | `info` | `off`, `error`, `warning`, `info` or `debug` |
| `handshake_timeout_ms` | 300000 | how long to wait for the Order Entry session to be established |
| `latency_total` | `false` | have the card measure, for each order, the time from the market data that triggered it arriving to the order leaving |

## Starting

`start()` takes an `hfb::RuntimeOptions`, which says which card to use and what to load onto it:

```cpp
hfb::RuntimeOptions runtime;
runtime.device_index = 0;                                   // which FPGA card
runtime.xclbin   = sdk_root + "/fpga/hardware/hfb.xclbin";  // the bitstream
runtime.strategy = "my_strategy/build/strategy.cfg";        // the built strategy
app.start(runtime);
```

`device_index` is the card's index as XRT numbers it. `strategy` is the `strategy.cfg` file written when the strategy was built (see [Building](../building-and-running/building.md)). Every application loads a strategy, even one that never runs it.

`start()` needs at least one worker to exist, and every callback has to be registered before it is called. It loads the bitstream, sets up the card's network, loads the strategy, starts listening to the market data and connects to the exchange. If any of that fails, it throws. When it returns, the connection and the market data are not ready yet: they become ready in the background, and the workers find out about it as they go.

!!! note
    The strategy is loaded, but not run. Running it is something the application asks for explicitly, later; see [Running a Strategy](fpga-control.md).

## Waiting and Stopping

After `start()`, the work happens in the workers' callbacks, each on its own thread. `main()` only has to wait until it's time to stop, and keep an eye on `fault()`, which returns the first error any worker ran into, or an empty string:

```cpp
std::signal(SIGINT, request_stop);      // only sets a flag
while (!finished && app.fault().empty())
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
const bool clean = app.stop();
```

`stop()` stops admitting orders, waits for the callbacks to finish, and releases the card. It can be called more than once. It returns `false` when the application couldn't shut down cleanly, for example because the card didn't stop in time; in that case the card needs to be reset, and the orders and positions checked against the exchange's, before it's used again.

`stop()` doesn't cancel any order or close any position. If the application wants that, it has to do it itself before stopping.

A few rules keep this safe:

- Call `start()` and `stop()` from `main()`, never from a callback or a signal handler. A signal handler should only set a flag, as above.
- Everything the callbacks use must stay alive until `stop()` returns.
- A callback must never block indefinitely. It would hold up its worker and keep `stop()` from finishing.

## Market Information

Once the application is running, it can be asked about any instrument of the session:

- `app.instrument(symbol, out)` fills an `hfb::Instrument` with what the definition feed said about it (`security_id`, `tick`, `segment`) and whether it can be traded (`trade`). It returns `false` until the instrument has been found.
- `app.book(symbol, out)` copies the latest state of its book into an `hfb::BookView` (see [Workers](workers.md#books)). It returns `false` if there is no book yet.
- `app.market_ready(symbol)` says whether its market data is currently in a usable state.

`hfb::Application::cpu_now()` returns the host's clock, in nanoseconds. It is a steady clock, unrelated to the exchange's timestamps and to the FPGA's cycle counter.
