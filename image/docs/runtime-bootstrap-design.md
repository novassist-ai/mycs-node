# Node configuration at the first start

This document tells how a node configures itself at its first start, and what
occurs at each subsequent start.

- [First start](#first-start)
- [Configuration file](#configuration-file)
- [Sequence of the scripts](#sequence-of-the-scripts)
- [Run a script again](#run-a-script-again)
- [Subsequent starts](#subsequent-starts)
- [Problems](#problems)

## First start

1. Terraform makes a VM from the node image. It gives the VM cloud-init data.
2. cloud-init writes the configuration file, the certificates and the keys.
3. cloud-init starts `init_instance`.
4. `init_instance` runs one script for each service.

cloud-init and the scripts run only at the first start. Thus, a later change to
the configuration does not change a node that exists.

The scripts are in `/usr/local/lib/cloud-inceptor/`.

## Configuration file

Terraform makes the file in
[`cloud/modules/bastion-config/bastion.tf`](../../cloud/modules/bastion-config/bastion.tf).
On the node, the file is `/etc/mycs/config.yml`. Only the user `mycs` can read it.

| Section | Contents |
|---------|----------|
| `mycs` | Times and limits of the MyCS service |
| `server` | Address, name, network interfaces and administrator |
| `data` | The data volume. It is mounted at `/data`. |
| `services` | Ports of the MyCS service |
| `webserver` | Ports of Apache |
| `powerdns` | Internal DNS zones and records |
| `smtp` | Mail relay |
| `vpn` | VPN type, client addresses, users and certificate data |
| `vpn_gateway` | Connections to other sites |

The function `parse_yaml` in `common` reads the file. It makes a bash variable for
each value. For example, `vpn.type` becomes `config_vpn_type`.

## Sequence of the scripts

| Sequence | Script | Function | More data |
|----------|--------|----------|-----------|
| 1 | `mount_volume` | Mounts the data volume | |
| 2 | `configure_network` | Interfaces, routes and firewall | [Network](network-design.md) |
| 3 | `configure_users` | The administrator user | |
| 4 | `configure_apache` | Web server | |
| 5 | `configure_docker` | Docker | [Network](network-design.md#docker) |
| 6 | `configure_powerdns` | DNS and Pi-hole | [DNS](dns-design.md) |
| 7 | `configure_smtp` | Mail relay | |
| 8 | `configure_openvpn` | OpenVPN | [Client VPN](vpn-design.md) |
| 9 | `configure_strongswan` | IPsec | [Client VPN](vpn-design.md) |
| 10 | `configure_wireguard` | WireGuard | [Client VPN](vpn-design.md) |
| 11 | `configure_vpn_gateway` | Connections to other sites | [VPN gateway](vpn-gateway-design.md) |
| 12 | `configure_squidproxy` | Web proxy | |
| 13 | `configure_mycsnode` | MyCS service | |

A script does nothing if the configuration file does not contain its data. If
`configure_network` fails, `init_instance` stops. If a different script fails,
`init_instance` continues with the subsequent scripts.

When all scripts are successful, `init_instance` makes the file
`/usr/local/etc/.init_instance_complete`.

At the end, `init_instance` always writes the status of the network to
`/var/log/network-configuration.dump`.

## Run a script again

Each script makes a marker file, for example
`/usr/local/etc/.strongswan_installed`. A script with a marker file does not run
again. To run a script again, delete its marker file:

```bash
sudo rm -f /usr/local/etc/.strongswan_installed
sudo /usr/local/lib/cloud-inceptor/configure_strongswan
```

## Subsequent starts

At each start, `/etc/rc.local` does these steps:

1. It loads the saved firewall rules and the kernel configuration.
2. It sets the permissions of `/var/run/mycs`.
3. It configures Apache again.

Then these services start:

| Service | Function |
|---------|----------|
| `cloud-inceptor-docker-pihole` | Starts Docker and Pi-hole after the firewall rules are ready |
| `cloud-inceptor-docker-forward` | Permits forwarded traffic in the Docker firewall rules |
| `cloud-inceptor-vpn-gateway-peers` | Loads the firewall rules and the routes for other sites |
| `cloud-inceptor-vpn-gateway-dnsdist` | Connects to the DNS servers of other sites |

## Problems

### Find out if the configuration is complete

```bash
test -f /usr/local/etc/.init_instance_complete && echo OK || echo INCOMPLETE
```

### Read the logs

```bash
sudo tail -f /var/log/init_instance.log
sudo ls -la /var/log/configure_*.log
sudo cat /var/log/configure_network.log
```

### Configure the network again

```bash
sudo rm -f /usr/local/etc/.network_installed
sudo /usr/local/lib/cloud-inceptor/configure_network 2>&1 | tee /var/log/configure_network.log
```

### Write the network status to a file

```bash
sudo /usr/local/lib/cloud-inceptor/network_dump /tmp/dump.txt success
less /tmp/dump.txt
```
