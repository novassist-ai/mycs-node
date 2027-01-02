# Development

[Documents](../README.md) / [vpnb](README.md) / Development

This page tells you how to change, test and build `vpnb`. Developers run `vpnb` in a Python virtual environment. End users run the Docker
image. See [Installation](installation.md).

## Table of contents

- [Necessary tools](#necessary-tools)
- [Set up the environment](#set-up-the-environment)
- [Do the tests](#do-the-tests)
- [Change the Terraform versions](#change-the-terraform-versions)
- [Deploy a node with your changes](#deploy-a-node-with-your-changes)
- [Build the Docker image](#build-the-docker-image)
- [Get the name of the node image](#get-the-name-of-the-node-image)
- [Environment variables](#environment-variables)
- [Release](#release)
- [Related pages](#related-pages)

## Necessary tools

| Tool | When it is necessary |
|------|----------------------|
| Python 3.12 or later | Always |
| Terraform, `jq`, `aws`, `az`, `gcloud` | To deploy a node |
| Docker | To build the Docker image |
| Go 1.20 or later | To build the utility programs for local recipes |
| Vagrant and VirtualBox | For `vagrant-vbox` recipes |

## Set up the environment

All Python projects in this repository use the same virtual environment, in the folder `venv` of the repository root.

On macOS or Linux:

```bash
cd /path/to/mycs-node
python3.12 -m venv venv
venv/bin/python -m pip install -e "apps/clients/vpn-node-builder[dev]"
venv/bin/vpnb --help
```

On Windows:

```powershell
cd \path\to\mycs-node
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -e "apps/clients/vpn-node-builder[dev]"
venv\Scripts\vpnb.exe --help
```

To use `vpnb` without its path, run `source venv/bin/activate`. On Windows, run `venv\Scripts\Activate.ps1`.

## Do the tests

Run these commands before each commit:

```bash
cd apps/clients/vpn-node-builder
../../../venv/bin/python -m pytest
../../../venv/bin/python -m ruff check src tests
```

To run one test file, give its path:

```bash
../../../venv/bin/python -m pytest tests/test_router.py
```

| Test files | Examine |
|---|---|
| `test_cli.py`, `test_cli_help.py`, `test_commands_4x.py` | The commands and their help text |
| `test_operations.py`, `test_download_vpn_config.py`, `test_start_tunnel.py` | The operations on a node |
| `test_dashboard.py`, `test_dashboard_router.py` | The dashboard |
| `test_router.py`, `test_router_openwrt.py` | The router connection |
| `test_recipes.py`, `test_terraform_versions.py` | The recipes and the provider versions |
| `test_terraform.py`, `test_filters.py`, `test_state_owner.py` | Terraform and the state storage |
| `test_settings.py`, `test_environment.py`, `test_init.py` | The configuration files |
| `test_docker_scripts.py`, `test_clipboard.py` | The launchers |

The tests do not connect to a cloud. `tests/fake_tools.py` replaces the external programs.

If you change `src/vpn_node_builder/router` or `operations/router.py`, also test with real
OpenWrt systems. This test needs Docker, and takes some minutes:

```bash
VPNB_OPENWRT_TESTS=1 ../../../venv/bin/python -m pytest tests/test_router_openwrt.py
```

The test uses OpenWrt 21.02, 24.10 and 25.12. It has no strongSwan and no IPsec kernel
modules. Thus, also test a real tunnel with a real router before a release.

The tests also examine the recipes. They make sure that:

- Each recipe uses a relative module path.
- Each recipe gives the module only the inputs that the module has.
- Each provider of a recipe has a version in `versions.json`.

To validate a recipe with Terraform, run:

```bash
cd cloud/cookbook/recipes/sandbox/aws
terraform init -backend=false
terraform validate
```

## Change the Terraform versions

[`cloud/cookbook/versions.json`](../../cloud/cookbook/versions.json) contains
the version of Terraform and of each provider. The image build uses this file. To
change a version, do these steps:

1. Change the version in `versions.json`.
2. Build the Docker image.
3. For a node that exists, look at the plan with `vpnb-dev deploy-node ... -s`.
4. Commit the file. The next release contains the new version.

To do a test without a change to the file, give the versions to the build. Use exact
versions, with a space between them:

```bash
TERRAFORM_VERSIONS="terraform=1.5.7 aws=6.60.0" \
  ./apps/clients/vpn-node-builder/scripts/build-docker.sh dev dev
```

If you run `vpnb` or Terraform without Docker, apply the versions to your checkout:

```bash
./apps/clients/vpn-node-builder/scripts/apply_terraform_versions.py cloud/cookbook
```

The script writes `versions_override.tf.json` in each recipe. Git ignores these files.
Run the script again after each change to `versions.json`. If a recipe uses a new
provider, first add the provider to `versions.json`.

> **Caution:** A newer provider can change the Terraform state of a node. An older
> `vpnb` release then possibly cannot read this state.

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

The build does not copy local files, for example Terraform lock files and credentials. The file
`.dockerignore` in the repository root lists them.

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
| `VPNB_OPEN_REQUEST` | The file in which `vpnb` in Docker asks the macOS launcher to open a VPN profile. The launcher sets it. |
| `VPNB_CLIPBOARD_REQUEST` | The file in which `vpnb` in Docker asks the macOS or Windows launcher to copy a text. The launcher sets it, and deletes the file after the copy. |
| `VPNB_IMAGE` or `VPN_NODE_BUILDER_IMAGE` | The full name of the Docker image, for the launcher |
| `VPNB_REGISTRY_IMAGE` | The Docker image name without the tag, for the launcher |

For the node image variables, see [Installation](installation.md#node-image).

## Release

See [Make a release](../delivery/README.md#make-a-release).

## Related pages

- [Design](design.md)
- [Add a feature](../contributing/add-a-feature.md)
- [Python standards](../coding-standards/python.md)
- [Recipes](../cloud/recipes.md)
