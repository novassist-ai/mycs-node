# Terraform helpers

[Documents](../README.md) / [vpnb](README.md) / Terraform helpers

The package `vpn_node_builder/terraform` runs Terraform for the `vpnb` commands.

| Module | Function |
|--------|----------|
| `lifecycle.py` | Runs `init`, `plan`, `apply`, `destroy` and `taint` |
| `backend.py` | Makes, finds and deletes the state storage |
| `region.py` | Sets the region and the node name (`TF_VAR_name`) |
| `runner.py` | Starts the Terraform process |
| `filters.py` | Removes lines from the console output |

For the names of the nodes and of the state storage, see
[Design](design.md#names-and-state-storage).

## Table of contents

- [Terraform command](#terraform-command)
- [Delete the state storage](#delete-the-state-storage)
- [Console filters](#console-filters)
- [Related pages](#related-pages)

## Terraform command

`vpnb` runs `terraform -chdir=<recipe>` and sets `TF_DATA_DIR` to
`<run directory>/.terraform`. Thus, more than one node can use the same recipe.

## Delete the state storage

`delete_backend_resources()` deletes the storage of one region. Only
`vpnb destroy-all` uses it, after it destroys all nodes.

| Storage | What it deletes |
|---------|-----------------|
| `s3`, `gcs` | The bucket and its contents |
| `azurerm` | The storage account. It keeps the resource group `default`. |

## Console filters

A filter changes only the console output. The log files always contain the full
output.

| Filter | Function |
|--------|----------|
| `HideRandomStringFilter` | Hides the generated passwords and API keys |
| `DropPlanOutNoteFilter` | Removes the note about the `-out` option |
| `drop_prefix(...)` | Removes the lines that start with a prefix |
| `compose_filters(...)` | Puts more than one filter together |

Add new filters to `filters.py`. Then give them to `run_terraform_tee` in
`lifecycle.py`.

## Related pages

- [vpnb design](design.md)
- [Recipes](../cloud/recipes.md)
- [vpnb development](development.md)
