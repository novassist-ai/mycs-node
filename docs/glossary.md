# Glossary

[Documents](README.md) / Glossary

This page gives the meaning of the terms in this repository. Use one term for one thing in the code, the messages and the documents.

## Table of contents

- [Parts of the system](#parts-of-the-system)
- [Deployment](#deployment)
- [Network and VPN](#network-and-vpn)
- [Related pages](#related-pages)

## Parts of the system

| Term | Meaning |
|---|---|
| **MyCS** | MyCloudSpace, the product that this repository is a part of. |
| **Node**, **VPN node** | A virtual machine (VM) that runs the VPN server and its network services. |
| **Bastion** | The name of the node in the code, for example in `bastion-config`. In documents, write "node". |
| **Node image** | The disk image from which a node starts. It contains all programs, but no configuration. |
| **`vpnb`** | The command line interface (CLI) that deploys and manages nodes. |
| **Launcher** | The small program on the computer of the user that starts `vpnb` in Docker. |
| **Dashboard** | The full-screen display of `vpnb`. |
| **Router** | A home router with OpenWrt that `vpnb` connects to a node. |
| **Jump box** | An optional VM in the internal network. Developers use it for tests. |
| **Stand-alone node** | A node without MyCS keys. `vpnb` deploys these nodes. The service `mycs-node` does not run on them. |
| **Managed node** | A node with MyCS keys. The service `mycs-node` runs on it, and a MyCS client controls it. |

## Deployment

| Term | Meaning |
|---|---|
| **Recipe** | A Terraform root module that deploys one type of node to one cloud, for example `sandbox/aws`. |
| **Cookbook** | All recipes, and the files that they share. |
| **Module** | A Terraform module in `cloud/modules` that a recipe uses. |
| **Node type** | The first part of the recipe name, for example `sandbox`. |
| **Cloud target** | The second part of the recipe name, for example `aws`. |
| **Project directory** | The directory of a user that contains `cloud-creds.sh` and `build-vars.sh`. |
| **Workspace** | The data that `vpnb` keeps for a project, in the directory `.workspace`. |
| **Run directory** | The part of the workspace for one node. It contains the outputs, the keys and the logs. |
| **State storage** | The cloud storage that contains the Terraform state. |
| **Channel** | The type of a release: development (`dev`) or production. |

## Network and VPN

| Term | Meaning |
|---|---|
| **VPN client** | A computer or telephone that connects to a node with a VPN. The code also uses "road warrior". |
| **VPN user** | The name and password of a person or a device that uses the VPN. |
| **DMZ interface** | The external network interface of the node. It connects to the internet. |
| **Admin interface** | The internal network interface of the node. It is optional. |
| **Admin network** | The internal network behind the node, for applications. |
| **LAN** | Local area network. On a router, it is the network of the home devices. |
| **NAT** | Network address translation. It replaces an address in a packet. |
| **SNAT** | Source NAT. It replaces the source address of a packet. |
| **Peer** | The node at the other site of a connection between two sites. |
| **Traffic selector** | The list of addresses that an IPsec connection accepts. |
| **Traffic masking** | A second tunnel that hides the OpenVPN traffic from a network that blocks it. |
| **CA** | Certificate authority. It signs certificates. Each node has its own CA. |
| **Host key** | The key that identifies an SSH server. |

## Related pages

- [Architecture](architecture/README.md)
- [Repository map](architecture/repository-map.md)
- [Write documents](contributing/write-documents.md)
