# Configuration Metadata

The configuration metadata is the part of the source that tells the SDK tooling and the host process how to set the strategy up before any of its code runs. In the current SDK it is written with the `HFB_STRATEGY_CONFIG` macro from `hfb_host.h`. The macro emits a fixed-width descriptor that `strategy-build` decodes into `strategy.cfg`, and into the `hfb_config` block in data memory, which the strategy can read.

The macro is written like a struct initialization. A typical usage example is shown below. (Note: the values listed are not universal settings; they describe one specific environment, so they should be reviewed before reusing them in another setup).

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

## Instruments Field

The `.instruments` array declares which symbols the strategy may observe or trade. The SDK supports at most two instrument entries. The first one, at index 0, must be a book instrument; the second one, if present, is at index 1 and may have any role. Symbols must be unique. Each entry has the form:

```c
{
  .symbol  = "WDOV26",
  .role    = HFB_ROLE_BOOK | HFB_ROLE_TRADE,
  .channel = HFB_CHANNEL_AUTO
}
```

`.role` is a bitmask:

- `HFB_ROLE_BOOK`: the instrument can be observed as a book.
- `HFB_ROLE_TRADE`: the instrument can be traded.
- `HFB_ROLE_BOOK | HFB_ROLE_TRADE`: the instrument can be both observed and traded.

A book-only instrument cannot submit orders. A trade-only instrument can submit orders but does not create a book. With both instruments declared as books, the strategy follows two books, each with four price levels per side (see [Market Depth](events.md#market-depth)).

The roles are the place where trading permissions are declared. The host turns them into the `hfb_instrument_permissions` table, and the risk guard refuses orders on an instrument without `HFB_ROLE_TRADE`.

`.symbol` is the instrument's identifier and is used as a lookup key so the host knows which instrument to bind. The host scans the configured feed channels for `InstrumentDefinition` messages and matches the `symbol` field in those messages against the symbol declared here. Once a definition matches, the host fills in the instrument's runtime metadata, such as its security ID, tick, market segment, and financial information. The strategy can then read those values through `hfb_symbol_map`, `hfb_instrument_tick()`, and related tables. If the declared symbol is absent from the Definition stream, preparation fails. If the same symbol appears in more than one feed channel, the host rejects it as ambiguous.

`.channel` is a legacy hint and is normally left as `HFB_CHANNEL_AUTO`. When it is automatic, the host scans the configured channels and records which channel actually carries each symbol.

## Channels Field

The `.channels` array declares the feed channels the strategy may use. The SDK supports up to four channels. Each channel is identified by a numeric ID and can contain up to three feeds:

- `.definition`: instrument definition feed;
- `.snapshot`: snapshot feed;
- `.incremental`: incremental feed.

Each feed has a multicast `.group`, a `.port`, and an interface. A complete channel declaration, with its numeric `.id`, looks like this:

```c
{
 .id=78,
 .definition  = {.group="233.252.8.21", .port=10078, .intf=HFB_HOST_NIC("lo")},
 .snapshot    = {.group="233.252.8.19", .port=30078, .intf=HFB_HOST_NIC("lo")},
 .incremental = {.group="233.252.8.20", .port=20078, .intf=HFB_FPGA_PORT(0)}
}
```

The build validates the channel declarations against the following rules:

- every declared channel must have a `.definition` feed;
- snapshot and incremental feeds must be declared together;
- at least one channel must have all three feeds; a channel that only serves a trade-only instrument may declare only Definition;
- the incremental feed must use `HFB_FPGA_PORT(0)` (it is the only feed the FPGA receives directly); definition and snapshot feeds must use `HFB_HOST_NIC(...)`;
- each `.group` must be an IPv4 multicast address, and each `.port` must be in 1–65535;
- the definition and snapshot endpoints of a channel must differ;
- channel IDs must be unique and in the range 0–255.

## Order Entry Field

The `.orderentry` block describes how the strategy's orders leave the FPGA and reach the exchange simulator or OE server. It includes both connection settings and identity fields.

Main connection fields:

| Field | Meaning |
|---|---|
| `.address` | OE server IPv4 address |
| `.port` | OE server TCP port |
| `.account` | trading account |
| `.session_id` | OE session identifier |
| `.session_version` | OE session version |

Identity fields:

| Field | Meaning |
|---|---|
| `.password` | OE authentication password |
| `.sender_location` | sender location string |
| `.entering_trader` | entering trader string |
| `.entering_firm` | entering firm identifier |

Application and keepalive fields:

| Field | Meaning |
|---|---|
| `.keepalive_ms` | keepalive interval, in milliseconds |
| `.client_app_name` | client application name |
| `.client_app_version` | client application version |
| `.cancel_on_disconnect_type` | cancel-on-disconnect behaviour |
| `.cod_timeout_window_ms` | cancel-on-disconnect timeout window, in milliseconds |

These fields are used to establish the OE session and to set up the identity that orders will carry. Most of them are host-only and never reach the FPGA's memories.

String fields have fixed maximum lengths (`.sender_location` 10 characters, `.entering_trader` 5, `.client_app_name` and `.client_app_version` 30) and must be printable ASCII without spaces or quote/`#` characters. The build also checks numeric ranges, e.g. `.keepalive_ms` in 1–3600000 and `.cancel_on_disconnect_type` in 0–3.

## Risk Field

The `.risk` block declares the limits enforced by the hardware risk guard before any order can leave the FPGA.

- `.max_order_quantity`: maximum quantity per order;
- `.min_price`: minimum allowed order price;
- `.max_price`: maximum allowed order price;
- `.max_orders`: order budget, i.e. the maximum number of accepted order commands until the next reset.

Prices are integer mantissas in the price scale used by the instrument. The build validates that `min_price` is positive and that `min_price` is not greater than `max_price`. The generated package also checks that the product of `max_order_quantity` and `max_price` stays within a bounded notional limit.

Accepted order commands consume the `max_orders` budget. Only a reset restarts that budget. The hardware guard checks the complete effective order record before submission; the strategy cannot bypass it.

This block does not declare a position limit. Position limits are the responsibility of the strategy's own logic.

## Strategy Parameters

The configuration only describes infrastructure: feeds, the Order Entry session and risk limits. Parameters of the strategy itself, such as order sizes, spread thresholds or position limits, are not part of it; define them as constants in the strategy's own code.

The limits in `.risk` are upper bounds enforced by the hardware, independent of what the strategy intends to do. The loaded values can be read at run time through `hfb_config` (`max_quantity`, `min_price`, `max_price` and `max_orders`).
