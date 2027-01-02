# Security

[Documents](../README.md) / [Architecture](README.md) / Security

This page tells where the keys and passwords are, who can connect to a node, and which limits you must know.

## Table of contents

- [Trust](#trust)
- [Keys and passwords](#keys-and-passwords)
- [Open ports](#open-ports)
- [Access to a node](#access-to-a-node)
- [Access to a router](#access-to-a-router)
- [Known limits](#known-limits)
- [Related pages](#related-pages)

## Trust

```mermaid
flowchart LR
  CA[CA of the node<br/>Terraform makes it] -->|signs| SRV[Server certificate]
  CA -->|signs| USR[Client certificates]
  USR --> P[VPN profile<br/>of one user]
  SRV --> NODE[VPN server]
  P --> CL[VPN client or router]
  CL <-->|each side examines the certificate of the other side| NODE
```

- Each node has its own CA. A client certificate of one node does not operate on a different node.
- IPsec clients identify themselves with a certificate only. The password protects the certificate file and the download page.
- OpenVPN clients identify themselves with a certificate and a password.

## Keys and passwords

| Secret | Who makes it | Where it is |
|---|---|---|
| Cloud credentials | The user | `cloud-creds.sh` in the project directory |
| VPN user passwords | The user | `build-vars.sh`, the Terraform state and the node |
| Password of `mycs-user` | Terraform | `output.json` and the Terraform state |
| Administrator password and SSH key | Terraform | The run directory and the Terraform state |
| CA key and server key | Terraform | The Terraform state and the node |
| Client keys | The node | `/data/strongswan/private` or `/data/openvpn`, and the VPN profile |
| SSH key of the router | `vpnb` | `.workspace/router`, which only the user can read |
| Root password of the router | The user | Nowhere. `vpnb` uses it one time and does not save it. |

> **Caution:** Do not share the project directory or the state storage. They contain all keys of the nodes.

`vpnb` hides the generated passwords in the output on the screen. The log files and `output.json` contain the full values.

## Open ports

The cloud firewall permits these connections from the internet:

| Port | Protocol | Service | When it is open |
|---|---|---|---|
| 80 | TCP | Web server, which sends the client to HTTPS, and Let's Encrypt | Always |
| 443 | TCP | Web server: VPN profiles and the MyCS service | Always |
| 22, or `bastion_admin_ssh_port` | TCP | SSH | If `bastion_allow_public_ssh` is `true`. `vpnb` recipes set it. |
| 500, 4500 | UDP | IPsec | IPsec nodes |
| 4495 | UDP or TCP | OpenVPN | OpenVPN nodes |
| 3399 | UDP | WireGuard | WireGuard nodes |
| 4496 to 5596 | UDP and TCP | Traffic masking | If `mask_vpn_traffic` is `yes` |
| 3478 | UDP | STUN of the MyCS service | `vpnb` recipes always open it |

The `input` chain of the node firewall accepts all connections by default. Thus, the cloud firewall protects the node. In a network without a cloud firewall, add one before the node.

## Access to a node

| User | Access |
|---|---|
| `mycs-admin` | SSH with the key in the run directory. `sudo` needs the administrator password. |
| VPN users | The download page `https://<node>/static/~<user>/`, with their password |
| `mycs-user` | The same as a VPN user. Terraform makes it on each node. |

## Access to a router

- `vpnb` shows the host key before the first connection, and the user must accept it.
- After that, `vpnb` connects only if the host key is the same.
- `vpnb` uses the root password only to install its SSH key.
- Files and keys go through the input of SSH. Thus, they are not in a command line.

See [Router design](../router/design.md#security).

## Known limits

Know these limits before you change the related code:

| Limit | Effect |
|---|---|
| cloud-init writes the CA key and the server key on the node with the mode `0644` | All Linux users of the node can read them. The VPN users are Linux users. |
| The configuration scripts run with `set -x` | Their logs in `/var/log` contain passwords. Only `root` can read these logs. |
| The cloud firewall always opens 443 for HTTPS | If you change `TF_VAR_bastion_admin_api_port` in a cloud, the download page is not available. |
| `ssh-node` does not examine the host key of a node | The address of a node can change, and then its host key also changes. |

## Related pages

- [Network](../node/network.md)
- [Client VPN](../node/client-vpn.md)
- [Router design](../router/design.md)
- [Review code](../contributing/review-code.md#security)
