# Hardware and Protocols

This page gathers the details of the hardware the SDK 0.0.15 is built for. They are recorded in the SDK's `manifest.json`, which is the reference if anything here and there disagree.

## The Card

| | |
|---|---|
| Card | Xilinx Alveo U250 |
| Platform | `xilinx_u250_gen3x16_xdma_4_1_202210_1` |
| XRT | 2.13.466 |
| Bitstream | `fpga/hardware/hfb.xclbin` |
| Clock of the device strategy's CPU | 235 MHz |

The bitstream changes with every release that changes the hardware, and so can the clock. A device strategy should never assume a clock frequency; the SDK's conversion helpers (see [FPGA Strategies > Events > Microseconds and Cycles](../fpga-strategies/events.md#microseconds-and-cycles)) use the value the host gives them.

## The Strategy's CPU

| | |
|---|---|
| Instruction set | RV32IM |
| Code memory | 16 KiB |
| Data memory, including the stack | 16 KiB |
| Instruments | 2, numbered 0 and 1 |
| Book depth | 4 price levels per side, for each instrument with a book |
| Template orders | 1 per instrument |

Books followed by the device strategy use the exchange's price scale of 4 decimal places, and only instruments whose tick is 100, 5000 or 50000 in that scale can have a book on the card. A configuration asking for a book on any other instrument is rejected with `unsupported hardware book scale/tick`.

## The Risk Guard

Every order the device strategy sends goes through the risk guard, in hardware, before it can leave the card. It checks the whole order, whatever fields the device strategy changed, and refuses it unless:

- it is a LIMIT order with a DAY, IOC or FOK time-in-force; MARKET and STOP orders are not accepted;
- its instrument may be traded in this execution;
- its client ID is not 0 and belongs to this execution;
- for a NEW or a MODIFY, its quantity is positive and within the execution's maximum, and its price is within the execution's range;
- for a NEW or a MODIFY, the execution's command budget isn't used up.

CANCEL orders are only checked for their format, instrument and client ID, so a device strategy can always pull its orders. They still count towards the budget.

The host's own orders are checked against the same kinds of limits by the host, in software, before they are sent.

## Protocols

| Stream | Protocol | SBE schema | Version |
|---|---|---|---|
| Order Entry | B3 Order Entry 8.4.2 | 1 | 6 |
| Market Data | B3 Market Data 2.3.1 | 2 | 17 |

The host, the card and the SDK's simulator all use exactly these versions. Recorded market data used for testing must use them too.
