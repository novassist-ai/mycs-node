# Router user guide

[Documents](../README.md) / [Router](README.md) / Router user guide

This page tells you how to connect the local area network (LAN) of a router to an IPsec node.

## Table of contents

- [Before you start](#before-you-start)
- [Set up the router](#set-up-the-router)
- [Connect the router to a node](#connect-the-router-to-a-node)
- [Effects of the connection](#effects-of-the-connection)
- [Changes of a node](#changes-of-a-node)
- [Remove the router](#remove-the-router)
- [Router commands](#router-commands)
- [Related pages](#related-pages)

## Before you start

- Make sure that the router uses OpenWrt and has SSH with the user `root`. Other Linux routers are not supported.
- Deploy an IPsec node. See [Usage](../vpnb/usage.md#usual-procedure).
- Add a VPN user that only the router uses. Do this in `build-vars.sh` before you deploy the node.

## Set up the router

Do this procedure one time for each router.

1. Connect your computer to the LAN or the main Wi-Fi of the router.
2. In the dashboard, select **Set up the router**.
3. Type the address and the root password of the router. If the router has no password, keep the field empty.
4. Select **Configure**.
5. Make sure that the host key is the key of your router.
6. If `vpnb` asks for it, restart the router.

`vpnb` uses the password only to install an SSH key, and does not save it. Before the first change, it saves a backup of the router configuration in `.workspace/router`.

> **Caution:** Do not give the backup to other persons. It contains passwords.

`vpnb` installs the packages `strongswan-full`, `ip-full` and `xfrm` if they are missing. If the installation would change a package that the router already has, `vpnb` stops. It does not change the administration page or the VPN settings of the router manufacturer.

## Connect the router to a node

1. Select the node, and then select **Configure the router VPN**.
2. Select the VPN user of the router.
3. Select **Connect the router**.

You can configure the router for more than one node. If the router is connected to a different node, `vpnb` disconnects it from that node first.

## Effects of the connection

While the router is connected:

- All IPv4 traffic and all DNS queries of the LAN go through the node.
- The router blocks IPv6 traffic to the internet and IPv6 DNS queries.
- Guest networks use the normal connection.
- The router connects again after a restart.
- If the tunnel stops, the LAN has no internet connection until the tunnel starts again.
- **The node does not stop when it is idle.** This can cost money.

To go back to the normal connection, select **Disconnect the router**. You can do this at any time, also when the tunnel does not operate.

## Changes of a node

Before `vpnb` stops, starts, deploys or destroys a node, it disconnects the router from that node. After the operation, connect the router again.

When you destroy or rebuild a node, `vpnb` also removes its VPN from the router. If the router does not answer, `vpnb` does this later.

## Remove the router

Select **Remove the router**. This deletes all settings that `vpnb` added to the router. The installed packages stay.

## Router commands

You can also use direct commands:

```bash
vpnb setup-router 192.168.1.1
vpnb configure-router <NODE_TYPE> <CLOUD> -r <REGION> -u <USER>
vpnb connect-router <NODE_TYPE> <CLOUD> -r <REGION>
vpnb show-router
vpnb disconnect-router
vpnb remove-router
```

This example connects a GL.iNet router to a node in Ireland:

```bash
vpnb setup-router 192.168.8.1
vpnb configure-router sandbox aws -r eu-west-1 -u router
vpnb connect-router sandbox aws -r eu-west-1
```

| Option | Function |
|---|---|
| `setup-router --port`, `--lan` | The SSH port, and the OpenWrt network that uses the VPN. The default network is `lan`. |
| `setup-router --restart` | Restarts the router without a question, if this is necessary |
| `setup-router -y` | Accepts the host key without a question |
| `configure-router -p` | The VPN password. The default is the password in `build-vars.sh`. |
| `remove-router --force` | Also forgets a router that does not answer |

## Related pages

- [Router problems](../vpnb/troubleshooting.md#router)
- [Router design](design.md)
- [vpnb usage](../vpnb/usage.md)
