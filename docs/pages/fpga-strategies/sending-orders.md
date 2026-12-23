# Sending Orders

A device strategy sends three kinds of order commands: NEW, MODIFY and CANCEL. Every command goes through the hardware risk guard before it can leave the FPGA, using the limits the host chose for the execution (see [FPGA Strategies > Introduction > Instruments](strategy.md#instruments)). Orders are always LIMIT orders, with one of three time-in-force values: DAY, IOC or FOK.

Sending never blocks. Each call makes one attempt and returns a status code right away; the exchange's answer arrives later as a REPORT event.

## Order Templates

Each instrument has one *order template*, a complete order record kept in hardware. Sending an order means changing some fields of the template and submitting the whole record. Fields that are not changed keep the value they had in the previous order, so most fields are written once and never touched again.

The record is an `hfb_order_t`:

```c
typedef struct {
    uint8_t  bypass,                    /* must be 0 */
             side,                      /* HFB_BID or HFB_ASK */
             type,                      /* HFB_LIMIT */
             tif,                       /* time-in-force: HFB_DAY, HFB_IOC or HFB_FOK */
             segment,                   /* market segment (filled by the SDK) */
             opcode,                    /* HFB_NEW, HFB_MODIFY or HFB_CANCEL */
             padding1, padding0;
    uint32_t session, account;          /* filled by the SDK */
    uint64_t timestamp,                 /* origin timestamp, see below */
             security_id,               /* filled by the SDK */
             client_id,                 /* client order ID (clOrdID) */
             quantity,
             price,
             stop_price;                /* must be 0 */
    uint8_t  sender_location[10],       /* filled by the SDK */
             entering_trader[5],
             identity_padding;
} hfb_order_t;
```

The fields a device strategy normally works with are `side`, `opcode`, `price`, `quantity`, `client_id` and `timestamp`. `type` and `tif` are tipically set once, when the template is created.

### Creating the Templates

A template is created with `hfb_order_init()`, which takes the instrument index (0 or 1, see [FPGA Strategies > Introduction > Instruments](strategy.md#instruments)) and an initial record:

```c
uint32_t hfb_order_init(uint32_t symbol, const hfb_order_t *initial);
```

The template is a copy of `initial`, except for the session, account, security ID, market segment and identity strings, which the SDK fills in from the host's Order Entry session and from the instrument's definition. `initial` only needs the order type and time-in-force. Set them explicitly, as the risk guard only accepts `HFB_LIMIT`, with `HFB_DAY`, `HFB_IOC` or `HFB_FOK`:

```c
int main(void)
{
    const hfb_order_t initial = { .type = HFB_LIMIT, .tif = HFB_DAY };
    if (hfb_order_init(0, &initial) != HFB_ACCEPTED)
        return HFB_BAD_RECORD;

    hfb_on_book(on_book);
    hfb_on_report(on_report);
    return hfb_run();
}
```

Call it once for each instrument the device strategy trades, in `main()`, before entering the event loop. It does not send anything. It returns `HFB_ACCEPTED` on success and `HFB_BAD_RECORD` if there is no instrument at that index. If it fails, there is no point in running the device strategy, as no order on that instrument will be sent.

### Time-in-Force

The time-in-force says how long an order may wait at the exchange:

- `HFB_DAY`: the order rests in the book until it fills, is cancelled, or the trading day ends;
- `HFB_IOC` (immediate or cancel): the order fills as much as it can right away, and whatever is left is cancelled;
- `HFB_FOK` (fill or kill): the order either fills completely right away, or not at all.

An IOC or FOK order that doesn't fill, or the part of an IOC order that doesn't, comes back as a cancel report, sometimes without an acknowledgement before it.

The value in the template applies to every order sent on that instrument. A device strategy that mixes them, for example resting DAY orders on one side and taking liquidity with IOC orders on the other, changes it with the `HFB_ORDER_TIF` mask described below.

## Sending an Order

Orders are sent with `hfb_order_send()`:

```c
uint32_t hfb_order_send(uint32_t symbol,             /* instrument index */
                        const hfb_order_t *update,   /* new field values */
                        uint32_t fields);            /* which ones to apply */
```

`fields` is a mask that selects which members of `update` are copied into the template. After applying them, the complete template is submitted as one order. Members that are not selected are never read, so `update` does not need to be zeroed; only the selected members need values.

| Mask | Template field |
|---|---|
| `HFB_ORDER_OPERATION` | `opcode` |
| `HFB_ORDER_SIDE` | `side` |
| `HFB_ORDER_PRICE` | `price` |
| `HFB_ORDER_QUANTITY` | `quantity` |
| `HFB_ORDER_CLIENT_ID` | `client_id` |
| `HFB_ORDER_TIMESTAMP` | `timestamp` |
| `HFB_ORDER_TYPE`, `HFB_ORDER_TIF` | `type`, `tif` |
| `HFB_ORDER_DYNAMIC` | all of `opcode`, `side`, `price`, `quantity`, `client_id`, `timestamp` |

There are also masks for the fields filled in by the SDK, which a device strategy has no reason to change.

The values are interpreted as follows:

- `side` is `HFB_BID` (0) to buy and `HFB_ASK` (1) to sell.
- `price` and `quantity` use the same integer scale as the book values, so a price read from a BOOK event can be used as is.
- `client_id` is the client order ID (`clOrdID`). A NEW order needs a fresh one, which you get by calling `hfb_next_client_id()`. The same ID comes back in the `client_id` field of the order's reports, so keep it.
- `timestamp` should be `hfb_order_timestamp(event)`, where `event` is the event that triggered the order. The host uses it to measure the latency between the market data and the order.

Client IDs are unique across executions: the upper 32 bits of every ID hold a number that identifies the execution, and the lower 32 bits count up from there. That leaves about four billion IDs per execution. The risk guard checks the upper bits too, so always take IDs from `hfb_next_client_id()` rather than making them up. When they run out, `hfb_next_client_id()` returns 0 instead of reusing one, and an order with a client ID of 0 is refused by the risk guard, so check for it:

```c
update.client_id = hfb_next_client_id();
if (!update.client_id)
    return;                 /* no IDs left in this execution */
```

For example, a NEW order shares nothing with the previous order except the fields the SDK fills in, so it sets all six of the fields above. `HFB_ORDER_DYNAMIC` selects exactly those six:

```c
hfb_order_t update;                       /* no need to clear it */
update.opcode    = HFB_NEW;
update.side      = HFB_BID;
update.price     = price;
update.quantity  = 1;
update.client_id = hfb_next_client_id();
update.timestamp = hfb_order_timestamp(event);

uint32_t result = hfb_order_send(0, &update, HFB_ORDER_DYNAMIC);
```

Write the mask as a constant expression, as above, whenever possible. `hfb_order_send()` is inlined, and with a constant mask the compiler only emits the work for the selected fields. A few common masks take an even shorter path through the hardware: `HFB_ORDER_PRICE` alone, `HFB_ORDER_OPERATION | HFB_ORDER_PRICE | HFB_ORDER_TIMESTAMP`, and `HFB_ORDER_PRICE | HFB_ORDER_CLIENT_ID | HFB_ORDER_TIMESTAMP`. The last one suits a device strategy that sends one kind of order over and over, with everything else set once in the template.

The return value says what happened to the attempt:

| Return value | Meaning |
|---|---|
| `HFB_ACCEPTED` (1) | the order passed the risk guard and entered the output queue |
| `HFB_FULL` (2) | the output queue is full |
| `HFB_DISABLED` (3) | order output is currently disabled |
| `HFB_BAD_RECORD` (4) | malformed call: invalid index or mask, null `update`, or no template for this instrument |
| `HFB_RISK_REJECTED` (5) | the risk guard refused the order |
| `HFB_BUSY` (6) | the order engine was still busy with a previous order |

`HFB_ACCEPTED` only means the order is on its way out of the FPGA, not that the exchange has it. Whether the exchange accepted, filled or rejected it is only known from the REPORT events that follow. Only accepted commands count against the execution's command budget, `hfb_config.max_orders`.

### Retrying

Nothing is retried automatically, and the selected fields stay in the template even when the attempt fails. To try the same order again, call `hfb_order_send()` with an empty mask:

```c
hfb_order_send(0, 0, 0);
```

This resubmits the template exactly as it is, with the same client ID and timestamp. Don't call it after `HFB_ACCEPTED`, as the order would be sent a second time.

Don't loop on `hfb_order_send()` inside a handler waiting for it to succeed. Either try again on a later event, or arm a timer ([FPGA Strategies > Events > Timer](events.md#timer)) and retry when it fires.

### Example

The example below sends one buy order at the best ask and allows no new order until the previous one has finished:

```c
static uint64_t pending_id;   /* 0 when no order is outstanding */

static void on_book(const hfb_event_t *event)
{
    hfb_top_book_t book;
    if (pending_id || !hfb_read_top_book(event, &book) || !should_buy(&book))
        return;

    hfb_order_t update;
    update.opcode    = HFB_NEW;
    update.side      = HFB_BID;
    update.price     = book.ask;
    update.quantity  = 1;
    update.client_id = hfb_next_client_id();
    update.timestamp = hfb_order_timestamp(event);

    if (hfb_order_send(0, &update, HFB_ORDER_DYNAMIC) == HFB_ACCEPTED)
        pending_id = update.client_id;
}

static void on_report(const hfb_event_t *event)
{
    hfb_report_t report;
    if (!hfb_read_report(event, &report))
        return;

    /* A rejected NEW may come back as NEW_REPORT with status '8'. */
    if (report.opcode == HFB_NEW_REPORT && report.status == '8')
        report.opcode = HFB_REJECT_REPORT;

    if (hfb_report_finishes(&report, pending_id))
        pending_id = 0;
}
```

Here `should_buy()` stands for the device strategy's own decision logic.

## Modifying and Cancelling Orders

MODIFY and CANCEL act on an order that is already resting at the exchange. Neither gets a new client ID; both are sent with the ID of the original NEW order, and their reports come back with that same ID.

A MODIFY carries the order's new price and new total quantity, not a difference from the old values. If the last order sent on this instrument was the one being modified, the template still holds its ID, side and quantity, and only the opcode, price and timestamp need to change:

```c
update.opcode    = HFB_MODIFY;
update.price     = new_price;
update.timestamp = hfb_order_timestamp(event);
hfb_order_send(0, &update,
               HFB_ORDER_OPERATION | HFB_ORDER_PRICE | HFB_ORDER_TIMESTAMP);
```

A CANCEL only needs the right ID and side. The risk guard does not apply the price, quantity or budget limits to cancels, so a device strategy can always pull its resting orders, and the price and quantity left in the template do not matter:

```c
update.opcode    = HFB_CANCEL;
update.timestamp = hfb_order_timestamp(event);
hfb_order_send(0, &update, HFB_ORDER_OPERATION | HFB_ORDER_TIMESTAMP);
```

Keep in mind that there is one template per instrument, not one per order. If the device strategy has more than one order open on the same instrument, the template holds whatever was sent last. Select `HFB_ORDER_CLIENT_ID`, `HFB_ORDER_SIDE` and `HFB_ORDER_QUANTITY` too, or simply use `HFB_ORDER_DYNAMIC`, so the command goes to the intended order.

An order is only modified or cancelled once its REPORT says so. Until then, the device strategy should treat the order as still live at its old price.
