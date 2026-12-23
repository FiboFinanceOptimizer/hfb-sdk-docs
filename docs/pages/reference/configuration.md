# Legacy: Compiled Configuration

Before version 0.0.15, a device strategy carried its whole session configuration in its own source, with the `HFB_STRATEGY_CONFIG` macro: its instruments, its market data channels, how to reach the Order Entry server, and its risk limits. Device strategies written that way still build, but they belong to an older way of running device strategies:

- the host application API refuses them; `start()` throws, asking for the device strategy to be rebuilt with `HFB_HOST_CONFIGURED()`;
- they can only be run with the SDK's shell, `bin/aat_shell_exe`, described below;
- the shell, in turn, can't run device strategies that use `HFB_HOST_CONFIGURED()`, which includes all of the SDK's examples.

New device strategies should use `HFB_HOST_CONFIGURED()` and a host application. This page is a reference for maintaining existing ones, and for moving them over.

## Moving a Strategy to `HFB_HOST_CONFIGURED()`

1. Replace the whole `HFB_STRATEGY_CONFIG({...})` block with `HFB_HOST_CONFIGURED();`.
2. Move its values into the host application's `ApplicationConfig`, following the table below.
3. Decide in the host application which instrument is the device strategy's 0 and which its 1, as `.instruments` used to (see [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md)).
4. Make sure the device strategy's code doesn't assume anything the host no longer guarantees, such as its position at startup, and that it checks its instruments (see [FPGA Strategies > Introduction](../fpga-strategies/strategy.md)).

| `HFB_STRATEGY_CONFIG` | Host application |
|---|---|
| `.instruments[i].symbol`, `.role` | `ApplicationConfig::instruments` for the session, and `FpgaConfiguration::instruments[i]` for the execution, with `hfb::FpgaBook` and `hfb::FpgaTrade` for the roles |
| `.channels[].id`, `.definition`, `.snapshot`, `.incremental` | `ApplicationConfig::marketdata[id]`; `HFB_HOST_NIC("lo")` becomes the interface `"lo"`, `HFB_FPGA_PORT(0)` becomes `"fpga:0"` |
| `.orderentry.*` | `ApplicationConfig::orderentry`, with the same field names |
| `.risk.max_order_quantity`, `.min_price`, `.max_price` | `ApplicationConfig::risk` and the worker's `CpuRisk` |
| `.risk.max_orders` | `FpgaConfiguration::command_budget`, out of the session's `risk.max_commands` |

## The Descriptor

For reference, a complete descriptor looked like this. The values describe one specific environment.

```c
HFB_STRATEGY_CONFIG({
    .instruments = {
      {
        .symbol  = "WDOV26",
        .role    = HFB_ROLE_BOOK | HFB_ROLE_TRADE,
        .channel = HFB_CHANNEL_AUTO
      },
    },
    .channels = {
      {
         .id=78,
         .definition  = {.group="233.252.8.21", .port=10078, .intf=HFB_HOST_NIC("lo")},
         .snapshot    = {.group="233.252.8.19", .port=30078, .intf=HFB_HOST_NIC("lo")},
         .incremental = {.group="233.252.8.20", .port=20078, .intf=HFB_FPGA_PORT(0)}
      },
    },
    .orderentry = {
      .address="10.245.68.66",      .port=8090,
      .account=999,                 .session_id=1,
      .session_version=1,           .password="12345",
      .sender_location="DMAHFBIC",  .entering_trader="FIBO",
      .keepalive_ms=60000,          .entering_firm=1,
      .client_app_name="HFB100-OE", .client_app_version="v1.0",
      .cancel_on_disconnect_type=3, .cod_timeout_window_ms=10000,
    },
    .risk = {
        .max_order_quantity=5, .min_price=1,
        .max_price=61680000,   .max_orders=100,
    },
});
```

`strategy-build` decodes it into `strategy.cfg`, which then holds the session's settings, password included, next to the files of the built device strategy.

- **Instruments**: at most two. The first must have `HFB_ROLE_BOOK`; the second may have any role. Symbols must be unique, and are looked up in the definition feeds when the device strategy is prepared. `.channel` is normally `HFB_CHANNEL_AUTO`, letting the host find the channel.
- **Channels**: up to four, with IDs from 0 to 255. Every channel needs a definition feed; snapshot and incremental feeds go together, and at least one channel needs all three. Definition and snapshot feeds arrive on a host interface, `HFB_HOST_NIC(...)`; the incremental feed arrives on the card, `HFB_FPGA_PORT(0)`, or on a host interface. Groups must be IPv4 multicast addresses, and a channel's definition and snapshot endpoints must differ.
- **Order Entry**: the same fields as in [Host Applications > Host Application Setup > Order Entry](../host-applications/setup.md#order-entry), except `client_app_name` and `client_app_version`, which are limited to 30 characters here.
- **Risk**: `max_order_quantity`, `min_price` and `max_price` limit every order; `max_orders` is the number of order commands accepted until the next reset.

## The Shell

`bin/aat_shell_exe` is a command shell for the card, which runs from the same working directory as host applications (see [Getting Started > Installation > Working Directory](../getting-started/installation.md#working-directory)). `-d` selects the card. Anything after the options is a command, run as soon as the shell starts; with `-i`, the shell then stays open for more commands. Typically, that first command applies a session file that loads the bitstream and sets up the network, such as `config/session.example.cfg`, whose `[hw]` and `[startup]` sections do both:

```bash
aat_shell_exe -d 0 -i config apply config/session.example.cfg
```

At the prompt, `strategy run` then loads a built device strategy, prepares the market data, connects to the exchange and starts the device strategy once everything is ready:

```text
strategy run my_strategy/build/strategy.cfg
```

The same steps can also be done one by one, with `strategy load`, `marketdata prepare`, `strategy prepare flat-confirmed`, `strategy connect` and `strategy start`.

| Command | Meaning |
|---|---|
| `strategy status` | the state of the session, the instruments, the orders, the position, and the risk guard: its limits, how much of the budget is used, and why it refused the last order it refused |
| `strategy stop` | pauses the device strategy, keeping the market data and the Order Entry session up. Open orders are not cancelled |
| `strategy start` | resumes a paused device strategy where it stopped, without resetting its state |
| `network status`, `marketdata status` | the state of the network and of the market data |

Unlike an execution started by a host application, a device strategy paused with `strategy stop` resumes exactly where it was. Once its `main()` has returned, though, it can't be started again without loading everything anew.
