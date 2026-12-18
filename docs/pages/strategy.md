# Writing a Strategy

This section explains how to write the strategy itself, the part of an HFB system that runs on the softcore CPU inside the FPGA. The host application that drives it is covered later, in [Host Applications](application.md).

## The Strategy's World

A strategy is compiled for a small RV32IM CPU with no operating system. It has 16 KiB for its code and another 16 KiB for its data, which also holds the stack. There is no heap, no libc and no floating point unit; prices and quantities are integers anyway, so a strategy rarely needs anything else.

A strategy lives in its own directory, with its entry point in a file named `strategy.c`. Every `.c` and `.S` file in that directory is compiled into it. The strategy includes two headers from the SDK's `fpga/include` directory:

- `hfb.h`, with everything the strategy's code uses: events, order books, orders, timers and telemetry;
- `hfb_host.h`, which declares how the strategy gets its configuration.

## Host Configuration

Exactly one source file of the strategy must contain this line, outside any function:

```c
HFB_HOST_CONFIGURED();
```

It does two things. It reserves a small block in the strategy's data memory, the global `hfb_config`, which the host fills in before every execution. And it marks the built strategy as one that is configured by the host, which is what the host application expects. A strategy without it doesn't link, and a strategy that declares its own configuration in its source, as older versions of the SDK did, is refused by the host application (see [Legacy: Compiled Configuration](configuration.md)).

Nothing about the session itself goes into the strategy's source: no feeds, no addresses, no passwords, no risk limits. Parameters of the strategy's own logic, such as order sizes or spread thresholds, are another matter. They can be constants in the code, or the host can send them at the start of each execution, as described in [Execution Parameters](execution-parameters.md).

## Instruments

A strategy works with at most two instruments, numbered 0 and 1. These numbers are what every function of the API uses to refer to an instrument; the strategy never sees a symbol name.

Which instrument is behind each number is decided by the host application, separately for each execution (see [Running a Strategy](fpga-control.md)). So is what the strategy may do with it:

- instrument 0 always has an order book, which the strategy can follow, and may also be tradable;
- instrument 1 is optional. If present, it may have a book, be tradable, or both.

A book-only instrument can be observed but not traded, and a trade-only instrument can be traded but has no book. The hardware refuses orders on an instrument that isn't tradable.

Before the execution starts, the host looks each instrument up in the exchange's instrument definitions and writes what the strategy needs into a few global tables:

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
| `max_orders` | how many order commands the strategy may send in this execution |

All of these stay fixed while an execution runs. Since the host chooses them, a strategy that expects a particular setup should check it at startup, before it sends anything, and refuse to run if what it got doesn't make sense:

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

The host application runs the strategy in *executions*. Each one starts at the beginning of `main()`, with a clean slate:

- global variables that start at zero (or have no initializer) are cleared;
- global variables with an initializer are set back to their initial value;
- the instrument tables, `hfb_config` and the strategy's parameters hold the values the host chose for this execution.

Nothing carries over from one execution to the next. If the strategy needs to know something about earlier executions, such as its current position, the host has to send it.

An execution ends in one of two ways:

- `main()` returns. The strategy is done, and control goes back to the host.
- The host pauses it. The strategy isn't told; the CPU simply stops wherever it is.

Either way, any orders the strategy left at the exchange stay there. From that point on, they are the host's responsibility. A paused execution is never resumed: the next time the strategy runs, it is a new execution, starting from `main()` again.

!!! note
    Returning from `main()` is how a strategy says it has finished its job. A strategy that runs until the host stops it simply never returns. Both styles are used in the SDK's examples; see [Examples](examples-catalog.md).

The rest of this section describes the strategy's API: how it receives [events](events.md), how it [sends orders](sending-orders.md), and how it [reports what it is doing](telemetry.md).
