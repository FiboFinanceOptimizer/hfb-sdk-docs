# Commented Example

## A Bid-Joining Quoter

To tie the previous sections together, this page walks through a small but complete strategy. It trades one instrument and never has more than one order at the exchange. While it has no position, it keeps a buy order resting at the best bid, moving it whenever the bid moves. When that order fills, it switches sides and rests a sell order for the whole position at the best ask, following the ask the same way. If the book stops being usable (the market isn't open, the spread is too wide, or no updates have arrived for a while), it pulls its order, and if something happens that it doesn't expect, it stops trading altogether.

Along the way it uses most of what the earlier sections covered: BOOK and REPORT handlers, a periodic timer, NEW, MODIFY and CANCEL orders sent through a template, and both kinds of telemetry, `hfb_stats` and `hfb_printf()`. The one thing it leaves out is market depth, since it only ever looks at the top of the book. The whole thing fits in a single `strategy.c`, which is reproduced in full at the [end of the page](#full-source).

We'll go through the code in the order that makes it easiest to follow, which isn't the order it has in the file. C needs each function to appear before it's used, so in the actual source the configuration and state come first, followed by `halt()`, `send()`, `decide()`, the three handlers, and finally `main()`.

### Configuration and State

The configuration is the one from [Configuration Metadata](configuration.md), trimmed down to a single instrument that is both a book and tradable:

```c
HFB_STRATEGY_CONFIG({
    .instruments = {
        {
            .symbol="WDOV26",
            .role=HFB_ROLE_BOOK | HFB_ROLE_TRADE,   // observe and trade
            .channel=HFB_CHANNEL_AUTO               // host finds the channel
        },
    },
    .channels   = { /* channel 78, as in Configuration Metadata */ },
    .orderentry = { /* as in Configuration Metadata */ },
    .risk = {
        .max_order_quantity=5, .min_price=1,
        .max_price=61680000,   .max_orders=100,
    },
});
```

Everything specific to the strategy itself is a plain `#define`. The timing values are written in microseconds, which are easier to think about, and converted to clock cycles once at startup with `hfb_us_to_cycles()` (see [Microseconds and Cycles](events.md#microseconds-and-cycles)):

```c
#define ORDER_QTY         1u   // size of each entry order
#define SPREAD_TICKS      2u   // only quote when the spread is <= 2 ticks
#define POLL_US       10000u   // timer period
#define ACK_US      2000000u   // longest wait for an OE response
#define STALE_US    1000000u   // oldest book we still trust
#define MAX_REJECTS       3u   // stop after this many rejections
```

The strategy state lives in a single static struct:

```c
// What the one outstanding request is, if any.
enum { IDLE, NEW_SENT, MODIFY_SENT, CANCEL_SENT };

static struct {
    // cached at startup
    uint32_t tick, poll_cycles;         // price tick; timer period in cycles
    uint64_t ack_cycles, stale_cycles;  // ACK_US and STALE_US in cycles
    // market
    uint32_t bid, ask;                  // last best bid and ask
    uint32_t book_ok;                   // 1 if the book is fit to quote on
    uint32_t timer_started;             // the timer is armed once, on the first book
    // our single order
    uint64_t id;                        // its client ID (clOrdID)
    uint32_t live;                      // 1 while it rests at the exchange
    uint32_t side, price, quantity;     // as last confirmed
    // the one request waiting for its report
    uint32_t pending;                   // IDLE, NEW_SENT, MODIFY_SENT or CANCEL_SENT
    uint32_t requested_price;           // price asked for by that request
    uint64_t pending_since;             // cycle at which it was sent
    // position and safety
    int32_t position;                   // net quantity bought in this session
    uint32_t rejections;                // rejections so far
    uint32_t halted;                    // 1 once the strategy has stopped trading
} s;
```

Most of the design hinges on `pending`. The strategy never sends a request while the previous one is still waiting for its report. That makes it a little slower to react, but in exchange every report lines up with exactly one request, and these few fields are all the bookkeeping it needs.

When something goes wrong, the strategy calls `halt()`, which stops trading and writes the reason to `strategy.log`. Checking `s.halted` first keeps the message from being printed more than once:

```c
// Stop trading for good, logging why (only the first reason is logged).
static void halt(const char *reason)
{
    if (!s.halted)
        hfb_printf("halted: %s (position %d)", reason, (int)s.position);
    s.halted = 1;
}
```

### Startup

`main()` takes care of everything that only has to happen once. It reads the instrument's tick, filled in by the host, converts the timing parameters to cycles, and creates the order template. If any of that fails, there's no point trading with bad values, so it returns straight away:

```c
int main(void)
{
    /* Session, account, security ID, segment and identity are filled in by
     * the SDK; we only choose the order type and time-in-force. */
    const hfb_order_t initial = { .type = HFB_LIMIT, .tif = HFB_DAY };

    // Convert the timing parameters from microseconds to cycles, once.
    s.poll_cycles  = (uint32_t)hfb_us_to_cycles(POLL_US);
    s.ack_cycles   = hfb_us_to_cycles(ACK_US);
    s.stale_cycles = hfb_us_to_cycles(STALE_US);

    s.tick = hfb_instrument_tick(0);
    if (!s.tick || !s.poll_cycles || !s.ack_cycles || !s.stale_cycles ||
        hfb_order_init(0, &initial) != HFB_ACCEPTED)
        return HFB_BAD_RECORD;     // don't trade with bad values

    hfb_on_book(on_book);
    hfb_on_report(on_report);
    hfb_on_timer(on_timer);
    return hfb_run();              // returns only if the strategy exits
}
```

### Reading the Book

The BOOK handler doesn't make any decisions itself. It records the best bid and ask and works out whether the book is fit to quote on. The spread limit is measured in ticks rather than in price units, so the same code works for any instrument:

```c
static void on_book(const hfb_event_t *event)
{
    hfb_top_book_t book;
    if (!hfb_read_top_book(event, &book) || book.symbol != 0)
        return; // not a book for our instrument

    s.bid = book.bid;
    s.ask = book.ask;
    s.book_ok = book.status == HFB_OPEN &&                    // market open
                book.bid_qty > 0 && book.ask_qty > 0 &&       // both sides present
                book.ask > book.bid &&                        // not crossed
                book.ask - book.bid <= s.tick * SPREAD_TICKS; // spread narrow enough

    // Start the timer on the first book only; from then on it re-arms itself.
    if (!s.timer_started) {
        hfb_timer_arm(s.poll_cycles);
        s.timer_started = 1;
    }
    decide(event);
}
```

The handler also starts the timer, but only on the first book. After that, the timer re-arms itself from its own handler, so it ticks at a steady rate however busy the market is. If we armed it here on every book, each new book would push the deadline back, and in an active market the timer would never fire.

### Deciding and Sending

Every handler updates the state and then calls `decide()`, which is the only place where trading decisions are made. The side to quote depends on the position: with no position we buy at the bid, and once we're long we sell at the ask:

```c
// Look at the current state and send at most one command.
static void decide(const hfb_event_t *event)
{
    if (s.halted || s.pending)
        return; // one request in flight at a time

    // Flat: buy at the bid. Long: sell at the ask.
    uint32_t side   = s.position > 0 ? HFB_ASK : HFB_BID;
    uint32_t target = side == HFB_BID ? s.bid : s.ask;

    if (s.live) {
        if (!s.book_ok || s.side != side)
            // bad book, or a buy left over after a partial fill
            send(event, HFB_CANCEL, s.side, 0, 0);
        else if (target != s.price)
            // the best price moved: follow it
            send(event, HFB_MODIFY, side, target, s.quantity);
    } else if (s.book_ok) {
        // No order: enter with ORDER_QTY, or exit the whole position.
        uint32_t quantity = side == HFB_ASK ? (uint32_t)s.position : ORDER_QTY;
        send(event, HFB_NEW, side, target, quantity);
    }
}
```

If there's no live order, a NEW goes out as soon as the book is usable. If there is one, the order is cancelled when the book has become unusable or when the order is on the wrong side, and a new one goes out once the cancel is confirmed. Being on the wrong side happens after a partial fill: the strategy is now long, but its order is still a buy. Otherwise, if the best price has moved away from the order, the order is modified to follow it, and if it hasn't, there's nothing to do.

`send()` is a thin wrapper around `hfb_order_send()` that also records what was sent:

```c
// Send one command for our order and record it as the pending request.
static void send(const hfb_event_t *event, uint32_t opcode, uint32_t side,
                 uint32_t price, uint32_t quantity)
{
    /* No need to zero the struct: only the fields selected by the mask
     * below are read. */
    hfb_order_t order;
    order.opcode    = opcode;
    order.side      = side;
    order.price     = price;
    order.quantity  = quantity;
    // A NEW gets a fresh ID; MODIFY and CANCEL refer to the existing order.
    order.client_id = opcode == HFB_NEW ? hfb_next_client_id() : s.id;
    order.timestamp = hfb_order_timestamp(event);   // for latency measurement

    uint32_t result = hfb_order_send(0, &order, HFB_ORDER_DYNAMIC);
    if (result == HFB_RISK_REJECTED || result == HFB_BAD_RECORD) {
        ++hfb_stats.rejected;
        halt("order refused locally");   // our own logic is wrong
        return;
    }
    if (result != HFB_ACCEPTED) {
        ++hfb_stats.busy;          // FULL, BUSY, DISABLED: try again later
        return;
    }

    // Accepted: the command is on its way to the exchange.
    ++hfb_stats.orders;
    if (opcode == HFB_NEW) {
        // A new order replaces the old one in our state right away.
        s.id = order.client_id;
        s.live = 1;
        s.side = side;
        s.price = price;
        s.quantity = quantity;
    }
    // MODIFY and CANCEL only take effect when their report arrives.
    s.pending = opcode == HFB_NEW    ? NEW_SENT
              : opcode == HFB_MODIFY ? MODIFY_SENT
                                     : CANCEL_SENT;
    s.requested_price = price;
    s.pending_since = hfb_cycles();     // start the acknowledgement clock
}
```

Failures fall into two groups. `HFB_FULL`, `HFB_BUSY` and `HFB_DISABLED` are temporary, so `send()` records nothing and `decide()` tries again on the next event. `HFB_RISK_REJECTED` and `HFB_BAD_RECORD` mean the strategy itself got something wrong: it built a malformed order, or one the risk guard won't accept, such as a price outside the limits or one order too many for the budget. Trying again won't help, so it halts.

You may notice that every command, MODIFY and CANCEL included, uses `HFB_ORDER_DYNAMIC`. With only one order on the instrument, a MODIFY or CANCEL could get away with fewer fields (see [Modifying and Cancelling Orders](sending-orders.md#modifying-and-cancelling-orders)). Writing all of them keeps `send()` simple, though, and makes sure the template always describes the order being acted on, even if a failed attempt left other values in it. The price and quantity of 0 on a CANCEL are harmless, since the risk guard doesn't check them on cancels.

MODIFY and CANCEL reuse `s.id`. Sending a MODIFY doesn't touch `s.price` either; that only changes once the exchange confirms the modification.

### Handling Reports

While the BOOK handler only feeds decisions, the REPORT handler is where the order's state actually changes. It starts by copying the report's identity into `hfb_stats`, so the host can see the latest report, and then ignores anything that isn't about the current order. Fills don't happen often, so each one gets printed:

```c
static void on_report(const hfb_event_t *event)
{
    hfb_report_t r;
    if (!hfb_read_report(event, &r)) {
        ++hfb_stats.abi_errors;
        return;
    }

    // Let the host see the latest report, whatever order it is about.
    hfb_stats.last_id_low  = (uint32_t)r.client_id;
    hfb_stats.last_id_high = (uint32_t)(r.client_id >> 32);
    hfb_stats.last_opcode  = r.opcode;
    hfb_stats.last_symbol  = r.symbol;

    if (r.client_id != s.id)
        return; // not about our current order

    // Status '8' is a rejection, whatever kind of acknowledgement carries it.
    if (r.opcode != HFB_TRADE_REPORT && r.status == '8')
        r.opcode = HFB_REJECT_REPORT;

    switch (r.opcode) {
    case HFB_TRADE_REPORT:
        // Count each (possibly partial) fill into the position.
        s.position += s.side == HFB_BID ? (int32_t)r.last_qty
                                        : -(int32_t)r.last_qty;
        hfb_printf("fill %s %llu @ %llu, position %d",
                   s.side == HFB_BID ? "buy" : "sell",
                   (unsigned long long)r.last_qty,
                   (unsigned long long)r.last_price, (int)s.position);
        if (r.leaves_or_cum_qty == 0)
            s.live = 0;            // fully filled
        if (s.pending == NEW_SENT)
            s.pending = IDLE;      // a fill proves the NEW was accepted
        break;
    case HFB_NEW_REPORT:
        s.pending = IDLE;          // the order is now resting
        break;
    case HFB_MODIFY_REPORT:
        s.price = s.requested_price;   // only now does the price change
        s.pending = IDLE;
        break;
    case HFB_CANCEL_REPORT:
        s.live = 0;
        s.pending = IDLE;
        break;
    case HFB_REJECT_REPORT:
        ++hfb_stats.rejected;
        if (s.pending == NEW_SENT)
            s.live = 0;            // the order never existed
        else if (s.pending == CANCEL_SENT && s.live)
            halt("cancel rejected");   // we can't pull our own order
        // a rejected MODIFY leaves the order live at its old price
        s.pending = IDLE;
        if (++s.rejections >= MAX_REJECTS)
            halt("too many rejections");
        break;
    }
    decide(event);                 // act on the new state right away
}
```

Some things here are easy to miss:

- Status `'8'` means rejected, and the handler treats it that way on any acknowledgement, not only on a NEW.
- The position is updated from `last_qty` on every fill, so partial fills add up correctly. The order only counts as gone once nothing is left (`leaves_or_cum_qty == 0`).
- A fill can arrive while a MODIFY or CANCEL is pending, if the order gets filled before the exchange gets to the request. `pending` then stays set until the request's own answer comes back, which is usually a rejection, since by then the order no longer exists. That's what the `s.live` check is for: without it, that harmless rejection would halt the strategy.
- The handler ends with a call to `decide()`, so after a fill or a cancel the next order goes out immediately instead of waiting for the next book.

### The Timer

The timer covers whatever has to happen even when no other events arrive:

```c
static void on_timer(const hfb_event_t *event)
{
    uint64_t now = hfb_cycles();

    if (now - hfb_last_book_cycles() >= s.stale_cycles)
        s.book_ok = 0;             // market data stopped: pull the quote
    if (s.pending && now - s.pending_since >= s.ack_cycles)
        halt("no answer from OE"); // we no longer know our order's state

    decide(event);
    hfb_timer_arm(s.poll_cycles);  // the timer is one-shot: re-arm it
}
```

It checks two things. If no book has arrived for `STALE_US`, the book is marked unusable and `decide()` pulls the quote; an order resting on stale prices is the easiest way to get picked off. If a request has gone unanswered for `ACK_US`, the strategy no longer knows the real state of its order, and rather than guess, it halts.

### Limitations

This example is meant to be read, not run against a real market. A production strategy would at least have to deal with the following:

- Once halted, it does nothing at all, not even pulling a live order. Someone has to compare its state with the exchange's and restart it.
- Business rejects don't carry the order's client ID, so the ID check filters them out, and the strategy only notices them when the acknowledgement times out.
- It only knows its position from this session's fills. There's no position limit beyond the size of a single entry order, and no profit target or stop loss: the exit sell follows the ask wherever it goes.
- There's no rate limit. In a fast market it sends one MODIFY per price change, as fast as the exchange answers them.

### Full Source

Here is the whole strategy in one file, in the order the compiler needs. The configuration block uses the values from [Configuration Metadata](configuration.md), which describe one specific lab setup, so check them against your environment first. If you want to try it, save the file as `strategy.c` in its own directory and follow [Deploying a Strategy](deploying.md).

```c
/*
 * Bid-joining quoter: rests a buy at the best bid while flat, then a sell
 * for the whole position at the best ask once filled. One order at a time.
 */
#include "hfb.h"
#include "hfb_host.h"

// ---- Configuration ----------------------------------------------------

HFB_STRATEGY_CONFIG({
    .instruments = {
        {
            .symbol="WDOV26",
            .role=HFB_ROLE_BOOK | HFB_ROLE_TRADE,   // observe and trade
            .channel=HFB_CHANNEL_AUTO               // host finds the channel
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

// ---- Parameters -------------------------------------------------------

#define ORDER_QTY         1u   // size of each entry order
#define SPREAD_TICKS      2u   // only quote when the spread is <= 2 ticks
#define POLL_US       10000u   // timer period
#define ACK_US      2000000u   // longest wait for an OE response
#define STALE_US    1000000u   // oldest book we still trust
#define MAX_REJECTS       3u   // stop after this many rejections

// ---- State ------------------------------------------------------------

// What the one outstanding request is, if any.
enum { IDLE, NEW_SENT, MODIFY_SENT, CANCEL_SENT };

static struct {
    // cached at startup
    uint32_t tick, poll_cycles;         // price tick; timer period in cycles
    uint64_t ack_cycles, stale_cycles;  // ACK_US and STALE_US in cycles
    // market
    uint32_t bid, ask;                  // last best bid and ask
    uint32_t book_ok;                   // 1 if the book is fit to quote on
    uint32_t timer_started;             // the timer is armed once, on the first book
    // our single order
    uint64_t id;                        // its client ID (clOrdID)
    uint32_t live;                      // 1 while it rests at the exchange
    uint32_t side, price, quantity;     // as last confirmed
    // the one request waiting for its report
    uint32_t pending;                   // IDLE, NEW_SENT, MODIFY_SENT or CANCEL_SENT
    uint32_t requested_price;           // price asked for by that request
    uint64_t pending_since;             // cycle at which it was sent
    // position and safety
    int32_t position;                   // net quantity bought in this session
    uint32_t rejections;                // rejections so far
    uint32_t halted;                    // 1 once the strategy has stopped trading
} s;

// ---- Helpers ----------------------------------------------------------

// Stop trading for good, logging why (only the first reason is logged).
static void halt(const char *reason)
{
    if (!s.halted)
        hfb_printf("halted: %s (position %d)", reason, (int)s.position);
    s.halted = 1;
}

// Send one command for our order and record it as the pending request.
static void send(const hfb_event_t *event, uint32_t opcode, uint32_t side,
                 uint32_t price, uint32_t quantity)
{
    /* No need to zero the struct: only the fields selected by the mask
     * below are read. */
    hfb_order_t order;
    order.opcode    = opcode;
    order.side      = side;
    order.price     = price;
    order.quantity  = quantity;
    // A NEW gets a fresh ID; MODIFY and CANCEL refer to the existing order.
    order.client_id = opcode == HFB_NEW ? hfb_next_client_id() : s.id;
    order.timestamp = hfb_order_timestamp(event);   // for latency measurement

    uint32_t result = hfb_order_send(0, &order, HFB_ORDER_DYNAMIC);
    if (result == HFB_RISK_REJECTED || result == HFB_BAD_RECORD) {
        ++hfb_stats.rejected;
        halt("order refused locally");   // our own logic is wrong
        return;
    }
    if (result != HFB_ACCEPTED) {
        ++hfb_stats.busy;          // FULL, BUSY, DISABLED: try again later
        return;
    }

    // Accepted: the command is on its way to the exchange.
    ++hfb_stats.orders;
    if (opcode == HFB_NEW) {
        // A new order replaces the old one in our state right away.
        s.id = order.client_id;
        s.live = 1;
        s.side = side;
        s.price = price;
        s.quantity = quantity;
    }
    // MODIFY and CANCEL only take effect when their report arrives.
    s.pending = opcode == HFB_NEW    ? NEW_SENT
              : opcode == HFB_MODIFY ? MODIFY_SENT
                                     : CANCEL_SENT;
    s.requested_price = price;
    s.pending_since = hfb_cycles();     // start the acknowledgement clock
}

// Look at the current state and send at most one command.
static void decide(const hfb_event_t *event)
{
    if (s.halted || s.pending)
        return;                    // one request in flight at a time

    // Flat: buy at the bid. Long: sell at the ask.
    uint32_t side   = s.position > 0 ? HFB_ASK : HFB_BID;
    uint32_t target = side == HFB_BID ? s.bid : s.ask;

    if (s.live) {
        if (!s.book_ok || s.side != side)
            // bad book, or a buy left over after a partial fill
            send(event, HFB_CANCEL, s.side, 0, 0);
        else if (target != s.price)
            // the best price moved: follow it
            send(event, HFB_MODIFY, side, target, s.quantity);
    } else if (s.book_ok) {
        // No order: enter with ORDER_QTY, or exit the whole position.
        uint32_t quantity = side == HFB_ASK ? (uint32_t)s.position : ORDER_QTY;
        send(event, HFB_NEW, side, target, quantity);
    }
}

// ---- Event handlers ---------------------------------------------------

static void on_book(const hfb_event_t *event)
{
    hfb_top_book_t book;
    if (!hfb_read_top_book(event, &book) || book.symbol != 0)
        return;                    // not a book for our instrument

    s.bid = book.bid;
    s.ask = book.ask;
    s.book_ok = book.status == HFB_OPEN &&                    // market open
                book.bid_qty > 0 && book.ask_qty > 0 &&       // both sides present
                book.ask > book.bid &&                        // not crossed
                book.ask - book.bid <= s.tick * SPREAD_TICKS; // spread narrow enough

    // Start the timer on the first book only; from then on it re-arms itself.
    if (!s.timer_started) {
        hfb_timer_arm(s.poll_cycles);
        s.timer_started = 1;
    }
    decide(event);
}

static void on_report(const hfb_event_t *event)
{
    hfb_report_t r;
    if (!hfb_read_report(event, &r)) {
        ++hfb_stats.abi_errors;
        return;
    }

    // Let the host see the latest report, whatever order it is about.
    hfb_stats.last_id_low  = (uint32_t)r.client_id;
    hfb_stats.last_id_high = (uint32_t)(r.client_id >> 32);
    hfb_stats.last_opcode  = r.opcode;
    hfb_stats.last_symbol  = r.symbol;

    if (r.client_id != s.id)
        return;                    // not about our current order

    // Status '8' is a rejection, whatever kind of acknowledgement carries it.
    if (r.opcode != HFB_TRADE_REPORT && r.status == '8')
        r.opcode = HFB_REJECT_REPORT;

    switch (r.opcode) {
    case HFB_TRADE_REPORT:
        // Count each (possibly partial) fill into the position.
        s.position += s.side == HFB_BID ? (int32_t)r.last_qty
                                        : -(int32_t)r.last_qty;
        hfb_printf("fill %s %llu @ %llu, position %d",
                   s.side == HFB_BID ? "buy" : "sell",
                   (unsigned long long)r.last_qty,
                   (unsigned long long)r.last_price, (int)s.position);
        if (r.leaves_or_cum_qty == 0)
            s.live = 0;            // fully filled
        if (s.pending == NEW_SENT)
            s.pending = IDLE;      // a fill proves the NEW was accepted
        break;
    case HFB_NEW_REPORT:
        s.pending = IDLE;          // the order is now resting
        break;
    case HFB_MODIFY_REPORT:
        s.price = s.requested_price;   // only now does the price change
        s.pending = IDLE;
        break;
    case HFB_CANCEL_REPORT:
        s.live = 0;
        s.pending = IDLE;
        break;
    case HFB_REJECT_REPORT:
        ++hfb_stats.rejected;
        if (s.pending == NEW_SENT)
            s.live = 0;            // the order never existed
        else if (s.pending == CANCEL_SENT && s.live)
            halt("cancel rejected");   // we can't pull our own order
        // a rejected MODIFY leaves the order live at its old price
        s.pending = IDLE;
        if (++s.rejections >= MAX_REJECTS)
            halt("too many rejections");
        break;
    }
    decide(event);                 // act on the new state right away
}

static void on_timer(const hfb_event_t *event)
{
    uint64_t now = hfb_cycles();

    if (now - hfb_last_book_cycles() >= s.stale_cycles)
        s.book_ok = 0;             // market data stopped: pull the quote
    if (s.pending && now - s.pending_since >= s.ack_cycles)
        halt("no answer from OE"); // we no longer know our order's state

    decide(event);
    hfb_timer_arm(s.poll_cycles);  // the timer is one-shot: re-arm it
}

// ---- Entry point ------------------------------------------------------

int main(void)
{
    /* Session, account, security ID, segment and identity are filled in by
     * the SDK; we only choose the order type and time-in-force. */
    const hfb_order_t initial = { .type = HFB_LIMIT, .tif = HFB_DAY };

    // Convert the timing parameters from microseconds to cycles, once.
    s.poll_cycles  = (uint32_t)hfb_us_to_cycles(POLL_US);
    s.ack_cycles   = hfb_us_to_cycles(ACK_US);
    s.stale_cycles = hfb_us_to_cycles(STALE_US);

    s.tick = hfb_instrument_tick(0);
    if (!s.tick || !s.poll_cycles || !s.ack_cycles || !s.stale_cycles ||
        hfb_order_init(0, &initial) != HFB_ACCEPTED)
        return HFB_BAD_RECORD;     // don't trade with bad values

    hfb_on_book(on_book);
    hfb_on_report(on_report);
    hfb_on_timer(on_timer);
    return hfb_run();              // returns only if the strategy exits
}
```
