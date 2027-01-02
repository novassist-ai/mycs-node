# Architecture

[Documents](../README.md) / Architecture

This page shows how the parts of this repository make, deploy and operate a VPN node. The pages of each part contain the details.

## Table of contents

- [System overview](#system-overview)
- [Life of a node](#life-of-a-node)
- [Two times of configuration](#two-times-of-configuration)
- [Stand-alone and managed nodes](#stand-alone-and-managed-nodes)
- [Network of a deployment](#network-of-a-deployment)
- [Design rules](#design-rules)
- [Old pictures](#old-pictures)
- [Related pages](#related-pages)

## System overview

```mermaid
flowchart TB
  subgraph build [Build time: GitHub Actions]
    PK[Packer<br/>image/]
    DK[Docker build<br/>apps/clients/vpn-node-builder]
  end
  subgraph user [Computer of the user]
    CLI[vpnb]
    APP[VPN client]
  end
  subgraph home [Home network]
    RT[OpenWrt router]
    DEV[LAN devices]
  end
  subgraph cloud [Cloud account of the user]
    ST[(Terraform state)]
    NODE[VPN node]
    INT[Admin network<br/>optional]
  end
  NET((Internet))

  PK -->|publishes| AMI[Node image]
  PK -->|starts, with the image name| DK
  DK -->|publishes| IMG[vpnb Docker image]
  IMG --> CLI
  CLI -->|Terraform| NODE
  CLI --> ST
  AMI --> NODE
  CLI -->|SSH| RT
  CLI -->|downloads the VPN profile| NODE
  APP ==>|VPN| NODE
  DEV --> RT
  RT ==>|IPsec| NODE
  NODE --> NET
  NODE --> INT
```

| Part | Function | Specification |
|---|---|---|
| Node image | Contains all programs of the node, but no configuration | [Image](../image/README.md) |
| Terraform code | Makes the network, the VM, the keys and the configuration file | [Cloud](../cloud/README.md) |
| VPN node | Configures itself, and then routes the traffic of the VPN clients | [VPN node](../node/README.md) |
| `vpnb` | Runs Terraform, and gives the user one tool for all tasks | [vpnb design](../vpnb/design.md) |
| Router | Sends the traffic of a full LAN through a node | [Router design](../router/design.md) |
| Workflows | Build, test and publish the images | [Delivery](../delivery/README.md) |

The source code of the services `mycs-node` and `mycs-daemon` is not in this repository. The image build downloads them from the GitHub releases.

## Life of a node

```mermaid
sequenceDiagram
  actor U as User
  participant V as vpnb
  participant T as Terraform
  participant C as Cloud
  participant N as Node

  U->>V: vpnb deploy-node sandbox aws -r us-east-1
  V->>V: examine the files, credentials and address
  V->>T: init and apply, with TF_VAR_ values
  T->>C: make the network, keys, data volume and VM
  C->>N: first start, with cloud-init data
  N->>N: init_instance runs one script for each service
  V-->>U: the node is deployed
  U->>V: vpnb download-vpn-config
  V->>N: HTTPS, with the VPN user and password
  N-->>V: VPN profile
  U->>N: VPN connection
  N->>N: count the clients each minute
  N->>C: stop, if there are no clients
```

The configuration goes in one direction, from the user to the services:

| Step | Name of the value | File |
|---|---|---|
| 1. The user sets a variable | `TF_VAR_vpn_type=ipsec` | `build-vars.sh` in the project directory |
| 2. The recipe reads it | `var.vpn_type` | `cloud/cookbook/common/sandbox/input.tf` |
| 3. The bootstrap module gets it | `vpn_type = local.vpn_type` | `cloud/cookbook/recipes/sandbox/aws/main.tf` |
| 4. The configuration module writes it | `type: '${var.vpn_type}'` | `cloud/modules/bastion-config/bastion.tf` |
| 5. The node reads it | `config_vpn_type` | `/etc/mycs/config.yml`, which `common` reads |
| 6. A script uses it | `configure_strongswan` | `image/scripts/config/` |

[Add a feature](../contributing/add-a-feature.md#add-a-setting-of-the-node) shows how to add a value to this path.

## Two times of configuration

The system keeps the programs and the configuration apart:

| Time | What occurs | Result |
|---|---|---|
| Build | Packer installs the programs and copies the scripts | One image for all users, with no secrets |
| First start | The node reads its configuration file and runs the scripts | A node with its own keys and users |

Thus, a change to a script has an effect only on a new node image. A change to the Terraform configuration has an effect only on a new or rebuilt VM.

## Stand-alone and managed nodes

The same image can operate in two modes. The value `mycs_node_id_key` selects the mode.

| Item | Stand-alone node | Managed node |
|---|---|---|
| Keys | `mycs_node_id_key` is empty | The MyCS client supplies the keys |
| Who deploys it | `vpnb` | A MyCS client |
| `mycs-node`, `mycs-daemon` | Off | On |
| VPN types | IPsec, OpenVPN | Also WireGuard, and a mesh network |
| Who manages the users | The scripts on the node | The service `mycs-node` |

The documents in this repository describe the stand-alone node, unless they tell you something different.

## Network of a deployment

This is the default network on AWS. `configure_admin_network` adds the admin subnet, the second interface and the static IP address.

```mermaid
flowchart TB
  NET((Internet)) --- IGW[Internet gateway]
  subgraph vpc [VPC 172.16.0.0/16]
    IGW --- DMZ
    subgraph dmz [DMZ subnet]
      DMZ[DMZ interface<br/>security group: bastion public]
    end
    subgraph admin [Admin subnet, optional]
      ADM[Admin interface<br/>security group: internal]
      APPS[Applications]
    end
    DMZ --- N[VPN node<br/>router and NAT]
    N --- ADM
    ADM --- APPS
  end
  N --- POOL[VPN clients<br/>192.168.111.0/24]
  N --- VOL[(Data volume /data)]
```

- The node is the NAT router of the admin subnet, if `bastion_as_nat` is `true`. This is the default.
- All persistent data is on the data volume. Thus, `vpnb deploy-node -u` can replace the VM and keep the users and the certificates.

See [Network](../node/network.md) for the rules on the node, and [Modules](../cloud/modules.md) for the cloud resources.

## Design rules

Keep these rules when you change the system:

1. **Keep the image without configuration.** Do not put a secret or a fixed address in the image.
2. **Use one release for recipes and modules.** The recipes use relative module paths.
3. **Keep the scripts idempotent.** You can run each script two times with the same result.
4. **Never send the traffic around the VPN.** If the tunnel of a router stops, the LAN has no internet connection.
5. **Keep persistent data in `/data`.** All other data on the node is lost when `vpnb` replaces the VM.
6. **Show the change before you make it.** Each operation that changes the cloud has a plan.

## Old pictures

These two pictures are from an earlier version of the product. They are here only for the history of the design. Do not use them to understand the current system.

| Picture | What is different now |
|---|---|
| [AWS network](images/AWS-Inception-Network.png) | The node also does the NAT for the internal network. There is one availability zone by default. |
| [Redundant nodes](images/cloud-inceptor-redundancy.png) | This design does not exist in the code. |

## Related pages

- [Repository map](repository-map.md)
- [Security](security.md)
- [VPN node](../node/README.md)
- [Glossary](../glossary.md)
