# Terraform code

This directory contains the Terraform code that deploys a MyCS node.

| Path | Contents |
|------|----------|
| `cookbook/recipes/<node_type>/<cloud>` | The recipes. `vpnb` runs one recipe for each deployment. |
| `cookbook/common` | Files that more than one recipe uses. The recipes contain links to these files. |
| `modules/bootstrap/<cloud>` | Makes the network, the DNS records and the VM of the node |
| `modules/bastion-config` | Makes the certificates and the configuration file of the node |
| `modules/dns/<cloud>` | Makes public DNS records. See its [README](modules/dns/README.md). |
| `modules/app-config`, `modules/peer-node` | Modules for applications and for peer nodes |
| `test` | Deployments that developers use for tests |

## Recipes

| Recipe | Status |
|--------|--------|
| `sandbox/aws` | Tested |
| `sandbox/azure`, `sandbox/google` | They agree with the AWS recipe, but they are not tested. |
| `sandbox/vagrant-vbox` | Not tested |
| `approuter/docker` | Not tested |

The AWS recipe is the reference. When you change it, make the same change in the
Azure and Google recipes.

## Rules for modules

- Use a relative path for each module `source`. Thus, the recipes and the modules
  always come from the same release.
- Keep `cookbook` and `modules` in the same directory.

## Differences between the clouds

| Item | AWS | Azure | Google |
|------|-----|-------|--------|
| Node image | Shared AMI | Copied from a storage account | Copied from a bucket |
| Private DNS zone | Yes | No | No |
| Node name without a DNS zone | AWS public DNS name | Azure public DNS name | A name that contains the IP address |
| NAT for the internal network (`bastion_as_nat`) | Yes | No | No |
| New configuration for a node that exists | Changes the VM data | Replaces the VM | Ignored. Use `deploy-node -u`. |

## Validate a recipe

```bash
cd cloud/cookbook/recipes/sandbox/aws
terraform init -backend=false
terraform validate
```

The [CLI tests](../apps/clients/vpn-node-builder/docs/development.md#do-the-tests)
also examine all recipes.
