# CI/CD scripts

[Documents](../README.md) / [Workflows and releases](README.md) / CI/CD scripts

The directory `cicd/scripts` contains the scripts for versions, releases and cleanup.

| Script | Function |
|--------|----------|
| [`generate-version.sh`](#generate-versionsh) | Calculates the next release tag |
| [`bump-homebrew-vpn-node-builder.sh`](#bump-homebrew-vpn-node-buildersh) | Updates the Homebrew formula |
| [`cleanup_releases.sh`](#cleanup_releasessh) | Deletes old GitHub releases and tags |
| [`cleanup_workflow_logs.sh`](#cleanup_workflow_logssh) | Deletes old workflow logs |

Run the scripts in a git checkout of this repository. The option `-h` shows the
help text.

## Table of contents

- [`generate-version.sh`](#generate-versionsh)
- [`bump-homebrew-vpn-node-builder.sh`](#bump-homebrew-vpn-node-buildersh)
- [`cleanup_releases.sh`](#cleanup_releasessh)
- [`cleanup_workflow_logs.sh`](#cleanup_workflow_logssh)
- [Related pages](#related-pages)

## `generate-version.sh`

This script reads the tags and the branch name. It shows the next tag. It does not
make the tag.

| Branch | Tag | Function |
|--------|-----|----------|
| `dev` | `name_X.Y.Z-devN` | Development release |
| `*_dev` | `name_X.Y.Z-devN-<branch>-<timestamp>` | Release of a feature branch |
| `main` | `name_X.Y.Z` | Production release |
| `patch_name_X.Y.Z` | `name_X.Y.Z-patchN` | Correction of a release |

```bash
./cicd/scripts/generate-version.sh -n vpnb -b dev
```

| Option | Function |
|--------|----------|
| `-n`, `--name` | The application name. This option is necessary. |
| `-v`, `--version` | The major version. The default is `0`. |
| `-b`, `--branch` | The branch name. The default is `dev`. |
| `-d`, `--debug` | Shows the commands |

## `bump-homebrew-vpn-node-builder.sh`

This script changes the formula in a local checkout of `novassist-ai/homebrew-tap`.
It sets the archive address, the checksum and the license of a `vpnb_X.Y.Z` release. It does not
make a commit.

The production workflow of the CLI runs this script. For this, the
`HOMEBREW_TAP_TOKEN` secret is necessary. The token must have write access to the
tap repository. Development releases do not change the formula.

```bash
./cicd/scripts/bump-homebrew-vpn-node-builder.sh -t vpnb_0.9.0 -d /path/to/homebrew-tap
```

| Option | Function |
|--------|----------|
| `-t`, `--tag` | The release tag. This option is necessary. |
| `-d`, `--tap-dir` | The path of the tap checkout. The default is `./homebrew-tap`. |
| `-r`, `--repo` | The repository of the archive. The default is `novassist-ai/mycs-node`. |

## `cleanup_releases.sh`

This script deletes GitHub releases and git tags that are older than a date. For
each application, it always keeps the latest production release and the latest
development release.

> **Caution:** You cannot get deleted releases back. Use `-d` first to see what
> the script will delete.

```bash
./cicd/scripts/cleanup_releases.sh -D 2025-01-01 -d
./cicd/scripts/cleanup_releases.sh -D 2025-01-01 -p vpnb -k 2 -y
```

| Option | Function |
|--------|----------|
| `-D`, `--date` | Deletes items that are older than this date. This option is necessary. |
| `-p`, `--prefix` | Uses only names that start with this prefix |
| `-k`, `--keep` | The number of releases to keep of each type. The default is `1`. |
| `-r`, `--releases-only` | Deletes only releases and their tags |
| `-t`, `--tags-only` | Deletes only tags |
| `-y`, `--yes` | Does not ask for approval |
| `-d`, `--dry-run` | Shows the items but does not delete them |

`gh` with a login, or `GITHUB_TOKEN`, is necessary.

## `cleanup_workflow_logs.sh`

This script deletes the logs of completed workflow runs that are older than a
date. It uses the repository of the `origin` remote.

> **Caution:** You cannot get deleted logs back. Use `-d` first.

```bash
./cicd/scripts/cleanup_workflow_logs.sh -D 2025-01-01 -d
```

| Option | Function |
|--------|----------|
| `-D`, `--date` | Deletes the logs of runs before this date. This option is necessary. |
| `--delete-runs` | Deletes the full run, not only the log |
| `-y`, `--yes` | Does not ask for approval |
| `-d`, `--dry-run` | Shows the runs but does not delete them |

`gh` with a login, or `GITHUB_TOKEN`, is necessary. The token must have write
access to Actions.

## Related pages

- [Workflows and releases](README.md)
- [Bash standards](../coding-standards/bash.md)
