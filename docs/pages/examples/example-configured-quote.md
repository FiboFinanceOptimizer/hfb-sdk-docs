# Walkthrough: configured_quote

`configured_quote` is the SDK's example of a host application and a device strategy working together, with execution parameters passed from one to the other (see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md)). It is the example run in [Getting Started > Quickstart](../getting-started/quickstart.md). It comes in three files:

| File | Contents |
|---|---|
| `cpu/examples/configured_quote/main.cpp` | the host application |
| `fpga/examples/configured_quote/strategy.c` | the device strategy |
| `quote_params.h`, in both directories | the parameters, shared by both |

The idea is simple. The host application decides the order: side, quantity, how far from the best price, how much liquidity there must be at the top of the book, and how long to keep the order after the exchange acknowledges it. The device strategy waits for a book that qualifies, sends a single passive LIMIT order, and returns from `main()` once that time has passed or the order is done. The host then cancels the order if it's still open.

## The Parameters

`quote_params.h` defines five 32-bit fields and the schema that identifies them:

```c
#define QUOTE_PARAMETER_SCHEMA UINT32_C(0x51540001)
#define QUOTE_PARAMETER_BYTES 20u

typedef struct {
    uint32_t quantity;
    uint32_t min_top_quantity;
    uint32_t offset_ticks;  // passive: bid - offset*tick, ask + offset*tick
    uint32_t side;          // 0 = buy, 1 = sell
    uint32_t hold_us;       // starts on the NEW acknowledgement
} quote_params_t;
```

It also has two helpers, written once and used by both programs:

