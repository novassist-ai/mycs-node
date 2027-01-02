# vpnb design

[Documents](../README.md) / [vpnb](README.md) / vpnb design

This page is the specification of `vpnb`, the command line interface (CLI) that deploys and manages VPN nodes.

## Table of contents

- [Components](#components)
  - [Path of an operation](#path-of-an-operation)
- [Recipes and modules are one release](#recipes-and-modules-are-one-release)
- [Workspace](#workspace)
- [Names and state storage](#names-and-state-storage)
- [VPN types](#vpn-types)
- [Router](#router)
- [Checks](#checks)
- [Releases](#releases)
- [Related pages](#related-pages)

## Components

```mermaid
flowchart LR
  L[Launcher vpnb] --> D[Docker image]
  D --> C[Python CLI]
  C --> R[Recipes<br/>cloud/cookbook]
  R --> M[Modules<br/>cloud/modules]
  M --> N[VPN node]
  I[Node image] --> N
```

| Path in the repository | Function |
|------------------------|----------|
| `apps/clients/vpn-node-builder/scripts/vpnb-docker` | The launcher for macOS and Linux |
| `apps/clients/vpn-node-builder/src` | The Python CLI |
| `cloud/cookbook/recipes/<node_type>/<cloud>` | The Terraform recipes |
| `cloud/modules` | The Terraform modules that the recipes use |
| `libs/shared/app/golang` | The utility programs for local recipes |

The Python CLI has these packages:

| Package | Function |
|---------|----------|
| `commands` | The arguments of each command |
| `dashboard` | The full-screen dashboard. Only this package uses Textual |
| `operations` | The work of each command, for `commands` and `dashboard` |
| `core` | Paths, workspace, configuration files, license and VPN type rules |
| `cloud` | Credentials, regions, node status and power control |
| `router` | The SSH connection to the router, and the script that runs on it |
| `terraform` | State storage and Terraform commands |
| `ui` | Tables and error messages |

The operations do not ask questions and do not use `print`. They use `core/output.py`,
which writes to the terminal or to the output pane of the dashboard. A `print` in an
operation would damage the full-screen display.

`operations/deployment.py` gives an operation all data about one node: its recipe, its
directory, its variables and its cloud session. Start a new operation with
`open_deployment`. To read `output.json`, use `core/node_output.py`.

The dashboard runs each operation in a thread, and only one can run at a time. A different
thread reads the node status. Only the main thread can change the screen.

### Path of an operation

A command and an action of the dashboard call the same operation:

```mermaid
flowchart TB
  C[commands/nodes.py<br/>stop_node] --> O
  D[dashboard/app.py<br/>_do_stop] -->|in a thread| O[operations/nodes.py<br/>stop]
  O --> DP[operations/deployment.py<br/>open_deployment]
  DP --> CO[core<br/>workspace and files]
  O --> R[operations/router.py<br/>release]
  O --> CL[cloud/power.py<br/>aws, az or gcloud]
  O --> OUT[core/output.py<br/>terminal or output pane]
```

| Rule | Cause |
|---|---|
| `commands` and `dashboard` contain no work on a node | The two interfaces must always do the same |
| `core` does not import `operations` | The parts stay independent |
| An operation raises `VpnNodeBuilderError` with a message for the user | The command prints the message. The dashboard shows it in the output pane. |
| Only `dashboard` imports Textual | The direct commands stay fast |

To add a command or a setting, follow [Add a feature](../contributing/add-a-feature.md). A test makes sure that the dashboard has all commands and options.

`core/control_files.py` writes `cloud-creds.sh` and `build-vars.sh`. It tests the new text with Bash before it changes a file.

## Recipes and modules are one release

The Docker image contains the recipes and the modules from the same commit. The
recipes use relative module paths:

```hcl
module "bootstrap" {
  source = "../../../../modules/bootstrap/aws"
}
```

Thus, a release always deploys the modules that were tested with it. Do not
replace these paths with a remote source.

Earlier releases got the modules from the `dev` branch on GitHub. If a workspace
has such modules, `deploy-node` initializes Terraform again.

| Item | Path in the Docker image |
|------|--------------------------|
| Recipes | `/usr/local/lib/vpn-node-builder/cloud/cookbook` |
| Modules | `/usr/local/lib/vpn-node-builder/cloud/modules` |
| Project directory | `/work` |

## Workspace

`vpnb` looks for a `.workspace` directory in the current directory and in its
parent directories. If it does not find one, it makes one in the current
directory.

```text
<project directory>/
├── cloud-creds.sh
├── build-vars.sh
├── configs/<node_name>/              VPN client files
└── .workspace/
    ├── router/                       Address, SSH key, host key and backups of the router
    ├── templates/                    Links to the recipes
    └── run/
        ├── eula_accepted
        └── <node_type>/<cloud>/<region>/
            ├── output.json           Terraform outputs
            ├── *.pem                 SSH keys
            ├── client_tunnel         Only for OpenVPN with traffic masking
            ├── plan.log, apply.log
            └── .terraform/
```

## Names and state storage

`vpnb` keeps the Terraform state in the cloud. Each region has its own storage.
Nodes of different types in one region use the same storage.

| Item | Name |
|------|------|
| Node | `<workspace>-<cloud>-<region>` |
| S3 or Google bucket | `vpnb-<workspace>-<region>[-<suffix>]` |
| Azure storage account | `vpnb<workspace><region>[<suffix>]`, with a maximum of 24 characters |
| State key | `<node_type>` |

`VPNB_STATE_SUFFIX` in `build-vars.sh` is the optional suffix. It must not change while there
are nodes: `deploy-node`, `reinit-node` and `destroy-node` stop if the storage of a node would
change.

`vpnb` makes the node name. It ignores a `TF_VAR_name` value in `build-vars.sh`.

For `vagrant-vbox` and `docker`, the state is in the workspace.

> **Known problem:** Two Azure regions can get the same storage account name,
> because `vpnb` cuts names that are too long. This will be corrected before the
> Azure deployment tests.

## VPN types

The recipes accept `wg`, `ovpn` and `ipsec`. If a recipe gets a different value,
it deploys IPsec. If it gets no value, it deploys WireGuard.

`vpnb` does not permit this. `core/vpn_type.py` accepts only `ipsec` and `ovpn`,
and uses `ipsec` when there is no value. `vpnb` does this check before it starts
Terraform. The check does not apply to `destroy-node`. Thus, you can always
destroy a node.

WireGuard stays in the recipes and in the node image for other MyCS clients.

## Router

`vpnb` can connect an OpenWrt router to an IPsec node. [Router design](../router/design.md) is the specification.

Each operation that changes a node must call `router.release` first. After a destroy or a rebuild, it must call `router.forget`.

## Checks

| Command | Check |
|---------|-------|
| `init`, `doctor` | They show problems but do not stop |
| The dashboard | It asks for the license and for missing files, and shows other problems |
| Other commands | They stop if the license, a tool, a file or an argument is not correct |

## Releases

A merge into `dev` makes a development release, and a merge into `main` makes a production release. [Workflows and releases](../delivery/README.md) is the specification.

## Related pages

- [Development](development.md)
- [Terraform helpers](terraform.md)
- [Recipes](../cloud/recipes.md)
- [Router design](../router/design.md)
