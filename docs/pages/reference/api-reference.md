# API Reference

This page lists everything in the two APIs, with a pointer to where each item is explained. The headers themselves, `fpga/include/hfb.h` and `cpu/include/hfb.h`, have the exact signatures.

## Strategy API (`fpga/include/hfb.h`, `hfb_host.h`)

### Declarations

| Name | Purpose | See |
|---|---|---|
| `HFB_HOST_CONFIGURED()` | the session is configured by the host; required once | [FPGA Strategies > Introduction > Host Configuration](../fpga-strategies/strategy.md#host-configuration) |
| `HFB_EXECUTION_PARAMETERS(schema, type)` | declares the parameters the device strategy expects | [Host and FPGA Together > Execution Parameters > Device Strategy Side](../host-and-fpga/execution-parameters.md#device-strategy-side) |
| `HFB_STRATEGY_CONFIG({...})` | legacy compiled configuration | [Reference > Legacy: Compiled Configuration](configuration.md) |

### Events

| Name | Purpose | See |
|---|---|---|
| `hfb_on_book()`, `hfb_on_report()`, `hfb_on_timer()` | register callbacks | [FPGA Strategies > Events > Callbacks](../fpga-strategies/events.md#callbacks) |
| `hfb_run()` | run the callbacks until asked to exit | [FPGA Strategies > Events > Callbacks](../fpga-strategies/events.md#callbacks) |
| `hfb_request_exit(code)` | make `hfb_run()` return `code` after the current callback | [FPGA Strategies > Events > Callbacks](../fpga-strategies/events.md#callbacks) |
| `hfb_poll_event()`, `hfb_event_done()` | acquire and release events | [FPGA Strategies > Events > Polling](../fpga-strategies/events.md#polling) |
| `hfb_read_top_book()` | read a BOOK event's top of book | [FPGA Strategies > Events > Book](../fpga-strategies/events.md#book) |
| `hfb_book_depth_read()`, `hfb_book_level_read()` | read four levels, or one, of a book | [FPGA Strategies > Events > Market Depth](../fpga-strategies/events.md#market-depth) |
| `hfb_read_report()` | decode a REPORT event | [FPGA Strategies > Events > Report](../fpga-strategies/events.md#report) |
| `hfb_report_finishes()` | does this report finish a given order? | [FPGA Strategies > Events > Report](../fpga-strategies/events.md#report) |

### Orders

| Name | Purpose | See |
|---|---|---|
| `hfb_order_init()` | create an instrument's order template | [FPGA Strategies > Sending Orders > Creating the Templates](../fpga-strategies/sending-orders.md#creating-the-templates) |
| `hfb_order_send()` | change template fields and send the order | [FPGA Strategies > Sending Orders > Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order) |
| `hfb_next_client_id()` | a fresh client ID; 0 when exhausted | [FPGA Strategies > Sending Orders > Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order) |
| `hfb_order_timestamp()` | the timestamp to put in an order | [FPGA Strategies > Sending Orders > Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order) |

### Time

| Name | Purpose | See |
|---|---|---|
| `hfb_cycles()` | the CPU's cycle counter | [FPGA Strategies > Events > Timer](../fpga-strategies/events.md#timer) |
| `hfb_last_book_cycles()` | when the last book update arrived | [FPGA Strategies > Events > Timer](../fpga-strategies/events.md#timer) |
| `hfb_timer_arm()`, `hfb_timer_arm_us()`, `hfb_timer_cancel()` | the one-shot timer | [FPGA Strategies > Events > Timer](../fpga-strategies/events.md#timer) |
| `hfb_us_to_cycles()`, `hfb_elapsed_us()` | convert between microseconds and cycles | [FPGA Strategies > Events > Microseconds and Cycles](../fpga-strategies/events.md#microseconds-and-cycles) |

### Execution and Configuration

| Name | Purpose | See |
|---|---|---|
| `hfb_execution_read()` | copy the execution's parameters | [Host and FPGA Together > Execution Parameters > Device Strategy Side](../host-and-fpga/execution-parameters.md#device-strategy-side) |
| `hfb_execution_generation()` | the execution's number | [Host and FPGA Together > Execution Parameters > Device Strategy Side](../host-and-fpga/execution-parameters.md#device-strategy-side) |
| `hfb_config` | the execution's limits and identity | [FPGA Strategies > Introduction > Instruments](../fpga-strategies/strategy.md#instruments) |
| `hfb_symbol_map[]`, `hfb_instrument_permissions[]`, `hfb_instrument_segments[]`, `hfb_instrument_tick()` | what the host found out about each instrument | [FPGA Strategies > Introduction > Instruments](../fpga-strategies/strategy.md#instruments) |

### Telemetry

| Name | Purpose | See |
|---|---|---|
| `hfb_stats` | counters read live by the host | [FPGA Strategies > Telemetry > Counters](../fpga-strategies/telemetry.md#counters) |
| `hfb_printf()`, `hfb_printf_failures` | debug messages to `strategy.log` | [FPGA Strategies > Telemetry > Debug Messages](../fpga-strategies/telemetry.md#debug-messages) |

## Host Application API (`cpu/include/hfb.h`)

### Functions

| Name | Purpose | See |
|---|---|---|
| `hfb::load_network_config(path)` | read the network settings from a file | [Host Applications > Host Application Setup > Network](../host-applications/setup.md#network) |
| `hfb::load_config(path)` | read a whole session from a file | [Building and Running > Configuration Files > Reading a Session from a File](../building-and-running/configuration-files.md#reading-a-session-from-a-file) |
| `hfb::fpga_state_name(state)` | a printable name for a device strategy state | [Host Applications > Running a Device Strategy > States](../host-applications/fpga-control.md#states) |

### `hfb::Application`

| Member | Purpose | See |
|---|---|---|
| `configure(config)` | set the session | [Host Applications > Host Application Setup > Application Session](../host-applications/setup.md#application-session) |
| `create_cpu_worker(options)` | create a worker | [Host Applications > Workers](../host-applications/workers.md) |
| `add_market_channel(id, channel)` | add a market data channel before starting | [Host Applications > Host Application Setup > Market Data](../host-applications/setup.md#market-data) |
| `start(options)`, `stop()`, `fault()` | run the host application | [Host Applications > Host Application Setup > Starting](../host-applications/setup.md#starting), [Host Applications > Host Application Setup > Waiting and Stopping](../host-applications/setup.md#waiting-and-stopping) |
| `instrument()`, `book()`, `market_ready()` | ask about an instrument | [Host Applications > Host Application Setup > Market Information](../host-applications/setup.md#market-information) |
| `cpu_now()` | the host's clock, in nanoseconds | [Host Applications > Host Application Setup > Market Information](../host-applications/setup.md#market-information) |

### `hfb::CpuWorker`

| Member | Purpose | See |
|---|---|---|
| `on_book()`, `on_report()`, `on_timer()`, `on_fpga()` | register callbacks | [Host Applications > Workers > Callbacks](../host-applications/workers.md#callbacks) |
| `schedule_after()`, `schedule_every()`, `cancel_timer()` | timers | [Host Applications > Workers > Timers](../host-applications/workers.md#timers) |
| `send_order()`, `modify_order()`, `cancel_order()` | the host's own orders | [Host Applications > Workers > Sending Orders](../host-applications/workers.md#sending-orders) |
| `fpga_configure()`, `fpga_start()`, `fpga_pause()`, `fpga_status()` | run the device strategy | [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md) |
| `metrics()` | the worker's counters | [Host Applications > Workers > Metrics](../host-applications/workers.md#metrics) |

### Types

| Type | Purpose | See |
|---|---|---|
| `ApplicationConfig`, `NetworkConfig`, `MarketChannel`, `FeedEndpoint`, `OrderEntryConfig`, `SessionInstrument`, `CpuRisk`, `RuntimeConfig` | the session | [Host Applications > Host Application Setup > Application Session](../host-applications/setup.md#application-session) |
| `RuntimeOptions` | what to load onto the card | [Host Applications > Host Application Setup > Starting](../host-applications/setup.md#starting) |
| `CpuWorkerOptions` | a worker's instruments and limits | [Host Applications > Workers](../host-applications/workers.md) |
| `BookView`, `Level` | a book | [Host Applications > Workers > Books](../host-applications/workers.md#books) |
| `TimerEvent` | an expired timer | [Host Applications > Workers > Timers](../host-applications/workers.md#timers) |
| `OrderRequest`, `Submission`, `SubmitCode`, `Side`, `TimeInForce` | the host's orders | [Host Applications > Workers > Sending Orders](../host-applications/workers.md#sending-orders) |
| `ExecutionReport`, `Origin` | reports | [Host Applications > Workers > Reports](../host-applications/workers.md#reports) |
| `FpgaConfiguration`, `FpgaInstrument`, `ExecutionParameters`, `FpgaSnapshotSource` | an execution | [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md) |
| `FpgaRequest`, `FpgaStatus`, `FpgaState` | following an execution | [Host Applications > Running a Device Strategy > States](../host-applications/fpga-control.md#states) |
| `Instrument` | what the definition feed said about an instrument | [Host Applications > Host Application Setup > Market Information](../host-applications/setup.md#market-information) |
