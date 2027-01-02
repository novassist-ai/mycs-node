# KVM image build

[Documents](../README.md) / [Node image](README.md) / KVM image build

This page tells how to build a node image for KVM. OpenStack, CloudStack and
Proxmox can use this image. The image has the `qcow2` format.

The images for AWS, Azure, Google and OVHcloud do not use this build. See
[Node image build](build.md).

## Table of contents

- [Computers that can build the image](#computers-that-can-build-the-image)
- [Prepare your computer](#prepare-your-computer)
  - [macOS](#macos)
  - [Linux](#linux)
- [Build the image](#build-the-image)
- [Start the image in UTM](#start-the-image-in-utm)
- [Publish the image](#publish-the-image)
- [GitHub Actions](#github-actions)
- [Related pages](#related-pages)

## Computers that can build the image

By default, the script builds an image for the processor of your computer.

| Computer | Image | Speed |
|----------|-------|-------|
| Linux, `amd64`, with `/dev/kvm` | `amd64` | Fast |
| Linux, `arm64`, with `/dev/kvm` | `arm64` | Fast |
| Mac with an Apple processor | `arm64` | Fast |
| Mac with an Intel processor | `amd64` | Fast |
| All | A different processor | Very slow. Set `QCOW2_ALLOW_TCG=1`. |

## Prepare your computer

### macOS

```bash
brew install packer qemu xorriso jq gh
gh auth login
```

The script finds the firmware files of QEMU automatically.

### Linux

```bash
sudo apt-get update
sudo apt-get install -y qemu-system-x86 qemu-system-arm qemu-utils qemu-efi-aarch64 \
  packer xorriso jq curl git
```

Also install the [GitHub CLI](https://cli.github.com/), and run `gh auth login`. Your user must be in the group `kvm`.

If you have a Mac and Linux is necessary, make an Ubuntu VM in UTM. Then build the
image in this VM.

## Build the image

```bash
cd image
./build/build-qcow2-image.sh [IMAGE_VERSION] [ARCH]

# Examples
./build/build-qcow2-image.sh dev              # The processor of your computer
./build/build-qcow2-image.sh 0.1.0 arm64      # arm64
./build/build-qcow2-image.sh 0.1.0 amd64      # amd64
```

The script does these steps:

1. It finds the correct QEMU program for your computer.
2. It downloads the Ubuntu image.
3. It downloads the `mycs-node` service.
4. It runs Packer, and Packer runs `install_packages`.
5. It writes the image.

| Path | Contents |
|------|----------|
| `image/.build/qcow2/mycs-node-image_<version>.qcow2` | The image |
| `image/.build/qcow2/cache/` | The Ubuntu images |
| `build-qcow2-<processor>.log` | The log, in the current directory |

| Variable | Default | Function |
|----------|---------|----------|
| `QCOW2_MEMORY` | `8192` | Memory of the temporary VM, in MiB |
| `QCOW2_CPUS` | `4` | Processors of the temporary VM |
| `QCOW2_DISK_SIZE` | `25600M` | Disk size |
| `QCOW2_HEADLESS` | `true` | `false` shows the console of the VM |
| `UBUNTU_RELEASE` | `resolute` | Ubuntu release |

> **Caution:** Do not add `qemuargs` to the Packer template. They remove the disk
> and the firmware from the VM, and the build does not complete.

## Start the image in UTM

1. In UTM, make a new VM and import the `.qcow2` file as a disk.
2. To log in, attach a cloud-init disk with the label `cidata`. It must contain
   `user-data` and `meta-data`.
3. Make sure that `/usr/local/lib/cloud-inceptor/` exists on the VM.

## Publish the image

```bash
export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=...
./build/build-qcow2-image.sh 0.1.0 arm64
./build/publish-qcow2-image.sh 0.1.0 arm64 dev
```

The script puts the image at this S3 address. The channel is `dev` or `prod`:

```
s3://novassist-public/mycs-releases/mycs-node/image/<channel>/mycs-node-image_<VERSION>_<ARCH>.qcow2
```

If an image with the same name exists, the script replaces it. All persons can
download the images. The script adds the necessary permission to the bucket.

| Script | Function |
|--------|----------|
| `publish-qcow2-image.sh <version> <processor> <channel>` | Publishes an image |
| `delete-qcow2-images.sh <channel> [processor]` | Shows the images |
| `delete-qcow2-images.sh --all <channel> [processor]` | Deletes the images |

## GitHub Actions

The two node image workflows also build and publish the KVM image.

- They always build the `amd64` image.
- They build the `arm64` image only if you start the workflow manually with
  `build_arm64=build`. This build is very slow, because the GitHub computers have
  no KVM for `arm64`.
- The development workflow deletes the old development images. The production
  workflow keeps all images.
- The two workflows use the `DEV_AWS_*` secrets to publish KVM images.

## Related pages

- [Node image](README.md)
- [Image build](build.md)
- [Test deployments](../cloud/test-deployments.md)
