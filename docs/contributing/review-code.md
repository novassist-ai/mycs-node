# Review code

[Documents](../README.md) / [Start to contribute](README.md) / Review code

Use this page to examine your change before you open a pull request, and to review the change of a different person.

## Table of contents

- [Sequence of a review](#sequence-of-a-review)
- [All changes](#all-changes)
- [Changes of `vpnb`](#changes-of-vpnb)
- [Changes of Terraform code](#changes-of-terraform-code)
- [Changes of scripts on the node](#changes-of-scripts-on-the-node)
- [Changes of the router](#changes-of-the-router)
- [Security](#security)
- [Run the checks](#run-the-checks)
- [Related pages](#related-pages)

## Sequence of a review

1. Read the description of the pull request. Make sure that it tells the cause of the change.
2. Read the specification of the part. The [repository map](../architecture/repository-map.md#code-documents-and-tests) shows where it is.
3. Compare the code with the specification. If they are different, one of them must change.
4. Use the lists below for each part that the change touches.
5. Run the [checks](#run-the-checks).

Tell the author the file, the line, the effect of the problem and a possible correction. Show which problems must be corrected before the merge, and which are only proposals.

## All changes

- Does the change do only what the description tells?
- Is there a test that fails without the change?
- Does the code use a function that exists, and not a copy of it?
- Do the error messages tell the user what occurred and what to do?
- Do [values that must agree](../architecture/repository-map.md#values-that-must-agree) still agree?
- Did the author change the specification, the usage and the glossary?
- Does the text obey Simplified Technical English?

## Changes of `vpnb`

- Is the work in `operations`, and not in `commands` or `dashboard`?
- Does each operation that can stop a node call `router.release` first?
- Can the user see the plan before the cloud changes?
- Does the operation also work after an interruption, or when it runs two times?
- Does the code have a timeout for each network call?
- Does it operate in Docker, where only the project directory is available?
- Does it operate on macOS, Linux and Windows?

## Changes of Terraform code

- Did the author make the same change in the AWS, Azure and Google modules?
- Does the plan for a node that exists replace the VM or the data volume? If it does, is this in the description?
- Is each output with a secret marked as `sensitive`?
- Is the name of each output that starts with `cb_` the same as before?
- Is the new provider in `versions.json`?

## Changes of scripts on the node

- Can the script run two times with the same result?
- Does the script operate with an empty configuration value?
- Is the persistent data in `/data`?
- Does the change operate on a stand-alone node and on a managed node?
- Does the change operate after a restart of the node, and after `deploy-node -u`?
- Did the author test the change on a real node?

## Changes of the router

- Does `router.sh` use only the syntax of BusyBox ash?
- Can LAN traffic go around the tunnel, also for a short time?
- Can the user always disconnect the router?
- Does `cmd_remove` remove all new settings?
- Does the change keep the software of the router manufacturer as it is?
- Did the author test the change with a real router?

## Security

Examine these items for all changes:

- There are no secrets in the code, in test data, in logs or in command lines.
- Data from the user, the cloud, the node and the router is validated before use.
- A value goes to a program as a separate argument, not as part of a shell command.
- Files with keys have the mode `0600`.
- A new open port is necessary, and it is in the [table of open ports](../architecture/security.md#open-ports).
- The connection examines the certificate or the host key of the other side.
- The license of a new dependency permits its use with the [Elastic License 2.0](../../LICENSE).

## Run the checks

Run the checks for the files that the change touches:

| Files | Commands, from the repository root |
|---|---|
| `docs`, and all other `.md` files | `venv/bin/python -m pytest docs/checks` |
| `apps/clients/vpn-node-builder` | `cd apps/clients/vpn-node-builder`, and then the [vpnb tests](../vpnb/development.md#do-the-tests) |
| `router/router.sh`, `operations/router.py` | Also the [OpenWrt test](../vpnb/development.md#do-the-tests) |
| `cloud` | `tests/test_recipes.py`, and [`terraform validate`](../cloud/README.md#validate-a-recipe) |
| `image/scripts`, and other Bash files | `bash -n <file>`, and the commands in the [Bash standards](../coding-standards/bash.md) |
| `libs/shared/app/golang` | `gofmt -l .` and `go vet ./...` |

## Related pages

- [Coding standards](../coding-standards/README.md)
- [Add a feature](add-a-feature.md)
- [Security](../architecture/security.md)
- [Workflows and releases](../delivery/README.md)
