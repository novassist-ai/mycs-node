# Troubleshooting

[Documents](../README.md) / [vpnb](README.md) / Troubleshooting

This page gives the solution for each known problem. Always run `vpnb doctor` first. It shows most configuration problems. To see the
commands that `vpnb` runs, add `-d` to the command.

## Table of contents

- [Configuration](#configuration)
  - [`cloud-creds.sh` or `build-vars.sh` is missing](#cloud-credssh-or-build-varssh-is-missing)
  - [The credentials are not correct](#the-credentials-are-not-correct)
  - [The license question shows again](#the-license-question-shows-again)
  - [The workspace name is `work`](#the-workspace-name-is-work)
  - [`this project did not deploy it`](#this-project-did-not-deploy-it)
  - [No node types or cloud targets show](#no-node-types-or-cloud-targets-show)
- [Deployment](#deployment)
  - [`vpnb does not support WireGuard deployments`](#vpnb-does-not-support-wireguard-deployments)
  - [`'openvpn' is not a correct value for TF_VAR_vpn_type`](#openvpn-is-not-a-correct-value-for-tf_var_vpn_type)
  - [Terraform tells you that a module is not installed or that its source changed](#terraform-tells-you-that-a-module-is-not-installed-or-that-its-source-changed)
  - [`vpnb` cannot make the state storage](#vpnb-cannot-make-the-state-storage)
  - [Azure: two regions use the same storage account](#azure-two-regions-use-the-same-storage-account)
  - [Local recipes: a utility program is missing](#local-recipes-a-utility-program-is-missing)
- [Router](#router)
  - [`There is no SSH server at ...`](#there-is-no-ssh-server-at-)
  - [The host key is not the key that you approved](#the-host-key-is-not-the-key-that-you-approved)
  - [`The router has a different VPN`](#the-router-has-a-different-vpn)
  - [`The installation would change packages that the router already has`](#the-installation-would-change-packages-that-the-router-already-has)
  - [The status is `no tunnel to ...`](#the-status-is-no-tunnel-to-)
  - [The router is connected, but the LAN has no internet connection](#the-router-is-connected-but-the-lan-has-no-internet-connection)
  - [The LAN has no internet connection and you cannot use `vpnb`](#the-lan-has-no-internet-connection-and-you-cannot-use-vpnb)
  - [The tunnel starts, but large pages do not load](#the-tunnel-starts-but-large-pages-do-not-load)
- [VPN](#vpn)
  - [`The node did not accept the password`](#the-node-did-not-accept-the-password)
  - [The download did not complete in 10 minutes](#the-download-did-not-complete-in-10-minutes)
  - [The download shows a certificate error](#the-download-shows-a-certificate-error)
  - [`The client tunnel script has not been retrieved`](#the-client-tunnel-script-has-not-been-retrieved)
  - [`port is already allocated`](#port-is-already-allocated)
  - [A WireGuard node does not supply a configuration](#a-wireguard-node-does-not-supply-a-configuration)
- [Related pages](#related-pages)

## Configuration

### `cloud-creds.sh` or `build-vars.sh` is missing

Go to the project directory. If the files do not exist, run `vpnb init`.

### The credentials are not correct

- Use the variable names from the `cloud-creds.sh` file. For AWS, these are
  `AWS_ACCESS_KEY` and `AWS_SECRET_KEY`.
- With Docker, the container can see only the project directory. Put the Google
  key file in that directory, and set `GOOGLE_CREDENTIALS` to
  `/work/<file name>`.

### The license question shows again

Type `yes`. `vpnb` does not accept `y`. The file
`.workspace/run/eula_accepted` keeps your answer.

### The workspace name is `work`

The Docker container did not get the name of your directory. Use the launcher, or
set `VPNB_WORKSPACE_NAME`.

### `this project did not deploy it`

A different project in your cloud account has the same workspace name. See
[Workspace name](usage.md#workspace-name).

### No node types or cloud targets show

The template links are not correct. This occurs when you change between Docker and
a native installation.

1. Delete the links: `rm -rf .workspace/templates`
2. Run `vpnb doctor`. It makes the links again.

## Deployment

### `vpnb does not support WireGuard deployments`

Set `TF_VAR_vpn_type` to `ipsec` or `ovpn` in `build-vars.sh`.

### `'openvpn' is not a correct value for TF_VAR_vpn_type`

- To deploy an OpenVPN node, use `ovpn`.
- To keep a node that an earlier release deployed with `openvpn`, use `ipsec`.
  Earlier releases deployed IPsec for this value.

### Terraform tells you that a module is not installed or that its source changed

Run the deployment again with `-i`.

### `vpnb` cannot make the state storage

- Make sure that the credentials can make an S3 bucket, a Google bucket or an
  Azure storage account.
- If AWS shows `OperationAborted`, the bucket was deleted a short time before.
  Wait some minutes, and then try again.

### Azure: two regions use the same storage account

This is a known problem. An Azure storage account name has a maximum of 24
characters, and `vpnb` cuts longer names. With a long workspace name, two regions
can get the same name. Use a short workspace name.

### Local recipes: a utility program is missing

This applies to `vagrant-vbox` and `docker`. From the repository root, run:

```bash
./apps/clients/vpn-node-builder/scripts/build-utils.sh :dev:clean-all:
```

## Router

### `There is no SSH server at ...`

- Connect the computer to the LAN or the main Wi-Fi of the router, not to the guest network.
- Disconnect the VPN on the computer.
- Make sure that SSH is on in the settings of the router.
- On a Mac, go to **System Settings > Privacy & Security > Local Network** and permit Docker.

### The host key is not the key that you approved

The router was reset, or a different device has its address. If you know the cause, use
**Remove the router** and then set up the router again.

### `The router has a different VPN`

`vpnb` does not change a VPN that it did not make. Turn off the VPN in the administration page
of the router, or remove the other IPsec configuration. Then try again.

### `The installation would change packages that the router already has`

`vpnb` stops, because such a change can damage the software of the router manufacturer. Update
the firmware of the router with the instructions of the manufacturer, and then try again.

### The status is `no tunnel to ...`

The node does not answer, and the LAN has no internet connection. The router tries again every
20 seconds. If the node is off, select **Disconnect the router**, and then start the node. To see
the messages of the router, run `logread -e vpnb` on the router.

If a firmware update deleted the packages, the LAN can have no internet connection. Set up the
router again. Then configure and connect the nodes again.

### The router is connected, but the LAN has no internet connection

Select **Show the router status**, or run `vpnb show-router`. While the router is connected, this
also examines the tunnel, the route of a LAN device, the DNS server and the firewall. Find the
first line with `FAILED` or `MISSING`:

- **Route into the tunnel**: Disconnect the router, and connect it again.
- **Internet through the tunnel, 56 bytes**: The node does not send the traffic to the internet.
- **Internet through the tunnel, 1300 bytes**: Only small packets go through. See
  [this section](#the-tunnel-starts-but-large-pages-do-not-load).
- **DNS through the tunnel**: The DNS server does not answer. Connect the router again. If the
  server of the node does not answer, the LAN then uses 1.1.1.1 through the tunnel.
- **Firewall**: Disconnect the router, and set up the router again.

If all lines are `ok`, turn off the VPN and the private DNS settings of the LAN device.

You can always select **Disconnect the router**, also when the status is not correct.

### The LAN has no internet connection and you cannot use `vpnb`

Connect to the router with SSH and run:

```bash
(cat /etc/vpnb/router.sh; echo cmd_disconnect) | sh -s
```

### The tunnel starts, but large pages do not load

Some routers have a hardware acceleration that does not operate with IPsec. On a GL.iNet router,
turn off **Network Acceleration**, or select its software mode.

## VPN

### `The node did not accept the password`

Use a user name and a password that were in `TF_VAR_vpn_users` when you deployed
the node. The node makes the VPN users only at its first start. Thus, a later
change to `TF_VAR_vpn_users` does not change the users of the node.

### The download did not complete in 10 minutes

The error shows the last cause. Do these steps:

1. Run `vpnb show-nodes`. Make sure that the node is on.
2. If the cause is `HTTP 404`, make sure that the user name is correct.
3. If the node is new, run the command again. The first start can be slow.
4. If the problem continues, connect to the node with SSH. Read
   `/var/log/init_instance.log`.

### The download shows a certificate error

This can occur when `TF_VAR_certify_bastion` is `true`. Make sure that your DNS
zone is correct and that the node name resolves to the node address.

### `The client tunnel script has not been retrieved`

The node must use OpenVPN and hide the traffic. Run `download-vpn-config`, and
then run `start-tunnel` again.

### `port is already allocated`

A different `vpnb` is open. The Docker launcher uses port 4495 for each `vpnb`. Close the
dashboard or the tunnel in the other terminal.

### A WireGuard node does not supply a configuration

`vpnb` cannot get the configuration of a WireGuard node. Use the MyCS client.

## Related pages

- [Usage](usage.md)
- [Router user guide](../router/user-guide.md)
- [First start of the node](../node/startup.md#problems)
- [Client VPN on the node](../node/client-vpn.md)
