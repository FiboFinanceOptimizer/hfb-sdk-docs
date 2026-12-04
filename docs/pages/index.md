# Introduction

## What an HFB strategy actually is

An HFB strategy is not a normal program that runs on an OS's user space. It is a freestanding, bare-metal RISC-V program that runs on a softcore RV32IM CPU inside the FPGA. This means that HFB strategies have no access to operating system utilities such as threads, `malloc` or libc.

## Skeleton of a Strategy

An HFB strategy's source code has two main pieces. They are usually written in the same file, but they belong to different layers.

The first is a section on host configuration, which indicates the instruments and channels on which the strategy operates, information on how to communicate with the Order Entry feed, and risk management parameters. This configuration does not become instructions on the final strategy logic; it is consumed by the strategy builder executable (`strategy-build`) and the host shell, and it is materialized into config directives that are executed when the strategy is loaded by the host, plus runtime tables that can be read by the strategy logic through global structs.

The second part of a strategy is the code that is actually executed by the CPU, including the event handlers and state variables. This is the part of the source code that gets compiled into an RV32IM image and runs on the FPGA. Every strategy has a `main()` function, which is where execution starts.

HFB strategies are event-driven. They see three event types:

- `HFB_BOOK`: triggered when an order book updates.
- `HFB_REPORT`: triggered when an Order Entry response for the current session arrives.
- `HFB_TIMER`: triggered once when a one-shot timer armed by the strategy expires.

A typical source file looks like this:

```c
HFB_STRATEGY_CONFIG({
    /* host configuration */
    .instruments = { ... },
    .channels    = { ... },
    .orderentry  = { ... },
    .risk        = { ... },
});

static void on_book(const hfb_event_t *event)   { /* event handler */ }
static void on_report(const hfb_event_t *event) { /* event handler */ }

int main(void)
{
    hfb_on_book(on_book);
    hfb_on_report(on_report);
    return hfb_run();
}
```

Over the next sections, we'll go into detail on how to properly setup the configuration metadata, and on how to write a strategy's logic. A commented example implementations is also provided. Finally, we go over instructions on how to deploy and execute strategies on the FPGA.
