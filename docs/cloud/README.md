# Terraform code

[Documents](../README.md) / Terraform code

The directory `cloud` contains the Terraform code that deploys a VPN node. `vpnb` runs one recipe for each node.

```mermaid
flowchart TB
  V[vpnb] -->|TF_VAR_ values| R[Recipe<br/>cookbook/recipes/sandbox/aws]
  C[Shared files<br/>cookbook/common] -.->|links| R
  R --> B[modules/bootstrap/aws<br/>network, firewall, DNS and VM]
  B --> G[modules/bastion-config<br/>keys, certificates and configuration file]
  G -->|cloud-init data| N[VPN node]
  B --> N
  T[cloud/test] --> B
```

| Page | Read it to |
|---|---|
| [Recipes](recipes.md) | Understand or add a recipe |
| [Modules](modules.md) | Change the cloud resources or the configuration file of the node |
| [DNS modules](dns-modules.md) | Make public DNS records for a cloud without a DNS service |
| [Test deployments](test-deployments.md) | Deploy a node without `vpnb` for a test |
| [Local programs](local-programs.md) | Change the programs of the recipes for VirtualBox and Docker |

## Table of contents

- [Directories](#directories)
- [Rules](#rules)
- [Differences between the clouds](#differences-between-the-clouds)
- [Validate a recipe](#validate-a-recipe)
- [Related pages](#related-pages)

## Directories

| Path | Contents |
|---|---|
| `cookbook/recipes/<node_type>/<cloud>` | The recipes |
| `cookbook/common` | Files that more than one recipe uses |
| `cookbook/versions.json` | The versions of Terraform and of the providers |
| `modules/bootstrap/<cloud>` | The network, the DNS records and the VM of the node |
| `modules/bastion-config` | The certificates and the configuration file of the node |
| `modules/dns/<cloud>` | Public DNS records |
| `modules/app-config`, `modules/peer-node` | Modules for applications and for peer nodes |
| `test` | Deployments that developers use for tests |

## Rules

- Use a relative path for each module `source`. Thus, the recipes and the modules always come from the same release.
- Keep `cookbook` and `modules` in the same directory.
- The AWS recipe is the reference. When you change it, make the same change in the Azure and Google recipes.
- Add each new provider to `versions.json`.

## Differences between the clouds

| Item | AWS | Azure | Google |
|---|---|---|---|
| Node image | Shared AMI | Copied from a storage account | Copied from a bucket |
| Private DNS zone | Yes | No | No |
| Node name without a DNS zone | AWS public DNS name | Azure public DNS name | A name that contains the IP address |
| NAT for the internal network (`bastion_as_nat`) | Yes | No | No |
| New configuration for a node that exists | Changes the VM data | Replaces the VM | Ignored. Use `deploy-node -u`. |

OpenStack has a bootstrap module, but no recipe. Use it with a [test deployment](test-deployments.md).

## Validate a recipe

```bash
cd cloud/cookbook/recipes/sandbox/aws
terraform init -backend=false
terraform validate
```

The [CLI tests](../vpnb/development.md#do-the-tests) also examine all recipes.

## Related pages

- [Architecture](../architecture/README.md)
- [vpnb design](../vpnb/design.md)
- [Image build](../image/build.md)
