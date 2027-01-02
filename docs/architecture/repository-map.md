# Repository map

[Documents](../README.md) / [Architecture](README.md) / Repository map

This page tells where the code is, which document describes it, and which tests examine it.

## Table of contents

- [Directories](#directories)
- [Code, documents and tests](#code-documents-and-tests)
- [Values that must agree](#values-that-must-agree)
- [Related pages](#related-pages)

## Directories

```text
mycs-node/
├── .github/workflows/         Build and release workflows
├── apps/clients/vpn-node-builder/
│   ├── Dockerfile             The vpnb Docker image
│   ├── scripts/               Launchers and build scripts
│   ├── src/vpn_node_builder/  The Python CLI
│   └── tests/                 The tests of the CLI and of the recipes
├── cicd/scripts/              Scripts for versions, releases and cleanup
├── cloud/
│   ├── cookbook/              Recipes, and versions.json
│   ├── modules/               Terraform modules
│   └── test/                  Test deployments for developers
├── docs/                      All documents
├── image/
│   ├── build/                 Scripts that build, publish and delete images
│   ├── packer/                One template for each target
│   ├── scripts/config/        Scripts that run on the node
│   └── www/                   Files for the web server of the node
└── libs/shared/app/golang/    Programs for local recipes
```

## Code, documents and tests

| Path | Document | Tests |
|---|---|---|
| `apps/clients/vpn-node-builder/src/vpn_node_builder` | [vpnb design](../vpnb/design.md) | `tests/`, with pytest |
| `.../vpn_node_builder/router` | [Router design](../router/design.md) | `test_router.py`, `test_router_openwrt.py` |
| `.../vpn_node_builder/terraform` | [Terraform helpers](../vpnb/terraform.md) | `test_terraform.py`, `test_filters.py` |
| `apps/clients/vpn-node-builder/scripts` | [Installation](../vpnb/installation.md), [Development](../vpnb/development.md) | `test_docker_scripts.py`, `test_terraform_versions.py` |
| `cloud/cookbook` | [Recipes](../cloud/recipes.md) | `test_recipes.py`, `terraform validate` |
| `cloud/modules` | [Modules](../cloud/modules.md), [DNS modules](../cloud/dns-modules.md) | `test_recipes.py` examines the inputs |
| `cloud/test` | [Test deployments](../cloud/test-deployments.md) | Manual |
| `image/build`, `image/packer` | [Image build](../image/build.md), [KVM image](../image/kvm-image.md) | The image workflows |
| `image/scripts/config` | [Services and scripts](../node/services.md) | Manual, on a test node |
| `image/www` | [Services and scripts](../node/services.md#web-server) | Manual |
| `libs/shared/app/golang` | [Local programs](../cloud/local-programs.md) | The Docker build compiles them |
| `cicd/scripts` | [CI/CD scripts](../delivery/scripts.md) | Manual, with the option `-d` |
| `.github/workflows` | [Workflows and releases](../delivery/README.md) | A pull request to `dev` |
| `docs` | [Write documents](../contributing/write-documents.md) | `docs/checks` |

> **Known limit:** The scripts in `image/scripts/config` have no automatic tests. Test a change of these scripts on a real node.

## Values that must agree

Some values are in more than one file. If you change one of them, change all of them.

| Value | Files |
|---|---|
| IPsec proposals | `configure_strongswan`, `create_ipsecvpn_user`, `router/profile.py` |
| Interface ID `30317` | `router/profile.py`, `router/router.sh` |
| VPN type names | `cloud/cookbook/common/sandbox/input.tf`, `core/vpn_type.py` |
| Defaults of the settings | `cloud/cookbook/common/sandbox/input.tf`, `operations/settings.py` |
| Inputs of the three cloud modules | `__inputs.tf` in `bootstrap/aws`, `bootstrap/azure` and `bootstrap/google` |
| Sections of `/etc/mycs/config.yml` | `bastion-config/bastion.tf`, and the scripts that read them |

## Related pages

- [Architecture](README.md)
- [Add a feature](../contributing/add-a-feature.md)
- [Coding standards](../coding-standards/README.md)
