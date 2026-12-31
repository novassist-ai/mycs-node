# Client VPN

This document tells how clients connect to the node with a VPN. For connections
between two sites, see [VPN gateway](vpn-gateway-design.md).

- [VPN types](#vpn-types)
- [Configuration](#configuration)
- [OpenVPN](#openvpn)
- [IPsec](#ipsec)
- [WireGuard](#wireguard)
- [Users](#users)
- [Automatic stop](#automatic-stop)
- [Problems](#problems)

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
See [Firewall rules for VPN clients](network-design.md#vpn-clients).

## Configuration

The `vpn` section of `/etc/mycs/config.yml`:

| Value | Function |
|-------|----------|
| `type` | The VPN type |
| `subnet`, `netmask` | The network for the client addresses |
| `restricted_subnet` | The part of the network that uses the DNS filter |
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
- If `tunnel_vpn` is configured, the node also starts the servers that hide the
  VPN traffic. The script `client_tunnel` starts the tunnel on the client.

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

The connection has the name `ikev2-eap-tls`. The server and the clients identify
themselves with certificates. The certificate authority of the node signs the
client certificates.

If you change the configuration, load it again:

```bash
strongswan_sync_runtime   # copy to /etc/swanctl, remove legacy ipsec files
swanctl --load-all
systemctl restart strongswan.service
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
there are no clients for `mycs.idle_shutdown_time` minutes, the node stops.

To start the node again, use `vpnb show-nodes`.

## Problems

### An IPsec client cannot connect

```bash
sudo systemctl status strongswan
sudo journalctl -u strongswan -n 50 --no-pager
sudo swanctl --list-conns
sudo swanctl --list-sas    # must run as root
ls -la /var/run/charon.vici
```

```bash
# On bastion — verify listener and INPUT rules
sudo ss -ulnp | grep -E '500|4500'
sudo nft list chain inet mycs_filter input | grep -E '500|4500'

# Verify cert pool
sudo swanctl --list-pools
sudo ls /data/strongswan/x509/
```

### A client connects but cannot find the internal network

```bash
# Forward rules for ipsec
sudo nft list chain inet mycs_filter forward | grep ipsec
sysctl net.ipv4.ip_forward

# Docker blocking?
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
