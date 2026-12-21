# FPGA Control - Running Device Strategies

A device strategy is loaded onto the FPGA when the host application starts, but it doesn't run until a worker asks for it. Running it takes three steps, all asynchronous:

1. **Configure**: the worker says which instruments the device strategy will work with, and with which parameters. The host application prepares everything the device strategy needs.
2. **Start**: once the preparation is done, the worker starts the device strategy, and the device strategy's `main()` begins executing on the embedded softcore RVI32 CPU.
3. **Pause**: the device strategy stops, either because the device strategy's `main()` returned or because the worker paused it, and the host takes control back.

Each pass through these steps is one *execution*. Only one worker can run the device strategy at a time, and it's always the worker that configured it.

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

`instruments` has one or two entries. Their indices in this initialization is what determines their IDs in the device strategy: the first is instrument 0, the second instrument 1 (see [FPGA Strategies > Introduction > Instruments](../fpga-strategies/strategy.md#instruments)). Each entry has a symbol and a bitmask representing what the device strategy may do with each instrument:

- `hfb::FpgaBook`: the device strategy follows the instrument's book;
- `hfb::FpgaTrade`: the device strategy may trade it;
- both, combined with `|`.

The first entry must have `hfb::FpgaBook`. Every symbol must be one of the worker subscribes to and one of the session's instruments; to have `hfb::FpgaTrade`, it must also be tradable in the session. And an instrument with `hfb::FpgaBook` must have its incremental feed arriving on `fpga:0`, since that's the only way the card can keep its book (see [Host Applications > Host Application Setup > Market Data](setup.md#market-data)).

Nothing checks that these choices match what the device strategy expects. If the device strategy is written for a book on instrument 0 and a trade-only instrument 1, the host has to configure it that way. That's why device strategies should check their instruments at startup.

### Command Budget

`command_budget` is how many order commands the device strategy may send. It is taken out of the session's `max_commands` the first time a device strategy is configured, and stays set aside for the device strategy for the rest of the session. Every later execution in the session must ask for the same budget, and the budget isn't refilled when a new execution starts. The host's own orders can only use what is left of the session's limit.

The budget must be positive and no larger than the worker's `max_commands`. The device strategy sees it as `hfb_config.max_orders`.

### Risk Limits

The device strategy doesn't get limits of its own. Its quantity and price limits are those of the session and of the worker that runs it, together: the smallest maximum quantity and price, the largest minimum price. The device strategy sees them in `hfb_config` (see [FPGA Strategies > Introduction > Instruments](../fpga-strategies/strategy.md#instruments)), and the hardware enforces them on every order.

### Other Settings

| Field | Default | Meaning |
|---|---|---|
| `parameters` | none | values sent to the device strategy; see [Host and FPGA Together > Execution Parameters](../host-and-fpga/execution-parameters.md) |
| `timeout_ms` | 30000 | the longest any step of preparing or pausing may take |
| `snapshot_source` | `Nic` | where the card's books start from, see below |

Before the device strategy runs, the card's book for each of its instruments has to be brought up to date. With `hfb::FpgaSnapshotSource::Nic`, the card waits for the next round of the snapshot feed. With `hfb::FpgaSnapshotSource::Cpu`, the host copies the book it already has into the card, which is usually quicker. The `Cpu` option isn't always possible, and when it isn't, the configuration is rejected with a reason saying so; use `Nic` then.

## States

The worker follows the device strategy through its `on_fpga()` callback, which receives an `hfb::FpgaStatus` every time the state changes. Its `state` is one of:

| State | Meaning |
|---|---|
| `Idle` | no execution has been configured yet |
| `Preparing` | the host is setting the device strategy up |
| `WaitingSnapshot` | the card's books are being brought up to date |
| `Prepared` | everything is ready; waiting for `fpga_start()` |
| `Running` | the device strategy is running |
| `Draining` | the device strategy has stopped, and the host is waiting for its last orders to go out |
| `Paused` | the execution is over, and the host is in control |
| `Rejected` | a request was refused; `reason` says why |
| `Fault` | something went wrong that the host application can't recover from |

`hfb::fpga_state_name()` turns a state into a printable name, and `reason` holds a description of what happened. The same status, with the latest values, can be read at any time from the host application with `worker->fpga_status()`.

A normal execution goes through these states in order:

```text
fpga_configure()                         → Preparing → WaitingSnapshot → Prepared
fpga_start()                             → Running
device's main() returns, or fpga_pause() → Draining → Paused
```

A worker that changes its mind after `Prepared` can call `fpga_pause()` instead of `fpga_start()`. Once `Paused`, the device strategy can be configured again for a new execution, maybe with other instruments or parameters. It can't be resumed: `fpga_start()` only works on a freshly prepared execution.

`Rejected` doesn't change anything; the device strategy stays as it was, and the worker can try again. `Fault` is different. It happens when a step takes longer than `timeout_ms`, among other things. From then on the host application admits no more orders, and the card has to be reset and the orders and positions checked against the exchange's before trading again.

## Requests

`fpga_configure()`, `fpga_start()` and `fpga_pause()` return an `hfb::FpgaRequest`, which converts to `true` when the request was queued. Like an order, being queued is only the beginning; the outcome arrives later through `on_fpga()`. When it isn't queued, `code` says why:

- `NotReady` means the session isn't ready yet: usually the Order Entry session is still connecting. A book being valid doesn't mean the Order Entry session is up, so a worker should simply try again a little later, from a timer.
- `Invalid` means the configuration itself is wrong: no instruments or more than two, a first instrument without a book, a symbol the worker doesn't subscribe to, a zero budget or timeout, or parameters that are too large.
- `Full` means too many requests are already waiting.

Even a queued configuration can still be rejected later. Before preparing anything, the host application checks a few more things, and answers with `Rejected` if any fails:

- the device strategy must be idle or paused;
- the Order Entry session must be established, and the market data ready;
- the host must have **no position and no open order** in any instrument.

That last condition is checked again when the device strategy starts. The device strategy always starts flat: whatever the previous execution left behind, the host has to close before the next one can begin.

## Further Notes on Device vs. Host Control

The host and the device strategy never trade at the same time. From the moment a configuration is accepted until the device strategy is `Paused`, the device strategy owns all trading; every order a worker tries to send, including cancels, is answered with `NotReady`.

While the device strategy runs, the host application still sees everything it does. Each order the device strategy sends is recorded, and its reports reach the worker that ran the device strategy, with `origin` set to `hfb::Origin::Fpga`. That is how the host knows, once it's back in control, which orders the device strategy left open and what position it built.

Once the state is `Paused`, those orders and that position are the host's responsibility. What it does with them is up to the host application, with one condition: a device strategy can only be configured and started again when the host has **no open order and no position** in any instrument (see [Host Applications > Running a Device Strategy > Requests](#requests)). So if the device strategy is going to run again, the host has to cancel every order it left open and close the position it built, instrument by instrument.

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

Every status and every report from the device strategy's orders carries a `generation`, the number that identifies the execution, which is also the upper half of the device strategy's client IDs. If a fill for an order of an earlier execution arrives while a new one is running, the host application faults, since the new execution was started on the assumption that it was flat.

## Putting It Together

Here is the skeleton from [Host Applications > Introduction > The Shape of a Host Application](intro.md#the-shape-of-a-host-application), extended with everything on this page. It waits for a valid book, runs the device strategy on that one instrument, and pauses it after a minute or when Ctrl+C is pressed, unless the device strategy returns from `main()` first. Either way, it then cancels whatever the device strategy left open and exits. The parts that didn't change, the session and the helper functions, are left out.

```cpp
#include <hfb.h>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <thread>

// stopping, request_stop(), env() and make_session(): as in the skeleton.

int main(int argc, char **argv)
{
    if (argc != 3) {
        std::cerr << "usage: application <device-index> <strategy.cfg>\n";
        return 2;
    }
    try {
        hfb::Application app;
        app.configure(make_session());

        hfb::CpuWorkerOptions options;
        options.name        = "main";
        options.instruments = {"WDOV26"};
        options.risk        = {5, 100, 1, 61680000};
        auto worker = app.create_cpu_worker(options);

        // State shared by the callbacks. They all run on the worker's thread,
        // one at a time; main() only reads `finished`, hence the atomic.
        bool requested = false, pause_requested = false, host_control = false;
        hfb::CpuTime running_since = 0;
        std::set<hfb::OrderId> open, cancelling;
        std::atomic<bool> finished{false};

        // Once the strategy is paused, cancel what it left open; finish when
        // nothing is open or waiting for an answer any more.
        auto clean_up = [&] {
            if (!host_control)
                return;
            for (auto id : open)
                if (!cancelling.count(id) && worker->cancel_order(id))
                    cancelling.insert(id);
            const auto status = worker->fpga_status();
            if (!status.open_orders && !status.pending_commands)
                finished = true;
        };

        // Decide when to run the strategy, and when to stop it.
        worker->on_timer([&](const hfb::TimerEvent &) {
            if (!requested && !stopping) {
                hfb::BookView book;
                if (!app.book("WDOV26", book) || !book.valid)
                    return;                              // not ready yet
                hfb::FpgaConfiguration execution;
                execution.instruments    = {{"WDOV26", hfb::FpgaBook | hfb::FpgaTrade}};
                execution.command_budget = 100;
                const auto request = worker->fpga_configure(execution);
                if (request)
                    requested = true;
                else if (request.code != hfb::SubmitCode::NotReady &&
                         request.code != hfb::SubmitCode::Full)
                    throw std::runtime_error("configuration refused");
            }
            const bool too_long = running_since &&
                hfb::Application::cpu_now() - running_since > 60000000000ULL;  // 60 s
            if ((stopping || too_long) && running_since && !pause_requested)
                pause_requested = bool(worker->fpga_pause());
            if (stopping && !requested)
                finished = true;                         // never ran; nothing to clean up
            clean_up();
        });

        // Follow the strategy through its states.
        worker->on_fpga([&](const hfb::FpgaStatus &status) {
            std::cout << "strategy " << hfb::fpga_state_name(status.state)
                      << ' ' << status.reason << '\n';
            switch (status.state) {
            case hfb::FpgaState::Prepared:
                if (stopping)
                    pause_requested = bool(worker->fpga_pause());
                else if (!worker->fpga_start())
                    throw std::runtime_error("start refused");
                break;
            case hfb::FpgaState::Running:
                running_since = hfb::Application::cpu_now();
                break;
            case hfb::FpgaState::Paused:                   // main() returned, or we paused it
                host_control = pause_requested = true;
                clean_up();
                break;
            case hfb::FpgaState::Rejected:
            case hfb::FpgaState::Fault:
                throw std::runtime_error(status.reason);  // faults the application
            default:
                break;
            }
        });

        // Keep track of the strategy's open orders.
        worker->on_report([&](const hfb::ExecutionReport &report) {
            if (report.origin == hfb::Origin::Fpga && !report.terminal &&
                (report.template_id == 200 || report.template_id == 203))
                open.insert(report.order_id);
            if (report.terminal || report.template_id == 202)
                open.erase(report.order_id);
            if (report.rejected)
                cancelling.erase(report.order_id);
            clean_up();
        });

        worker->schedule_every(std::chrono::milliseconds(100));

        hfb::RuntimeOptions runtime;
        runtime.device_index = std::stoul(argv[1]);
        runtime.xclbin       = env("HFB_SDK_ROOT") + "/fpga/hardware/hfb.xclbin";
        runtime.strategy     = argv[2];
        app.start(runtime);
        std::signal(SIGINT, request_stop);
        std::signal(SIGTERM, request_stop);

        // Wait until the strategy has run and the host has cleaned up after it.
        while (!finished && app.fault().empty())
            std::this_thread::sleep_for(std::chrono::milliseconds(100));

        const auto fault = app.fault();
        const bool clean = app.stop();
        if (!fault.empty())
            std::cerr << fault << '\n';
        return clean && fault.empty() ? 0 : 1;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
```

Compared with the skeleton:

- the worker no longer prints books; its timer now decides when to configure the device strategy, and when to pause it;
- a new **`on_fpga()`** callback starts the device strategy once it's `Prepared`, notes when it's `Running`, and takes control once it's `Paused`; a rejection or a fault throws, which faults the whole host application;
- the reports callback keeps the set of the device strategy's open orders, for the clean-up;
- **`main()`** no longer waits for Ctrl+C itself, but for `finished`, which the callbacks set once the device strategy has run and nothing it left behind is still open. Ctrl+C only asks the device strategy to pause.

The position the device strategy built is left as it is. Before the device strategy could run again, the host application would have to close it (see [Host Applications > Running a Device Strategy > Requests](#requests)).
