# Execution Parameters

A device strategy's own parameters, such as order sizes, thresholds or how long to wait for something, can be constants in its source. Changing one then means rebuilding the device strategy. *Execution parameters* are the alternative: the host application sends them at the start of every execution, so they can change from one execution to the next without rebuilding anything.

They are a small block of bytes, at most 128, whose meaning is entirely up to you. The SDK only carries them from the host to the device strategy, and makes sure both sides agree on what they are.

## Defining the Parameters

Both programs need the same definition of the parameters, so it's best kept in one header that both include. It has to be valid C, for the device strategy, and valid C++, for the host:

```c
#ifndef QUOTE_PARAMS_H
#define QUOTE_PARAMS_H
#include <stdint.h>

#define QUOTE_PARAMETER_SCHEMA UINT32_C(0x51540001)

typedef struct {
    uint32_t quantity;
    uint32_t min_top_quantity;
    uint32_t offset_ticks;
    uint32_t side;          /* 0 = buy, 1 = sell */
    uint32_t hold_us;
} quote_params_t;

#ifdef __cplusplus
static_assert(sizeof(quote_params_t) == 20, "parameter layout");
#else
_Static_assert(sizeof(quote_params_t) == 20, "parameter layout");
#endif

#endif
```

Two things identify a set of parameters: a *schema*, which is any positive 32-bit number you choose, and the size of the block. The host and the device strategy must agree on both, or the execution doesn't start. The schema is what tells two versions of the parameters apart. Whenever the fields or their meaning change, give the parameters a new schema, so that a host application and a device strategy built from different versions of the header can't run together by mistake.

The parameters cross from a 64-bit x86 machine to a 32-bit RISC-V CPU, so their layout must be the same on both. Stick to fixed-width integers (`uint32_t`, `int64_t` and so on), with no pointers, `size_t`, `bool`, floating point or strings. The size check above catches the common mistake of a compiler adding padding on one side but not the other.

Nothing forces the definition to live in one file, but copying it into each project means keeping the copies in sync by hand. A quoted `#include` is resolved relative to the file that contains it, so both projects can include the same header from a directory next to them:

```text
my_strategy/
├── shared/quote_params.h
├── fpga/strategy.c      #include "../shared/quote_params.h"
└── cpu/main.cpp         #include "../shared/quote_params.h"
```

## In the Strategy

The device strategy declares which parameters it expects with `HFB_EXECUTION_PARAMETERS()`, from `hfb.h`, once, outside any function:

```c
#include "hfb.h"
#include "hfb_host.h"
#include "../shared/quote_params.h"

HFB_HOST_CONFIGURED();
HFB_EXECUTION_PARAMETERS(QUOTE_PARAMETER_SCHEMA, quote_params_t);
```

It takes the schema and the type, works out the size, and records both in the built device strategy, where the host finds them. The build fails if the type is larger than 128 bytes or the schema is zero.

The parameters are read with `hfb_execution_read()`, which copies them into a variable of the device strategy's:

```c
int hfb_execution_read(void *out, uint32_t bytes, uint32_t schema);
```

It returns 1 when it copied the parameters, and 0 when there are none, or when their schema or size isn't what the device strategy asked for. Read them once, at the start of `main()`, and keep them in a global; they don't change while the execution runs. Then check that the values make sense before using them, even though the host is expected to have checked them already:

```c
static quote_params_t parameters;

int main(void)
{
    if (!hfb_execution_read(&parameters, sizeof(parameters), QUOTE_PARAMETER_SCHEMA) ||
        parameters.quantity == 0 || parameters.side > 1)
        return HFB_BAD_RECORD;         /* never trade on missing or bad values */
    ...
}
```

`hfb_execution_generation()` returns the number of the current execution, the same one that makes up the upper half of the device strategy's client IDs (see [FPGA Strategies > Sending Orders > Sending an Order](../fpga-strategies/sending-orders.md#sending-an-order)). Printing it along with the parameters, once at startup, makes the device strategy's log easy to match with what the host sent.

## In the Host Application

The host fills in the `parameters` member of the execution's configuration (see [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md)): the schema, and the bytes themselves.

```cpp
#include "../shared/quote_params.h"

quote_params_t params{2, 25, 1, 0, 100000};

hfb::FpgaConfiguration execution;
execution.instruments = {{"WDOV26", hfb::FpgaBook | hfb::FpgaTrade}};
execution.command_budget = 20;
execution.parameters.schema = QUOTE_PARAMETER_SCHEMA;
execution.parameters.bytes.resize(sizeof(params));
encode(params, execution.parameters.bytes.data());
worker->fpga_configure(execution);
```

The bytes are copied into the device strategy's memory as they are, and the RISC-V CPU reads them as little-endian. The host is little-endian too, so copying the struct with `memcpy` would work, but writing each field out explicitly keeps working if the struct ever changes in a way that would make a plain copy wrong:

```cpp
static void encode(const quote_params_t &p, uint8_t *out)
{
    const uint32_t words[] = {p.quantity, p.min_top_quantity, p.offset_ticks,
                              p.side, p.hold_us};
    for (unsigned n = 0; n < 5; ++n)
        for (unsigned b = 0; b < 4; ++b)
            out[4 * n + b] = uint8_t(words[n] >> (8 * b));
}
```

## When They Don't Match

Before it prepares an execution, the host compares the schema and the size it was given with the ones the device strategy declared. A device strategy that declares no parameters counts as schema 0 and size 0, and so does a configuration without any. If the two don't match exactly, the configuration is rejected, and the status's `reason` says why. In particular:

- a device strategy that declares parameters can't be run without them;
- parameters can't be sent to a device strategy that doesn't declare any;
- a host application and a device strategy built with different versions of the parameters, and so different schemas, can't run together.

## What Parameters Can't Do

Parameters only reach the device strategy's own logic. They don't change the risk limits, which come from the session and the worker (see [Host Applications > Running a Device Strategy > Risk Limits](../host-applications/fpga-control.md#risk-limits)), and the hardware enforces those whatever the parameters say. Making a device strategy accept larger orders takes larger limits on the host side, not larger parameters.

Changing which parameters exist, or what they mean, takes a new schema and rebuilding both programs.
