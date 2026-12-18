# Introduction

## What HFB is

HFB runs trading strategies inside an FPGA. The card receives market data from the exchange, keeps the order books up to date, and sends orders through its own Order Entry (OE) connection, all without going through the operating system. Next to that machinery sits a small CPU, a softcore RV32IM, which runs the strategy's decision logic as close to the wire as possible.

An HFB system is made of two programs that work together:

- The **strategy**, a freestanding, bare-metal RISC-V program that runs on the softcore CPU inside the FPGA. It has no operating system underneath it, so there are no threads, no `malloc` and no libc. It reacts to market data and to the exchange's answers, and it sends orders.
- The **host application**, an ordinary C++ program that runs on the machine where the FPGA card is installed. It sets everything up: the network, the market data feeds, the Order Entry session and the risk limits. It then decides when the strategy runs, on which instruments and with which parameters, and it takes control back when the strategy is done.

The host application can also trade by itself, without the FPGA strategy ever running. The two never send orders at the same time, though: while the strategy is running, the orders belong to it, and the host only takes over after the strategy has stopped.

## Skeleton of a Strategy

A strategy is a C program. Its source has two parts.

The first is a single line declaring that the strategy takes its configuration from the host:

```c
HFB_HOST_CONFIGURED();
```

The strategy itself doesn't say which instruments it trades, which feeds it listens to, how to reach the exchange or what its risk limits are. All of that belongs to the host application, which fills it in before the strategy starts. The line above reserves the space where the host writes it.

The second part is the code that actually runs on the softcore CPU: the event handlers and the state they work with. Every strategy has a `main()` function, which is where execution starts. Strategies are event-driven, and they see three types of events:

- `HFB_BOOK`: triggered when an order book updates;
- `HFB_REPORT`: triggered when an Order Entry response for the current session arrives;
- `HFB_TIMER`: triggered once when a one-shot timer armed by the strategy expires.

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

The host application is a C++14 program that includes `<hfb.h>` from the SDK's `cpu/include` directory and links against the SDK's `libhfb.so`. Its shape is always the same:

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

The host application loads the strategy onto the FPGA when it starts, but the strategy doesn't run straight away. The host first chooses what the strategy will trade and asks for it to be prepared; only then does it start it. Each of these runs of the strategy is called an *execution*. An execution always starts from the beginning of `main()`, and it ends either when `main()` returns or when the host pauses it.

## How This Guide Is Organized

- [Getting Started](installation.md) covers installing the SDK and running a complete example against the exchange simulator.
- [FPGA Strategies](strategy.md) explains how to write the strategy: how it receives events, sends orders and reports what it is doing.
- [Host Applications](application.md) explains the C++ side: configuring the session, receiving market data and reports on the host, and running the strategy.
- [Host and FPGA Together](execution-parameters.md) covers what the two programs share: parameters passed from the host to the strategy, and everything else that has to match between them.
- [Building and Running](building.md) describes the tools and configuration files.
- [Examples](examples-catalog.md) walks through complete programs.
- [Reference](api-reference.md) lists the whole API, the hardware details and what changed since the previous version of the SDK.
