# vpnb

[Documents](../README.md) / vpnb

`vpnb` is the command line interface (CLI) that deploys and manages VPN nodes. It uses the Terraform [recipes](../cloud/recipes.md).

With `vpnb`, you can:

- Do all tasks in a full-screen dashboard, or with direct commands.
- Make a project directory with the necessary configuration files.
- Deploy, update, stop, start and destroy VPN nodes.
- Download the VPN client configuration.
- Connect an OpenWrt router to a node.
- Start a tunnel that hides the VPN traffic.

| Page | Read it to |
|---|---|
| [Installation](installation.md) | Install the CLI with Homebrew, on Windows, or with Docker |
| [Usage](usage.md) | Follow the usual procedure, and find all commands |
| [Troubleshooting](troubleshooting.md) | Correct a problem |
| [Design](design.md) | Understand the structure, the workspace and the state storage |
| [Development](development.md) | Change, test and build the CLI |
| [Terraform helpers](terraform.md) | Change how `vpnb` runs Terraform |

## Table of contents

- [Quick start](#quick-start)
- [How `vpnb` runs](#how-vpnb-runs)
- [Status of the cloud targets](#status-of-the-cloud-targets)
- [Related pages](#related-pages)

## Quick start

```bash
brew install novassist-ai/tap/vpn-node-builder

mkdir my-nodes && cd my-nodes
vpnb init
# Edit cloud-creds.sh and build-vars.sh.
vpnb doctor
vpnb deploy-node sandbox aws -r us-east-1 -s    # Show the plan only
vpnb deploy-node sandbox aws -r us-east-1       # Deploy
vpnb                                            # Open the dashboard
```

## How `vpnb` runs

| User | How `vpnb` runs |
|---|---|
| End user | A launcher on the computer starts the Docker image `ghcr.io/novassist-ai/vpn-node-builder`. The project directory is mounted at `/work`. |
| Developer | A Python 3.12 virtual environment in the repository root. |

The commands are the same in the two modes.

## Status of the cloud targets

| Target | Status |
|---|---|
| AWS | Tested. Use this target. |
| Google, Azure | The recipes agree with the AWS recipe, but they are not tested. The workflows do not make node images for these clouds. |
| `vagrant-vbox` | Not tested. |

## Related pages

- [Router](../router/README.md)
- [Terraform code](../cloud/README.md)
- [Workflows and releases](../delivery/README.md)
