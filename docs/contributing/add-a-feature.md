# Add a feature

[Documents](../README.md) / [Start to contribute](README.md) / Add a feature

This page shows which files to change for each type of feature. Each section has an example from the code.

## Table of contents

- [Find the correct part](#find-the-correct-part)
- [Add a command](#add-a-command)
- [Add a setting to the dashboard](#add-a-setting-to-the-dashboard)
- [Add a setting of the node](#add-a-setting-of-the-node)
- [Add a firewall rule](#add-a-firewall-rule)
- [Add a function of the router](#add-a-function-of-the-router)
- [Add a cloud](#add-a-cloud)
- [Before you complete the change](#before-you-complete-the-change)
- [Related pages](#related-pages)

## Find the correct part

| You want to | Section |
|---|---|
| Add a command or an action to `vpnb` | [Add a command](#add-a-command) |
| Let the user change a Terraform input that exists | [Add a setting to the dashboard](#add-a-setting-to-the-dashboard) |
| Send a new value to the node | [Add a setting of the node](#add-a-setting-of-the-node) |
| Add a service to the node | [Add a script](../node/services.md#add-a-script) |
| Permit traffic through the node | [Add a firewall rule](#add-a-firewall-rule) |
| Change what occurs on the router | [Add a function of the router](#add-a-function-of-the-router) |
| Support a new cloud | [Add a cloud](#add-a-cloud) |

## Add a command

Each command has an operation, a command function, a usage text and an action in the dashboard. This example shows `stop-node`.

1. Write the operation in `operations`. Start with `open_deployment`. Use `emit` for messages, and never use `print`:

   ```python
   def stop(target: NodeTarget) -> None:
       """Stop the VM of a node."""
       deployment = open_deployment(target, "stop_node")
       node = deployment.read_node()
       router.release(deployment)
       state = deployment.vm_state(node)
       if state != "running":
           raise VpnNodeBuilderError(f'Cannot stop a node with the state "{state}".')
       emit(f'\n[green]Stopping "{escape(node.address)}"...[/green]')
       deployment.stop_vm(node)
   ```

2. Write the command function in `commands`. It reads the arguments and calls the operation:

   ```python
   def stop_node(
       node_type: str = NODE_TYPE,
       cloud: str = CLOUD,
       region: str | None = REGION,
       debug: bool = DEBUG,
   ) -> None:
       """Stop a node that is on. This keeps the node and its data."""
       with run_operation(debug=debug):
           nodes.stop(NodeTarget(node_type, cloud, region))
   ```

3. Register the command in `commands/__init__.py`:

   ```python
   app.command("stop-node")(nodes.stop_node)
   ```

4. Add the usage text in `core/usage.py`. The key is the name that you gave to `open_deployment`:

   ```python
   "stop_node": _Usage("This CLI command stops a node that is on.", (_REGION,)),
   ```

5. Add the action in `dashboard/actions.py`:

   ```python
   Action("stop", "Stop the node", "stop-node"),
   ```

6. Add the method `_do_<id>` in `dashboard/app.py`:

   ```python
   def _do_stop(self, target: NodeTarget) -> None:
       self._run_simple("stop", target, nodes.stop)
   ```

7. If the action is not always possible, add its condition to `unavailable_reason` in `dashboard/actions.py`.
8. Add tests to `tests/test_operations.py` and `tests/test_dashboard.py`.
9. Describe the command in [Usage](../vpnb/usage.md#commands).

The test `test_each_command_and_option_is_in_the_dashboard` fails if a command or an option has no action.

If the operation stops or replaces the node, call `router.release` first. See [Router design](../router/design.md#operations-on-a-node).

## Add a setting to the dashboard

`operations/settings.py` contains the settings that the user can change in the dashboard. Add a `Setting` to the correct group:

```python
Setting("TF_VAR_idle_shutdown_time", "Idle minutes to stop", "10", pattern=_NUMBER),
```

| Field | Function |
|---|---|
| `name` | The variable in `build-vars.sh` |
| `label` | The text in the dashboard |
| `default` | The default of the recipe. The two values must agree. |
| `choices` | The list of correct values |
| `pattern` | A regular expression for the full value |
| `secret` | Hides the value |
| `example` | The format that an empty field shows |

Then do these steps:

1. If a new project must have the variable, add it to the template in `core/init_files.py`.
2. Add a test to `tests/test_settings.py`.
3. Add the variable to the table in [Usage](../vpnb/usage.md#build-varssh).

## Add a setting of the node

A value goes from `build-vars.sh` through Terraform to a script on the node. [Architecture](../architecture/README.md#life-of-a-node) shows the full path. This example adds the port of a new service.

1. Add the input to the recipes, in `cloud/cookbook/common/sandbox/input.tf`:

   ```hcl
   # The port of the example service
   #
   # @order: 120
   # @tags: recipe,target-undeployed
   # @value_inclusion_filter: ^[0-9]+$
   # @value_inclusion_filter_message: The port must be a number.
   #
   variable "example_port" {
     description = "The port of the example service."
     default     = ""
   }
   ```

2. Give the value to the module in the `main.tf` of each recipe:

   ```hcl
   example_port = var.example_port
   ```

3. Add the variable to `__inputs.tf` of each bootstrap module. Give it to `bastion-config` in `config.tf`.
4. Add the variable to `cloud/modules/bastion-config/__inputs.tf`.
5. Add the value to the template `bastion_config` in `cloud/modules/bastion-config/bastion.tf`:

   ```yaml
   example:
     port: '${var.example_port}'
   ```

6. Use the value in a script on the node. The library `common` changes each key into a variable with the prefix `config_`:

   ```bash
   source $SCRIPT_HOME/common

   if [[ -n $config_example_port ]]; then
     echo "The example service uses port $config_example_port."
   fi
   ```

7. Run `tests/test_recipes.py`. It fails if a recipe gives a module an input that the module does not have.
8. Add the value to the table in [First start](../node/startup.md).

An old node image does not know the new value, and a new image can get a configuration without it. Thus, the script must operate when the variable is empty.

## Add a firewall rule

Use the functions in `image/scripts/config/common`. Do not call `nft` directly, because the rules must also be in the saved file.

```bash
network_nft_ensure_init
network_nft_add_input iifname "$public_itf" udp dport "$config_example_port" accept
network_nft_save
```

| Function | Chain |
|---|---|
| `network_nft_add_input`, `network_nft_insert_input` | Traffic to the node |
| `network_nft_add_forward`, `network_nft_insert_forward` | Traffic through the node |
| `network_nft_add_nat`, `network_nft_insert_nat` | Replacement of the source address |
| `network_nft_add_mangle` | Maximum packet size |

`add` puts the rule at the end of the chain, and `insert` puts it at the start.

If clients on the internet use the port, also open it in the cloud firewall. Change `bastion.tf` for AWS and OpenStack, and `firewall.tf` for Azure and Google. Then add the port to the table in [Security](../architecture/security.md#open-ports).

## Add a function of the router

1. Write a function with the prefix `cmd_` in `router/router.sh`. The shell is BusyBox ash, not Bash:

   ```sh
   # cmd_example <network>: one line that tells what the function does.
   cmd_example() {
     [ -n "$1" ] || fail "The name of the network is empty."
     uci set "network.vpnb_example=interface" || fail "Could not change the network settings."
     uci commit network
     say "The example is ready."
   }
   ```

2. Make sure that each new name starts with `vpnb`.
3. Remove the settings of the function in `cmd_remove`. If they apply only while the router is connected, remove them in `unroute_lan`.
4. Call the function from `operations/router.py`:

   ```python
   shell.run(["cmd_example", settings.lan], show=True)
   ```

5. Add tests to `tests/test_router.py` and `tests/test_router_openwrt.py`. Run the [OpenWrt test](../vpnb/development.md#do-the-tests).
6. Change [Router design](../router/design.md).

Never give a secret to a function as part of the SSH command. `RouterShell.run` sends the arguments through the input of SSH.

## Add a cloud

A new cloud needs changes in all parts:

| Step | Files |
|---|---|
| 1. Build a node image | `image/packer/build-<cloud>.pkr.hcl`, `image/build/build-<cloud>-image.sh` |
| 2. Make the cloud resources | `cloud/modules/bootstrap/<cloud>`, with the same interface as `aws` |
| 3. Make the recipe | `cloud/cookbook/recipes/sandbox/<cloud>`. See [Add a recipe](../cloud/recipes.md#add-a-recipe). |
| 4. Set the provider version | `cloud/cookbook/versions.json` |
| 5. Read the credentials and regions | `core/credentials.py`, `cloud/credentials.py`, `cloud/regions.py` |
| 6. Read and change the VM state | `cloud/nodes.py`, `cloud/power.py` |
| 7. Make the state storage | `terraform/backend.py` |
| 8. Examine the address of the node | `operations/node_address.py` |
| 9. Add the settings | `operations/settings.py`, `core/init_files.py` |
| 10. Install the CLI of the cloud | `scripts/prepare-image.sh`, which the Docker build runs |
| 11. Add a test deployment | `cloud/test/bastion/<cloud>` |
| 12. Describe the cloud | [Terraform code](../cloud/README.md), [Recipes](../cloud/recipes.md), [Image](../image/README.md), [Usage](../vpnb/usage.md) |

Search for a cloud that exists to find all files, for example:

```bash
grep -rln '"azure"' apps/clients/vpn-node-builder/src
```

## Before you complete the change

Follow [Review code](review-code.md). Then open a pull request to `dev`.

## Related pages

- [Start to contribute](README.md)
- [Repository map](../architecture/repository-map.md)
- [vpnb design](../vpnb/design.md)
- [Services and scripts](../node/services.md)
