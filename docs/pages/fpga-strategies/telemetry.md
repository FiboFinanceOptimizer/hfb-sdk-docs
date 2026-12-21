# Telemetry

There are two ways to watch a running device strategy: a block of counters that the host reads live, and debug messages printed with `hfb_printf()`.

## Counters

The global `hfb_stats` (type `hfb_stats_t`) is a fixed block of counters at an address the host reads live:

```c
typedef struct {
    uint32_t events,          /* every acquired event (runtime) */
             books,           /* BOOK events (runtime) */
             reports,         /* REPORT events (runtime) */
             orders,          /* accepted submissions (you) */
             rejected,        /* submissions you rejected (you) */
             busy,            /* submissions refused as busy (you) */
             init_cookie;     /* boot marker 0xc04dcafe (runtime) */
    uint32_t last_id_low,     /* client id of the last report (you) */
             last_id_high,
             last_leaves_low, /* its leaves/cum quantity (you) */
             last_leaves_high,
             last_opcode,     /* its opcode (you) */
             last_symbol,     /* its instrument (you) */
             abi_errors,      /* undecodable events (you) */
             data_cookie;     /* boot marker 0xdec0de01 (runtime) */
} hfb_stats_t;
```

Only three fields update themselves: the runtime increments `events`, `books`, and `reports` as events flow, so don't increment them again. `init_cookie` and `data_cookie` are integrity markers written once at boot; if the host reads anything else, the image is corrupt.

Everything else is the programmer's responsibility. None of it affects execution; it's there so the host can see what the device strategy is doing. Count accepted submissions in `orders`, rejections in `rejected`, busy refusals in `busy`, and bad events in `abi_errors`.

## Debug Messages

`hfb_printf()` formats a message and sends it to the host, which writes it to `strategy.log`:

```c
int hfb_printf(const char *format, ...);
```

It is meant for diagnostics, not for logging every event. Formatting runs on the softcore and costs instructions like any other code, so print rare events (a fill, a rejection, the reason the device strategy stopped) or sample frequent ones:

```c
if (++state.books % 1024 == 0)
    hfb_printf("book bid=%u/%u ask=%u/%u",
               book.bid, book.bid_qty, book.ask, book.ask_qty);
```

Only a subset of `printf` formats is supported:

- `%d`, `%i`, `%u`, `%x`, `%X`, with the `l` and `ll` length modifiers;
- `%s`, `%c` and `%%`;
- a field width of up to 32 for integers, optionally padded with zeros (`%08x`).

There is no floating point, no precision (`%.2d`) and no width for strings. Pass arguments of the type the format expects; for 64-bit values, use `%llu` or `%llx` and cast to `unsigned long long`:

```c
hfb_printf("fill id=%016llx qty=%llu",
           (unsigned long long)report.client_id,
           (unsigned long long)report.last_qty);
```

A message is at most 256 characters, and it is sent whole or not at all. The call never waits; it returns the number of characters sent, or a negative error code:

| Return value | Meaning |
|---|---|
| `HFB_PRINT_FULL` (-1) | no room for the message; it was dropped |
| `HFB_PRINT_FORMAT` (-2) | unsupported format |
| `HFB_PRINT_TOO_LONG` (-3) | message longer than 256 characters |
| `HFB_PRINT_IO` (-4) | the message could not be handed to the output |

Up to 16 messages can wait to be sent. When the device strategy prints faster than that, the extra messages are dropped. Don't retry a failed print inside a handler; the global `hfb_printf_failures` counts the failures, so they can be checked later.

Each message becomes one line of `strategy.log`, in the host application's log directory. Unless the host application chooses another one (see [Host Applications > Host Application Setup > Runtime](../host-applications/setup.md#runtime)), that is `logs/` under the directory the host application runs in, its working directory (see [Getting Started > Installation > Working Directory](../getting-started/installation.md#working-directory)):

```text
2026/11/24 14:00:00.123456 [INFO] [STRATEGY] "seq=1 cycle=12345 book bid=5000/10 ask=5005/3"
```

The time at the start of the line is when the host received the message. `seq` numbers the messages, and `cycle` is the value of the softcore's cycle counter when the message was sent, on the same clock as `hfb_cycles()`.

A message accepted by `hfb_printf()` is not guaranteed to reach the file: if the host falls behind writing the log, it drops messages and reports how many in its status. Don't print credentials or anything else that should not end up in a log file.

The same directory holds two other logs written by the host: `aat.log`, with the host's own events, including every state the device strategy goes through (see [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md)), and `orderentry.log`, with every message sent to and received from the exchange.
