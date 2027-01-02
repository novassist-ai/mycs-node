# Services and scripts

[Documents](../README.md) / [VPN node](README.md) / Services and scripts

This page describes the services that have no page of their own. It also lists all scripts on the node, and it shows how to add a script.

## Table of contents

- [List of the scripts](#list-of-the-scripts)
  - [Scripts of the first start](#scripts-of-the-first-start)
  - [Scripts that run later](#scripts-that-run-later)
  - [Libraries](#libraries)
- [Data volume](#data-volume)
- [Linux users](#linux-users)
- [Web server](#web-server)
- [Mail relay](#mail-relay)
- [Web proxy](#web-proxy)
- [MyCS service](#mycs-service)
- [Automatic stop](#automatic-stop)
- [Add a script](#add-a-script)
- [Related pages](#related-pages)

## List of the scripts

The scripts are in `image/scripts/config`. On the node, they are in `/usr/local/lib/cloud-inceptor`.

### Scripts of the first start

[Node configuration at the first start](startup.md#sequence-of-the-scripts) contains their sequence.

| Script | Function | Document |
|---|---|---|
| `init_instance` | Runs all scripts of this table | [First start](startup.md) |
| `mount_volume` | Formats and mounts the data volume | [Data volume](#data-volume) |
| `configure_network` | Interfaces, routes and basic firewall rules | [Network](network.md) |
| `configure_users` | The administrator | [Linux users](#linux-users) |
| `configure_apache` | Web server and server certificate | [Web server](#web-server) |
| `configure_docker` | Docker | [Docker](network.md#docker) |
| `configure_powerdns` | DNS | [DNS](dns.md) |
| `configure_smtp` | Mail relay | [Mail relay](#mail-relay) |
| `configure_openvpn`, `configure_strongswan`, `configure_wireguard` | VPN for clients | [Client VPN](client-vpn.md) |
| `configure_vpn_gateway` | Connections between sites | [VPN gateway](vpn-gateway.md) |
| `configure_squidproxy` | Web proxy | [Web proxy](#web-proxy) |
| `configure_mycsnode` | MyCS service | [MyCS service](#mycs-service) |

### Scripts that run later

| Script | When it runs | Function |
|---|---|---|
| `rc.local` | Each start | Loads the firewall rules, and configures Apache again |
| `boot_docker_pihole` | Each start | Starts Docker and Pi-hole |
| `apply_docker_user_forward` | Each start of Docker | Permits forwarded traffic in the Docker rules |
| `idle_shutdown_strongswan`, `idle_shutdown_openvpn`, `idle_shutdown_wireguard` | Each minute | [Automatic stop](#automatic-stop) |
| `create_ipsecvpn_user`, `create_openvpn_user` | The administrator runs `create_vpn_user` | Makes a VPN user |
| `delete_ipsecvpn_user`, `delete_openvpn_user` | The administrator runs `delete_vpn_user` | Deletes a VPN user |
| `manage_vpn_gateway_peer` | The administrator runs it | Adds, removes and applies peers |
| `set-wireguard-peer` | The administrator runs it | Connects the WireGuard servers of two nodes |
| `network_dump` | The end of the first start, or the administrator runs it | Writes the status of the network to a file |
| `restart_nics` | The administrator runs it | Starts the network interfaces again |
| `delete_wireguard_user` | Never | Old. The MyCS service manages the WireGuard users. |

### Libraries

| File | Contents |
|---|---|
| `common` | Reads the configuration, and contains the functions for the network, strongSwan and DNS |
| `vpn_gateway_common` | The functions for peers |
| `network_dump` | Also a library for `common` and `init_instance` |

`install_packages` runs only when Packer builds the image. It is not on the node. See [Image build](../image/build.md#what-install_packages-does).

## Data volume

`mount_volume` mounts the second disk at `/data`. It formats the disk only if the disk has no file system. If there is no disk after one minute, the node continues and keeps its data on the root disk.

| Directory | Contents |
|---|---|
| `/data/network/etc` | Firewall rules |
| `/data/strongswan` | Configuration, certificates and peers of IPsec |
| `/data/openvpn` | Configuration and certificates of OpenVPN |
| `/data/wireguard` | Configuration and key of WireGuard |
| `/data/powerdns` | Database of the DNS zones |
| `/data/pi-hole` | Configuration and lists of Pi-hole |
| `/data/users/home` | Home directories, with the VPN profiles |
| `/data/users/etc` | A copy of the Linux user files |
| `/data/docker` | Images and containers of Docker |
| `/data/letsencrypt` | A copy of the Let's Encrypt certificates |

`vpnb deploy-node -u` replaces the VM and keeps this disk. The new VM finds its users and certificates there.

## Linux users

`configure_users` makes the administrator from `server.admin_user`. In `vpnb` recipes, the name is `mycs-admin`. The script also sets the SSH port. After that, `sudo` needs the administrator password.

Each VPN user is also a Linux user. The password of this Linux user gives access to the download page. The home directories are in `/data/users/home`.

## Web server

Apache listens on the DMZ interface. It supplies the VPN profiles, and it is the proxy for the MyCS service.

| Path | Destination |
|---|---|
| `/static/` | The files in `/var/www/html`, from `image/www` |
| `/static/~<user>/` | The home directory of a VPN user. The password of the user is necessary. |
| `/mycs/` | The API of `mycs-node` |
| `/ts2021`, `/derp` and all other paths | The mesh network control of `mycs-node` |

On a stand-alone node, only `/static/` gives a result, because the MyCS service is off.

The server certificate has one of these sources:

| `certify_bastion` | Certificate |
|---|---|
| `false` | Terraform makes it. The CA of the node signs it. |
| `true` | Let's Encrypt. The node must have a name in a public DNS zone, and port 80 must be open. |

`configure_apache` runs at each start, because the address of the node can change.

The directory `image/www/directory-listing` contains the design of the download page:

| File | Function |
|---|---|
| `htaccess-ipsec.txt`, `htaccess-openvpn.txt` | The settings of the page for each VPN type |
| `header.html`, `footer-*.html` | The text on the page |
| `*.css`, `icons/` | Colors, layout and icons |

## Mail relay

`configure_smtp` configures Postfix. Postfix accepts mail from the internal network and the VPN clients on port 2525. It sends the mail to the relay server in the `smtp` section of the configuration file. Set the inputs `smtp_relay_host`, `smtp_relay_port` and `smtp_relay_api_key` of the bootstrap module for this. The `vpnb` recipes do not set them.

## Web proxy

`configure_squidproxy` configures Squid if the configuration file has a `squidproxy` section.

> **Known limit:** The module `bastion-config` has the input `squidproxy_server_port`, but it does not write this section. Thus, Squid is off on all nodes that Terraform deploys.

## MyCS service

`configure_mycsnode` starts these services only if `mycs.node_id_key` has a value:

| Service | Linux user | Function |
|---|---|---|
| `mycs-node` | `mycs` | The API of the node, its users and the mesh network control |
| `mycs-daemon` | `root` | The network connections of the mesh network |

On a managed node, `mycs-daemon` controls the firewall. It deletes the tables `mycs_filter`, `mycs_nat` and `mycs_mangle` when it starts. DNSDist starts only after `mycs-node` makes its database.

`tailscaled` is installed only to examine problems of the mesh network. It is off.

## Automatic stop

A node costs money while it is on. Thus, a node can stop when it has no clients. Set `vpn_idle_action` to `shutdown` for this. This is the default in `vpnb` recipes.

```mermaid
flowchart TD
  A[Each minute] --> B{Are there clients?}
  B -->|Yes| C[Set the counter to<br/>idle_shutdown_time]
  B -->|No| D[Decrease the counter by 1]
  D --> E{Is the counter 0?}
  E -->|No| F[Wait for the next minute]
  E -->|Yes| G[Stop the VM]
  C --> F
```

| VPN type | How the script counts the clients |
|---|---|
| IPsec | The connections that `swanctl --list-sas` shows as `ESTABLISHED` |
| OpenVPN | The clients that the management port shows |
| WireGuard | The time of the last handshake, and the devices in the mesh network |

A router that is connected to the node is a client. Thus, a node with a connected router does not stop. A peer of the [VPN gateway](vpn-gateway.md) also counts as a client on an IPsec node.

To keep a node on, deploy it with `vpnb deploy-node --no-idle-shutdown`.

## Add a script

Use the same structure as the other scripts:

```bash
#!/bin/bash

set -exo pipefail

SCRIPT_HOME=$(cd $(dirname "$(ls -l $0 | awk '{ print $NF }')") && pwd)
source $SCRIPT_HOME/common

# Run one time only. To run the script again, delete this file.
[[ ! -e /usr/local/etc/.example_installed ]] || exit 0

# Do nothing if the configuration file has no data for this service.
if [[ -z $config_example_port ]]; then
  echo "Skipping the example service, because it has no configuration."
  exit 0
fi

mkdir -p /data/example
# ... configure the service, with its data in /data/example ...

systemctl enable example.service
systemctl restart example.service

set +ex
touch /usr/local/etc/.example_installed
```

Then do these steps:

1. Install the program in `install_packages`, and disable its service there.
2. Add `run_config_script configure_example` to `init_instance`, in the correct sequence.
3. Add the log file to the list in `init_instance`. Then only `root` can read it.
4. Add the section to the configuration file. See [Add a setting of the node](../contributing/add-a-feature.md#add-a-setting-of-the-node).
5. Describe the service on this page.
6. Build a development image, and deploy a test node with it.

## Related pages

- [Node configuration at the first start](startup.md)
- [Network on the node](network.md)
- [Bash standards](../coding-standards/bash.md)
- [Image build](../image/build.md)
