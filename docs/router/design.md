# Router design

[Documents](../README.md) / [Router](README.md) / Router design

This page is the specification of the connection between an OpenWrt router and a VPN node. It tells what `vpnb` changes on the router, and how the traffic goes through the tunnel.

## Table of contents

- [Design goals](#design-goals)
- [Parts](#parts)
- [How `vpnb` runs a function on the router](#how-vpnb-runs-a-function-on-the-router)
  - [Functions of the script](#functions-of-the-script)
- [Path of a packet](#path-of-a-packet)
  - [Routing rules](#routing-rules)
  - [DNS](#dns)
- [Connection settings](#connection-settings)
- [Connect sequence](#connect-sequence)
- [States](#states)
  - [The service `vpnb`](#the-service-vpnb)
- [Files and settings](#files-and-settings)
  - [On the router](#on-the-router)
  - [In the project](#in-the-project)
- [Operations on a node](#operations-on-a-node)
- [Security](#security)
- [Protection of the router software](#protection-of-the-router-software)
- [Known limits](#known-limits)
- [Tests](#tests)
- [Related pages](#related-pages)

## Design goals

1. Send all LAN traffic through the node, or send none. Traffic must not go around the tunnel.
2. Do not damage the software of the router manufacturer.
3. Make all changes removable. All names start with `vpnb`.
4. Let the user disconnect the router at any time.
5. Keep the tunnel operational without a computer.

## Parts

```mermaid
flowchart LR
  subgraph pc [Computer of the user]
    D[Dashboard or command] --> O[operations/router.py]
    O --> P[router/profile.py]
    O --> S[router/ssh.py]
    F[(.workspace/router)] --- O
  end
  subgraph r [OpenWrt router]
    SH[router.sh] --> U[uci: network and firewall]
    SH --> SW[strongSwan]
    SV[Service vpnb] --> SH2["/etc/vpnb/router.sh watch"]
    SH2 --> SW
  end
  S -->|SSH: script and function| SH
  P -->|VPN profile| N[VPN node]
  SW ==>|IPsec| N
```

| File | Function |
|---|---|
| `operations/router.py` | The operations: set up, configure, connect, disconnect, remove and show the status |
| `router/config.py` | The files of the router in the workspace |
| `router/profile.py` | Reads the `.mobileconfig` profile of the node, and makes the strongSwan connection |
| `router/ssh.py` | The host keys, the SSH key and the SSH session |
| `router/router.sh` | The part that runs on the router |
| `dashboard/router_dialog.py` | The dialog that sets up the router |

## How `vpnb` runs a function on the router

`vpnb` sends the full script `router.sh` through the input of SSH. The last line calls one or more functions:

```text
<contents of router.sh>
{ cmd_install_script '<script>' && cmd_connect vpnb-my-nodes-sandbox-aws-us-east-1-3fa9c1d2; } </dev/null
```

Thus, the router always runs the script of the `vpnb` release that the user has. Only the service uses the copy in `/etc/vpnb/router.sh`.

In Python, one call is a list with the function name and its arguments:

```python
shell.run(
    ["cmd_install_script", router_script()],
    ["cmd_connect", node_name(project, target)],
    show=True,
)
```

| Method of `RouterShell` | Use |
|---|---|
| `run` | Runs functions with the SSH key of the project. With `show=True`, it shows each line immediately. |
| `read_file` | Runs a function that prints a binary file, for example the backup |
| `run_with_password` | Signs in with the root password. Use it only to install the SSH key. |

A function reports an error with `fail`. It prints `ERROR: <message>`, and `vpnb` shows the message to the user.

### Functions of the script

| Function | Effect |
|---|---|
| `cmd_status` | Prints the system, the missing packages, the active node and the configured nodes |
| `cmd_check` | Examines each part of an active connection |
| `cmd_backup` | Prints a backup of the configuration |
| `cmd_add_key` | Installs the SSH key of the project |
| `cmd_packages` | Installs the missing packages |
| `cmd_setup` | Makes the network interface, the firewall zone and the service |
| `cmd_install_script` | Saves the copy of the script for the service |
| `cmd_restart` | Restarts the router |
| `cmd_configure` | Saves the connection and the keys of one node |
| `cmd_connect`, `cmd_disconnect` | Connects the LAN to a node, or disconnects it |
| `cmd_forget` | Removes the configuration of nodes |
| `cmd_remove` | Removes all that `vpnb` added, but not the packages |
| `cmd_watch` | The loop of the service |

The shell of OpenWrt is BusyBox ash. Do not use Bash syntax in `router.sh`.

## Path of a packet

```mermaid
flowchart TB
  C[LAN device] --> R500{Rule 500<br/>Is it a local network?}
  R500 -->|Yes| MAIN[Table main<br/>normal route]
  R500 -->|No| R501{Rule 501<br/>Does table 7667<br/>have a route?}
  R501 -->|Yes| DEV[vpnb0<br/>XFRM interface]
  R501 -->|No| R502[Rule 502<br/>unreachable]
  DEV --> NAT[Firewall zone vpnb<br/>source NAT to the tunnel address]
  NAT --> ESP[strongSwan encrypts the packet]
  ESP --> N[VPN node]
```

Rule 502 is the protection. If there is no tunnel, the router rejects the packet. Thus, the packet cannot go to the internet without encryption.

### Routing rules

| Priority | Packets | Result | When it exists |
|---|---|---|---|
| 498 | To the DNS server, from the router | Table 7667 | Only during the DNS test |
| 499 | From the router, through `vpnb0` | Table 7667 | After the setup |
| 500 | From the LAN, IPv4 and IPv6 | Table `main`, without its default route | While connected |
| 501 | From the LAN, IPv4 | Table 7667 | While connected |
| 502 | From the LAN, IPv4 and IPv6 | `unreachable` | While connected |

Table 7667 contains one route: `default dev vpnb0`. Linux deletes this route together with the last address of `vpnb0`, when a tunnel stops. Thus, each start of a tunnel adds the route again, in the `updown` script, in `add_route` and in the service.

> **Caution:** Do not use a `ping` from the router as proof that the LAN has a connection. A `ping` through `vpnb0` also operates without the route in table 7667.

### DNS

The firewall redirect `vpnb-dns` sends the IPv4 DNS queries of the LAN to the DNS server of the node. The rule `vpnb-dns6` rejects IPv6 DNS queries, because the router would answer them without the tunnel.

If the DNS server of the node does not answer, the LAN uses `1.1.1.1` through the tunnel.

## Connection settings

`router/profile.py` makes one file for each node from its VPN profile. This is the important part:

```text
connections {
  <name> {
    version = 2
    remote_addrs = <address of the node>
    vips = 0.0.0.0              # The node selects the address of the tunnel.
    encap = yes
    dpd_delay = 30s
    keyingtries = 1             # The service tries again. strongSwan does not.
    if_id_in = 30317            # The same ID as the interface vpnb0.
    if_id_out = 30317
    children {
      <name> {
        remote_ts = 0.0.0.0/0
        updown = /etc/vpnb/updown
      }
    }
  }
}
```

- The proposals must agree with `configure_strongswan` in the node image.
- The interface ID must agree with `INTERFACE_ID` in `router.sh`.
- The maximum packet size of `vpnb0` is 1400 bytes.

The name of a connection is `vpnb-<text>-<hash>`. The text is a maximum of 40 characters from the project, node type, cloud and region. The hash makes the name unique.

## Connect sequence

```mermaid
sequenceDiagram
  participant V as vpnb
  participant R as router.sh
  participant S as strongSwan
  participant N as Node

  V->>V: examine the router, the address and the state of the node
  V->>R: cmd_install_script, cmd_connect
  R->>R: stop the service
  R->>S: stop the previous tunnel, if there is one
  R->>S: load the connections and start the tunnel
  S->>N: IKEv2 with the certificate of the VPN user
  N-->>S: tunnel address and DNS server
  S->>R: updown script sets the address and the route
  R->>N: ping through the tunnel
  R->>R: save the active node
  R->>N: DNS test
  R->>R: add rules 500 to 502 and the DNS redirect
  R->>R: start the service
  R-->>V: the LAN now uses the VPN
```

If a step fails, the router disconnects, and the LAN uses the normal connection. When the router changes from one node to a different node, the rules for the LAN stay. Thus, no traffic goes around the tunnel during the change.

The script ignores the end of the SSH session. Thus, it completes a change also if the user closes `vpnb`.

## States

```mermaid
stateDiagram-v2
  [*] --> NotComplete: first sign-in
  state "setup not complete" as NotComplete
  state "restart necessary" as Restart
  state "ready" as Ready
  state "connected" as Connected
  state "tunnel down" as Down
  NotComplete --> Restart: new packages
  NotComplete --> Ready: cmd_setup
  Restart --> Ready: restart and cmd_setup
  Ready --> Connected: cmd_connect
  Connected --> Down: the node does not answer
  Down --> Connected: the service starts the tunnel
  Connected --> Ready: cmd_disconnect
  Down --> Ready: cmd_disconnect
```

These states show that `vpnb` cannot use the router:

| State | Cause |
|---|---|
| `not supported` | The router does not use OpenWrt, or the SSH user is not `root` |
| `not reachable` | There is no answer from the address |
| `sign-in failed` | The router does not accept the SSH key, or the host key changed |

### The service `vpnb`

The service runs `cmd_watch` while the router is connected. Each 20 seconds, it examines the tunnel. If the tunnel is off, the service starts it. It also adds a missing route. The service starts automatically after a restart of the router.

## Files and settings

### On the router

| Item | Contents |
|---|---|
| `/etc/vpnb/active` | The name of the active node |
| `/etc/vpnb/nodes/<name>` | The label, address and user of a configured node |
| `/etc/vpnb/router.sh`, `/etc/vpnb/updown` | The script of the service, and the script that strongSwan runs |
| `/etc/vpnb/lan`, `/etc/vpnb/services` | The LAN name, and the services that were on before the setup |
| `/etc/swanctl/conf.d/vpnb-*.conf` | One connection for each node |
| `/etc/swanctl/x509`, `x509ca`, `private` | The certificate, CA and key of each node |
| `/etc/strongswan.d/vpnb.conf` | The options of strongSwan |
| `/etc/init.d/vpnb` | The service |
| `/var/run/vpnb` | The DNS server that the node gave |
| `network.vpnb0`, `network.vpnb_*` | The interface, the route and the rules |
| `firewall.vpnb`, `firewall.vpnb_*` | The zone, the forwarding and the DNS rules |

The router is the only source for the configured nodes and the active node. Thus, `vpnb` reads them from the router each time.

### In the project

| File in `.workspace/router` | Contents |
|---|---|
| `id_ed25519`, `id_ed25519.pub` | The SSH key of the project |
| `known_hosts` | The host key that the user accepted |
| `router.json` | The address, port and LAN of the router, and the nodes to remove later |
| `backup-<address>-<time>.tar.gz` | The configuration of the router before the first change |

## Operations on a node

An operation that changes a node can also affect the router. The computer that runs Terraform can be behind the tunnel. Thus, these functions of `operations/router.py` are necessary:

| Function | When | Effect |
|---|---|---|
| `release` | Before a stop, start, deploy or destroy | Disconnects the router if it uses this node, and waits for the normal internet connection |
| `forget` | After a destroy or a rebuild | Removes the configuration of the node from the router |

`forget` writes the node to `pending_removal` in `router.json` first. If the router does not answer, `vpnb` removes the node the next time that it reads the router status. A router problem shows a caution, but it does not stop the operation on the node.

## Security

- The user must accept the host key before the first sign-in. Then `StrictHostKeyChecking=yes` applies to each session.
- The root password goes to `ssh` in an environment variable, not in a command line. `vpnb` does not save it.
- Certificates and keys go through the input of SSH. Only `root` can read them on the router.
- `vpnb` ignores the SSH configuration of the user, with `-F /dev/null`.
- `read_profile` accepts only names without special characters, because they go into the strongSwan configuration.

## Protection of the router software

| Risk | Protection |
|---|---|
| An installation replaces a package of the manufacturer | `install_packages` simulates the installation. If a package would change, it stops. |
| There is not sufficient free space | 10 MB of free space is necessary |
| A different VPN is on | `require_no_other_vpn` stops the operation |
| The administration page does not operate after the setup | `vpnb` examines the page before and after the setup, and shows a caution |
| strongSwan changes the DNS settings of the router | The options send the DNS server to `/var/run/vpnb`, not to `/etc/resolv.conf` |
| The user cannot use `vpnb` | The user can run `cmd_disconnect` with SSH. See [Troubleshooting](../vpnb/troubleshooting.md#the-lan-has-no-internet-connection-and-you-cannot-use-vpnb). |

## Known limits

- The tunnel contains only IPv4. The router blocks IPv6 to the internet while it is connected.
- Only IPsec nodes are supported.
- Guest networks do not use the tunnel.
- A firmware update can delete the packages and `/etc/vpnb`. Then the user must set up the router again.

## Tests

| Test | Examines |
|---|---|
| `tests/test_router.py` | The operations and the profile, with a simulated router |
| `tests/test_dashboard_router.py` | The dialogs and actions in the dashboard |
| `tests/test_router_openwrt.py` | `router.sh` on real OpenWrt systems in Docker |

The OpenWrt test has no IPsec kernel modules. Thus, also test a real tunnel with a real router before a release. See [Development](../vpnb/development.md#do-the-tests).

## Related pages

- [Router user guide](user-guide.md)
- [Client VPN on the node](../node/client-vpn.md)
- [vpnb design](../vpnb/design.md)
- [Security](../architecture/security.md)
