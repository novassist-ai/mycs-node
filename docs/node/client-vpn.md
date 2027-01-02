# Client VPN

[Documents](../README.md) / [VPN node](README.md) / Client VPN

This document tells how clients connect to the node with a VPN. For connections
between two sites, see [VPN gateway](vpn-gateway.md).

## Table of contents

- [VPN types](#vpn-types)
- [Configuration](#configuration)
- [OpenVPN](#openvpn)
  - [Traffic masking](#traffic-masking)
- [IPsec](#ipsec)
- [WireGuard](#wireguard)
- [Users](#users)
- [Automatic stop](#automatic-stop)
- [Problems](#problems)
  - [An IPsec client cannot connect](#an-ipsec-client-cannot-connect)
  - [A client connects but cannot find the internal network](#a-client-connects-but-cannot-find-the-internal-network)
  - [Identify the connection](#identify-the-connection)
  - [Configure IPsec again](#configure-ipsec-again)
  - [Read the logs](#read-the-logs)
- [Related pages](#related-pages)

## VPN types

A node has one VPN type for its clients. `vpn.type` in `/etc/mycs/config.yml` sets
the type.

| `vpn.type` | Script | `TF_VAR_vpn_type` | `vpnb` |
|------------|--------|-------------------|--------|
| `ipsec` | `configure_strongswan` | `ipsec` | Supported |
| `openvpn` | `configure_openvpn` | `ovpn` | Supported |
| `wireguard` | `configure_wireguard` | `wg` | Not supported |

The recipes and the configuration file use different names. In `build-vars.sh`,
always use the `TF_VAR_vpn_type` name.

Each script configures the server, starts the service and adds the firewall rules.
See [Firewall rules for VPN clients](network.md#vpn-clients).

## Configuration

The `vpn` section of `/etc/mycs/config.yml`:

| Value | Function |
|-------|----------|
| `type` | The VPN type |
| `subnet`, `netmask` | The network for the client addresses |
| `restricted_subnet` | The part of the network that must use the [DNS filter](dns.md#path-of-a-query) |
| `tunnel_client_traffic` | `yes` sends all client traffic through the VPN |
| `server_domain` | The internal domain |
| `server_description` | The name of the client configuration files |
| `users` | The users, in the form `user\|password` |
| `idle_action` | `shutdown` stops a node that has no clients |
| `openvpn.port`, `openvpn.protocol` | The OpenVPN port, and `udp` or `tcp` |
| `ipsec.support_legacy_clients` | `true` makes certificate files that macOS can read |
| `wireguard.*` | The WireGuard interface, address and port |
| `tunnel_vpn.port_start`, `tunnel_vpn.port_end` | The ports of the servers that hide VPN traffic |
| `vpn_cert.*` | The data for the certificates |

## OpenVPN

- The configuration and the certificates are in `/data/openvpn/`.
  `/etc/openvpn` is a link to this directory.
- The interface is `tun0`.
- The server sends the routes of the internal networks to the clients.
- The clients identify themselves with a certificate, a user name and a password.
- If `tunnel_vpn` is configured, the node also starts the servers that hide the VPN traffic. The script `client_tunnel` starts the tunnel on the client.

### Traffic masking

Some networks block OpenVPN. The masking servers put the OpenVPN packets in a different type of traffic. At the first start, the node selects four ports between `port_start` and `port_end`.

| `vpnb start-tunnel -t` | Server on the node | OpenVPN protocol |
|---|---|---|
| `udp_over_tcp` | `udp2raw`, in packets that look like TCP | UDP |
| `udp_over_udp` | `udp2raw`, in UDP packets | UDP |
| `udp_over_icmp` | `udp2raw`, in ICMP packets | UDP |
| `udp_over_udp_with_fec` | `udp-speeder`, which also repairs lost packets | UDP |
| `tcp_over_udp_with_fec` | `kcptun`, which also repairs lost packets | TCP |

## IPsec

The node uses strongSwan with IKEv2. It uses the `swanctl` configuration. It does
not use the old `ipsec.conf` files.

| Path | Contents |
|------|----------|
| `/data/strongswan/etc/swanctl.conf` | The configuration |
| `/data/strongswan/etc/conf.d/` | The configuration for other sites |
| `/data/strongswan/etc/serverinfo` | Data for the user scripts |
| `/data/strongswan/x509ca/`, `x509/`, `private/` | The certificates and keys |
| `/etc/swanctl/` | A copy that strongSwan reads |

The connection has the name `ikev2-eap-tls`. This is an old name, because the connection does not use EAP. The server and the clients identify themselves with certificates. The certificate authority (CA) of the node signs the client certificates.

```mermaid
sequenceDiagram
  participant C as VPN client
  participant S as strongSwan
  participant F as nftables
  participant I as Internet

  C->>S: IKEv2, UDP 500, and then UDP 4500
  S-->>C: server certificate
  C->>S: client certificate, signed by the CA of the node
  S-->>C: address from the VPN network, and the DNS server
  Note over C,S: The tunnel is ready
  C->>S: encrypted packets
  S->>F: packets with a VPN address
  F->>I: packets with the address of the node
  I-->>C: answer, on the same path
```

This is the important part of `swanctl.conf`. The function `write_roadwarrior_swanctl_conf` in `configure_strongswan` makes it:

```text
connections {
  ikev2-eap-tls {
    version = 2
    encap = yes                  # Always use UDP 4500. Some networks block ESP.
    unique = never               # One user can have more than one connection.
    pools = roadwarrior
    proposals = aes256gcm16-prfsha256-ecp521,...
    remote {
      auth = pubkey
      cacerts = bastion_ca.pem   # Accept only the certificates of this node.
    }
    children {
      net {
        local_ts = 0.0.0.0/0, ::/0
        esp_proposals = aes256gcm16-ecp521,...
      }
    }
  }
}
```

The proposals select the encryption. The clients must offer one of them. If you change them, also change `create_ipsecvpn_user` and the [router connection](../router/design.md#connection-settings).

If you change the configuration in `/data/strongswan/etc`, copy it and load it again:

```bash
sudo rsync -a /data/strongswan/etc/conf.d/ /etc/swanctl/conf.d/
sudo install -m 600 /data/strongswan/etc/swanctl.conf /etc/swanctl/swanctl.conf
sudo swanctl --load-all --noprompt
```

## WireGuard

The interface is `wg0`. The script `set-wireguard-peer` adds or deletes a peer.

`vpnb` does not deploy WireGuard nodes. Other MyCS clients configure WireGuard
through the API of the node.

## Users

The scripts make the users in `vpn.users` at the first start. To make or delete a
user later, connect to the node with SSH. Then run these commands as `root`.

For IPsec:

```bash
create_vpn_user <user> <password> [ssh_public_key] [legacy|modern]
delete_vpn_user <user>
```

- `legacy` makes a certificate file that macOS can read. This is the default.
- `modern` uses the encryption of OpenSSL 3.

For OpenVPN:

```bash
create_vpn_user <user> <password> [ssh_public_key]
delete_vpn_user <user>
```

> **Caution:** For OpenVPN, `create_vpn_user` with a password deletes the user and
> their files first, if the user exists.

The client files are at `https://<node>/static/~<user>/`. `vpnb
download-vpn-config` downloads them.

For IPsec, the script also makes a `.mobileconfig` file for Apple computers. It
contains the certificates and the VPN configuration.

## Automatic stop

If `vpn.idle_action` is `shutdown`, the node counts its clients each minute. If
there are no clients for `mycs.idle_shutdown_time` minutes, the node stops. [Automatic stop](services.md#automatic-stop) contains the design.

To start the node again, use `vpnb show-nodes`.

## Problems

### An IPsec client cannot connect

```bash
sudo systemctl status strongswan
sudo journalctl -u strongswan -n 50 --no-pager
sudo swanctl --list-conns
sudo swanctl --list-sas    # only as root
ls -la /var/run/charon.vici
```

```bash
# On the node: examine the ports and the input rules
sudo ss -ulnp | grep -E '500|4500'
sudo nft list chain inet mycs_filter input | grep -E '500|4500'

# Examine the address pool and the certificates
sudo swanctl --list-pools
sudo ls /data/strongswan/x509/
```

### A client connects but cannot find the internal network

```bash
# Forward rules for ipsec
sudo nft list chain inet mycs_filter forward | grep ipsec
sysctl net.ipv4.ip_forward

# Docker can block the traffic
sudo iptables -S DOCKER-USER
sudo /usr/local/lib/cloud-inceptor/apply_docker_user_forward
```

### Identify the connection

| Item | Client VPN | VPN gateway |
|------|------------|-------------|
| Connection name | `ikev2-eap-tls` | `vpn-gateway-<peer>` |
| Configuration | `swanctl.conf` | `conf.d/peer-*.conf` |

### Configure IPsec again

```bash
sudo rm -f /usr/local/etc/.strongswan_installed
sudo /usr/local/lib/cloud-inceptor/configure_strongswan 2>&1 | tee /var/log/configure_strongswan.log
```

### Read the logs

```bash
sudo cat /var/log/configure_strongswan.log
sudo cat /var/log/configure_openvpn.log
sudo cat /var/log/configure_wireguard.log
```

## Related pages

- [Network on the node](network.md#vpn-clients)
- [VPN gateway](vpn-gateway.md)
- [Router design](../router/design.md)
- [Security](../architecture/security.md)
