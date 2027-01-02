# Node image

[Documents](../README.md) / Node image

The node image is an Ubuntu disk image with all programs of a VPN node. The code calls the node "bastion".

The image contains no configuration. Terraform supplies the configuration when it deploys a node. The node then configures itself at its first start.

```mermaid
flowchart LR
  U[Ubuntu image] --> P[Packer]
  S[image/scripts/config] --> P
  W[image/www] --> P
  M[mycs-node release] --> P
  P --> I[Node image]
  I --> N[VPN node]
  T[Terraform configuration] --> N
```

| Page | Read it to |
|---|---|
| [Image build](build.md) | Understand or change the build |
| [KVM image](kvm-image.md) | Build an image for KVM, OpenStack or Proxmox |

## Table of contents

- [Files](#files)
- [Status of the targets](#status-of-the-targets)
- [Build an image](#build-an-image)
  - [Other targets](#other-targets)
  - [Variables of the build](#variables-of-the-build)
- [Release an image](#release-an-image)
- [Problems](#problems)
- [Related pages](#related-pages)

## Files

| Path | Contents |
|---|---|
| `image/build/` | Scripts that build, publish and delete images |
| `image/packer/` | Packer templates, one for each target |
| `image/scripts/config/` | Scripts that install and configure the node. See [Services and scripts](../node/services.md). |
| `image/www/` | Files for the web server of the node |

## Status of the targets

| Target | Status |
|---|---|
| AWS | GitHub Actions builds and publishes this image. `vpnb` uses it. |
| KVM | GitHub Actions builds and publishes this image. |
| Google, Azure, OVHcloud, Vagrant | There are build scripts, but no automatic builds. |

## Build an image

Usually, [GitHub Actions](build.md#github-actions) builds the images. To build an AWS image on your computer, do these steps:

1. Install [Packer](https://www.packer.io/), the [AWS CLI](https://aws.amazon.com/cli/), the [GitHub CLI](https://cli.github.com/) and [jq](https://jqlang.org/).
2. Log in to GitHub with `gh auth login`.
3. Set your AWS credentials:

   ```bash
   export AWS_ACCESS_KEY_ID=...
   export AWS_SECRET_ACCESS_KEY=...
   export AWS_DEFAULT_REGION=us-east-1
   ```

4. Build the image. The arguments are the region and the version:

   ```bash
   cd image
   ./build/build-aws-image.sh us-east-1 dev
   ```

The name of the image is `mycs-node-image_dev`.

> **Caution:** If an image with this name exists, the script deletes it first.

To deploy a node with this image, see [Deploy a node with your changes](../vpnb/development.md#deploy-a-node-with-your-changes).

### Other targets

| Target | Command | Necessary program |
|---|---|---|
| KVM | `./build/build-qcow2-image.sh <version> [amd64\|arm64]` | QEMU and xorriso |
| Google | `./build/build-google-image.sh <version>` | Google Cloud SDK |
| Azure | `./build/build-azure-image.sh <version> <location>` | Azure CLI |
| OVHcloud | `./build/build-ovh-image.sh <version> <region>` | OpenStack CLI |
| Vagrant | `./build/build-vagrant-image.sh <version>` | Vagrant and VirtualBox |

### Variables of the build

| Variable | Default | Function |
|---|---|---|
| `IS_DEV_BUILD` | `yes` | `no` makes a production build |
| `MYCS_NODE_RELEASE_REPO` | `novassist-ai/mycs-node` | The repository that contains the `mycs-node` releases |

## Release an image

1. Push the change to `dev`. The workflow makes a `-devN` image.
2. Do a test with `vpnb-dev`.
3. Merge `dev` into `main`. The workflow makes the production image.

Each workflow also starts the build of the `vpnb` Docker image, with the name of the new node image. See [Workflows and releases](../delivery/README.md).

## Problems

| Problem | Read |
|---|---|
| The build does not complete | [Image build](build.md#problems) |
| A node does not start correctly | [First start](../node/startup.md#problems) |
| The network of a node does not operate | [Network](../node/network.md#problems) |

## Related pages

- [Architecture](../architecture/README.md)
- [VPN node](../node/README.md)
- [Terraform code](../cloud/README.md)
