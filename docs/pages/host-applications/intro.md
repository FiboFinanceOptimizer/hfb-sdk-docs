# Introduction

An HFB host application is an ordinary C++ program which runs on the machine that hosts the FPGA card. It includes the `<hfb.h>` header from the SDK's `cpu/include` directory, and links against `libhfb.so` from `cpu/lib`; see [Building and Running > Building](../building-and-running/building.md) for how. Everything in the API lives in the `hfb` namespace.

!!! note
    The host and the device strategy each have a header called `hfb.h`, but they are different files. The device strategy's is in `fpga/include` and is C; the host's is in `cpu/include` and is C++.

At the center of the API is `hfb::Application`. It owns the FPGA card for as long as the program runs, and everything else is created through it. Its lifecycle will look something like the following:

1. Construct it. This doesn't touch the card.
2. Give it the session's configuration with `configure()`.
3. Create one or more *workers* and register their callbacks (see [Host Applications > Workers](workers.md)).
4. Call `start()`, which loads the bitstream and the device strategy onto the card and connects to the exchange.
5. Let the workers do their job, while `main()` waits.
6. Call `stop()`.

There can only be one `Application` per card, and it can only be started once.

## The Shape of a Host Application

Before going through each step in detail, here is a complete host application showing the lifecycle described above. It follows the book of one instrument, prints every change to it and every report it receives, and loads a device strategy without ever running it. The numbers in the comments are the steps above.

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

// (2) Session config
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
    // (1) Declare and construct hfb::Application instance.
    hfb::Application app;
    // (2) Session config
    app.configure(make_session());

    // (3) Create a host  CPU worker and setup its callbacks, all before app.start().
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

    // (5) The workers do the work; host's main() only waits.
    while (!stopping && app.fault().empty())
        std::this_thread::sleep_for(std::chrono::milliseconds(100));

    // (6) Stop, and say what went wrong, if anything.
    const auto fault = app.fault();
    const bool clean = app.stop();
    if (!fault.empty())
        std::cerr << fault << '\n';
    return clean && fault.empty() ? 0 : 1;
}
```

Everything else in this section belongs somewhere in this program:

- The session's settings, described in the rest of this page, go in `make_session()`.
- Callbacks, timers and the worker's own orders, described in [Host Applications > Workers](workers.md), are set up between creating the worker and calling `start()`. The callbacks' bodies only run later, on the worker's thread, once the host application has started.
- Running the device strategy, described in [Host Applications > Running a Device Strategy](fpga-control.md), adds to the timer callback and needs an `on_fpga()` callback too. That page ends with this same program, extended to run the device strategy and clean up after it.

The program is built with `cpu-build` and run with `cpu-run` (see [Building and Running > Building](../building-and-running/building.md) and [Building and Running > Running](../building-and-running/running.md)).
