# Network on the node

[Documents](../README.md) / [VPN node](README.md) / Network on the node

This document tells how the node routes, filters and changes network traffic.

## Table of contents

- [Overview](#overview)
- [Interfaces](#interfaces)
- [Basic firewall rules](#basic-firewall-rules)
- [VPN clients](#vpn-clients)
- [Connections to other sites](#connections-to-other-sites)
  - [Sequence of the rules](#sequence-of-the-rules)
- [Docker](#docker)
- [Saved rules and subsequent starts](#saved-rules-and-subsequent-starts)
- [Problems](#problems)
  - [Examine the full network](#examine-the-full-network)
  - [The node cannot connect to an internal network of a different site](#the-node-cannot-connect-to-an-internal-network-of-a-different-site)
  - [VPN clients cannot connect to a different site, but the node can](#vpn-clients-cannot-connect-to-a-different-site-but-the-node-can)
  - [Docker stops forwarded traffic after a restart](#docker-stops-forwarded-traffic-after-a-restart)
  - [Internal computers cannot connect to the internet](#internal-computers-cannot-connect-to-the-internet)
  - [Write the network status to a file](#write-the-network-status-to-a-file)
  - [Read the logs](#read-the-logs)
- [Precautions](#precautions)
- [Related pages](#related-pages)

## Overview

The node is a Linux router. Clients connect to it with a VPN. It sends their
traffic to the internet, to the internal network, or to a different site.

```mermaid
flowchart TB
  subgraph clients [VPN clients]
    RW[Computers and routers]
  end

  subgraph bastion [VPN node]
    NET[configure_network<br/>nftables + forwarding]
    RWVPN[configure_openvpn /<br/>configure_strongswan /<br/>configure_wireguard]
    GW[configure_vpn_gateway<br/>IPsec to peers]
  end

  subgraph internal [Internal networks]
    LAN[LAN hosts]
  end

  subgraph external [External]
    INET[Internet]
    UPGW[Peer]
    REMOTE[Internal network of the other site]
  end

  RW -->|client VPN| RWVPN
  RWVPN --> NET
  LAN --> NET
  NET --> INET
  NET --> LAN
  GW --> UPGW
  UPGW --> REMOTE
  NET -->|transit| GW
```

Two sections of `/etc/mycs/config.yml` control the VPN connections. They do not
depend on each other:

| Section | Function | Document |
|---------|----------|----------|
| `vpn` | How clients connect to the node | [Client VPN](client-vpn.md) |
| `vpn_gateway` | How the node connects to other sites | [VPN gateway](vpn-gateway.md) |

These scripts configure the network:

| Script | Function |
|--------|----------|
| `configure_network` | Interfaces, routes, kernel configuration and basic firewall rules |
| `configure_openvpn`, `configure_strongswan`, `configure_wireguard` | Firewall rules for VPN clients |
| `configure_vpn_gateway`, `manage_vpn_gateway_peer` | Firewall rules for other sites |
| `configure_docker` | Rules that let Docker and the VPN operate together |

The shared functions are in `common`. Their names start with `network_`.

## Interfaces

```mermaid
flowchart LR
  INET[Internet]

  subgraph bastion [VPN node]
    DMZ[DMZ interface<br/>config_server_dmz_itf_ip]
    ADM[Admin interface<br/>config_server_admin_itf_ip]
  end

  LAN[Admin network]

  INET <--> DMZ
  ADM <--> LAN
```

| Interface | Function |
|-----------|----------|
| External (first) | Connects to the internet. The VPN servers listen on this interface. |
| Internal (second, optional) | Connects to the internal network |

`server.lan_interfaces` contains the interfaces, with a comma between them. Each
interface has these fields:

```
private_ip|interface_cidr|static_route_cidr|gateway|dhcp_start|dhcp_end
```

| Field | Function |
|-------|----------|
| `private_ip` | A fixed address. An empty field uses DHCP. `x` ignores the interface. |
| `interface_cidr` | The network of the interface |
| `static_route_cidr` | The destination of the route on this interface |
| `gateway` | The next router for this route |
| `dhcp_start`, `dhcp_end` | The addresses that the node supplies with DHCP. These fields are optional. |

The first interface is always the external interface.

If the node does NAT for the internal network, Terraform does not set the route
to the full internal network. Such a route can take the traffic that must go to a
different site.

## Basic firewall rules

`configure_network` enables IP forwarding and makes these `nftables` tables:

| Table | Chain | Function |
|-------|-------|----------|
| `inet mycs_filter` | `input` | Traffic to the node |
| `inet mycs_filter` | `forward` | Traffic through the node |
| `ip mycs_nat` | `postrouting` | NAT for traffic that goes out |
| `ip mycs_mangle` | `forward` | Maximum packet size for IPsec |

All chains accept a packet that has no rule. Thus, the node does not block unknown traffic. The cloud firewall does this. See [Open ports](../architecture/security.md#open-ports).

The basic rules do these functions:

1. They accept the packets of connections that exist.
2. They discard packets that are not correct.
3. They let the internal networks connect to the internet and to each other.
4. They replace the source address of traffic to the internet (NAT).

For example, for one internal network:

```nft
insert rule ip mycs_nat postrouting oifname "ens3" ip saddr 172.20.64.128/26 masquerade
insert rule inet mycs_filter forward iifname "ens4" oifname "ens3" ip saddr 172.20.64.128/26 ct state new accept
```

## VPN clients

Each VPN script adds rules for its VPN type.

| VPN | Port on the external interface | Traffic of the clients |
|-----|--------------------------------|------------------------|
| OpenVPN | The configured port, UDP or TCP | Interface `tun0` |
| WireGuard | The configured port, UDP | Interface `wg0` |
| IPsec | UDP 500 and 4500 | Packets with an IPsec policy |

The rules send the client traffic to the internet with NAT, and to the internal
network. For IPsec, a rule also decreases the maximum packet size:

```nft
add rule ip mycs_mangle forward ipsec in ip saddr $vpn_subnet oifname $dmz \
  tcp flags syn,rst tcp option maxseg size 1361-1536 tcp option maxseg size set 1360
```

## Connections to other sites

The table `inet mycs_vpn_gateway` contains the rules for other sites. The function
`vpn_gateway_regenerate_nft` makes the table from the peer files.

```mermaid
flowchart LR
  SRC[Source CIDR]
  FWD[mycs_vpn_gateway forward]
  NAT[NAT bypass or peer SNAT]
  XFRM[IPsec policy]
  ESP[ESP to peer]

  SRC --> FWD --> NAT --> XFRM --> ESP
```

IPsec accepts only packets with the correct source and destination addresses.
Thus, NAT must not change these packets, or must change them to the correct
address. The rules for this are at the start of the `postrouting` chain, before
the usual NAT rule. See
[Firewall and NAT rules](vpn-gateway.md#firewall-and-nat-rules).

strongSwan puts its routes in table 220. The node has a rule that uses this table.

### Sequence of the rules

```
1. network_nft_init (configure_network)
2. LAN loop in configure_network — masquerade + inter-LAN forward
3. network_nft_save (configure_network)
4. network_apply_roadwarrior_vpn_nft (configure_openvpn / strongswan / wireguard)
5. vpn_gateway_regenerate_nft (configure_vpn_gateway / manage_vpn_gateway_peer)
6. network_nft_save after each VPN script
```

## Docker

Docker makes its own firewall rules. These rules discard all forwarded traffic
that Docker does not know. Thus, Docker can stop the VPN traffic.

To prevent this, the node adds rules to the `DOCKER-USER` chain. The rules accept
the traffic of the VPN clients, the internal networks and the other sites.

| Component | Function |
|-----------|----------|
| `boot_docker_pihole` | Starts Docker and Pi-hole, and then adds the rules |
| `apply_docker_user_forward` | Adds the rules. You can run it more than one time. |
| `docker.service.d/cloud-inceptor-forward.conf` | Adds the rules when Docker starts |

The sequence is important. The basic firewall rules must be ready before Docker
starts. The `DOCKER-USER` rules must be the last step, because Pi-hole can make the
Docker chains again.

## Saved rules and subsequent starts

| Path | Contents |
|------|----------|
| `/etc/netplan/99-bastion-network-config.yaml` | The interfaces |
| `/data/network/etc/nftables.conf` | The basic rules and the rules for VPN clients |
| `/data/network/etc/vpn-gateway-peers.nft` | The rules for other sites |

At each start, `rc.local` loads the saved rules. The scripts do not calculate them
again. The `DOCKER-USER` rules are not saved. The node adds them at each start.

The rules are on the data volume. Thus, a new VM with an old data volume can have
old rules. `configure_network` always makes the basic rules again before it saves
them.

## Problems

Run these commands as `root`.

### Examine the full network

```bash
echo "=== $(hostname) $(date -u) ==="

echo "--- strongswan ---"
systemctl is-active strongswan
ls -la /var/run/charon.vici

echo "--- peers ---"
manage_vpn_gateway_peer list
grep -E 'local_ts|remote_ts' /data/strongswan/etc/conf.d/peer-*.conf

echo "--- swanctl ---"
swanctl --list-conns | grep -E 'vpn-gateway|net:'
swanctl --list-sas

echo "--- routing ---"
ip route | grep -E '172\.(16|20)|default'
ip rule list
ip route show table 220 2>/dev/null

echo "--- nft NAT bypass ---"
nft -a list chain ip mycs_nat postrouting | grep -E 'vpn-gateway|172\.|192\.168' | head -15
nft list table inet mycs_vpn_gateway 2>/dev/null | head -30

echo "--- reachability ---"
ping -c1 -W2 <local_dmz_ip> >/dev/null && echo "DMZ ok" || echo "DMZ fail"
ping -I <admin_ip> -c2 -W2 <remote_jumpbox_ip>

echo "--- charon log ---"
journalctl -u strongswan -n 40 --no-pager
```

Replace the names in angle brackets with your addresses.

### The node cannot connect to an internal network of a different site

Look for these causes in this sequence:

1. **The source address is not correct.** Use the internal address of the node:

   ```bash
   ping -I <internal_ip> -c2 <remote_ip>
   ```

2. **A different route takes the traffic.** Look for a route to a large network on
   the internal interface. The command `manage_vpn_gateway_peer apply` removes it:

   ```bash
   ip route show dev <internal_interface>
   ```

3. **NAT changes the packets.** The `vpn-gateway` rules must come before the
   `masquerade` rules:

   ```bash
   nft -a list chain ip mycs_nat postrouting | head -20
   ```

4. **The strongSwan routes are not in use.** The output must show
   `from all lookup 220`:

   ```bash
   ip rule list | grep 220
   ```

If you corrected a problem, or if there is no connection, apply the peers again:

```bash
sudo manage_vpn_gateway_peer apply
swanctl --list-sas
```

### VPN clients cannot connect to a different site, but the node can

The connection does not include the network of the VPN clients. See
[VPN clients and other sites](vpn-gateway.md#vpn-clients-and-other-sites).

### Docker stops forwarded traffic after a restart

```bash
iptables -S DOCKER-USER
sudo /usr/local/lib/cloud-inceptor/apply_docker_user_forward
```

### Internal computers cannot connect to the internet

The saved firewall rules are possibly incomplete. Configure the network again:

```bash
sudo rm -f /usr/local/etc/.network_installed
sudo /usr/local/lib/cloud-inceptor/configure_network
sudo manage_vpn_gateway_peer apply   # if site-to-site VPN is enabled
```

### Write the network status to a file

```bash
sudo /usr/local/lib/cloud-inceptor/network_dump /tmp/netdump.txt success
less /tmp/netdump.txt
cat /var/log/network-configuration.dump
```

### Read the logs

```bash
sudo tail -100 /var/log/configure_network.log
sudo nft list ruleset | less
ip -4 addr; ip route; ip rule list
```

## Precautions

- Do not use the same addresses for the VPN clients, the internal network and
  other sites.
- Do not start the standard `nftables.service`. The node loads its own rules.
- Run `swanctl` as `root`. Other users get a permission error.

## Related pages

- [Client VPN](client-vpn.md)
- [VPN gateway](vpn-gateway.md)
- [DNS on the node](dns.md)
- [Security](../architecture/security.md)
