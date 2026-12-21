# Events

This section explains how a device strategy's logic receives the events it reacts to.

When writing the device strategy logic, we'll make heavy use of the event type constants, data structures, and functions defined in the `fpga/include/hfb.h` header. Include it with `#include "hfb.h"`.

An *event* is the unit of work delivered to a device strategy, of which there are three types, identified by constants in `hfb.h`:

- `HFB_BOOK` (0): an order book update;
- `HFB_REPORT` (1): an Order Entry response;
- `HFB_TIMER` (2): a one-shot timer expiry.

Events are not delivered from an unbounded stream. Behind the delivery API there is a small, fixed-capacity queue, and its behaviour depends on the event type:

- **BOOK** updates are coalesced per instrument: only the most recent pending book of each instrument survives, and a newer book overwrites an older one.
- **REPORT** is held in an ordered FIFO. Reports are never coalesced, and they are delivered in the order the Order Entry session produced them.
- **TIMER** is a one-shot message delivered upon expiration.

Every event is described by an `hfb_event_t`:

```c
typedef struct {
    uint32_t type,          // one of the constants above;
             id;            // used by the ownership management logic;
    uint64_t timestamp;     // 64-bit source timestamp (feed time for BOOK);
    uintptr_t snapshot;     // address of the immutable payload window, or 0 for TIMER;
    uint32_t bytes,         // payload length: 32 BOOK, 68 REPORT, 0 TIMER;
             symbol,        // instrument index the event refers to;
             flags;         /* raw status word (market status for BOOK,
                             * raw report flags for REPORT) */
    uint32_t _book_data[4], /* private: the captured top of book, */
             _book_cached;  /* read it with hfb_read_top_book() */
} hfb_event_t;
```

The last two members belong to the SDK. Don't read or change them directly.

## Consuming the Event Stream

The SDK offers two ways to consume the event stream: *callbacks* and *polling*. Both deliver the same `hfb_event_t`, so the same handler code works with either.

### Callbacks

In the callback style, `main()` registers one handler per event type and then hands control to the callback runtime. Event handlers are functions that match the following type:

```c
typedef void (*hfb_event_handler_t)(const hfb_event_t *event);
```

Each event type has its own registration function:

- `hfb_on_book(hfb_event_handler_t)` registers the BOOK handler;
- `hfb_on_report(hfb_event_handler_t)` registers the REPORT handler;
- `hfb_on_timer(hfb_event_handler_t)` registers the optional TIMER handler.

`hfb_run()` then enters the loop of acquiring an event, calling the matching handler, and releasing the event after the handler returns. `hfb_run()` requires a BOOK handler and a REPORT handler; without them it returns `HFB_BAD_RECORD` right away. TIMER is optional.

```c
int main(void)
{
    hfb_on_book(on_book);
    hfb_on_report(on_report);
    hfb_on_timer(on_timer); /* optional */
    return hfb_run();
}
```

It is important to keep in mind that, when using the callback structure, the runtime owns the event. A callback must not call any event ownership management functions nor acquire another event.

Regarding the contents of the handlers themselves, a handler must do bounded work and return as quickly as possible. Remember: the softcore CPU is single core and single thread, and callbacks are ordinary C calls, not interrupts. While a handler runs, no other event can be delivered.

