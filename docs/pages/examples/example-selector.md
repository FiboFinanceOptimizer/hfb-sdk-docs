# Walkthrough: selector and longshort

`selector` is a host application that runs the `longshort` device strategy, a market maker that trades two related instruments against each other. Compared with `configured_quote` (see [Examples > Walkthrough: configured_quote](example-configured-quote.md)), the balance is the other way around: the host application is short and simple, and the device strategy is a complete trading engine.

| Files | Contents |
|---|---|
| `cpu/examples/selector/main.cpp` | the host application |
| `fpga/examples/longshort_polling/` | the device strategy, consuming events by polling |
| `fpga/examples/longshort_events/` | the same device strategy, with callbacks |

The two device strategy directories differ only in `strategy.c`; the engine, `longshort_engine.c`, and its headers are the same files. Either one can be given to `selector`:

```bash
cpu-run selector/build/application 0 longshort_polling/build/strategy.cfg
```

## The Host Application

`selector` is built like `configured_quote`: a session from `session_config.h`, this time with two tradable instruments, `DOLV26` and `WDOV26`, and one worker following both books. Its timer waits until both books are valid, then configures the execution:

```cpp
hfb::FpgaConfiguration selected;
selected.instruments = {{"DOLV26", hfb::FpgaBook | hfb::FpgaTrade},
                        {"WDOV26", hfb::FpgaTrade}};
selected.command_budget = 500;
selected.timeout_ms = 30000;
selected.snapshot_source = hfb::FpgaSnapshotSource::Cpu;
```

There are no parameters: everything the device strategy needs to know is either filled in by the host or a constant in its code.

The order of the instruments is what the device strategy relies on. `DOLV26` becomes instrument 0, with a book and allowed to trade; `WDOV26` becomes instrument 1, allowed to trade but without a book. The device strategy prices both from the one book it has. Swapping the two would hand the device strategy the wrong legs: its startup checks would still pass, since both instruments are tradable and the book is instrument 0's, and it would quote and hedge the wrong contracts. Nothing on either side would notice (see [Host Applications > Running a Device Strategy > Instruments](../host-applications/fpga-control.md#instruments)).

"Both books are valid" is only a placeholder for the real decision. The point of the example is the shape of the host application: the host watches the market, possibly many instruments of it, and picks the moment and the instruments; the device strategy does the fast part.

The rest is the same as `configured_quote`: start on `Prepared`, and on `Paused` cancel what the device strategy left open and print the positions. One difference matters, though. The longshort device strategy never returns from `main()`, so the only way the execution ends is the host pausing it: after 30 seconds of running, or when Ctrl+C is pressed.

## The Strategy

### What It Trades

The device strategy makes a market in `WDOV26` (the mini dollar future, instrument 1) using the book of `DOLV26` (the full-size contract, instrument 0) as its reference, and hedges in `DOLV26`:

1. It keeps a passive order in instrument 1, priced from instrument 0's book: by default a buy at instrument 0's bid, minus a margin, rounded to instrument 1's tick. It follows instrument 0's book by modifying that order.
2. When the order fills, it hedges in instrument 0, on the other side, five contracts of `DOLV26` for every 25 of `WDOV26`. The hedge starts passive; if it hasn't filled after a short wait, it is repriced more aggressively, a limited number of times.
3. Once both legs are filled, it closes the pair: it quotes instrument 1 on the other side and unwinds instrument 0, until both positions are back to zero. Then the next round can begin.

### Two Ways to Run the Same Engine

`longshort_polling/strategy.c` is the polling loop from [FPGA Strategies > Events > Polling](../fpga-strategies/events.md#polling); `longshort_events/strategy.c` registers the same function for all three event types and calls `hfb_run()`. Both send every event to the same engine function, so the choice of style can't change the trades:

```c
int main(void)
{
    if (!longshort_prepare())
        return HFB_BAD_RECORD;

    hfb_on_book(longshort_on_event);
    hfb_on_report(longshort_on_event);
    hfb_on_timer(longshort_on_event);
    return hfb_run();
}
```

`HFB_HOST_CONFIGURED()` is in `longshort_engine.c` rather than in `strategy.c`. It can go in any of the device strategy's source files, as long as it appears in exactly one.

### Startup

`longshort_prepare()` checks that the host gave the device strategy what it needs before any event is handled: both instruments tradable, two different security IDs, and a tick for each. It converts all its timeouts from microseconds to cycles once, and creates a LIMIT DAY template for each instrument. If anything is missing, `main()` returns straight away.

### Handling Events

Every event goes through the same steps:

| Event | What happens |
|---|---|
| BOOK | must be instrument 0's; anything else is treated as a configuration error. The book is kept, and marked usable if the market is open, both sides are present and it isn't crossed |
| REPORT | matched to one of the device strategy's orders by client ID, checked for consistency, and applied: only the newly filled quantity is added to the position |
| TIMER | nothing by itself; it only wakes the engine up when no market data arrives |

After that, the engine decides what to do, always in the same order of priority: first check that no request has waited too long for its answer, then hedge any exposure it knows about, then pull the quote in instrument 1 if it's no longer safe, and only then move or place the quote. Finally, it arms the timer for the nearest deadline it has.

Anything unexpected, such as a report that doesn't add up or an order refused by the risk guard, puts the engine in a fault state, logged once to `strategy.log`. From then on it opens nothing new and pulls its quote, but it keeps running: cleaning up is left to the host, once it pauses the device strategy.

### Budget

The engine never opens a round unless enough of its command budget is left to finish it safely: to cancel its quote, hedge every possible partial fill, and close the pair. It reads the budget from `hfb_config.max_orders`. With the default settings, that reserve is 262 commands, so of the 500 that `selector` grants, about 240 are left for repricing the quote before the device strategy stops opening rounds.

### Settings

All of the device strategy's settings are `#ifndef` constants in `longshort_state.h`: quantities, the margin, timeouts, the maximum position, the message rate and more. Assertions in the engine reject combinations that don't make sense at build time. They are changed with `-D` when building (see [Building and Running > Building](../building-and-running/building.md)):

```bash
strategy-build longshort_polling -D LS_EDGE=3000 -D LS_QUOTE_QTY=10
```

Any change means rebuilding the device strategy. Turning the main settings into execution parameters (see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md)) would let the host change them for each execution instead.

### Executions and State

Like every device strategy, the engine starts each execution from a clean slate: its whole state, positions included, is cleared when `main()` begins. Since the host only allows an execution to start when it is flat, that is always correct. If the device strategy is paused with an open position, the host has to close it before `selector`, or any other host application, can run the device strategy again.
