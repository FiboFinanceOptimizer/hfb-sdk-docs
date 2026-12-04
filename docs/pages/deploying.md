# Deploying a Strategy

## Starting a New Strategy

A strategy lives in its own directory, with its entry point in a file named `strategy.c`. Every `.c` and `.S` file in that directory is compiled into the strategy. To start from one of the SDK's examples instead of an empty file, copy it with `scripts/create-strategy`:

```bash
./scripts/create-strategy my_strategy --template minimal_events
```

The available templates are `minimal_polling` (the default), `minimal_events`, `longshort_polling` and `longshort_events`. The destination must not exist yet; nothing is ever overwritten.

## Step 1: `strategy-build`

Run `./bin/strategy-build [your_strategy's_dir]`. This will compile the strategy for the softcore RISC-V CPU, prepare the hex memory layout for instruction and data memory, generate metadata and the `strategy.cfg` file which will be used to load the strategy. After running it, the output should look like:

```console
everton@fpga-a4:~/HFB_SDK$ ./bin/strategy-build examples/quote/
HFB_SDK [1/6] Verificando integridade do SDK e da toolchain... (0.0s)
HFB_SDK [2/6] Compilando e linkando a estrategia RV32IM... (3.0s)
HFB_SDK [3/6] Gerando imagens e configuracao do firmware... (3.4s)
PASS strategy image: 1538 code words, 54 data words, entry=0
HFB_SDK [4/6] Gerando o disassembly... (3.4s)
HFB_SDK [5/6] Publicando o pacote... (3.4s)
HFB_SDK [6/6] Build concluido (3.4s)
HFB_SDK package: /home/everton/HFB_SDK/examples/quote/build/strategy.cfg
```

The last line of output should display the path to the built strategy's `.cfg`. Make sure to save it for later.

`strategy-build` also accepts a few options:

| Option | Meaning |
|---|---|
| `-o DIR`, `--output DIR` | write the package to `DIR` instead of the strategy's `build/` directory |
| `-D NAME[=VALUE]` | define a preprocessor macro, as with `gcc -D`; can be repeated |
| `--validate-host` | add a step that checks the generated `strategy.cfg` with the bundled host shell, offline and without touching the FPGA. It needs the XRT version the SDK was built for (2.13), so it only works on the deployment machine |

`-D` is a convenient way to try different strategy parameters without editing the source, provided the parameters are wrapped in `#ifndef` (as in `examples/quote/quote_state.h`):

```bash
./bin/strategy-build examples/quote -D QUOTE_SIZE=2 --validate-host
```

A failed build removes the previous `strategy.cfg` from the output directory, so a stale package can't be loaded by mistake.

## Step 2 (optional, depends on environment): Initialize PCAP replayer and exchange simulator

First, run the pcap replayer with `sudo ./scripts/tcpreplay_marketdata.sh`. At this point, you may run Wireshark to verify whether the packets being replayed are indeed being received by the NIC.

Then, run the exchange simulator: `./simulator/hfboesimSample`. Once it is running, you may inspect its logs in real time by running `tail -f hfboesim.log`. You should see log messages on attempts to read the snapshot feed.

## Step 3: Running the `aat_shell`, setting up execution and enabling the strategy

`aat_shell` is an executable capable of setting the multiple configs (networking, runtime, and logging properties, among others) that need to be set in order for the bitstream and the soft-core strategy to work. When executing it, it is recommended to pass in a few command line arguments directly, though they can be set via shell commands.

```bash
./bin/aat_shell_exe -d 1 -i config apply [HFB_SDK_DIR]/config/hfb.cfg
```

!!! note
    The `config/hfb.cfg` file is *not* the `.cfg` file generated in the `strategy-build` step, though they both contain commands that will be inputted in the shell automatically for you.

`-d` is the index of the FPGA device that will receive the bitstream. For LSC's `a4` machine, use `-d 1`.

Once this is done, a sequence of commands needs to run before enabling the strategy:

1. `strategy load [PATH_TO_STRATEGY_CFG]`. This is the `.cfg` path from the `strategy-build` step. Upon running this, the shell should print the instruments the strategy operates on.
2. `marketdata prepare`
3. `strategy prepare flat-confirmed`. This command will make the strategy state follow the sequence below (you may inspect it by running `strategy status`):
   `marketdata_prepared` → `waiting_definition` → `waiting_snapshot` → `waiting_connection`
4. `strategy connect`. After successful connection, status should be `waiting_enable`.
5. Finally, `strategy enable`. After successful enabling, status should be `running_rv32i`.

At this point, you may check the logs of whatever exchange environment you're using to verify that orders are indeed coming in. If you're running `hfboesim`, `hfboesim.log` will start to display trade and keep-alive messages.
