# Development

Developers run `vpnb` in a Python virtual environment. End users run the Docker
image. See [Installation](installation.md).

## Necessary tools

| Tool | When it is necessary |
|------|----------------------|
| Python 3.12 or later | Always |
| Terraform 1.5.7, `jq`, `aws`, `az`, `gcloud` | To deploy a node |
| Docker | To build the Docker image |
| Go 1.20 or later | To build the utility programs for local recipes |
| Vagrant and VirtualBox | For `vagrant-vbox` recipes |

## Set up the environment

On macOS or Linux:

```bash
cd apps/clients/vpn-node-builder
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
vpnb --help
```

On Windows:

```powershell
cd apps\clients\vpn-node-builder
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
vpnb --help
```

## Do the tests

```bash
pytest
ruff check src tests
```

The tests also examine the recipes. They make sure that:

- Each recipe uses a relative module path.
- Each recipe gives the module only the inputs that the module has.

To validate a recipe with Terraform, run:

```bash
cd cloud/cookbook/recipes/sandbox/aws
terraform init -backend=false
terraform validate
```

## Deploy a node with your changes

```bash
cd /path/to/a-project-directory
export VPNB_COOKBOOK_PATH=/path/to/mycs-node/cloud/cookbook
export TF_VAR_bastion_image_name=mycs-node-image_dev
export TF_VAR_bastion_image_owner=244289018343
vpnb init
vpnb doctor
vpnb deploy-node sandbox aws -r us-east-1 -s
```

The recipes use relative module paths. Thus, Terraform uses the modules from your
checkout, with your changes. The directories `cookbook` and `modules` must stay
together.

## Build the Docker image

From the repository root:

```bash
./apps/clients/vpn-node-builder/scripts/build-docker.sh dev dev
docker run --rm ghcr.io/novassist-ai/vpn-node-builder:dev --version
docker run --rm ghcr.io/novassist-ai/vpn-node-builder:dev doctor
```

`vpnb-dev` then uses your local image. To go back to the published image, run
`vpnb-dev update`.

## Get the name of the node image

```bash
./apps/clients/vpn-node-builder/scripts/get-cloud-image.sh dev    # mycs-node-image_dev
./apps/clients/vpn-node-builder/scripts/get-cloud-image.sh ci     # Latest X.Y.Z-devN
./apps/clients/vpn-node-builder/scripts/get-cloud-image.sh prod   # Latest X.Y.Z
```

For `ci` and `prod`, AWS credentials are necessary.

## Environment variables

| Variable | Function |
|----------|----------|
| `VPNB_COOKBOOK_PATH` | The path of the cookbook. The `modules` directory must be beside it. |
| `EXT_COOKBOOK_PATH` | The path of external cookbooks |
| `VPNB_WORKSPACE_NAME` | The workspace name |
| `VPNB_SKIP_EULA` | `1` skips the license question. Use this only for tests. |
| `VPNB_IMAGE` or `VPN_NODE_BUILDER_IMAGE` | The full name of the Docker image, for the launcher |
| `VPNB_REGISTRY_IMAGE` | The Docker image name without the tag, for the launcher |

For the node image variables, see [Installation](installation.md#node-image).

## Release

See [Releases](design.md#releases).
