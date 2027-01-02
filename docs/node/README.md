# VPN node

[Documents](../README.md) / VPN node

The VPN node is a Linux VM that operates as a VPN server, a router and a DNS server. This page gives an overview. The other pages in this folder contain the design of each service.

## Table of contents

- [Pages](#pages)
- [Services](#services)
- [Path of a packet](#path-of-a-packet)
- [Addresses and ports in the node](#addresses-and-ports-in-the-node)
- [Files on the node](#files-on-the-node)
- [Related pages](#related-pages)

## Pages

| Page | Contents |
|---|---|
| [Node configuration at the first start](startup.md) | The configuration file, the sequence of the scripts, and each subsequent start |
| [Network on the node](network.md) | Interfaces, routes, firewall, NAT and Docker |
| [Client VPN](client-vpn.md) | IPsec, OpenVPN and WireGuard for clients |
| [VPN gateway](vpn-gateway.md) | IPsec connections between two sites |
| [DNS on the node](dns.md) | DNSDist, PowerDNS and Pi-hole |
| [Services and scripts](services.md) | Web server, mail, users, data volume, automatic stop, and a list of all scripts |

## Services

```mermaid
flowchart TB
  CL[VPN clients] ==>|IPsec, OpenVPN or WireGuard| VPN
  ADM[Administrator] -->|SSH| SSH
  BR[Browser or vpnb] -->|HTTPS| WEB

  subgraph node [VPN node]
    VPN[VPN server]
    FW[nftables<br/>routing and NAT]
    DNS[DNSDist]
    PDNS[PowerDNS<br/>server and recursor]
    PH[Pi-hole<br/>in Docker]
    WEB[Apache<br/>VPN profiles]
    SSH[SSH server]
    DATA[(/data)]
  end

  VPN --> FW
  VPN -->|DNS queries| DNS
  DNS --> PDNS
  DNS --> PH
  WEB --> DATA
  VPN --> DATA
  PDNS --> DATA
  FW --> NET((Internet))
  FW --> LAN[Admin network]
  FW --> SITE[Other site]
```

## Path of a packet

A VPN client opens a website. This is the path of the packet on an IPsec node:

1. The packet arrives on UDP port 4500 of the DMZ interface.
2. strongSwan decrypts the packet. Its source address is now from the VPN network, for example `192.168.111.1`.
3. The `forward` chain of `mycs_filter` accepts the packet, because it came through IPsec.
4. The `forward` chain of `mycs_mangle` decreases the maximum packet size of a new TCP connection.
5. The `postrouting` chain of `mycs_nat` replaces the source address with the address of the node.
6. The packet goes to the internet.

The answer uses the same path in the opposite direction. [Network on the node](network.md) contains the rules.

## Addresses and ports in the node

`<admin_ip>` is the address of the admin interface. If there is no admin network, it is the address of the DMZ interface.

| Address | Service |
|---|---|
| `<dmz_ip>:80`, `<dmz_ip>:443` | Apache |
| `<dmz_ip>:500`, `<dmz_ip>:4500` | strongSwan |
| `<admin_ip>:53` | DNSDist |
| `<admin_ip>:5300` | PowerDNS recursor |
| `127.0.0.1:5300` | PowerDNS server |
| `127.0.0.1:5301` | Pi-hole |
| `<admin_ip>:8888` | PowerDNS API |
| `<admin_ip>:9080`, `<admin_ip>:9443` | Administration page of Pi-hole |
| `127.0.0.1:8080` | Static files of the web server |
| `127.0.0.1:9080` | API of `mycs-node`, only on a managed node |
| `127.0.0.1:9081` | Mesh network control, only on a managed node |
| `127.0.0.1:7505` | Management of OpenVPN |
| `2525` | Postfix |

See [Security](../architecture/security.md#open-ports) for the ports that the internet can use.

## Files on the node

| Path | Contents |
|---|---|
| `/etc/mycs/config.yml` | The configuration of the node |
| `/usr/local/lib/cloud-inceptor/` | The scripts from `image/scripts/config` |
| `/usr/local/etc/.*_installed` | One marker file for each completed script |
| `/data/` | The data volume, with all persistent data |
| `/var/log/init_instance.log`, `/var/log/configure_*.log` | The logs of the first start |

## Related pages

- [Architecture](../architecture/README.md)
- [Modules](../cloud/modules.md)
- [Image build](../image/build.md)
- [Security](../architecture/security.md)
