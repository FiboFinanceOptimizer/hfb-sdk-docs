# Configuration Files

A host application can be configured entirely in code, as described in [Host Applications > Introduction](../host-applications/intro.md). Some of the configuration, though, belongs to the machine rather than to any one program, and some teams prefer to keep the whole session in a file. The SDK reads both from text files with the same format.

## The Format

A configuration file is a list of commands, one per line. Most are `config set` followed by a name and a value; a few groups of settings have commands of their own:

```text
# Lines starting with # are comments.
[network]
config set udp_ip 10.252.205.83
config set netmask 255.255.255.192
config ethernet 0 rxCutThrough no
```

Lines in brackets, like `[network]`, start a section. Sections only group the commands, with one exception: a section called `[hw]` only applies when running on the real card, and one called `[hw_emu]` only under emulation. Each section may appear once.

Every file starts with a `[general]` section saying which version of the format it uses and what kind of file it is:

```text
[general]
config set version 1
config set profile infrastructure
```

## The Machine's Network: `config/hfb.cfg`

The SDK keeps the network settings of the machine's card in `config/hfb.cfg`, in the SDK's directory. They are the same for every program running on that machine, so this file is usually edited once, when the machine is set up:

```text
[network]
config set udp_ip 10.252.205.83
config set tcp_ip 10.252.205.85
config set netmask 255.255.255.192
config set gateway 10.252.205.65
config set udp_mac auto
config set tcp_mac auto
config set oe_mac auto
config set igmp yes
config ethernet 0 rxCutThrough no
config ethernet 0 txFIFOThreshold 1
```

| Command | Meaning |
|---|---|
| `config set udp_ip`, `config set tcp_ip` | IP addresses of the card's market data (UDP) and Order Entry (TCP) ports |
| `config set netmask`, `config set gateway` | the network the card's ports are on |
| `config set udp_mac`, `tcp_mac`, `oe_mac` | MAC addresses, or `auto` to find them on the network |
| `config set igmp` | `yes` to join multicast groups with IGMP |
| `config ethernet N rxCutThrough`, `config ethernet N txFIFOThreshold` | tuning of the card's Ethernet port `N`, 0 to 3 |

A host application reads it with `hfb::load_network_config()`, which returns an `hfb::NetworkConfig` ready to go into the session's `network` member. Only the network settings are read; anything else in the file is ignored.

## A Whole Session in a File

The whole session can also be written as a file, with a `profile infrastructure` and one section for each part of the session. `config/session.example.cfg` in the SDK is a complete example. Each command corresponds to a field of `hfb::ApplicationConfig`:

| Command | Field |
|---|---|
| `config marketdata ID definition GROUP PORT INTERFACE` (and `snapshot`, `incremental`) | `marketdata[ID]` |
| `config set oe_ip`, `config set oe_port` | `orderentry.address`, `orderentry.port` |
| `config orderentry account`, `sessionID`, `sessionVersion`, `password` | `orderentry.account`, `session_id`, `session_version`, `password` |
| `config orderentry senderLocation`, `enteringTrader`, `enteringFirm` | `orderentry.sender_location`, `entering_trader`, `entering_firm` |
| `config orderentry clientAppName`, `clientAppVersion` | `orderentry.client_app_name`, `client_app_version` |
| `config orderentry keepAliveInterval`, `cancelOnDisconnectType`, `codTimeoutWindow` | `orderentry.keepalive_ms`, `cancel_on_disconnect_type`, `cod_timeout_window_ms` |
| `config orderentry reconnectAttempts`, `reconnectBackoffMs` | `orderentry.reconnect_attempts`, `reconnect_backoff_ms` |
| `config instrument SYMBOL trade` (or `book\|trade`) | an entry of `instruments` that can be traded |
| `config instrument SYMBOL book` | an entry of `instruments` that can only be watched |
| `config set risk_max_quantity`, `risk_max_orders`, `risk_min_price`, `risk_max_price`, `risk_max_notional` | `risk.max_quantity`, `max_commands`, `min_price`, `max_price`, `max_notional` |
| `config set log_directory`, `log_level`, `handshake_timeout_ms`, `latency_total`, ... | the `runtime` field of the same name |

To keep the password out of the file, `config set credentials_env NAME` reads it from the environment variable `NAME` instead, when the file is read. A file may use one or the other, not both.

!!! note
    In the file, `book` and `book|trade` are permissions, not choices for the device strategy. Which instruments the device strategy follows or trades is always chosen when it is run (see [Host Applications > Running a Device Strategy](../host-applications/fpga-control.md)).

### Reading a Session from a File

`hfb::load_config()` reads a session file and returns an `hfb::ApplicationConfig`. It only reads and checks the file; it doesn't touch the card or open any connection. The result can be changed in code before being handed to `configure()`, which makes it easy to keep defaults in the file and override a few of them:

```cpp
auto config = hfb::load_config("my_session.cfg");
config.orderentry.address = "10.245.68.66";   // only for this run; the file isn't changed
app.configure(config);
```

There is a second way: skip `configure()` and set `RuntimeOptions::config` to the file's path instead, so that `start()` reads it. The file must then contain `config set host_configured yes`. The two ways can't be mixed: a host application that calls `configure()` and also sets `RuntimeOptions::config` makes `start()` throw.

### What a Session File Can't Do

The command language is older than the host application API, and not everything it accepts has a meaning for a host application. In particular:

- commands that act on the card, like `download` (which loads a bitstream) and everything in a `[startup]` section, are checked but never run when a host application reads the file; the bitstream and the device strategy always come from `RuntimeOptions`;
- some older settings are accepted without having any effect;
- there is no way to save an `ApplicationConfig` back to a file.

Workers, their limits, and everything about running the device strategy only exist in code.
