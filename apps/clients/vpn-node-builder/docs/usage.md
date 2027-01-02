# Usage

This document tells you how to use `vpnb`. To install it, see
[Installation](installation.md).

- [Usual procedure](#usual-procedure)
- [Configuration files](#configuration-files)
- [Workspace name](#workspace-name)
- [Dashboard](#dashboard)
- [Router](#router)
- [Commands](#commands)

## Usual procedure

1. Make an empty project directory and go to it:

   ```bash
   mkdir my-nodes && cd my-nodes
   ```

2. Make the configuration files, and accept the
   [license agreement](https://novassist.ai/legal/):

   ```bash
   vpnb init
   ```

3. Put your cloud credentials in `cloud-creds.sh`.
4. Set the VPN type and the VPN users in `build-vars.sh`.
5. Make sure that the configuration is correct:

   ```bash
   vpnb doctor
   vpnb show-regions aws
   ```

6. Show the plan. This step does not change the cloud resources:

   ```bash
   vpnb deploy-node sandbox aws -r us-east-1 -s
   ```

7. Deploy the node:

   ```bash
   vpnb deploy-node sandbox aws -r us-east-1
   ```

8. Download the VPN client configuration:

   ```bash
   vpnb download-vpn-config sandbox aws -r us-east-1 -u user1 -p password1
   ```

9. Import the files from `configs/<node_name>/` into your VPN client.

To destroy the node when you do not need it, run
`vpnb destroy-node sandbox aws -r us-east-1`.

## Configuration files

The two files are bash scripts. `vpnb` runs them with bash and reads the
variables. The files contain passwords and credentials. **Do not put them in a
git repository.**

You can change the files with a text editor or in the [dashboard](#settings).

### `cloud-creds.sh`

Set the variables only for the clouds that you use.

| Cloud | Variables |
|-------|-----------|
| AWS | `AWS_ACCESS_KEY`, `AWS_SECRET_KEY` |
| Google | `GOOGLE_CREDENTIALS` (path of the key file), `GOOGLE_PROJECT` |
| Azure | `ARM_SUBSCRIPTION_ID`, `ARM_TENANT_ID`, `ARM_CLIENT_ID`, `ARM_CLIENT_SECRET` |

If you use Docker, put the Google key file in the project directory. Then set
`GOOGLE_CREDENTIALS` to `/work/<file name>`.

### `build-vars.sh`

| Variable | Function |
|----------|----------|
| `TF_VAR_vpn_type` | The VPN type. See the table that follows. |
| `TF_VAR_vpn_users` | The VPN users, in the format `"name\|password,name\|password"`. The default is empty. |
| `TF_VAR_idle_shutdown_time` | The time in minutes before a node with no clients stops |
| `TF_VAR_mask_vpn_traffic` | `yes` starts the servers that hide OpenVPN traffic |
| `TF_VAR_configure_admin_network` | `true` gives the node a static IP address, and makes an internal network for applications. See [Node address](#node-address). |
| `TF_VAR_attach_dns_zone` | `true` gives the node a name in your DNS zone |
| `TF_VAR_aws_dns_zone`, `TF_VAR_google_dns_zone`, `TF_VAR_azure_dns_zone` | The name of your DNS zone in that cloud |
| `TF_VAR_certify_bastion` | `true` gets a certificate from Let's Encrypt. A DNS zone is necessary. |
| `TF_VAR_company_name` and other names | The data for the certificate that the node signs |

Set the VPN users before you deploy a node. Only a new or rebuilt node gets them. Each node also
has the user `mycs-user` with a random password. This password is `non_root_passwd` in the
`output.json` file of the node.

### Node address

The VPN profile of a user contains the address of the node. AWS and Google give a node a new
IP address each time that it starts. Thus, a new node on these clouds must have one of these:

- **A static IP address**: Set `TF_VAR_configure_admin_network=true`. The profile contains the
  IP address. The cloud can also charge for the address while the node is off.
- **A DNS zone**: Set `TF_VAR_attach_dns_zone=true`, and set the zone of the cloud. The profile
  contains the name of the node. `vpnb start-node` updates the IP address of the name.

If you do not set one of these, `deploy-node` stops before it changes the cloud. The zone must be
in your cloud account. Terraform examines this when it makes the plan.
In the dashboard, the actions that make a node are gray until you set one of these.
**Deploy a new node** is available if one of the clouds with credentials has a permanent address.

Azure gives each node a name that does not change. Thus, these settings are optional for Azure.

For a node that exists, `deploy-node` only shows a caution. To correct the address of this node,
change the settings and [rebuild](#deploy-node) the node. **A rebuild deletes the data of the
node.** Then download the VPN configuration again.

### VPN types

| Value | VPN | `vpnb` |
|-------|-----|--------|
| `ipsec` | IPsec/IKEv2 | Supported. This is the default. |
| `ovpn` | OpenVPN | Supported |
| `wg` | WireGuard | **Not supported.** `deploy-node` stops with an error. |

`openvpn` is not a correct value. Earlier releases deployed IPsec for this value.
Now `deploy-node` stops with an error. If you have a node that was deployed with
this value, use `ipsec` to keep its VPN type.

You can destroy a WireGuard node that an earlier release deployed. You cannot
update it while its type is WireGuard.

## Workspace name

`vpnb` makes the names of the nodes and of the state storage from the workspace
name. The default is the name of the project directory. `vpnb` changes the name
to lowercase, and replaces other characters with `-`.

To use a different name, set `VPNB_WORKSPACE_NAME`.

> **Caution:** Do not change the workspace name after you deploy a node. `vpnb`
> cannot find the state of the node with a different name.

Two projects in the same cloud account must have different names. If a different project with the
same name already has a node of the same type in the region, `deploy-node` and `destroy-node`
stop, and they do not change that node. Set a different `VPNB_WORKSPACE_NAME` in the
`build-vars.sh` of the new project. A unique ending of the bucket name is not sufficient, because
the cloud resources also use the workspace name.

`vpnb` shows the same error if you deleted `.workspace`, or if you use the project on a different
computer. To continue with your node, run `vpnb deploy-node` with `--use-existing-state`. Use `-s`
first to examine the changes.

### State storage

Terraform keeps the state of the nodes in your cloud account. `vpnb` makes the storage at the
first deployment in a region:

| Cloud | Name |
|-------|------|
| AWS, Google | Bucket `vpnb-<workspace>-<region>` |
| Azure | Storage account `vpnb<workspace><region>`, with a maximum of 24 characters |

These names must be unique for all customers of the cloud. If a different customer uses the
name, the deployment fails. Then select **Add a unique ending to the bucket name** in the
[cloud credentials](#settings). This sets `VPNB_STATE_SUFFIX` in `build-vars.sh`, and the name
becomes, for example, `vpnb-my-nodes-us-east-1-3fa9c1`.

You can change this only while the workspace has no nodes.

## Dashboard

To open the dashboard, run `vpnb` with no command in your project directory:

```bash
vpnb
```

The dashboard shows:

- **Nodes**, at the top. The table shows the status of each node in the cloud. If the cloud
  does not answer, the status is `unknown`. `running` tells only that the VM is on. See
  also [Failed deployments](#failed-deployments).
- **Actions**, on the left. The first group is for the node that you selected. The second
  group is for the workspace. An action that is not possible now is gray.
  Hold the mouse pointer over it to see why.
- **Output**, on the right. It shows the output of Terraform while it runs.

Use the Tab key, the arrow keys and Enter, or the mouse. These keys are also available:

| Key | Function |
|-----|----------|
| `n` | Deploys a new node |
| `p` | Shows the plan for the selected node |
| `d` | Opens the deploy options for the selected node |
| `s` | Logs in to the selected node via SSH |
| `c` | Opens the cloud credentials |
| `v` | Opens the deployment settings |
| `r` | Reads the node status again |
| `f` | Pauses or continues the automatic scroll of the output |
| `z` | Hides or shows the actions, for a wide output |
| `t` | Sets the trace output (`-d`) for the subsequent operations |
| `q` | Closes the dashboard |

The output scrolls to the newest line. If you scroll up, it stays at that position. To
continue, go back to the bottom or push `f`.

To copy text from the output, select it with the mouse. `vpnb` copies it when you release
the button. **Copy password** copies the administrator password.

On macOS and Windows, `vpnb` uses the clipboard of the computer. With Docker, this needs the
launcher of the same release as the image. In all other cases, the terminal must permit the copy. If a message tells
you that the terminal must permit it, and you cannot paste the text:

- **iTerm2**: Set **Settings > General > Selection > Applications in terminal may access
  clipboard**. As an alternative, hold Option while you select the text, and push Cmd-C.
- **Terminal** of macOS: Update the launcher. As an alternative, push `z` to hide the actions,
  hold Fn while you select the text, and push Cmd-C.
- **Windows**: Update the launcher. As an alternative, hold Shift while you select the text.

The full text is also in the log file that the output shows.

The dashboard shows the direct command for each operation. You can copy this command into
a script.

After a plan, the bottom of the output pane asks if you want to deploy it. The question
stays visible while you scroll through the plan. The deploy calculates the changes again. Thus, if the cloud changed after
the plan, the deploy can do other changes. To rebuild or destroy a node, you must type the name of its region. To
destroy all nodes, you must type the workspace name.

### Settings

- **Cloud credentials** changes `cloud-creds.sh`. In a new project, the dashboard opens it
  automatically. For Google, put the key file in the project directory and type its name.
- **Deployment settings** changes `build-vars.sh`. An empty value selects the default. A node
  that exists changes only when you deploy it. Show its plan first, because some changes
  replace the VM. A value applies to all nodes of the project. VirtualBox nodes have different
  default HTTPS and SSH ports, and accept only ports from 1024 to 65535.

`vpnb` changes only the lines of the values that you change. It keeps your comments and all
other lines. It cannot change a line that also does something else, for example a line that sets
two variables, or a value with more than one line. Then it shows an error and does not change the
file. Use a text editor for these lines.

### Failed deployments

A deployment that fails can leave resources in the cloud, and these can cost money. Thus, the
table also shows these nodes:

| Status | Meaning |
|--------|---------|
| `failed` | The first deployment failed |
| `incomplete` | The first deployment is not complete. It runs now, or it was interrupted |
| `running (last change failed)` | The node exists, but its last deploy or destroy failed |

Select the node to see the possible actions. **Show the last error** shows the message from
Terraform. **Deploy again** continues the deployment, and **Destroy the node** removes its
resources. If the deployment failed before `terraform apply` started, the table does not show
the node, because there is nothing to remove.

### Operations

Only one operation can run at a time. You cannot close the dashboard during an operation,
because an interruption can damage the Terraform state.

> **Caution:** Do not close the terminal window during an operation.

With the Docker launcher, only one `vpnb` can run at a time, because each one uses port
4495. Close the dashboard before you run a direct command in a different terminal.

## Router

`vpnb` can connect the LAN of a router to an IPsec node. Then all devices in the LAN use the VPN
without a VPN client. Each project can have one router.

The router must use OpenWrt, for example a GL.iNet router, and have SSH with the user `root`.
Other Linux routers and OpenVPN nodes are not supported.

### Set up the router

1. Connect your computer to the LAN or the main Wi-Fi of the router.
2. In the dashboard, select **Set up the router**.
3. Type the address and the root password of the router, and select **Configure**. Leave the
   password empty if the router has none.
4. Make sure that the host key is the key of your router.
5. If `vpnb` asks for it, restart the router.

`vpnb` uses the password only to install an SSH key, and does not save it. Before the first
change, it saves a backup of the router configuration in `.workspace/router`. The backup
contains passwords.

`vpnb` installs `strongswan-full`, `ip-full` and `xfrm` if they are missing. It stops if the
installation would change a package that the router already has. It does not change the
administration page or the VPN settings of the router manufacturer. It also does not use a
switch on the router.

### Connect the router to a node

1. Select the node, and then **Configure the router VPN**. Select a VPN user. Use a user that
   only the router has. You can do this for each node. If the router uses this node now, it
   connects again with the new VPN user.
2. Select **Connect the router**. If the router is connected to a different node, `vpnb`
   disconnects it from that node first.

While the router is connected:

- All IPv4 and DNS traffic of the LAN goes through the node. IPv6 to the internet and IPv6 DNS
  are blocked.
  Guest networks use the normal connection.
- If the tunnel stops, the LAN has no internet connection until the tunnel starts again. To go
  back to the normal connection, select **Disconnect the router**.
- The router connects again after a restart.
- **The node does not stop when it is idle.** This can cost money.

Before `vpnb` stops, starts, deploys or destroys the node, it disconnects the router from it.
Connect the router again after the operation. When you destroy or rebuild a node, `vpnb` also
removes its VPN from the router. If the router does not answer, `vpnb` does this later.

**Remove the router** deletes everything that `vpnb` added to the router, but not the packages.

### Router commands

```bash
vpnb setup-router 192.168.1.1
vpnb configure-router <NODE_TYPE> <CLOUD> -r <REGION> -u <USER>
vpnb connect-router <NODE_TYPE> <CLOUD> -r <REGION>
vpnb show-router
vpnb disconnect-router
vpnb remove-router
```

| Option | Function |
|--------|----------|
| `setup-router --port`, `--lan` | The SSH port, and the OpenWrt network that uses the VPN (`lan`) |
| `setup-router --restart` | Restarts the router without a question, if this is necessary |
| `setup-router -y` | Accepts the host key without a question |
| `configure-router -p` | The VPN password. The default is the password in `build-vars.sh` |
| `remove-router --force` | Also forgets a router that does not answer |

## Commands

| Command | Function |
|---------|----------|
| [`init`](#init) | Makes the configuration files |
| [`doctor`](#doctor) | Shows the configuration and possible problems |
| [`show-regions`](#show-regions) | Shows the regions of a cloud |
| [`deploy-node`](#deploy-node) | Deploys or updates a node |
| [`show-nodes`](#show-nodes) | Shows the nodes and their status |
| [`start-node`](#start-node-stop-node-and-ssh-node) | Starts a node |
| [`stop-node`](#start-node-stop-node-and-ssh-node) | Stops a node |
| [`ssh-node`](#start-node-stop-node-and-ssh-node) | Connects to a node with SSH |
| [`download-vpn-config`](#download-vpn-config) | Downloads the VPN client files |
| [`start-tunnel`](#start-tunnel) | Starts a tunnel that hides VPN traffic |
| [`setup-router`](#router), `show-router`, `remove-router` | Sets up, shows or removes the router |
| [`configure-router`](#router) | Installs the VPN of a node on the router |
| [`connect-router`](#router), `disconnect-router` | Connects the router to a node, or disconnects it |
| [`reinit-node`](#reinit-node) | Initializes Terraform again |
| [`destroy-node`](#destroy-node) | Destroys a node |
| [`destroy-all`](#destroy-all) | Destroys all nodes and the state storage |

`<NODE_TYPE>` is usually `sandbox`. `<CLOUD>` is `aws`, `azure`, `google`,
`vagrant-vbox` or `docker`. A region is necessary for `aws`, `azure` and `google`.
If you do not give an argument, `vpnb` shows the permitted values.

Add `-d` to a command to show the commands that `vpnb` runs.

### `init`

```bash
vpnb init
```

This command makes `cloud-creds.sh` and `build-vars.sh`. It does not change files
that exist.

### `doctor`

```bash
vpnb doctor
```

This command shows the paths, the workspace name, the node image, the tools, the
credentials and the state storage. It does not change your cloud resources. Read
the hints at the end of the output.

### `show-regions`

```bash
vpnb show-regions <aws|azure|google>
```

### `deploy-node`

```bash
vpnb deploy-node <NODE_TYPE> <CLOUD> [options]
```

| Option | Function |
|--------|----------|
| `-r`, `--region` | The region of the node |
| `-s`, `--show` | Shows the plan only |
| `-u`, `--upgrade` | Replaces the VM and keeps the data volume |
| `-b`, `--rebuild` | Replaces the VM **and deletes the data volume** |
| `-i`, `--init` | Initializes Terraform again |
| `-c`, `--clean` | Deletes the local Terraform files, and then initializes Terraform |
| `-a`, `--no-idle-shutdown` | Keeps the node on when it has no clients |
| `--use-existing-state` | Continues with a node that this project did not deploy. See [Workspace name](#workspace-name) |
| `--dev` | Prints the values that a recipe gets from a different node. They can include passwords |

> **Caution:** A deploy starts immediately. `vpnb` does not ask for approval of
> the plan. Use `-s` first to examine the changes.

`vpnb` hides the generated passwords in the output of Terraform. The files `plan.log`,
`apply.log` and `output.json` in the workspace can contain passwords. Do not send these
files to other persons.

To get a new node image on a node that exists, use `-u`. With `-u -s` or `-b -s`, the
command shows the plan only, and the node does not change.

The results are in `.workspace/run/<node_type>/<cloud>/<region>/`. This directory
contains `output.json`, the SSH keys and the logs.

A recipe can use the outputs of a different node. For this, use this form of
`<NODE_TYPE>`:

```text
<input_node>[@<cloud>]:<cookbook>:<recipe>
```

### `show-nodes`

```bash
vpnb show-nodes
```

In a terminal, this command opens the [dashboard](#dashboard). In a script, it prints a
table of the nodes and their status.

### `start-node`, `stop-node` and `ssh-node`

```bash
vpnb stop-node <NODE_TYPE> <CLOUD> -r <REGION>
vpnb start-node <NODE_TYPE> <CLOUD> -r <REGION>
vpnb ssh-node <NODE_TYPE> <CLOUD> -r <REGION>
```

`stop-node` stops the VM and keeps its data. `start-node` starts the VM, and then does a
`deploy-node`, because the address of the node can change. `ssh-node` connects to a node
that is on.

### `download-vpn-config`

```bash
vpnb download-vpn-config <NODE_TYPE> <CLOUD> -r <REGION> -u <USER> -p <PASSWORD>
```

This command puts the client files in `configs/<node_name>/`.

A new node needs some minutes before it can supply the files. The command waits
for a maximum of 10 minutes, and shows why it waits. Then it stops with an error.
If the node does not accept the password, the command stops immediately.

If the node uses OpenVPN and hides the traffic, the command also downloads the
`client_tunnel` script.

On macOS, the command also opens the `.mobileconfig` profile of an IPsec node. macOS does
not permit a program to install a profile. To install it:

1. Go to **System Settings > General > Device Management**. In older versions of macOS,
   search for **Profiles** in the settings.
2. In the **Downloaded** section, double-click the profile.
3. Examine the profile, and then install it.

If you use Docker without the launcher, open the file from `configs/<node_name>/`.

### `start-tunnel`

```bash
vpnb start-tunnel <NODE_TYPE> <CLOUD> -r <REGION> -t <TUNNEL_TYPE>
```

Use this command if a network does not permit OpenVPN traffic. The node must have
`TF_VAR_vpn_type=ovpn` and `TF_VAR_mask_vpn_traffic=yes`. Run
`download-vpn-config` first.

The tunnel types are `udp_over_tcp`, `udp_over_icmp`, `udp_over_udp`,
`udp_over_udp_with_fec` and `tcp_over_udp_with_fec`.

If the node is off, the command starts it.

### `reinit-node`

```bash
vpnb reinit-node <NODE_TYPE> <CLOUD> -r <REGION>
```

This command initializes Terraform again. It does not change the node.

### `destroy-node`

```bash
vpnb destroy-node <NODE_TYPE> <CLOUD> -r <REGION>
```

This command destroys the node and its data volume. It keeps the state storage.

> **Caution:** The command starts immediately. It does not ask for approval.

### `destroy-all`

```bash
vpnb destroy-all [-y]
```

This command destroys all nodes in the workspace. Then it deletes the state
storage of each region that had a node. If it cannot destroy a node, it keeps the
state storage. Then you can run the command again.

> **Caution:** With `-y`, the command does not ask for approval.
