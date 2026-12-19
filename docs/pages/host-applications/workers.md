# Workers

A *worker* is where the host application's logic runs. Each worker follows the books of the instruments it subscribes to, receives the reports for its own orders, keeps its own timers, and can send orders of its own and run the strategy on the FPGA. An application has at least one.

In the [skeleton of an application](intro.md#the-shape-of-a-host-application), everything on this page is set up in step 3, between creating the worker and calling `start()`. The callbacks themselves run later, once the application has started, while `main()` waits.

Workers are created from the application, before it starts:

```cpp
hfb::CpuWorkerOptions options;
options.name        = "pair";                      // unique within the application
options.instruments = {"DOLV26", "WDOV26"};        // books it follows
options.risk        = {25, 1000, 1, 100000000};    // see Risk Limits below
auto worker = app.create_cpu_worker(options);
```

`create_cpu_worker()` returns a `std::shared_ptr<hfb::CpuWorker>`. The instruments must be among the session's (see [Instruments](intro.md#instruments)), and each worker needs a different name.

## Callbacks

A worker does its work in callbacks, which the application calls as things happen:

| Registration | Called when |
|---|---|
| `on_book(f)` | the book of a subscribed instrument changes |
| `on_report(f)` | a report about one of the worker's orders arrives |
| `on_timer(f)` | one of the worker's timers expires |
| `on_fpga(f)` | the strategy on the FPGA changes state (see [Running a Strategy](fpga-control.md)) |

Callbacks must be registered before the application starts. Each worker has its own thread, and its callbacks run there one at a time, never two at once. Two different workers, though, run in parallel, so data shared between them needs the usual protection.

Each callback receives a reference that is only valid while the callback runs. Copy whatever you want to keep.

If a callback throws an exception, the application treats it as a fault: it stops admitting orders, and `app.fault()` returns the exception's message. The SDK's examples rely on this to bail out when something they don't expect happens.

### What Gets Delivered First

A worker doesn't treat every event the same way:

- **Reports** are never dropped or merged, and they arrive in the order the exchange sent them. They also come first: when reports and other events are waiting at the same time, up to four reports are delivered before anything else gets a turn.
- **Strategy state changes** come next, then **timers**.
- **Books** are merged. If a book changes several times while the worker is busy, the callback only sees the latest state. `worker->metrics().coalesced` counts how often that happened.

## Books

A book arrives as an `hfb::BookView`:

```cpp
struct Level { int64_t bid, ask; uint64_t bid_quantity, ask_quantity; };
struct BookView {
    std::string symbol;
    uint64_t security_id, version, timestamp;   // timestamp: the exchange's
    CpuTime received_at;                         // host clock, on arrival
    bool valid;
    unsigned depth;                              // levels actually present
    std::array<Level, 4> levels;                 // levels[0] is the top
    ...
};
```

The book has up to four price levels per side. `valid` says whether it is in a usable state; check it before using anything else. `version` increases with every change.

```cpp
worker->on_book([&](const hfb::BookView &book) {
    if (!book.valid || !book.depth)
        return;
    const auto spread = book.levels[0].ask - book.levels[0].bid;
    ...
});
```

The latest book of any instrument can also be read at any time with `app.book()` (see [Market Information](intro.md#market-information)), which is what a timer callback usually does.

## Timers

Timers run on the host's clock:

```cpp
auto once  = worker->schedule_after(std::chrono::milliseconds(500));
auto every = worker->schedule_every(std::chrono::milliseconds(100));
worker->cancel_timer(once);
```

Both return an `hfb::TimerId`, and they can be scheduled before the application starts. When a timer expires, the worker's timer callback receives an `hfb::TimerEvent`, with the timer's `id`, the `deadline` it was due at and the time it was `delivered_at`. A periodic timer that falls behind isn't delivered several times in a row; `missed` says how many periods were skipped.

## Risk Limits

Every worker has its own limits, an `hfb::CpuRisk`. An order has to stay within both the worker's limits and the session's, so a worker's limits can only narrow the session's, never widen them:

```cpp
options.risk.max_quantity = 25;           // largest quantity in one order
options.risk.max_commands = 1000;         // order commands this worker may send
options.risk.min_price    = 1;            // range of allowed prices
options.risk.max_price    = 100000000;
options.risk.max_notional = 0;            // optional here; 0 means no limit
```

The four first ones are mandatory for a worker that trades. A worker whose limits are all zero can't send any order; it can only watch books.

These limits apply to the worker's own orders and also to the strategy when this worker runs it: the strategy's limits are those of the session and the worker together (see [Running a Strategy](fpga-control.md)).

## Sending Orders

A worker sends orders with three functions:

```cpp
hfb::OrderRequest request;
request.symbol   = "DOLV26";
request.side     = hfb::Side::Buy;
request.quantity = 1;
request.price    = price;                     // integer, in the book's scale
request.tif      = hfb::TimeInForce::Day;     // Day, IOC or FOK
auto sent = worker->send_order(request);
if (sent) {
    order_id = sent.order_id;                 // keep it
}

auto modified  = worker->modify_order(order_id, new_price, new_quantity);
auto cancelled = worker->cancel_order(order_id);
```

The time-in-force values mean the same as for the strategy (see [Time-in-Force](../fpga-strategies/sending-orders.md#time-in-force)). A MODIFY carries the new price and the new total quantity. The price must be a multiple of the instrument's tick.

Each call returns an `hfb::Submission`, which converts to `true` when the command was accepted into the outgoing queue. As with the strategy, that only means it is on its way; whether the exchange accepted it is only known from the reports that follow. Otherwise, `code` says why it wasn't:

| `code` | Meaning |
|---|---|
| `Queued` | accepted into the queue |
| `NotReady` | the session or the instrument's market data isn't ready yet, or the strategy on the FPGA is in control (see [Running a Strategy](fpga-control.md)) |
| `Invalid` | the instrument isn't one the worker subscribes to |
| `RiskRejected` | the order breaks a limit, isn't on a tick, or the instrument can't be traded |
| `Full` | the outgoing queue is full; try again later |
| `UnknownOrder` | no order of this worker has that ID |
| `Inflight` | the order still has a command waiting for its answer; wait for its report |
| `Closed` | the order has already finished |
| `Fault` | the application is in a faulted state |

## Reports

Every report about one of the worker's orders, whether the worker sent it or the strategy did, arrives as an `hfb::ExecutionReport`. Its most useful fields are:

| Field | Meaning |
|---|---|
| `order_id` | the order it is about, as returned by `send_order()`, or assigned by the host for the strategy's orders |
| `template_id` | the report's kind: 200 new-order acknowledgement, 201 modify acknowledgement, 202 cancel, 203 fill, 204 rejection, 206 business rejection |
| `rejected`, `reject_reason` | whether the command was rejected, and the exchange's reason |
| `terminal` | the order has finished: fully filled, or cancelled |
| `filled_quantity`, `fill_price` | for a fill, the quantity and price of this fill |
| `leaves` | for a fill, the quantity still open |
| `origin` | `hfb::Origin::Cpu` for the worker's own orders, `hfb::Origin::Fpga` for the strategy's |
| `symbol` | the instrument |

The application keeps track of every order and of the position in each instrument, adding up fills as they arrive, for the host's orders and the strategy's alike. If the exchange ever cancels a trade that already happened, the application faults, since its positions no longer match the exchange's.

## Metrics

`worker->metrics()` returns counters for the worker: how many books, reports and timers it delivered, how many books were merged, how many commands it sent, how many events are still waiting, and the longest delay between a book arriving and its callback running. Its `fault` field holds the worker's error, if any.
