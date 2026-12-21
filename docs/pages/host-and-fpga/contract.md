# What Has to Match

A host application and a device strategy are built separately, often by different people, and the device strategy is only loaded onto the card when the host application starts. This page gathers everything the two have to agree on, and says which of these agreements the SDK checks for you and which it doesn't.

| What | Device strategy side | Host side | Checked |
|---|---|---|---|
| SDK release | built with `strategy-build` | built with `cpu-build` | yes, when the host application loads the device strategy |
| Who configures the session | `HFB_HOST_CONFIGURED()` | `ApplicationConfig` | yes, when the host application starts |
| Instruments and what may be done with them | the numbers 0 and 1 its code uses | order and flags of `FpgaConfiguration::instruments` | **no** |
| Parameters | `HFB_EXECUTION_PARAMETERS()` | `FpgaConfiguration::parameters` | yes, when the execution is configured |
| Command budget | `hfb_config.max_orders` | `FpgaConfiguration::command_budget` | only against the limits |
| How the execution ends | returns from `main()`, or never does | pauses it, or waits for it | **no** |

## SDK Release

Both programs must come from the same SDK release. `strategy-build` writes a file called `sdk.contract` next to the built device strategy, and `cpu-build` does the same next to the host application. `cpu-run` refuses to run a host application built with another release, and the host application it runs refuses to load a device strategy whose `sdk.contract` belongs to another release. After updating the SDK, rebuild both.

## Session Configuration

The host application only loads device strategies that declare `HFB_HOST_CONFIGURED()`. A device strategy that declares its own session configuration (see [Reference > Legacy: Compiled Configuration](../reference/configuration.md)) makes `start()` throw, with a message asking for it to be rebuilt with `HFB_HOST_CONFIGURED()`.

## Instruments

This is the one agreement nothing checks. The device strategy's code refers to its instruments as 0 and 1, and assumes something about each: that instrument 0 is the one it quotes, that instrument 1 has no book, and so on. The host decides which symbol goes where, and what the device strategy may do with it, through the order and the flags of the execution's instruments (see [Host Applications > Running a Device Strategy > Choosing What the Strategy Trades](../host-applications/fpga-control.md#choosing-what-the-strategy-trades)). If the two disagree, the device strategy runs anyway, on the wrong instruments or without the permissions it needs.

The protection has to come from the device strategy: check, at startup, that each instrument is there and can do what the device strategy needs, using `hfb_symbol_map`, `hfb_instrument_permissions` and `hfb_instrument_tick()` (see [FPGA Strategies > Introduction > Instruments](../fpga-strategies/strategy.md#instruments)), and return from `main()` straight away if it doesn't. A device strategy can also check things the host can't know about, like an instrument's tick having the value its logic was written for.

## Parameters

The schema and size of the parameters sent by the host must be exactly those the device strategy declares. The host application compares them before preparing the execution, and rejects the configuration if they differ, including when one side has parameters and the other doesn't. See [Host and FPGA Together > Execution Parameters](execution-parameters.md).

## Command Budget

The device strategy sees its budget as `hfb_config.max_orders`. The host only checks the budget against the session's and the worker's limits; it doesn't know how many commands the device strategy needs. A device strategy that needs a minimum number of commands to work safely, for instance to always be able to cancel or hedge what it opened, should compare it with `hfb_config.max_orders` before opening anything.

## How the Execution Ends

Some device strategies finish their job and return from `main()`; others run until they are stopped. The host must be ready for both:

- if the device strategy may return, the host sees the state go to `Paused` without having asked;
- if the device strategy never returns, the host must pause it at some point, after a time limit or when it is asked to stop.

The SDK's examples do both: they pause the device strategy after a fixed time, or when the user presses Ctrl+C, whichever comes first, and they handle the device strategy returning by itself in the same place. In every case, it's the host that decides what to do with the orders and position left behind.
