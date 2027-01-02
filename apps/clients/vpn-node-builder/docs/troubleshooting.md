# Troubleshooting

Always run `vpnb doctor` first. It shows most configuration problems. To see the
commands that `vpnb` runs, add `-d` to the command.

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
