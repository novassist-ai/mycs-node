# VPN node builder CLI (`vpnb`)

`vpnb` deploys and manages MyCS VPN nodes. It uses the Terraform recipes in
[`cloud/cookbook`](../../../cloud/cookbook).

With `vpnb`, you can:

- Do all tasks in a full-screen dashboard, or with direct commands.
- Make a project directory with the necessary configuration files.
- Deploy, update, stop, start and destroy VPN nodes.
- Download the VPN client configuration.
- Start a tunnel that hides the VPN traffic.

## How `vpnb` runs

| User | How `vpnb` runs |
|------|-----------------|
| End user | A launcher on the computer starts the Docker image `ghcr.io/novassist-ai/vpn-node-builder`. The project directory is mounted at `/work`. |
| Developer | A Python 3.12 virtual environment in this directory. |

The commands are the same in the two modes.

## Status of the cloud targets

| Target | Status |
|--------|--------|
| AWS | Tested. Use this target. |
| Google, Azure | The recipes agree with the AWS recipe, but they are not tested. The CI does not make node images for these clouds. |
| `vagrant-vbox` | Not tested. |

## Documentation

| Document | Contents |
|----------|----------|
| [Installation](docs/installation.md) | How to install the CLI with Homebrew, on Windows, or with Docker |
| [Usage](docs/usage.md) | The usual procedure and all commands |
| [Troubleshooting](docs/troubleshooting.md) | Problems and their solutions |
| [Development](docs/development.md) | How to change, test and build the CLI |
| [Design](docs/design.md) | Structure, paths, state storage and releases |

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

## License

The license is the same as for the `mycs-node` repository (GPL-3.0).
