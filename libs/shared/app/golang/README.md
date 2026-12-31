# Utility programs for local recipes

The recipes `sandbox/vagrant-vbox` and `approuter/docker` use these programs. End
users do not run them. The Docker image of `vpnb` contains them.

| Program | Function |
|---------|----------|
| `system-env` | Shows data about the computer as JSON: operating system, paths, network and DNS |
| `vagrant-exec` | Runs `vagrant` and gives the result in a form that Terraform can read |
| `vboxmanage-exec` | Runs `VBoxManage`. It stops the VM safely before it changes a disk. |

## Build

Go 1.20 or later is necessary. From the repository root, run:

```bash
# For your computer. The result is in .build/bin/.
./apps/clients/vpn-node-builder/scripts/build-utils.sh :dev:clean-all:

# For a different platform. The result is in .build/releases/.
./apps/clients/vpn-node-builder/scripts/build-utils.sh :release:clean-all: linux amd64
```

The recipe directories contain links to `.build/bin`.

## Change a program

Do not change the JSON output without a change to the recipes that read it. The
build puts the version and the build time in `internal.Version` and
`internal.BuildTimestamp`.
