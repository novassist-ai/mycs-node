# Recipes

[Documents](../README.md) / [Terraform code](README.md) / Recipes

A recipe is a Terraform root module that deploys one type of node to one cloud. `vpnb` finds the recipes from their directory names.

## Table of contents

- [Status](#status)
- [Files of a recipe](#files-of-a-recipe)
- [Inputs](#inputs)
  - [VPN type](#vpn-type)
- [Outputs](#outputs)
- [Use the outputs of a different node](#use-the-outputs-of-a-different-node)
- [Add a recipe](#add-a-recipe)
- [Related pages](#related-pages)

## Status

| Recipe | Status |
|---|---|
| `sandbox/aws` | Tested |
| `sandbox/azure`, `sandbox/google` | They agree with the AWS recipe, but they are not tested. |
| `sandbox/vagrant-vbox` | Not tested |
| `approuter/docker` | Not tested |

The node type `sandbox` is a VPN node. The node type `approuter` deploys an application that uses the network of a VPN node.

## Files of a recipe

| File | Contents | Type |
|---|---|---|
| `main.tf` | The call of the bootstrap module | Only for this recipe |
| `<cloud>-input.tf` | The inputs of this cloud, for example the VM size | Only for this recipe |
| `input.tf` | The inputs of all `sandbox` recipes | Link to `common/sandbox/input.tf` |
| `output.tf` | The outputs of all `sandbox` recipes | Link to `common/sandbox/output.tf` |
| `cloud.tf` | The provider and the state storage | Link to `common/<cloud>-cloud.tf` |

The links are symbolic links. If you change a file in `common`, the change applies to all recipes that link to it.

`versions.json` contains the version of each provider. Do not put versions in the recipes. See [Change the Terraform versions](../vpnb/development.md#change-the-terraform-versions).

## Inputs

`vpnb` gives the inputs to Terraform as `TF_VAR_` variables. They come from `build-vars.sh`, from the command line and from `vpnb` itself.

```hcl
# Time interval in minutes before node is shut
# as no VPN clients connected during that time.
#
# @order: 21
# @tags: recipe,target-undeployed
# @value_inclusion_filter: ^[0-9]+$
# @value_inclusion_filter_message: The time interval should be a value greater than 0.
# @depends_on: idle_action=shutdown
#
variable "idle_shutdown_time" {
  description = "Time interval after last client disconnects ..."
  default     = 10
}
```

The lines with `@` are annotations. MyCS clients read them to make a form for the user. `vpnb` does not read them, and uses `operations/settings.py`.

| Annotation | Function |
|---|---|
| `@recipe_description`, `@is_bastion` | The description of the recipe, and if it deploys a VPN node |
| `@order` | The position of the input in the form |
| `@tags` | When the user can change the input: `recipe`, `target-undeployed` or `target-deployed` |
| `@accepted_values`, `@accepted_values_message` | The list of correct values, and the error message |
| `@value_inclusion_filter`, `@value_inclusion_filter_message` | A regular expression for correct values, and the error message |
| `@depends_on` | Shows the input only if a different input has this value |
| `@sensitive` | The value is a secret |
| `@target_key` | The input identifies the deployment |
| `@resource_instance_list`, `@resource_instance_data_list` | The VM and its data disk in the Terraform state |

### VPN type

The recipes change the VPN type of the user into the name that the modules use:

| `TF_VAR_vpn_type` | Modules and node |
|---|---|
| `wg` | `wireguard` |
| `ovpn` | `openvpn` |
| `ipsec`, and all other values | `ipsec` |

`vpnb` accepts only `ipsec` and `ovpn`. See [VPN types](../vpnb/design.md#vpn-types).

## Outputs

`vpnb` saves the outputs in `output.json` in the run directory. To read them in Python, use `core/node_output.py`.

| Output | Contents |
|---|---|
| `cb_managed_instances` | The VMs, with their address, ports, users, passwords and SSH key |
| `cb_node_description`, `cb_node_version` | Text for the user, and the version of the node image |
| `cb_root_ca_cert` | The CA certificate of the node |
| `cb_vpc_id`, `cb_vpc_name` | The network |
| `cb_deployment_networks`, `cb_deployment_security_group` | Where a different recipe can deploy an application |
| `cb_default_ssh_private_key`, `cb_default_ssh_key_pair` | The SSH key for applications |
| `cb_dns_configured`, `cb_internal_domain` | DNS data |
| `cb_internal_pdns_url`, `cb_internal_pdns_api_key` | The PowerDNS API of the node |
| `cb_vpn_type`, `cb_vpn_masking_available` | VPN data |
| `cb_idle_action` | `shutdown` or `none` |

> **Caution:** `vpnb` and other MyCS clients read these names. Do not change them.

## Use the outputs of a different node

An application can use the outputs of a VPN node as its inputs. `cookbook/common/space-node-vars.tf` contains these inputs. Use this form of the node type:

```text
<input_node>[@<cloud>]:<cookbook>:<recipe>
```

`vpnb` reads `output.json` of the input node. Then it gives each output to the recipe as a `TF_VAR_` variable.

## Add a recipe

1. Make the directory `cookbook/recipes/<node_type>/<cloud>`.
2. Make links to the shared files:

   ```bash
   cd cloud/cookbook/recipes/sandbox/example
   ln -s ../../../common/sandbox/input.tf input.tf
   ln -s ../../../common/sandbox/output.tf output.tf
   ln -s ../../../common/example-cloud.tf cloud.tf
   ```

3. Write `main.tf`. Use a relative path for the module:

   ```hcl
   module "bootstrap" {
     source = "../../../../modules/bootstrap/example"

     region    = var.region
     vpc_name  = local.space_domain
     vpn_type  = local.vpn_type
     vpn_users = split(",", local.vpn_users)
   }
   ```

4. Write the inputs of the cloud in `example-input.tf`.
5. Add the providers to `cookbook/versions.json`.
6. For a new cloud, also do the steps in [Add a cloud](../contributing/add-a-feature.md#add-a-cloud).
7. Validate the recipe, and run `tests/test_recipes.py`.
8. Add the recipe to the [status table](#status).

## Related pages

- [Modules](modules.md)
- [Local programs](local-programs.md)
- [Terraform helpers of vpnb](../vpnb/terraform.md)
