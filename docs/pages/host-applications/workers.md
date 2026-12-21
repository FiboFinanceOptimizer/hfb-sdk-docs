# Workers

A *worker* manages the thread in which a host application's logic runs. A worker follows the books of the instruments it subscribes to, receives the reports for its own orders, keeps its own timers, can send orders of its own, and decides how and when to run a device strategy on the FPGA. A host application has at least one worker.

This page goes into detail on the third step of the skeleton shown in [Host Applications > Introduction > The Shape of a Host Application](intro.md#the-shape-of-a-host-application), encompassing the steps between creating the worker and calling `start()`.

Workers are created with the `create_cpu_worker()` method, which receives an instance of `hfb::CpuWorkerOptions` as an argument and returns a `std::shared_ptr<hfb::CpuWorker>`. An example is shown below:

```cpp
hfb::CpuWorkerOptions options;
options.name        = "pair";                      // unique within the application
options.instruments = {"DOLV26", "WDOV26"};        // books it follows
options.risk        = {25, 1000, 1, 100000000};    // see Risk Limits below
auto worker = app.create_cpu_worker(options);
```

The instruments listed within a worker's options must be among the instruments specified when setting up the host application session's (see [Host Applications > Host Application Setup > Instruments](setup.md#instruments)), and each worker needs a different name.

## Callbacks

A worker does its work in callbacks, which the host application calls as things happen:

| Registration | Called when |
|---|---|
| `on_book(f)` | the book of a subscribed instrument changes |
| `on_report(f)` | a report about one of the worker's orders arrives |
| `on_timer(f)` | one of the worker's timers expires |
| `on_fpga(f)` | the device strategy changes state (see [Host Applications > Running a Device Strategy](fpga-control.md)) |

Put together, creating a worker and giving it its callbacks looks roughly like this:

```cpp
hfb::Application app;
app.configure(config);                        // the session, see Setup

auto worker = app.create_cpu_worker(options); // as above

worker->on_book([&](const hfb::BookView &book) {
    // an instrument's book changed: decide whether to trade
});
worker->on_report([&](const hfb::ExecutionReport &report) {
    // one of the worker's orders was accepted, filled, cancelled or rejected
});
worker->on_timer([&](const hfb::TimerEvent &timer) {
    // a timer expired: periodic checks, timeouts
});
worker->on_fpga([&](const hfb::FpgaStatus &status) {
    // the FPGA strategy changed state
});

app.start(runtime);                           // callbacks start being called from here on
```

A worker doesn't need all four; it only registers the ones it uses.

Callbacks must be registered before the host application starts. Each worker has its own thread, and its callbacks run on this thread sequentially, not concurrently. Two different workers, though, run in parallel, so data shared between them needs the usual protection.

Each callback receives a reference that is only valid while the callback runs. Copy whatever you want to keep. If a callback throws an exception, the host application treats it as a fault; in such cases, the host application stops admitting orders, and `app.fault()` returns the exception's message.

Different event types have different delivery priorities, similar to how events are delivered to device strategies. Report events have highest priority; they arrive in the order the exchange sent them. Device strategy state changes come next, then timers. Book events are merged, i.e. if a book changes several times while the worker is busy, the callback only sees the latest state; `worker->metrics().coalesced` counts how often that happened.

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

The latest book of any instrument can also be read at any time with `app.book()` (see [Host Applications > Host Application Setup > Market Information](setup.md#market-information)).

In the context of a whole host application, following a book looks roughly like this:

```cpp
hfb::Application app;
app.configure(config);

options.instruments = {"DOLV26", "WDOV26"};   // the books this worker follows
auto worker = app.create_cpu_worker(options);

worker->on_book([&](const hfb::BookView &book) {
    if (!book.valid || !book.depth)
        return;
    if (book.symbol == "DOLV26") {
        // react to DOLV26
    } else {
        // react to WDOV26
    }
});

app.start(runtime);

// later, from any thread:
hfb::BookView latest;
if (app.book("WDOV26", latest) && latest.valid) {
    // use the latest WDOV26 book
}
```

## Timers

Timers run on the host's clock:

```cpp
auto once  = worker->schedule_after(std::chrono::milliseconds(500));
auto every = worker->schedule_every(std::chrono::milliseconds(100));
worker->cancel_timer(once);
```

Both return an `hfb::TimerId`, and they can be scheduled before the host application starts. When a timer expires, the worker's timer callback receives an `hfb::TimerEvent`, with the timer's `id`, the `deadline` it was due at and the time it was `delivered_at`. A periodic timer that falls behind isn't delivered several times in a row; `missed` says how many periods were skipped.

Since all of a worker's timers share the same callback, the callback tells them apart by their `id`:

```cpp
auto worker = app.create_cpu_worker(options);

hfb::TimerId heartbeat, timeout;

worker->on_timer([&](const hfb::TimerEvent &timer) {
    if (timer.id == heartbeat) {
        // every 100 ms: check the books, the open orders...
    } else if (timer.id == timeout) {
        // 500 ms went by without an answer: give up on something
    }
});

worker->on_book([&](const hfb::BookView &book) {
    // ...send an order, then give it 500 ms to be answered:
    timeout = worker->schedule_after(std::chrono::milliseconds(500));
});

heartbeat = worker->schedule_every(std::chrono::milliseconds(100));  // before start()

app.start(runtime);
```

## Risk Limits

Every worker has its own limits defined by an instance of `hfb::CpuRisk`. An order has to stay within both the worker's limits and the session's. The limits are part of the worker's options, so they are set before the worker is created, and can't be changed afterwards:

```cpp
hfb::Application app;
app.configure(config);                     // config.risk: the session's limits

hfb::CpuWorkerOptions trader;
trader.name = "trader";
trader.instruments = {"WDOV26"};
trader.risk.max_quantity = 5;              // narrower than the session's
trader.risk.max_commands = 100;
trader.risk.min_price    = 1;
trader.risk.max_price    = 61680000;
auto trading = app.create_cpu_worker(trader);

hfb::CpuWorkerOptions watcher;
watcher.name = "watcher";
watcher.instruments = {"DOLV26"};         // risk left all zero: watches only
auto watching = app.create_cpu_worker(watcher);
```

The four first risk parameters (max_quantity, max_commands, min_price, and max_price) are mandatory for a worker that performs trades. A worker whose limits are all zero can't send any orders; it can only watch books.

## Sending Orders

A worker sends orders with three functions: `send_order()`, `modify_order()`, and `cancel_order()`.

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

The time-in-force values mean the same as for the device strategy (see [FPGA Strategies > Sending Orders > Time-in-Force](../fpga-strategies/sending-orders.md#time-in-force)). A MODIFY carries the new price and the new total quantity. The price must be a multiple of the instrument's tick.

Each call returns an `hfb::Submission`, which converts to `true` when the command was accepted into the outgoing queue. As with the device strategy, that only means it is on its way; whether the exchange accepted it is only known from the reports that follow. Otherwise, the returned `code` value says why it wasn't accepted:

| `code` | Meaning |
|---|---|
| `Queued` | accepted into the queue |
| `NotReady` | the session or the instrument's market data isn't ready yet, or the device strategy is in control (see [Host Applications > Running a Device Strategy](fpga-control.md)) |
| `Invalid` | the instrument isn't one the worker subscribes to |
| `RiskRejected` | the order breaks a limit, isn't on a tick, or the instrument can't be traded |
| `Full` | the outgoing queue is full; try again later |
| `UnknownOrder` | no order of this worker has that ID |
| `Inflight` | the order still has a command waiting for its answer; wait for its report |
| `Closed` | the order has already finished |
| `Fault` | the host application is in a faulted state |

Orders are sent from within the worker's callbacks, once the host application has started. An example of a worker that keeps one order resting at the top of the book is shown below:

```cpp
auto worker = app.create_cpu_worker(options);

hfb::OrderId order_id = 0;                    // 0: no order open

worker->on_book([&](const hfb::BookView &book) {
    if (!book.valid || !book.depth)
        return;
    const auto bid = book.levels[0].bid;

    if (!order_id) {
        hfb::OrderRequest request;
        ...                                   // symbol, side, quantity, tif
        request.price = bid;
        auto sent = worker->send_order(request);
        if (sent)
            order_id = sent.order_id;
        // otherwise sent.code says why; try again on the next book
    } else if (bid != current_price) {
        worker->modify_order(order_id, bid, quantity);   // Inflight: try later
    }
});

worker->on_report([&](const hfb::ExecutionReport &report) {
    if (report.order_id == order_id && (report.terminal || report.rejected))
        order_id = 0;                         // finished: a new one can be sent
});

app.start(runtime);
```

## Reports

Every report about one of a worker's orders, whether the worker itself sent it or the device strategy did, arrives as an `hfb::ExecutionReport`. Its most useful fields are:

| Field | Meaning |
|---|---|
| `order_id` | the order it is about, as returned by `send_order()`, or assigned by the host for the device strategy's orders |
| `template_id` | the report's kind: 200 new-order acknowledgement, 201 modify acknowledgement, 202 cancel, 203 fill, 204 rejection, 206 business rejection |
| `rejected`, `reject_reason` | whether the command was rejected, and the exchange's reason |
| `terminal` | the order has finished: fully filled, or cancelled |
| `filled_quantity`, `fill_price` | for a fill, the quantity and price of this fill |
| `leaves` | for a fill, the quantity still open |
| `origin` | `hfb::Origin::Cpu` for the worker's own orders, `hfb::Origin::Fpga` for the device strategy's |
| `symbol` | the instrument |

Behind the scenes, the host library keeps its own record of every order, both the workers' and the device strategy's, and of the position in each instrument, adding up fills as they arrive. A fill reported twice is only counted once. The host application uses this record for its own checks:

- it matches each report to its order and hands it to the worker that owns the order;
- it refuses to modify or cancel an order that doesn't exist (`UnknownOrder`), that already has a command waiting for an answer (`Inflight`) or that has already finished (`Closed`);
- it only lets a device strategy be started on the FPGA when no order is open and every position is zero (see [Host Applications > Running a Device Strategy > Requests](fpga-control.md#requests));
- if the exchange ever cancels a trade that already happened, it faults, since its positions no longer match the exchange's.

Most of this record, though, can't be read by the program. There is no way to ask the host application which of a worker's orders are open, at what price, or how much of them is left. The positions are the only part that can be read, through a function presented in [Host Applications > Running a Device Strategy > States](fpga-control.md#states), and they cover the whole session: every worker and the device strategy together, not a single worker.

So a worker that needs to know about its own orders, which is nearly every worker that trades, has to keep track of them itself, from the IDs `send_order()` returns and from the reports that follow.

A report callback usually keeps the worker's own view of its orders up to date:

```cpp
auto worker = app.create_cpu_worker(options);

worker->on_report([&](const hfb::ExecutionReport &report) {
    if (report.origin == hfb::Origin::Fpga) {
        // an order of the strategy on the FPGA
        return;
    }
    if (report.rejected) {
        // report.reject_reason says why
    } else if (report.template_id == 203) {
        // a fill: report.filled_quantity at report.fill_price, report.leaves still open
    }
    if (report.terminal) {
        // the order is finished: forget it
    }
});

app.start(runtime);
```

## Metrics

`worker->metrics()` returns counters for the worker, e.g. how many books, reports and timers it delivered, how many books were merged, how many commands it sent, how many events are still waiting, and the longest delay between a book arriving and its callback running. Its `fault` field holds the worker's last captured error, if any.

The metrics can be read from any thread, for example from the main thread while it waits for the host application to stop:

```cpp
auto worker = app.create_cpu_worker(options);
...
app.start(runtime);

while (!stopping && app.fault().empty()) {
    std::this_thread::sleep_for(std::chrono::seconds(1));
    const auto m = worker->metrics();
    std::cout << m.books << " books (" << m.coalesced << " merged), "
              << m.reports << " reports, " << m.commands << " commands\n";
}
app.stop();
```
