# Example Catalog

The SDK comes with example device strategies in `fpga/examples` and example host applications in `cpu/examples`. Every host application loads a device strategy when it starts, but only some of them run it, so the examples fall into three groups.

## Host and Device Together

These examples are pairs of device strategy and host applications. They show the whole process of how a host prepares the device strategy, starts it, and takes control back when it's done.

| Host application | Device strategy | What it shows |
|---|---|---|
| `cpu/examples/configured_quote` | `fpga/examples/configured_quote` | the host sends execution parameters (see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md)); the device strategy places one order and returns from `main()` |
| `cpu/examples/selector` | `fpga/examples/longshort_polling` or `longshort_events` | the host picks the moment and the instruments; the device strategy runs a two-instrument market maker until the host pauses it |

Both are taken apart in walkthroughs: [Examples > Walkthrough: configured_quote](example-configured-quote.md) and [Examples > Walkthrough: selector and longshort](example-selector.md).

## Host Applications That Don't Run a Device Strategy

These leave the device strategy loaded but never start it. They load `fpga/examples/minimal_polling`, which never sends an order, only because every host application has to load a device strategy.

| Host application | What it shows |
|---|---|
| `cpu/examples/observer` | the smallest complete host application: prints books, reports and timers |
| `cpu/examples/nic_observer` | the same, with the incremental feed received on a host network interface instead of the card (see [Host Applications > Host Application Setup > Market Data](../host-applications/setup.md#market-data)) |
| `cpu/examples/book_recorder` | records four levels of one instrument's book from the host |
| `cpu/examples/pair_arbitrage` | a complete trading strategy that runs entirely on the host, trading two instruments with IOC or FOK orders |

## Device Strategies on Their Own

These device strategies need a host application to run them. `selector` works for any device strategy that expects a book on instrument 0 and a trade-only instrument 1, and `configured_quote`'s host application, without the parameters, is a good starting point for one that expects a single instrument.

| Device strategy | Style | What it shows |
|---|---|---|
| `minimal_polling` | polling | follows its book and consumes its reports, without ever sending an order |
| `minimal_events` | callbacks | the same, with callbacks |
| `minimal_nic` | polling | the same as `minimal_polling`; the copy `nic_observer` is meant to be used with |
| `quote` | callbacks | buys at the best bid while flat, then offers the position at the best ask once filled |
| `lh_oe_probe` | polling | sends a burst of identical orders, to measure the time through the card with `latency_total` (see [Host Applications > Host Application Setup > Runtime](../host-applications/setup.md#runtime)) |

The commented example ([Examples > Commented Example: A Bid-Joining Quoter](example-bid-join.md)) builds a device strategy similar to `quote` from scratch, together with a host application to run it.

!!! warning
    The examples are meant to show how the SDK works, not to trade. Only run them against a simulated exchange.
