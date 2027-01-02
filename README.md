# MyCloudSpace node

This repository contains the MyCloudSpace (MyCS) VPN node. It has the node image, the Terraform code that deploys a node, and `vpnb`, the command line interface (CLI) that manages it.

**[Read the documents](docs/README.md)**. The start page shows which pages to read for each task.

## Deploy a VPN node

[Docker](https://docs.docker.com/get-docker/) is necessary. Install the CLI:

```bash
brew tap novassist-ai/tap
brew install vpn-node-builder
vpnb --help
```

Then follow the [usual procedure](docs/vpnb/usage.md#usual-procedure). You can also [connect a home router](docs/router/user-guide.md) to the node.

AWS is the only cloud that is tested at this time.

## How the parts operate together

```mermaid
flowchart LR
  IMG[image/<br/>Packer] -->|makes| AMI[Node image]
  CLI[vpnb CLI] -->|runs| TF[cloud/<br/>Terraform]
  TF -->|starts a VM from| AMI
  TF -->|sends the configuration| NODE[VPN node]
  AMI --> NODE
```

1. Packer makes a node image. The image contains all programs, but no
   configuration.
2. The `vpnb` CLI runs a Terraform recipe.
3. Terraform starts a VM from the node image and gives it a configuration file.
4. At the first start, the node reads the file and configures its services.

[Architecture](docs/architecture/README.md) contains the full design.

## Contents

| Path | Contents | Documents |
|---|---|---|
| [`docs`](docs/) | All documents | [Start page](docs/README.md) |
| [`apps/clients/vpn-node-builder`](apps/clients/vpn-node-builder/) | The `vpnb` CLI | [vpnb](docs/vpnb/README.md), [Router](docs/router/README.md) |
| [`image`](image/) | The node image and its configuration scripts | [Node image](docs/image/README.md), [VPN node](docs/node/README.md) |
| [`cloud`](cloud/) | Terraform recipes, modules and test deployments | [Terraform code](docs/cloud/README.md) |
| [`cicd/scripts`](cicd/scripts/) | Scripts for versions, releases and cleanup | [Workflows and releases](docs/delivery/README.md) |
| [`libs/shared/app/golang`](libs/shared/app/golang/) | Programs for local recipes | [Local programs](docs/cloud/local-programs.md) |

The source code of the `mycs-node` service is not in this repository. The image build downloads the service from the GitHub releases.

## Branches and releases

| Branch | Function |
|--------|----------|
| `dev` | Development. A push makes `-devN` releases. |
| `main` | Production. A merge from `dev` makes `X.Y.Z` releases. |

| Workflow | Status |
|----------|--------|
| Node image, development | [![Build Bastion Images (dev)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-image-dev.yml/badge.svg?branch=dev)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-image-dev.yml?query=branch%3Adev) |
| Node image, production | [![Build Bastion Images (prod)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-image-prod.yml/badge.svg?branch=main)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-image-prod.yml?query=branch%3Amain) |
| CLI, development | [![Build vpn-node-builder (dev)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-vpn-node-builder-dev.yml/badge.svg?branch=dev)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-vpn-node-builder-dev.yml?query=branch%3Adev) |
| CLI, production | [![Build vpn-node-builder (prod)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-vpn-node-builder-prod.yml/badge.svg?branch=main)](https://github.com/novassist-ai/mycs-node/actions/workflows/build-vpn-node-builder-prod.yml?query=branch%3Amain) |

[Workflows and releases](docs/delivery/README.md) tells how to make a release.

## Contribute

1. Read [Start to contribute](docs/contributing/README.md).
2. Obey the rules in [AGENTS.md](AGENTS.md). They apply to persons and to AI agents.
3. Find the page for your task on the [start page](docs/README.md#change-the-code).

## License

The license is the [Elastic License 2.0](LICENSE) (ELv2). You can use, copy, change and distribute the software. You must not supply it to other persons as a hosted or managed service. The text in `LICENSE` is the authority.

The releases before this license change stay under the GNU General Public License v3.0. The programs of other projects in the node image and in the Docker image keep their own licenses.
