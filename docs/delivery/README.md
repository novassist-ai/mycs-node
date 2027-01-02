# Workflows and releases

[Documents](../README.md) / Workflows and releases

This page is the specification of the GitHub Actions workflows in `.github/workflows`, and of the releases that they make.

## Table of contents

- [Overview](#overview)
- [Branches](#branches)
- [Workflows](#workflows)
  - [Docker tags of `vpnb`](#docker-tags-of-vpnb)
- [Versions](#versions)
- [Secrets](#secrets)
- [Make a release](#make-a-release)
- [Related pages](#related-pages)

## Overview

```mermaid
flowchart TB
  PR[Pull request to dev] --> CHK[Build vpnb for a test<br/>nothing is published]
  CHK --> DEV[dev branch]
  DEV -->|image files changed| ID[build-image-dev]
  DEV -->|CLI or cloud files changed| VD[build-vpn-node-builder-dev]
  ID -->|starts, with the image name| VD
  VD --> TD[vpnb:dev and vpnb_X.Y.Z-devN]
  DEV -->|merge| MAIN[main branch]
  MAIN -->|image files changed| IP[build-image-prod]
  MAIN -->|CLI or cloud files changed| VP[build-vpn-node-builder-prod]
  IP -->|starts, with the image name| VP
  VP --> TP[vpnb:latest and vpnb_X.Y.Z]
  TP --> HB[Homebrew formula]
```

The image workflow must complete before the CLI workflow, because the `vpnb` Docker image contains the name of the node image.

## Branches

| Branch | Function |
|---|---|
| `dev` | Development. A push makes `-devN` releases. |
| `main` | Production. A merge from `dev` makes `X.Y.Z` releases. |

Open a pull request to `dev`. Do not push a change directly to `main`.

## Workflows

| Workflow | Branch | Starts when these files change | Result |
|---|---|---|---|
| `build-image-dev.yml` | `dev` | `image/build`, `packer`, `scripts`, `www` | `mycs-node-image_X.Y.Z-devN` |
| `build-image-prod.yml` | `main` | The same | `mycs-node-image_X.Y.Z` |
| `build-vpn-node-builder-dev.yml` | `dev`, and pull requests to `dev` | `apps/clients/vpn-node-builder`, `cloud/cookbook`, `cloud/modules`, `libs/shared/app/golang` | `vpnb_X.Y.Z-devN` |
| `build-vpn-node-builder-prod.yml` | `main` | The same | `vpnb_X.Y.Z`, and the Homebrew formula |

- You can also start each workflow manually. The CLI workflows accept the name of a node image.
- A change to `docs` starts no workflow. Run the [document checks](../contributing/write-documents.md#checks) on your computer.
- A pull request builds the Docker image and runs `--version`, `--help` and `doctor`. It does not run the Python tests.

### Docker tags of `vpnb`

| Branch | Tags of `ghcr.io/novassist-ai/vpn-node-builder` |
|---|---|
| `dev` | `:dev`, `:X.Y.Z-devN` |
| `main` | `:latest`, `:X.Y.Z` |

The published images operate on `amd64` and `arm64`.

## Versions

`cicd/scripts/generate-version.sh` calculates each version from the git tags. Do not write a version in a file. [CI/CD scripts](scripts.md#generate-versionsh) contains the format of the tags.

## Secrets

The workflows need these repository secrets:

| Secret | Function |
|---|---|
| `DEV_AWS_ACCESS_KEY_ID`, `DEV_AWS_SECRET_ACCESS_KEY` | Development images, and all KVM images |
| `PROD_AWS_ACCESS_KEY_ID`, `PROD_AWS_SECRET_ACCESS_KEY` | Production images |
| `HOMEBREW_TAP_TOKEN` | Write access to `novassist-ai/homebrew-tap`. If it is missing, the workflow does not update the formula. |

## Make a release

1. Merge the pull request into `dev`.
2. Wait for the development workflows.
3. Do a test with the development release:

   ```bash
   vpnb-dev update
   vpnb-dev doctor
   vpnb-dev deploy-node sandbox aws -r us-east-1 -s
   vpnb-dev deploy-node sandbox aws -r us-east-1
   ```

4. Connect a VPN client to the node. If the router code changed, also connect a real router.
5. Destroy the test node.
6. Open a pull request from `dev` to `main`, and merge it.
7. Wait for the production workflows.
8. Install the release, and run `vpnb --version`:

   ```bash
   brew update && brew upgrade vpn-node-builder
   vpnb update
   vpnb --version
   ```

If a release has a problem, correct it on `dev` and make a new release. Do not move a tag.

## Related pages

- [CI/CD scripts](scripts.md)
- [Image build](../image/build.md)
- [vpnb development](../vpnb/development.md)
- [Start to contribute](../contributing/README.md)
