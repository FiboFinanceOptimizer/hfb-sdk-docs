# Running a Strategy

The strategy is loaded onto the FPGA when the application starts, but it doesn't run until a worker asks for it. Running it takes three steps, all asynchronous:

1. **Configure**: the worker says which instruments the strategy will work with, and with which parameters. The application prepares everything the strategy needs.
2. **Start**: once the preparation is done, the worker starts the strategy, and `main()` begins.
3. **Pause**: the strategy stops, either because `main()` returned or because the worker paused it, and the host takes control back.

Each pass through these steps is one *execution*. Only one worker can run the strategy at a time, and it's always the worker that configured it.

## Choosing What the Strategy Trades

The configuration for one execution is an `hfb::FpgaConfiguration`:

```cpp
hfb::FpgaConfiguration execution;
execution.instruments = {{"DOLV26", hfb::FpgaBook | hfb::FpgaTrade},   // instrument 0
                         {"WDOV26", hfb::FpgaTrade}};                  // instrument 1
execution.command_budget = 500;
auto request = worker->fpga_configure(execution);
```

### Instruments

`instruments` has one or two entries. Their order is what gives them their numbers in the strategy: the first is instrument 0, the second instrument 1 (see [Instruments](../fpga-strategies/strategy.md#instruments)). Each entry has a symbol and what the strategy may do with it:

- `hfb::FpgaBook`: the strategy follows the instrument's book;
- `hfb::FpgaTrade`: the strategy may trade it;
- both, combined with `|`.

The first entry must have `hfb::FpgaBook`. Every symbol must be one the worker subscribes to and one of the session's instruments; to have `hfb::FpgaTrade`, it must also be tradable in the session. And an instrument with `hfb::FpgaBook` must have its incremental feed arriving on `fpga:0`, since that's the only way the card can keep its book (see [Market Data](application.md#market-data)).

Nothing checks that these choices match what the strategy expects. If the strategy is written for a book on instrument 0 and a trade-only instrument 1, the host has to configure it that way. That's why strategies should check their instruments at startup.

### Command Budget

`command_budget` is how many order commands the strategy may send. It is taken out of the session's `max_commands` the first time a strategy is configured, and stays set aside for the strategy for the rest of the session. Every later execution in the session must ask for the same budget, and the budget isn't refilled when a new execution starts. The host's own orders can only use what is left of the session's limit.

The budget must be positive and no larger than the worker's `max_commands`. The strategy sees it as `hfb_config.max_orders`.

### Risk Limits

The strategy doesn't get limits of its own. Its quantity and price limits are those of the session and of the worker that runs it, together: the smallest maximum quantity and price, the largest minimum price. The strategy sees them in `hfb_config` (see [Instruments](../fpga-strategies/strategy.md#instruments)), and the hardware enforces them on every order.

### Other Settings

| Field | Default | Meaning |
|---|---|---|
| `parameters` | none | values sent to the strategy; see [Execution Parameters](../host-and-fpga/execution-parameters.md) |
| `timeout_ms` | 30000 | the longest any step of preparing or pausing may take |
| `snapshot_source` | `Nic` | where the card's books start from, see below |

Before the strategy runs, the card's book for each of its instruments has to be brought up to date. With `hfb::FpgaSnapshotSource::Nic`, the card waits for the next round of the snapshot feed. With `hfb::FpgaSnapshotSource::Cpu`, the host copies the book it already has into the card, which is usually quicker. The `Cpu` option isn't always possible, and when it isn't, the configuration is rejected with a reason saying so; use `Nic` then.

## States

The worker follows the strategy through its `on_fpga()` callback, which receives an `hfb::FpgaStatus` every time the state changes. Its `state` is one of:

| State | Meaning |
|---|---|
| `Idle` | no execution has been configured yet |
| `Preparing` | the host is setting the strategy up |
| `WaitingSnapshot` | the card's books are being brought up to date |
| `Prepared` | everything is ready; waiting for `fpga_start()` |
| `Running` | the strategy is running |
| `Draining` | the strategy has stopped, and the host is waiting for its last orders to go out |
| `Paused` | the execution is over, and the host is in control |
| `Rejected` | a request was refused; `reason` says why |
| `Fault` | something went wrong that the application can't recover from |

`hfb::fpga_state_name()` turns a state into a printable name, and `reason` holds a description of what happened. The same status, with the latest values, can be read at any time with `worker->fpga_status()`.

A normal execution goes through these states in order:

```text
fpga_configure() → Preparing → WaitingSnapshot → Prepared
fpga_start()     → Running
main() returns, or fpga_pause() → Draining → Paused
```

A worker that changes its mind after `Prepared` can call `fpga_pause()` instead of `fpga_start()`. Once `Paused`, the strategy can be configured again for a new execution, maybe with other instruments or parameters. It can't be resumed: `fpga_start()` only works on a freshly prepared execution.

`Rejected` doesn't change anything; the strategy stays as it was, and the worker can try again. `Fault` is different. It happens when a step takes longer than `timeout_ms`, among other things. From then on the application admits no more orders, and the card has to be reset and the orders and positions checked against the exchange's before trading again.

## Requests

`fpga_configure()`, `fpga_start()` and `fpga_pause()` return an `hfb::FpgaRequest`, which converts to `true` when the request was queued. Like an order, being queued is only the beginning; the outcome arrives later through `on_fpga()`. When it isn't queued, `code` says why:

- `NotReady` means the session isn't ready yet: usually the Order Entry session is still connecting. A book being valid doesn't mean the Order Entry session is up, so a worker should simply try again a little later, from a timer.
- `Invalid` means the configuration itself is wrong: no instruments or more than two, a first instrument without a book, a symbol the worker doesn't subscribe to, a zero budget or timeout, or parameters that are too large.
- `Full` means too many requests are already waiting.

Even a queued configuration can still be rejected later. Before preparing anything, the application checks a few more things, and answers with `Rejected` if any fails:

- the strategy must be idle or paused;
- the Order Entry session must be established, and the market data ready;
- the host must have **no position and no open order** in any instrument.

That last condition is checked again when the strategy starts. The strategy always starts flat: whatever the previous execution left behind, the host has to close before the next one can begin.

## Who Is in Control

The host and the strategy never trade at the same time. From the moment a configuration is accepted until the strategy is `Paused`, the strategy owns all trading: every order a worker tries to send, including cancels, is answered with `NotReady`.

While the strategy runs, the application still sees everything it does. Each order the strategy sends is recorded, and its reports reach the worker that ran the strategy, with `origin` set to `hfb::Origin::Fpga`. That is how the host knows, once it's back in control, which orders the strategy left open and what position it built.

Once the state is `Paused`, those orders are the host's responsibility. It can leave them, cancel them, or hedge the position; the SDK doesn't choose. All of the SDK's examples follow the same pattern: they keep the set of orders the strategy has open, from the reports, and cancel what's left once the strategy is paused:

```cpp
std::set<hfb::OrderId> open, cancelling;
bool host_control = false;

auto clean_up = [&] {
    if (!host_control)
        return;                                  // the strategy still owns the orders
    for (auto id : open)
        if (!cancelling.count(id) && worker->cancel_order(id))
            cancelling.insert(id);
};

worker->on_report([&](const hfb::ExecutionReport &report) {
    if (report.origin == hfb::Origin::Fpga && !report.terminal &&
        (report.template_id == 200 || report.template_id == 203))
        open.insert(report.order_id);            // acknowledged or partly filled
    if (report.terminal || report.template_id == 202)
        open.erase(report.order_id);             // finished
    if (report.rejected)
        cancelling.erase(report.order_id);       // the cancel failed; try again
    clean_up();
});

worker->on_fpga([&](const hfb::FpgaStatus &status) {
    if (status.state == hfb::FpgaState::Paused) {
        host_control = true;
        clean_up();
    }
});
```

`fpga_status()` also tells when the clean-up is complete: its `open_orders` and `pending_commands` count the execution's orders that are still open or still waiting for an answer, and `positions` holds the position in each instrument.

Every status and every report from the strategy's orders carries a `generation`, the number that identifies the execution, which is also the upper half of the strategy's client IDs. If a fill for an order of an earlier execution arrives while a new one is running, the application faults, since the new execution was started on the assumption that it was flat.
