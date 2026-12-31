# Node image

This directory contains the files that make the MyCS node image. The image is an
Ubuntu disk image with all programs of a VPN node. The scripts call the node
"bastion".

The image contains no configuration. Terraform supplies the configuration when it
deploys a node. The node then configures itself at its first start.

| Path | Contents |
|------|----------|
| `build/` | Scripts that build, publish and delete images |
| `packer/` | Packer templates, one for each target |
| `scripts/config/` | Scripts that install and configure the node |
| `www/` | Files for the web server of the node |
| `docs/` | [Documentation](docs/README.md) |

## Status of the targets

| Target | Status |
|--------|--------|
| AWS | GitHub Actions builds and publishes this image. `vpnb` uses it. |
| KVM | GitHub Actions builds and publishes this image. |
| Google, Azure, OVHcloud, Vagrant | There are build scripts, but no automatic builds. |

## Build an image

Usually, GitHub Actions builds the images. See
[GitHub Actions](docs/build-design.md#github-actions). To build an AWS image on your
computer, do these steps:

1. Install [Packer](https://www.packer.io/), the
   [AWS CLI](https://aws.amazon.com/cli/), the
   [GitHub CLI](https://cli.github.com/) and [jq](https://jqlang.org/).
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

The name of the image is `mycs-node-image_dev`. If an image with this name exists,
the script deletes it first.

For other targets, these programs are also necessary:

| Target | Command | Program |
|--------|---------|---------|
| KVM | `./build/build-qcow2-image.sh <version> [amd64\|arm64]` | QEMU and xorriso |
| Google | `./build/build-google-image.sh <version>` | Google Cloud SDK |
| Azure | `./build/build-azure-image.sh <version> <location>` | Azure CLI |
| OVHcloud | `./build/build-ovh-image.sh <version> <region>` | OpenStack CLI |
| Vagrant | `./build/build-vagrant-image.sh <version>` | Vagrant and VirtualBox |

These variables change the build:

| Variable | Default | Function |
|----------|---------|----------|
| `IS_DEV_BUILD` | `yes` | `no` makes a production build |
| `MYCS_NODE_RELEASE_REPO` | `novassist-ai/mycs-node` | The repository that contains the `mycs-node` releases |

## Release an image

1. Push the change to `dev`. The workflow makes a `-devN` image.
2. Do a test with `vpnb-dev`.
3. Merge `dev` into `main`. The workflow makes the production image.

Each workflow also builds the `vpnb` Docker image with the name of the new node
image.

## Problems

- For build problems, see [Node image build](docs/build-design.md#problems).
- For a node that does not start correctly, see
  [Node configuration at the first start](docs/runtime-bootstrap-design.md#problems).
- For network problems, see [Network](docs/network-design.md#problems).

## License

[GNU General Public License v3.0](../LICENSE)