To exit, a handler calls `hfb_request_exit(code)`. This only sets a flag; once the current handler returns, `hfb_run()` releases the event and returns `code`. It cannot interrupt a handler that never returns. Returning from `main()` releases any acquired event and ends the execution, handing control back to the host (see [FPGA Strategies > Introduction > Executions](strategy.md#executions)). The next execution starts from the beginning of `main()` again.

### Polling

In the polling style, `main()` performs event acquisition and release directly. The advantage is control rather than speed; the loop can be shaped freely (e.g. doing other bounded work between events).

Two functions drive the loop, and both are inlined into the device strategy, so the loop costs only a few instructions per event. `hfb_poll_event()` tries to acquire an event and returns 1 when one is acquired, 0 when there is nothing to acquire, and -1 on misuse (e.g. an event is already held); an empty attempt neither consumes nor reserves future input. `hfb_event_done()` releases the acquired event and returns 1 on success, or 0 if it is not the event currently held:

```c
int main(void) {
  for (;;) {
      hfb_event_t event;
      int available = hfb_poll_event(&event);
      if (available < 0) return HFB_BAD_RECORD;
      if (!available) continue; /* empty attempt, nothing reserved */

      switch (event.type) {
      case HFB_BOOK:   on_book(&event);   break;
      case HFB_REPORT: on_report(&event); break;
      case HFB_TIMER:  on_timer(&event);  break;
      }

      if (!hfb_event_done(&event)) return HFB_BAD_RECORD;
  }
}
```

*Example of using the polling method for consuming the event stream.*

When using the polling structure, events are owned by `main()` and therefore must be manually managed. Events must be released exactly once per acquired event, even when the handler decided to do nothing. Until it is released, no other event can be acquired, and incoming reports accumulate in their FIFO.

## Reading Event Data

An event arrives as an `hfb_event_t`, which says *what* happened (its `type`), *when* (its `timestamp`), and which instrument it refers to (its `symbol`), but it does not hand you the event data payload itself.

How that data is read depends on the event type. TIMER events carry no payload, but both BOOK and REPORT events do. Their data is read with the helper functions `hfb_read_top_book()` and `hfb_read_report()`. One thing to keep in mind is that an event is an *immutable snapshot*. Read it once, copy the fields you want to keep, and never keep a pointer into the snapshot after you release the event.

### Book

A BOOK event's top-of-book data is read with `hfb_read_top_book()`:

```c
int hfb_read_top_book(const hfb_event_t *event, hfb_top_book_t *book);
```

It returns 1 and fills `book` only when `event` is a BOOK event; otherwise 0. The output is `hfb_top_book_t`, the plain C view of the top of a book:

```c
typedef struct {
    uint32_t symbol,            /* instrument index */
             status;            /* market status of the book */
    uint64_t timestamp;         /* book timestamp */
    uint32_t bid, ask;          /* best bid and ask prices */
    uint32_t bid_qty, ask_qty;  /* quantities at those prices */
} hfb_top_book_t;
```

`status` is the instrument's market status. `HFB_OPEN` (17) means the instrument is open for trading; a device strategy should not quote on a book in any other state.

A minimal BOOK handler copies the values it needs into the device strategy's state:

```c
static void on_book(const hfb_event_t *event)
{
    hfb_top_book_t book;
    if (!hfb_read_top_book(event, &book))
        return;

    state.latest_book = book;
    ++state.books;
    hfb_stats.last_symbol = book.symbol;
}
```

#### Market Depth

Each book holds four price levels per side, and a device strategy may follow up to two books, one per instrument. The full depth of both books is available while any event is held, whatever its type; i.e. during a callback, or between `hfb_poll_event()` and `hfb_event_done()`. Both books stay frozen until the event is released.

`hfb_book_depth_read()` copies all four levels of one book, plus its metadata:

```c
int hfb_book_depth_read(unsigned slot, hfb_book_depth_t *out);

typedef struct {
    uint32_t bid, ask;          /* prices at this level */
    uint32_t bid_qty, ask_qty;  /* quantities at those prices */
} hfb_book_level_t;

typedef struct {
    uint32_t symbol,            /* instrument index */
             status;            /* market status, as in hfb_top_book_t */
    uint64_t timestamp;         /* book timestamp */
    hfb_book_level_t levels[HFB_BOOK_LEVELS];   /* levels[0] is the top */
    uint32_t version,           /* book version */
             bid_valid,         /* bit i set: bid side of levels[i] is valid */
             ask_valid;         /* bit i set: ask side of levels[i] is valid */
} hfb_book_depth_t;
```

`slot` is the instrument index (0 or 1). The function returns 0 when that book has not been received yet, for instance in the first moments after the device strategy starts, when only one of the two books has arrived.

A book being present does not mean it is usable. Check `status`, and check the validity bits before using a level (for instance, a thin market may not have four levels on each side).

When only one level is needed, `hfb_book_level_read(slot, level, &out)` reads just that level into an `hfb_book_level_t`, which is cheaper than copying the whole book. It does not check `status` or the validity bits.

Depth reads are slower than `hfb_read_top_book()`, which only copies values already captured with the event; read only the levels the device strategy uses.

The example below reads both books and checks that they can be used before looking at their levels:

```c
hfb_book_depth_t a, b;
if (!hfb_book_depth_read(0, &a) || !hfb_book_depth_read(1, &b))
    return;                     /* one of the books hasn't arrived yet */
if (a.status != HFB_OPEN || b.status != HFB_OPEN)
    return;
if (!(a.bid_valid & 1) || !(b.ask_valid & 8))
    return;                     /* level 0 bid of a, level 3 ask of b */

uint32_t best_bid   = a.levels[0].bid;
uint32_t fourth_ask = b.levels[3].ask;
```

The two books carry independent timestamps. They are not a picture of both markets taken at the same instant, only the latest state of each book at the time the event was acquired.

### Report

REPORT payloads are read and decoded with `hfb_read_report()`:

```c
int hfb_read_report(const hfb_event_t *event, hfb_report_t *report);
```

It returns 1 and fills `report` only when `event` is a real REPORT; otherwise 0.

`hfb_report_t` has eight 64-bit fields copied from the report, and four 32-bit fields decoded from the report's flags word (the same word found in `event->flags`):

```c
typedef struct {
    uint64_t timestamp,         /* server timestamp of the report */
             security_id,       /* security ID of the order */
             secondary_id,      /* secondary order identifier */
             order_qty,         /* original order quantity */
             leaves_or_cum_qty, /* leaves or cumulative quantity,
                                 * depending on the report kind */
             last_price,        /* last fill price */
             last_qty,          /* last fill quantity */
             client_id;         /* clOrdID you assigned; correlates the
                                 * report to your order */
    uint32_t opcode,            /* report kind: new, modify, cancel,
                                 * trade, reject, business reject */
             side,              /* order side */
             status,            /* exchange status character */
             symbol;            /* instrument index */
} hfb_report_t;
```

The `client_id` field is the same `clOrdID` assigned at order time, and it's the key to use when matching this report back to a live order. `opcode` says what kind of report it is:

- `HFB_NEW_REPORT` (200): a new-order acknowledgement;
- `HFB_MODIFY_REPORT` (201): a modify acknowledgement;
- `HFB_CANCEL_REPORT` (202): a cancel acknowledgement;
- `HFB_TRADE_REPORT` (203): a fill;
- `HFB_REJECT_REPORT` (204): a rejection;
- `HFB_BUSINESS_REJECT` (206): a business-level rejection.

Note that a rejected NEW order may arrive as `HFB_NEW_REPORT` with `status == '8'` rather than as `HFB_REJECT_REPORT`. A device strategy waiting for its order to finish should treat that combination as a rejection.

<!-- TODO: confirm with the OE hardware owner which report kinds put cumQty
     (rather than leavesQty) in this field. hfb_report_finishes() in
     fpga/runtime/api.c reads it as leaves on TRADE reports. -->
`leaves_or_cum_qty` carries either the leaves quantity or the cumulative quantity, depending on the report kind. The SDK helper `hfb_report_finishes(&report, pending_id)` treats a TRADE report with `leaves_or_cum_qty == 0` as a complete fill, i.e. it reads the field as *leaves* on fills. The helper returns 1 when the report closes the order `pending_id` (complete fill, cancel or reject) and 0 otherwise.

A minimal handler decodes the report, keeps the fields it needs for correlation, and branches on the `opcode`:

```c
static void on_report(const hfb_event_t *event)
{
    hfb_report_t report;

    if (!hfb_read_report(event, &report)) {
        ++hfb_stats.abi_errors;      /* corrupt or misdelivered */
        return;
    }

    /* The snapshot dies when you return: copy out what you keep. */
    hfb_stats.last_id_low  = (uint32_t)report.client_id;
    hfb_stats.last_id_high = (uint32_t)(report.client_id >> 32);
    hfb_stats.last_opcode  = report.opcode;
    hfb_stats.last_symbol  = report.symbol;

    switch (report.opcode) {
    case HFB_TRADE_REPORT:           /* a fill */
        /* update position / PnL from last_price and last_qty */
        break;
    case HFB_REJECT_REPORT:          /* rejected */
    case HFB_BUSINESS_REJECT:
        /* mark the order dead; clear it from open-order state */
        break;
    default:                         /* new / modify / cancel acks */
        /* update order state */
        break;
    }
}
```

### Timer

A TIMER event carries no payload; `bytes` and `snapshot` are both zero. It exists to wake the handler so you can check whether a deadline has passed. Arm it with `hfb_timer_arm(delay_cycles)`, giving a delay in CPU clock cycles (1 to `UINT32_MAX`); it returns 1 when the timer was armed and 0 when the delay is zero. Cancel a pending timer with `hfb_timer_cancel()`. On arrival there is nothing to read except `event->type == HFB_TIMER`; then check the clock and decide what to do:

```c
static void on_timer(const hfb_event_t *event)
{
    (void)event;                 /* no payload to read */

    uint64_t now = hfb_cycles();        /* local cycle counter */

    if (now >= state.next_deadline) {
        /* do the deferred action, e.g. cancel a stale order */
        state.next_deadline = now + PERIOD;
        hfb_timer_arm(PERIOD);   /* one-shot: re-arm for next wakeup */
    }
}
```

`hfb_cycles()` returns the 64-bit local cycle counter, and `hfb_last_book_cycles()` returns the cycle at which the last book update was accepted, for any instrument (useful to detect a stale book). `PERIOD` is your own interval, in cycles. TIMER is one-shot, so re-arm with `hfb_timer_arm()` inside the handler if you want it to fire again. There is only one timer; a device strategy with several deadlines has to arm it for the nearest one.

#### Microseconds and Cycles

Intervals are easier to think about in microseconds than in cycles. The host tells the runtime the device's actual clock frequency before each execution starts, and the SDK provides three helpers that use it. The clock can change from one release of the hardware to the next, so a device strategy should never assume a frequency of its own:

```c
uint64_t hfb_us_to_cycles(uint32_t microseconds);
uint64_t hfb_elapsed_us(uint64_t start_cycles, uint64_t end_cycles);
int      hfb_timer_arm_us(uint32_t microseconds);
```

- `hfb_us_to_cycles()` converts a duration in microseconds to cycles.
- `hfb_elapsed_us()` returns the time between two `hfb_cycles()` readings, in whole microseconds (fractions are truncated).
- `hfb_timer_arm_us()` arms the timer with a delay in microseconds. It returns 1 on success, and 0 without touching the timer already armed on failure (delay is zero, the clock is unknown, or the delay does not fit in `UINT32_MAX` cycles (about 18 seconds at the current clock of 235 MHz)).

```c
static uint64_t period_cycles;

int main(void)
{
    period_cycles = hfb_us_to_cycles(10000);   /* 10 ms */
    if (!period_cycles || period_cycles > UINT32_MAX)
        return HFB_BAD_RECORD;                 /* unknown clock, or too long */
    ...
}
```
