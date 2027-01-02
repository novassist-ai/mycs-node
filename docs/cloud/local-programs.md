# Local programs

[Documents](../README.md) / [Terraform code](README.md) / Local programs

The recipes `sandbox/vagrant-vbox` and `approuter/docker` use the Go programs in `libs/shared/app/golang`. Terraform runs these programs, and not the user. The Docker image of `vpnb` contains them.

| Program | Function |
|---------|----------|
| `system-env` | Shows data about the computer as JSON: operating system, paths, network and DNS |
| `vagrant-exec` | Runs `vagrant` and gives the result in a form that Terraform can read |
| `vboxmanage-exec` | Runs `VBoxManage`. It stops the VM safely before it changes a disk. |

## Table of contents

- [Build](#build)
- [Output of `system-env`](#output-of-system-env)
- [Options of the other programs](#options-of-the-other-programs)
- [Change a program](#change-a-program)
- [Related pages](#related-pages)

## Build

Go 1.20 or later is necessary. From the repository root, run:

```bash
# For your computer. The result is in .build/bin/.
./apps/clients/vpn-node-builder/scripts/build-utils.sh :dev:clean-all:

# For a different platform. The result is in .build/releases/.
./apps/clients/vpn-node-builder/scripts/build-utils.sh :release:clean-all: linux amd64
```

The recipe directories contain links to `.build/bin`.

## Output of `system-env`

The file `cookbook/common/system-env.tf` runs `system-env` and reads this JSON text:

```json
{
  "version": "0.9.0",
  "buildTimestamp": "...",
  "os": "linux",
  "arch": "amd64",
  "paths": { "globalDataDir": "...", "localDataDir": "..." },
  "network": {
    "defaultItf": "eth0",
    "defaultIP": "192.0.2.10",
    "defaultNetwork": "192.0.2.0/24",
    "gatewayIP": "192.0.2.1",
    "nameservers": ["192.0.2.1"],
    "publicIP": "203.0.113.5"
  },
  "tools": { "vagrantInstalled": "false", "vboxInstalled": "false" },
  "vbox": { "defaultBridge": "", "vboxmanageCLI": "" },
  "error": "",
  "msgs": []
}
```

The program gets the public IP address from `http://ifconfig.me`. Thus, it needs an internet connection.

## Options of the other programs

| Program | Option | Function |
|---|---|---|
| `vagrant-exec` | `-info <file>` | Waits for this file, and returns its contents in `vminfo` |
| `vagrant-exec` | `-timeout <seconds>` | The maximum time to wait for the file |
| `vboxmanage-exec` | `-shutdown` | Stops the VM before the command |

The other arguments go to `vagrant` or `VBoxManage`. The programs write the output of these tools to `vagrant.out` and `vboxmanage.out`.

## Change a program

1. Change the code in `cmd/<program>`. The files with `windows` in their name contain the code for Windows.
2. If you change the JSON output, also change the recipes that read it.
3. Obey the [Go standards](../coding-standards/go.md), and run `go vet ./...`.
4. Build the programs for all platforms that you changed.

> **Known limit:** These programs have no automatic tests. The Docker build of `vpnb` only compiles them.

The build puts the version and the build time in `internal.Version` and `internal.BuildTimestamp`.

## Related pages

- [Recipes](recipes.md)
- [vpnb development](../vpnb/development.md)
