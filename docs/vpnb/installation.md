# Installation

[Documents](../README.md) / [vpnb](README.md) / Installation

The installation puts a small launcher on your computer. The launcher starts the
Docker image `ghcr.io/novassist-ai/vpn-node-builder`. The image contains Python,
Terraform, the cloud CLIs, the recipes and the Terraform modules. Thus, you do
not have to install these tools.

## Table of contents

- [Before you start](#before-you-start)
- [Channels](#channels)
- [Install on macOS or Linux](#install-on-macos-or-linux)
- [Install on Windows](#install-on-windows)
- [Use Docker without the launcher](#use-docker-without-the-launcher)
- [Commands of the launcher](#commands-of-the-launcher)
- [Update the CLI](#update-the-cli)
- [Node image](#node-image)
- [Next step](#next-step)
- [Related pages](#related-pages)

## Before you start

- Install [Docker](https://docs.docker.com/get-docker/) and start it.
- Make sure that your computer can connect to `ghcr.io`.

## Channels

| Command | Docker image | Node image |
|---------|--------------|------------|
| `vpnb` | `ghcr.io/novassist-ai/vpn-node-builder:latest` | Production: `mycs-node-image_X.Y.Z` |
| `vpnb-dev` | `ghcr.io/novassist-ai/vpn-node-builder:dev` | Development: `mycs-node-image_X.Y.Z-devN` |

To use a specified release, set `VPNB_IMAGE`:

```bash
export VPNB_IMAGE=ghcr.io/novassist-ai/vpn-node-builder:0.9.0
vpnb doctor
```

## Install on macOS or Linux

1. Install the launcher:

   ```bash
   brew tap novassist-ai/tap
   brew install vpn-node-builder
   ```

2. Make sure that the launcher operates correctly:

   ```bash
   vpnb --help
   ```

The formula installs `vpnb` and `vpnb-dev`. The first command downloads the
Docker image. This can take some minutes.

To install the launcher from the `dev` branch, use
`brew install --HEAD vpn-node-builder`.

## Install on Windows

1. Start Docker Desktop.
2. Get the scripts from
   [`apps/clients/vpn-node-builder/scripts`](../../apps/clients/vpn-node-builder/scripts): `vpnb.cmd`, `vpnb.ps1`,
   `vpnb-dev.cmd` and `vpnb-dev.ps1`.
3. Put all of them in one directory that is in your `PATH`. The `vpnb-dev` scripts use the
   `vpnb` scripts.
4. Run `vpnb --help`.

There is no Windows release package at this time.

## Use Docker without the launcher

```bash
docker run --privileged --rm -it \
  -p 4495:4495 -p 4495:4495/udp \
  -e "VPNB_WORKSPACE_NAME=$(basename "$(pwd)")" \
  -v "$(pwd):/work" -w /work \
  ghcr.io/novassist-ai/vpn-node-builder:latest \
  --help
```

Always set `VPNB_WORKSPACE_NAME`. If you do not set it, the workspace name is
`work` for all projects. See [Workspace name](usage.md#workspace-name).

## Commands of the launcher

The launcher does these commands on your computer. It does not send them to the
container.

| Command | Function |
|---------|----------|
| `pull` | Downloads the Docker image of the channel |
| `update` | Deletes the local Docker image, and then downloads it again |
| `--version` or `-V` | Shows the version of the launcher and of the Docker image |

```text
$ vpnb --version
launcher 0.9.0
image    0.9.0 (ghcr.io/novassist-ai/vpn-node-builder:latest)
```

## Update the CLI

1. Update the launcher:

   ```bash
   brew update && brew upgrade vpn-node-builder
   ```

2. Update the Docker image:

   ```bash
   vpnb update
   ```

A `brew upgrade` does not update the Docker image. The recipes, the Terraform
modules and the node image name are in the Docker image. Thus, step 2 is
necessary to get a new release.

## Node image

Each Docker image contains the name of a node image and the account that owns it.
`vpnb doctor` shows the name.

| Variable | Function | Development | Production |
|----------|----------|-------------|------------|
| `TF_VAR_bastion_image_name` | Node image name | Latest `X.Y.Z-devN` | Latest `X.Y.Z` |
| `TF_VAR_bastion_image_owner` | AWS account that owns the AMI | `244289018343` | `975050267636` |
| `TF_VAR_bastion_image_bucket_prefix` | Google bucket prefix | `mycsimages` | `mycsimages` |
| `TF_VAR_bastion_image_storage_account_prefix` | Azure storage account prefix | `mycs` | `mycs` |
| `TF_VAR_bastion_image_container` | Azure container | `nodeimage` | `nodeimage` |

To use a different node image, set the variables in `build-vars.sh`:

```bash
export TF_VAR_bastion_image_name=mycs-node-image_0.1.0-dev*
export TF_VAR_bastion_image_owner=244289018343
```

On AWS, the name can contain the wildcards `*` and `?`. If more than one AMI
agrees with the name, Terraform uses the most recent AMI.

## Next step

Follow the [usual procedure](usage.md#usual-procedure).

## Related pages

- [Usage](usage.md)
- [Troubleshooting](troubleshooting.md)
- [Workflows and releases](../delivery/README.md)