- `quote_params_valid()` checks every field against the example's bounds: a quantity from 1 to 10, an offset of at most 100 ticks, a hold time between 1 ms and 1 s, and so on.
- `quote_params_encode()` writes the five fields out as little-endian bytes, as described in [Host and FPGA Together > Execution Parameters > Host Application Side](../host-and-fpga/execution-parameters.md#host-application-side).

The header is copied into both directories, so that each one is a complete project on its own. In a project of your own, a single shared header is easier to keep in sync (see [Host and FPGA Together > Execution Parameters > Defining the Parameters](../host-and-fpga/execution-parameters.md#defining-the-parameters)).

## The Host Application

### Setting Up

`main()` starts by turning its command-line options into a `quote_params_t`, and checks it with `quote_params_valid()` before going any further. It then configures the session from `session_config.h`, with the chosen symbol as the only instrument, and creates one worker:

```cpp
hfb::CpuWorkerOptions options;
options.name = "configured-quote";
options.instruments = {symbol};
options.risk = {QUOTE_MAX_QUANTITY, QUOTE_MAX_COMMANDS, 1, QUOTE_MAX_PRICE};
auto worker = app.create_cpu_worker(options);
```

The worker's limits come from the same header, so the host's limits and the parameters' bounds stay consistent.

### Configuring the Execution

The timer runs every 100 ms. Until the execution has been requested, it waits for a valid book, then builds the configuration:

```cpp
hfb::FpgaConfiguration selected;
selected.instruments = {{symbol, hfb::FpgaBook | hfb::FpgaTrade}};
selected.command_budget = 20;
selected.timeout_ms = 30000;
selected.parameters.schema = QUOTE_PARAMETER_SCHEMA;
selected.parameters.bytes.resize(QUOTE_PARAMETER_BYTES);
quote_params_encode(&params, selected.parameters.bytes.data());
selected.snapshot_source = hfb::FpgaSnapshotSource::Cpu;
const auto request = worker->fpga_configure(selected);
```

If the answer is `NotReady`, the Order Entry session is usually still connecting. The timer prints `Waiting for OE session/runtime readiness...` once, and tries again on its next tick. Any other refusal, apart from `Full`, is treated as an error.

### Following the Execution

The `on_fpga()` callback does three things:

- on `Prepared`, it starts the device strategy, or pauses it straight away if Ctrl+C was pressed in the meantime;
- on `Running`, it notes the time, so the timer can pause the device strategy if nothing has happened after 20 seconds;
- on `Paused`, it takes control and starts cleaning up.

A `Rejected` or `Fault` state throws an exception, which faults the host application and ends it; the example never retries on its own.

The clean-up is the pattern described in [Host Applications > Running a Device Strategy > Further Notes on Device vs. Host Control](../host-applications/fpga-control.md#further-notes-on-device-vs-host-control): the reports callback keeps the set of the device strategy's orders that are still open, and once the device strategy is paused, the host application cancels them and waits until `fpga_status()` shows no open order and no pending command. It then prints the positions, which it leaves as they are, and finishes.

## The Strategy

### Startup

The device strategy declares both its configuration and its parameters:

```c
HFB_HOST_CONFIGURED();
HFB_EXECUTION_PARAMETERS(QUOTE_PARAMETER_SCHEMA, quote_params_t);
```

`configured_quote_prepare()` runs once, at the start of `main()`. It reads the parameters and checks them again with the same `quote_params_valid()` the host used, reads the instrument's tick, which it refuses to guess if it's missing, and creates the order template with the chosen side and quantity:

```c
const hfb_order_t initial = {
    .opcode = HFB_NEW,
    .side = (uint8_t)parameters.side,
    .type = HFB_LIMIT,
    .tif = HFB_DAY,
    .quantity = parameters.quantity,
};
```

It also takes the one client ID the order will use, and prints what it received, including the execution's number, to `strategy.log`. If any of that fails, `main()` returns at once, without trading.

### The Event Loop

`main()` uses polling. Each event goes to `configured_quote_event()`, which returns 0 to keep going, 1 when the device strategy is done, or a negative number on an error. The event is always released before `main()` acts on that answer:

```c
for (;;) {
    hfb_event_t event;
    const int available = hfb_poll_event(&event);
    if (available < 0)
        return HFB_BAD_RECORD;
    if (!available)
        continue;
    const int outcome = configured_quote_event(&event);
    if (!hfb_event_done(&event))
        return HFB_BAD_RECORD;
    if (outcome)
        return outcome < 0 ? -outcome : 0;
}
```

### Sending the Order

On each BOOK event, until the order has been sent, the device strategy checks that the book is open, has both sides and isn't crossed, and that the quantity at the top of *its* side is at least `min_top_quantity`. It then computes a passive price, `offset_ticks` ticks behind the best price on its side, and sends the order:

```c
update.price = price;
update.client_id = order_id;
update.timestamp = hfb_order_timestamp(event);
const uint32_t rc = hfb_order_send(0, &update,
                                   HFB_ORDER_PRICE | HFB_ORDER_CLIENT_ID | HFB_ORDER_TIMESTAMP);
```

Everything else was set in the template at startup, so only the price, the client ID and the timestamp change. That's one of the masks with a shorter path through the hardware (see [FPGA Strategies > Sending Orders > Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order)).

If the order is refused because the output is busy or full, the device strategy doesn't loop; it waits for the next book. If the risk guard refuses it, the device strategy returns with an error.

### Ending

The REPORT handler ignores anything that isn't about its order. When the order finishes, filled, cancelled or rejected, the device strategy cancels its timer and returns. When the NEW is acknowledged, it arms the timer for `hold_us`. When the timer fires, it returns too, with the order still resting at the exchange: cancelling it is the host's job.

## Changing Things

| To change | Do this |
|---|---|
| the quantity, side, offset, minimum quantity or hold time | pass other command-line options; nothing is rebuilt |
| the instrument | pass another `--symbol`; it must be in the definition feeds of the session's channels |
| the fields of the parameters, or what they mean | change `quote_params.h` and its schema, and rebuild both programs |
| the bounds of the parameters | change `quote_params.h`, and make sure the session's and the worker's limits allow the new values; rebuild both |

The order's limits are always those of the session and the worker. No value in the parameters can widen them.
