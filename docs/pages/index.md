# Introduction

## What HFB is

HFB is an FPGA-powered trading engine designed for the B3 stock exchange. It allows for running trading strategies inside an FPGA, but also exposes many of its FPGA-embedded services to a C++ API, which can be accessed by regular host applications. These services include handling the arrival of market data messages from the exchange, order-book keeping, and order entry management; these are all implemented in hardware, and their operations don't need to go through an operating system. Next to that machinery sits a small CPU, a softcore RV32IM, which enables running a strategy's decision logic as close to the wire as possible.

An HFB system is made of two programs that work together:

- The **device strategy**, a freestanding, bare-metal RISC-V program that runs on the softcore CPU inside the FPGA, with no operating system underneath it. It reacts to market data and to the exchange's answers, and it sends orders.
- The **host application**, an ordinary C++ program that runs on the machine where the FPGA card is installed. It is responsible for setting up the network, the market data feeds, the Order Entry session and the risk limits. It then decides when the device strategy runs, on which instruments and with which parameters, and it takes control back when the device strategy is done. The host application can also trade by itself, without the device strategy ever running. At a given moment, the two never send orders at the same time; while the device strategy is running, the orders belong to it, and the host only takes over after the device strategy has stopped.

## Skeleton of a Device Strategy

A device strategy is a bare-metal C program. The device strategy itself doesn't say which instruments it trades, which feeds it listens to, how to reach the exchange or what its risk limits are. All of that belongs to the host application, which sets everything up before the device strategy starts.

Every device strategy has a `main()` function, which is where execution starts. Device strategies are event-driven, and they see three types of events:

- `HFB_BOOK`: triggered when an order book updates;
- `HFB_REPORT`: triggered when an Order Entry response for the current session arrives;
- `HFB_TIMER`: triggered once when a one-shot timer armed by the device strategy expires.

A typical source file looks like this:

```c
#include "hfb.h"
#include "hfb_host.h"

HFB_HOST_CONFIGURED();

static void on_book(const hfb_event_t *event)   { /* event handler */ }
static void on_report(const hfb_event_t *event) { /* event handler */ }

int main(void)
{
    hfb_on_book(on_book);
    hfb_on_report(on_report);
    return hfb_run();
}
```

## Skeleton of a Host Application

A host application is a C++ program that includes `<hfb.h>` from the SDK's `cpu/include` directory and links against the SDK's `libhfb.so`. Its shape will generally look like the following:

```cpp
#include <hfb.h>

int main()
{
    hfb::Application app;
    app.configure(/* network, feeds, Order Entry session, instruments, risk */);

    auto worker = app.create_cpu_worker(/* instruments and limits */);
    worker->on_fpga(/* react to the strategy's state changes */);
    worker->on_timer(/* decide when the strategy should run */);

    app.start(/* which FPGA card, the hardware design to load onto it, and the strategy */);
    /* wait until done */
    app.stop();
}
```

The host application loads the device strategy onto the FPGA when it starts, but the device strategy doesn't run straight away. The host first chooses what the device strategy will trade and asks for it to be prepared; only then does it start it. Each of these runs of the device strategy is called an *execution*. An execution always starts from the beginning of the device strategy's `main()`, and it ends either when `main()` returns or when the host pauses it.

## How This Guide Is Organized

- [Getting Started](getting-started/installation.md) covers installing the SDK and running a complete example against the exchange simulator.
- [FPGA Strategies](fpga-strategies/strategy.md) explains how to write device strategies. It shows how device strategies receive events, send orders and report what they are doing.
- [Host Applications](host-applications/intro.md) explains the C++ side. It goes over configuring the session, receiving market data and reports on the host, and running the device strategy.
- [Host and FPGA Together](host-and-fpga/execution-parameters.md) covers the features that allow for joint host and FPGA logic. It shows how parameters are passed from the host to the device strategy, and everything else that has to match between them.
- [Building and Running](building-and-running/building.md) describes the tools and configuration files.
- [Examples](examples/examples-catalog.md) walks through complete programs.
- [Reference](reference/api-reference.md) lists the whole API, the hardware details and what changed since the previous version of the SDK.
