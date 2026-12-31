# MyCloudSpace node

This repository contains the MyCS VPN node: the machine image, the Terraform code
that deploys it, and the CLI that you use to manage it.

## Deploy a VPN node

[Docker](https://docs.docker.com/get-docker/) is necessary. Install the CLI:

```bash
brew tap novassist-ai/tap
brew install vpn-node-builder
vpnb --help
```

Then follow the [usual procedure](apps/clients/vpn-node-builder/docs/usage.md#usual-procedure).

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

## Contents

| Path | Contents | Documentation |
|------|----------|---------------|
| [`apps/clients/vpn-node-builder`](apps/clients/vpn-node-builder/) | The `vpnb` CLI | [README](apps/clients/vpn-node-builder/README.md) |
| [`image`](image/) | The node image and its configuration scripts | [README](image/README.md) |
| [`cloud`](cloud/) | Terraform recipes, modules and test deployments | [README](cloud/README.md) |
| [`cicd/scripts`](cicd/scripts/) | Scripts for versions, releases and cleanup | [README](cicd/scripts/README.md) |
| [`libs/shared/app/golang`](libs/shared/app/golang/) | Utility programs for local recipes | [README](libs/shared/app/golang/README.md) |

The source code of the `mycs-node` service is not in this repository. The image
build downloads the service from the GitHub releases.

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

## Write documentation

Write all documentation in
[ASD-STE100 Simplified Technical English](https://www.asd-ste100.org/):

- Use short sentences: a maximum of 20 words in a procedure, and 25 words in a
  description.
- Use the active voice. In a procedure, start with the verb.
- Give one instruction in each sentence.
- Use one word for one meaning. Do not use a different word for the same thing.
- Do not use contractions, slang or abbreviations that you did not explain.

## License

[GNU General Public License v3.0](LICENSE)
