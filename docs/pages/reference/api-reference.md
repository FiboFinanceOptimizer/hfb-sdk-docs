# API Reference

This page lists everything in the two APIs, with a pointer to where each item is explained. The headers themselves, `fpga/include/hfb.h` and `cpu/include/hfb.h`, have the exact signatures.

## Strategy API (`fpga/include/hfb.h`, `hfb_host.h`)

### Declarations

| Name | Purpose | See |
|---|---|---|
| `HFB_HOST_CONFIGURED()` | the session is configured by the host; required once | [Writing a Strategy](../fpga-strategies/strategy.md#host-configuration) |
| `HFB_EXECUTION_PARAMETERS(schema, type)` | declares the parameters the strategy expects | [Execution Parameters](../host-and-fpga/execution-parameters.md#in-the-strategy) |
| `HFB_STRATEGY_CONFIG({...})` | legacy compiled configuration | [Legacy](configuration.md) |

### Events

| Name | Purpose | See |
|---|---|---|
| `hfb_on_book()`, `hfb_on_report()`, `hfb_on_timer()` | register callbacks | [Callbacks](../fpga-strategies/events.md#callbacks) |
| `hfb_run()` | run the callbacks until asked to exit | [Callbacks](../fpga-strategies/events.md#callbacks) |
| `hfb_request_exit(code)` | make `hfb_run()` return `code` after the current callback | [Callbacks](../fpga-strategies/events.md#callbacks) |
| `hfb_poll_event()`, `hfb_event_done()` | acquire and release events | [Polling](../fpga-strategies/events.md#polling) |
| `hfb_read_top_book()` | read a BOOK event's top of book | [Book](../fpga-strategies/events.md#book) |
| `hfb_book_depth_read()`, `hfb_book_level_read()` | read four levels, or one, of a book | [Market Depth](../fpga-strategies/events.md#market-depth) |
| `hfb_read_report()` | decode a REPORT event | [Report](../fpga-strategies/events.md#report) |
| `hfb_report_finishes()` | does this report finish a given order? | [Report](../fpga-strategies/events.md#report) |

### Orders

| Name | Purpose | See |
|---|---|---|
| `hfb_order_init()` | create an instrument's order template | [Creating the Templates](../fpga-strategies/sending-orders.md#creating-the-templates) |
| `hfb_order_send()` | change template fields and send the order | [Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order) |
| `hfb_next_client_id()` | a fresh client ID; 0 when exhausted | [Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order) |
| `hfb_order_timestamp()` | the timestamp to put in an order | [Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order) |

### Time

| Name | Purpose | See |
|---|---|---|
| `hfb_cycles()` | the CPU's cycle counter | [Timer](../fpga-strategies/events.md#timer) |
| `hfb_last_book_cycles()` | when the last book update arrived | [Timer](../fpga-strategies/events.md#timer) |
| `hfb_timer_arm()`, `hfb_timer_arm_us()`, `hfb_timer_cancel()` | the one-shot timer | [Timer](../fpga-strategies/events.md#timer) |
| `hfb_us_to_cycles()`, `hfb_elapsed_us()` | convert between microseconds and cycles | [Microseconds and Cycles](../fpga-strategies/events.md#microseconds-and-cycles) |

### Execution and Configuration

| Name | Purpose | See |
|---|---|---|
| `hfb_execution_read()` | copy the execution's parameters | [Execution Parameters](../host-and-fpga/execution-parameters.md#in-the-strategy) |
| `hfb_execution_generation()` | the execution's number | [Execution Parameters](../host-and-fpga/execution-parameters.md#in-the-strategy) |
| `hfb_config` | the execution's limits and identity | [Instruments](../fpga-strategies/strategy.md#instruments) |
| `hfb_symbol_map[]`, `hfb_instrument_permissions[]`, `hfb_instrument_segments[]`, `hfb_instrument_tick()` | what the host found out about each instrument | [Instruments](../fpga-strategies/strategy.md#instruments) |

### Telemetry

| Name | Purpose | See |
|---|---|---|
| `hfb_stats` | counters read live by the host | [Counters](../fpga-strategies/telemetry.md#counters) |
| `hfb_printf()`, `hfb_printf_failures` | debug messages to `strategy.log` | [Debug Messages](../fpga-strategies/telemetry.md#debug-messages) |

## Host Application API (`cpu/include/hfb.h`)

### Functions

| Name | Purpose | See |
|---|---|---|
| `hfb::load_network_config(path)` | read the network settings from a file | [Network](../host-applications/application.md#network) |
| `hfb::load_config(path)` | read a whole session from a file | [Configuration Files](../building-and-running/configuration-files.md#reading-a-session-from-a-file) |
| `hfb::fpga_state_name(state)` | a printable name for a strategy state | [States](../host-applications/fpga-control.md#states) |

### `hfb::Application`

| Member | Purpose | See |
|---|---|---|
| `configure(config)` | set the session | [The Session](../host-applications/application.md#the-session) |
| `create_cpu_worker(options)` | create a worker | [Workers](../host-applications/workers.md) |
| `add_market_channel(id, channel)` | add a market data channel before starting | [Market Data](../host-applications/application.md#market-data) |
| `start(options)`, `stop()`, `fault()` | run the application | [Starting](../host-applications/application.md#starting), [Waiting and Stopping](../host-applications/application.md#waiting-and-stopping) |
| `instrument()`, `book()`, `market_ready()` | ask about an instrument | [Market Information](../host-applications/application.md#market-information) |
| `cpu_now()` | the host's clock, in nanoseconds | [Market Information](../host-applications/application.md#market-information) |

### `hfb::CpuWorker`

| Member | Purpose | See |
|---|---|---|
| `on_book()`, `on_report()`, `on_timer()`, `on_fpga()` | register callbacks | [Callbacks](../host-applications/workers.md#callbacks) |
| `schedule_after()`, `schedule_every()`, `cancel_timer()` | timers | [Timers](../host-applications/workers.md#timers) |
| `send_order()`, `modify_order()`, `cancel_order()` | the host's own orders | [Sending Orders](../host-applications/workers.md#sending-orders) |
| `fpga_configure()`, `fpga_start()`, `fpga_pause()`, `fpga_status()` | run the strategy | [Running a Strategy](../host-applications/fpga-control.md) |
| `metrics()` | the worker's counters | [Metrics](../host-applications/workers.md#metrics) |

### Types

| Type | Purpose | See |
|---|---|---|
| `ApplicationConfig`, `NetworkConfig`, `MarketChannel`, `FeedEndpoint`, `OrderEntryConfig`, `SessionInstrument`, `CpuRisk`, `RuntimeConfig` | the session | [The Session](../host-applications/application.md#the-session) |
| `RuntimeOptions` | what to load onto the card | [Starting](../host-applications/application.md#starting) |
| `CpuWorkerOptions` | a worker's instruments and limits | [Workers](../host-applications/workers.md) |
| `BookView`, `Level` | a book | [Books](../host-applications/workers.md#books) |
| `TimerEvent` | an expired timer | [Timers](../host-applications/workers.md#timers) |
| `OrderRequest`, `Submission`, `SubmitCode`, `Side`, `TimeInForce` | the host's orders | [Sending Orders](../host-applications/workers.md#sending-orders) |
| `ExecutionReport`, `Origin` | reports | [Reports](../host-applications/workers.md#reports) |
| `FpgaConfiguration`, `FpgaInstrument`, `ExecutionParameters`, `FpgaSnapshotSource` | an execution | [Running a Strategy](../host-applications/fpga-control.md) |
| `FpgaRequest`, `FpgaStatus`, `FpgaState` | following an execution | [States](../host-applications/fpga-control.md#states) |
| `Instrument` | what the definition feed said about an instrument | [Market Information](../host-applications/application.md#market-information) |
