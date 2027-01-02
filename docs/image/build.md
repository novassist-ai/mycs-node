# Node image build

[Documents](../README.md) / [Node image](README.md) / Node image build

This page is the specification of the node image build. To build an image, see [Node image](README.md#build-an-image).

## Table of contents

- [Two phases](#two-phases)
- [Build scripts](#build-scripts)
- [Build sequence](#build-sequence)
- [What `install_packages` does](#what-install_packages-does)
- [Image names](#image-names)
- [GitHub Actions](#github-actions)
- [Problems](#problems)
  - [Packer cannot find a plugin](#packer-cannot-find-a-plugin)
  - [The build stops because cloud-init is not complete](#the-build-stops-because-cloud-init-is-not-complete)
  - [The build cannot download the `mycs-node` service](#the-build-cannot-download-the-mycs-node-service)
  - [OVHcloud does not accept the login](#ovhcloud-does-not-accept-the-login)
  - [The image is incomplete](#the-image-is-incomplete)
- [Related pages](#related-pages)

## Two phases

| Phase | Time | What occurs |
|-------|------|-------------|
| Build | Packer runs on a temporary VM | The VM gets the programs and the scripts. All services are off. |
| Start | The first start of a node | `init_instance` reads the configuration and configures the services. |

The image contains no passwords, DNS zones or network configuration. Terraform
supplies these data when it deploys a node. See
[Node configuration at the first start](../node/startup.md).

## Build scripts

The scripts are in `image/build/`.

| Script | Target | Processor | Base image | CI |
|--------|--------|-----------|------------|----|
| `build-aws-image.sh` | AWS | `arm64` | Ubuntu 26.04 | Yes |
| `build-qcow2-image.sh` | KVM | `amd64` or `arm64` | Ubuntu 26.04 | Yes |
| `build-ovh-image.sh` | OVHcloud | `amd64` | Ubuntu 24.04 | No |
| `build-google-image.sh` | Google | `amd64` | Ubuntu 22.04 | No |
| `build-azure-image.sh` | Azure | `amd64` | Ubuntu 22.04 | No |
| `build-vagrant-image.sh` | VirtualBox | `amd64` | Ubuntu 22.04 | No |

> **Known limit:** `install_packages` uses PowerDNS packages for Ubuntu 26.04.
> The builds with an older Ubuntu release are not tested with this version of the
> script.

For each target, there is also a `delete-*-images.sh` script. For all targets
except Vagrant, there is a `publish-*-image.sh` script. The publish script copies
an image to other regions or to a public location.

Do not use `create-release.sh`. It is an old script for a `master` branch, and
this repository has no such branch. To make a release, merge `dev` into `main`.

## Build sequence

```mermaid
flowchart LR
  S[Build script] --> D[Download the<br/>mycs-node service]
  D --> P[Packer]
  P --> V[Temporary VM]
  V --> I[install_packages]
  I --> A[Image]
  A --> R[Publish to regions]
```

1. The build script examines the necessary tools.
2. It makes the directory `image/.download/`. This directory contains the version
   and the `mycs-node` service. The service comes from the GitHub releases of
   `novassist-ai/mycs-node`.
3. It deletes an image that has the same name.
4. It runs Packer. Packer copies these files to a temporary VM:

```
file  .download/           → /tmp/download
file  scripts/config/      → /tmp/inceptor-scripts
file  www/                 → /tmp/www-static-home
shell chmod +x + install_packages
```

5. Packer runs `install_packages` on the VM.
6. Packer makes the image and deletes the VM.

The build script writes a log file, for example `build-aws-us-east-1.log`. The
file is in the directory where you started the script.

## What `install_packages` does

`install_packages` runs only during the build. It installs these programs:

| Function | Programs |
|----------|----------|
| Network | nftables, DHCP server |
| VPN | OpenVPN, WireGuard, strongSwan |
| VPN traffic masking | udp-speeder, udp2raw, kcptun |
| DNS | PowerDNS server and recursor, DNSDist, Pi-hole (Docker image) |
| Web | Apache |
| Mail | Postfix |
| Proxy | Squid |
| Containers | Docker |
| MyCS control | mycs-node, mycs-daemon, Tailscale, Headscale |
| Certificates and updates | certbot, unattended-upgrades |

It stops and disables all services. It also copies these files:

| Path in the repository | Path in the image |
|------------------------|-------------------|
| `image/scripts/config/*` | `/usr/local/lib/cloud-inceptor/` |
| `image/scripts/config/rc.local` | `/etc/rc.local` |
| `image/www/` | `/var/www/html/` |

At the end, it removes the SSH host keys, the shell history, the package cache and
the cloud-init data. Thus, each new node gets its own keys and its own identity.

## Image names

| Target | Name |
|--------|------|
| AWS | `mycs-node-image_<version>` |
| KVM | `mycs-node-image_<version>_<processor>.qcow2` in S3 |
| OVHcloud | `mycs-node-image_<version>` |
| Google | `mycs-node-image-<version>`, with `-` in place of `.` |
| Azure | `mycs-node-image-<environment>_<location>` |
| Vagrant | `mycloudspace/mycs-node-image` |

## GitHub Actions

| Workflow | Start | Result |
|----------|-------|--------|
| `build-image-dev.yml` | A push to `dev` that changes the image files, or manual | `mycs-node-image_X.Y.Z-devN` |
| `build-image-prod.yml` | A push to `main` that changes the image files, or manual | `mycs-node-image_X.Y.Z` |

Each workflow does these steps. [Workflows and releases](../delivery/README.md) shows how the workflows operate together.

1. It calculates the version with `cicd/scripts/generate-version.sh`.
2. The development workflow deletes the old development images.
3. It builds the AWS image in `us-east-1` and copies it to other regions.
4. It builds the [KVM image](kvm-image.md) and puts it in S3.
5. It makes the git tag.
6. It starts the CLI workflow with the name of the new image.

A change to the documentation does not start an image build.

These repository secrets are necessary:

| Secret | Function |
|--------|----------|
| `DEV_AWS_ACCESS_KEY_ID`, `DEV_AWS_SECRET_ACCESS_KEY` | Development images, and all KVM images |
| `PROD_AWS_ACCESS_KEY_ID`, `PROD_AWS_SECRET_ACCESS_KEY` | Production images |

## Problems

### Packer cannot find a plugin

```bash
cd packer
packer init build-aws.pkr.hcl   # or the template of a different target
```

### The build stops because cloud-init is not complete

`install_packages` waits for a maximum of 180 seconds. Make sure that the
temporary VM can connect to the Ubuntu servers. Then start the build again.

### The build cannot download the `mycs-node` service

Log in to GitHub with `gh auth login`. Your account must have access to the
releases of `novassist-ai/mycs-node`.

### OVHcloud does not accept the login

```bash
export OS_OPENRC_FILE=/path/to/openrc.sh
source "$OS_OPENRC_FILE"
openstack token issue
pip install python-openstackclient
packer plugins install github.com/hashicorp/openstack
```

### The image is incomplete

The Packer templates permit an SSH disconnection during `install_packages`. Thus,
a disconnection does not always stop the build. Read the log file and make sure
that `install_packages` completed.

## Related pages

- [Node image](README.md)
- [KVM image](kvm-image.md)
- [Services and scripts](../node/services.md)
- [Workflows and releases](../delivery/README.md)
