# Design

This document tells how `vpnb` is made.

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

To add a setting of `build-vars.sh` to the dashboard, add it to `operations/settings.py`.
`core/control_files.py` writes the two configuration files. It tests the new text with bash
before it changes a file.

To add a command or an option:

1. Write the operation in `operations`.
2. Add the arguments in `commands`, and the usage text in `core/usage.py`.
3. Add an action in `dashboard/actions.py`, and the method `_do_<id>` in `dashboard/app.py`.

A test makes sure that the dashboard has all commands and options.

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

`operations/router.py` has the operations, and `router/router.sh` does the work on the router.
For each operation, `vpnb` sends the script through SSH and runs one function of it. Files and
keys go through the input of SSH. Thus, they are not in a command line.

The router keeps the truth in `/etc/vpnb`: the configured nodes and the active node. The project
keeps only the connection data, and the nodes to remove when the router answers again.

| Part of the router | Use |
|--------------------|-----|
| Network `vpnb0` (`proto xfrm`) | The tunnel interface. strongSwan gives it the address |
| Routing table 7667 | The default route through the tunnel |
| Rules 500 to 502 for the LAN | Local networks, then table 7667, then `unreachable`. Thus, nothing goes around the tunnel |
| Firewall zone `vpnb` | NAT for the LAN traffic |
| Firewall redirect `vpnb-dns` | Sends DNS queries of the LAN to the DNS server of the node |
| `/etc/swanctl/conf.d/vpnb-*.conf` | One connection for each node |
| Service `vpnb` | Starts the tunnel again after a restart of the router or the node |

Linux deletes the route in table 7667 together with the last address of `vpnb0`, when a tunnel
stops. Thus, each start of a tunnel adds the route again. A `ping` from the router through
`vpnb0` also operates without this route, and does not show that the LAN has a connection.

Rules 500 to 502 and the redirect exist only while the router is connected. All names start with
`vpnb`, and `cmd_remove` deletes them.

An operation that changes a node calls `router.release` first, because the computer that runs
Terraform can be behind the tunnel. After a destroy or a rebuild, `router.forget` removes the
configuration. A router problem shows a caution but does not stop these operations.

The proposals in `router/profile.py` must agree with `configure_strongswan` in the node image.

## Checks

| Command | Check |
|---------|-------|
| `init`, `doctor` | They show problems but do not stop |
| The dashboard | It asks for the license and for missing files, and shows other problems |
| Other commands | They stop if the license, a tool, a file or an argument is not correct |

## Releases

The two workflows build the CLI:

| Workflow | Branch | Docker tags | Git tag |
|----------|--------|-------------|---------|
| `build-vpn-node-builder-dev.yml` | `dev` | `:dev`, `:X.Y.Z-devN` | `vpnb_X.Y.Z-devN` |
| `build-vpn-node-builder-prod.yml` | `main` | `:latest`, `:X.Y.Z` | `vpnb_X.Y.Z` |

- A change to the CLI, the recipes, the modules or the utility programs starts
  the workflow.
- A pull request to `dev` builds the image and does a short test. It does not
  publish the image.
- A new node image also starts the workflow. The workflow puts the name of the
  node image in the Docker image.
- The production workflow also updates the Homebrew formula in
  [`novassist-ai/homebrew-tap`](https://github.com/novassist-ai/homebrew-tap).
  For this, the `HOMEBREW_TAP_TOKEN` secret is necessary.

To make a production release, merge `dev` into `main`.
