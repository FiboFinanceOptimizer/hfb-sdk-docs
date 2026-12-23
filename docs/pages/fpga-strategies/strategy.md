# Writing a Device Strategy

This section explains how to write a device strategy, the part of an HFB system that runs on the softcore CPU inside the FPGA. The host application that drives it is covered later, in [Host Applications > Introduction](../host-applications/intro.md).

## Environment of a Device Strategy

A device strategy is compiled for a small RV32IM CPU with no operating system. It has 16 KiB for its code and another 16 KiB for its data, which also holds the stack. There is no heap, no libc and no floating point unit; prices and quantities are dealt as integers.

A device strategy lives in its own directory, with its entry point in a file named `strategy.c`. Every `.c` and `.S` file in that directory is compiled into it. The device strategy includes two headers from the SDK's `fpga/include` directory:

- `hfb.h`, with everything the device strategy's code uses: events, order books, orders, timers and telemetry;
- `hfb_host.h`, which declares how the device strategy gets its configuration.

## Host Configuration

Exactly one source file of the device strategy must contain the following macro, outside any function:

```c
HFB_HOST_CONFIGURED();
```

It does two things. 1: It reserves a small block in the device strategy's data memory for the global `hfb_config` struct, which the host fills in before every execution; and 2: it marks the built device strategy as one that is configured by the host, which is what the host application expects. A device strategy without it doesn't link, and a device strategy that declares its own configuration in its source, as older versions of the SDK did, is refused by the host application (see [Reference > Legacy: Compiled Configuration](../reference/configuration.md)).

In the current version of the SDK (0.0.15), nothing about the session itself should go into the device strategy's source (i.e. feed info, IP addresses, passwords, etc). Parameters of the device strategy's own logic, such as order sizes or spread thresholds, are another matter. They can be constants in the code, or the host can send them at the start of each execution, as described in [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md).

## Instruments

A device strategy works with at most two instruments, indexed 0 and 1. These indices are what every function of the API uses to refer to an instrument; the device strategy never sees a symbol name.

Which instrument is behind each index is decided by the host application, separately for each execution (see [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md)). So is what the device strategy may do with it; instruments have two main operations which are supported by on-hardware structures: trading and order-book keeping. If trading is enabled for an instrument, the on-FPGA Order Entry module will be setup to handle its trades; similarly, if order-book keeping is enabled for an instrument, an on-FPGA order book structure will also be setup to handle it. Assigning these roles to instruments is done by the host application, and must comply with the following rules:

- instrument 0 always has an order book, which the device strategy can follow, and may also be tradable;
- instrument 1 is optional. If present, it may have a book, be tradable, or both.

A book-only instrument can be observed but not traded, and a trade-only instrument can be traded but has no book. The hardware refuses orders on an instrument that isn't tradable.

Before the execution starts, the host looks each instrument up in the exchange's instrument definitions and writes what the device strategy needs into a few global tables:

| Table | Contents |
|---|---|
| `hfb_symbol_map[i]` | the instrument's security ID, or 0 if there is no instrument `i` |
| `hfb_instrument_tick(i)` | the instrument's price tick, in the same integer scale as prices; 0 if unknown |
| `hfb_instrument_permissions[i]` | a bitmask: `HFB_INSTRUMENT_BOOK` if it has a book, `HFB_INSTRUMENT_TRADE` if it can be traded |
| `hfb_instrument_segments[i]` | the instrument's market segment |

`hfb_instrument_tick()` is a function; the others are arrays. The host also fills in `hfb_config` with the limits the hardware enforces for this execution:

| `hfb_config` field | Meaning |
|---|---|
| `max_quantity` | largest quantity allowed in one order |
| `min_price`, `max_price` | range of allowed order prices |
| `max_orders` | how many order commands the device strategy may send in this execution |

All of these stay fixed while an execution runs. Since the host chooses them, a device strategy that expects a particular setup should check it at startup, before it sends anything, and refuse to run if what it got doesn't make sense:

```c
int main(void)
{
    if (!(hfb_instrument_permissions[0] & HFB_INSTRUMENT_TRADE) ||
        !hfb_instrument_tick(0))
        return HFB_BAD_RECORD;          /* we need to trade instrument 0 */
    ...
}
```

## Executions

The host application runs the device strategy in *executions*. Each one starts at the beginning of `main()`, with a clean slate:

- global variables that start at zero (or have no initializer) are cleared;
- global variables with an initializer are set back to their initial value;
- the instrument tables, `hfb_config` and the device strategy's parameters hold the values the host chose for this execution.

Nothing carries over from one execution to the next. If the device strategy needs to know something about earlier executions, such as its current position, the host has to send it.

An execution ends in one of two ways:

- `main()` returns. The device strategy is done, and control goes back to the host.
- The host pauses it. If this happens, the device strategy isn't notified in any way; the CPU simply stops wherever it is.

Either way, any orders the device strategy left at the exchange stay there. From that point on, they are the host's responsibility. A paused execution is never resumed: the next time the device strategy runs, it is a new execution, starting from `main()` again.

!!! note
    Returning from `main()` is how a device strategy says it has finished its job. A device strategy that runs until the host stops it simply never returns. Both styles are used in the SDK's examples; see [Examples > Example Catalog](../examples/examples-catalog.md).

The rest of this section describes the API that device strategies have access to: how they receive events, how they send orders, and how they report what they are doing (see [FPGA Strategies > Events](events.md), [FPGA Strategies > Sending Orders](sending-orders.md) and [FPGA Strategies > Telemetry](telemetry.md)).
