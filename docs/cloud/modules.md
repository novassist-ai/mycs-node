# Modules

[Documents](../README.md) / [Terraform code](README.md) / Modules

This page describes the Terraform modules in `cloud/modules`.

```mermaid
flowchart LR
  BA[bootstrap/aws] --> BC[bastion-config]
  BZ[bootstrap/azure] --> BC
  BG[bootstrap/google] --> BC
  BO[bootstrap/openstack] --> BC
  BO -->|optional| DNS[dns/aws]
  BC --> CI[cloud-init data of the node]
```

## Table of contents

- [Bootstrap](#bootstrap)
  - [Important inputs](#important-inputs)
  - [Jump box](#jump-box)
- [Bastion config](#bastion-config)
  - [Cloud-init data](#cloud-init-data)
  - [Network interfaces](#network-interfaces)
- [DNS](#dns)
- [App config](#app-config)
- [Peer node](#peer-node)
- [Change a module](#change-a-module)
- [Related pages](#related-pages)

## Bootstrap

`bootstrap/<cloud>` makes all cloud resources of a node. Each module has the same files:

| File | Resources |
|---|---|
| `__inputs.tf`, `__outputs.tf` | The interface of the module |
| `main.tf` | The network, the internal firewall and the SSH key for applications |
| `network.tf` | The subnets and the routes |
| `bastion.tf` | The VM, its network interfaces, its address, its data volume and its firewall |
| `firewall.tf` | Azure and Google: the firewall rules |
| `dns.tf` | The DNS zone and the records |
| `config.tf` | The call of `bastion-config` |
| `jumpbox.tf` | The optional jump box |

Keep the inputs and outputs the same in `aws`, `azure` and `google`, because the recipes share their files.

### Important inputs

| Input | Function |
|---|---|
| `vpc_name`, `vpc_cidr` | The name and the address range of the network |
| `configure_admin_network` | Makes the admin subnet, the second interface and a static IP address |
| `attach_dns_zone`, `vpc_dns_zone` | Makes a public DNS zone for the node |
| `bastion_image_name`, `bastion_image_owner` | The node image |
| `vpn_type`, `vpn_network`, `vpn_users` | The VPN |
| `vpn_idle_action`, `vpn_idle_shutdown_time` | The [automatic stop](../node/services.md#automatic-stop) |
| `vpn_gateway_enabled`, `vpn_gateway_peer_*` | The [VPN gateway](../node/vpn-gateway.md) |
| `bastion_allow_public_ssh`, `bastion_admin_ssh_port` | SSH from the internet |
| `bastion_admin_api_port` | The HTTPS port in the configuration of the node |
| `deploy_jumpbox` | Makes the [jump box](#jump-box) |

> **Known limit:** The firewall always opens port 443 for HTTPS. If `bastion_admin_api_port` has a different value, clients cannot download the VPN profile from the internet.

### Jump box

The jump box is a small Ubuntu VM in the admin network. Developers use it to test the internal network. The module makes it only if `deploy_jumpbox` is `true` and there is an internal DNS zone. Its name is `jumpbox.<first internal zone>`.

## Bastion config

`bastion-config` makes no cloud resources. Thus, all clouds use it. It makes these items:

| File | Result |
|---|---|
| `certs.tf` | The CA of the node and the server certificate |
| `bastion.tf` | The SSH key, the passwords, the configuration file and the cloud-init data |
| `vpn-gateway-peer.tf` | The peer file for a remote site |
| `www-static-home/` | The home page of the web server |

### Cloud-init data

cloud-init writes these files at the first start of the VM. Then it starts `init_instance`.

| Path on the node | Contents |
|---|---|
| `/usr/local/etc/bastion-config.yml` | The configuration of the node |
| `/etc/ssl/certs/bastion_ca.pem`, `bastion_ca_key.pem` | The CA certificate and its key |
| `/etc/ssl/certs/bastion_cert.pem`, `/etc/ssl/private/bastion_key.pem` | The server certificate and its key |
| `/etc/mycs/node-private-key.pem` | The key of a managed node |
| `/usr/local/etc/vpn-gw-peers/` | The peer files |
| `/var/www/html/index.html` | The home page |

[First start](../node/startup.md) tells how the node uses the configuration file.

### Network interfaces

The input `bastion_nic_config` is a list with one text for each network interface. The first interface is the DMZ interface. The second interface is the admin interface.

```text
<private_ip>|<subnet>|<networks to route>|<gateway>
```

If the address is empty, the node uses DHCP. For example, a node on AWS with an admin network gets these values:

```text
|172.16.0.0/26|0.0.0.0/0
172.16.0.125|172.16.0.64/26||
```

See [Network on the node](../node/network.md) for the use of these values.

## DNS

See [DNS modules](dns-modules.md).

## App config

`app-config` makes the cloud-init data for an application that connects to the mesh network of a managed node. The recipe `approuter/docker` uses it.

## Peer node

`peer-node/aws` connects the networks of two AWS nodes, and then connects their WireGuard servers. The [peering test](test-deployments.md#peering) uses it.

> **Known limit:** This module uses the data source `aws_subnet_ids`. The AWS provider in `versions.json` does not have it. Replace it with `aws_subnets` before you use the module.

## Change a module

1. Change `bootstrap/aws` first.
2. Make the same change in `bootstrap/azure` and `bootstrap/google`.
3. Give the new input to the module in the recipes.
4. Run `terraform validate` in each recipe.
5. Examine the plan for a node that exists. The change must not replace its data volume.

To send a new value to the node, see [Add a setting of the node](../contributing/add-a-feature.md#add-a-setting-of-the-node).

## Related pages

- [Recipes](recipes.md)
- [First start of the node](../node/startup.md)
- [Security](../architecture/security.md)
