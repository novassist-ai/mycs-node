# VPN gateway

[Documents](../README.md) / [VPN node](README.md) / VPN gateway

This document tells how to connect the internal networks of two sites with IPsec.
Each site has a node. For VPN connections of clients, see
[Client VPN](client-vpn.md).

In this document, a **peer** is the node at the other site. A **traffic selector**
is the list of addresses that IPsec accepts:

- `local_ts` contains the addresses at this site.
- `remote_ts` contains the addresses at the other site.

## Table of contents

- [Connect two sites](#connect-two-sites)
- [Peer file](#peer-file)
- [Commands](#commands)
- [Symmetric connection](#symmetric-connection)
- [Connection with NAT](#connection-with-nat)
- [VPN clients and other sites](#vpn-clients-and-other-sites)
  - [Two sites use the same VPN network](#two-sites-use-the-same-vpn-network)
- [Firewall and NAT rules](#firewall-and-nat-rules)
- [DNS between sites](#dns-between-sites)
- [Terraform inputs](#terraform-inputs)
- [Problems](#problems)
- [Related pages](#related-pages)

## Connect two sites

1. Make sure that the two sites use different network addresses.
2. Set `vpn_gateway_enabled` to `true` in Terraform for the two sites.
3. Make a [peer file](#peer-file) for each site.
4. On site A, run `sudo manage_vpn_gateway_peer add <file>`.
5. On site B, run `sudo manage_vpn_gateway_peer add <file>`.
6. On the two sites, run `sudo manage_vpn_gateway_peer apply`.
7. Make sure that there is a connection:

   ```bash
   sudo swanctl --list-sas
   ```

8. In the cloud network, add a route to the other site. The next router is the
   node.

The two nodes start the connection. Thus, the log can show the same connection two
times. This is not a problem.

## Peer file

On the node, the peer files are in `/data/strongswan/peers/`. You can add a peer at
any time. A new image or a new deployment is not necessary.

These fields are necessary:

| Field | Function |
|-------|----------|
| `name` | The name of the peer |
| `host` | The address of the peer |
| `remote_cidr` | The internal network at the other site |
| `auth` | `cert` uses certificates. `psk` uses a pre-shared key (PSK). |

These fields are optional:

| Field | Default | Function |
|-------|---------|----------|
| `remote_id` | | The identity of the peer, usually its full name |
| `remote_ca`, `remote_ca_pem` | | The file name and the contents of the peer CA certificate |
| `remote_ca_file` | | The path of the CA certificate on the node, in place of `remote_ca_pem` |
| `psk` | | The pre-shared key. It is necessary for `auth: psk`. |
| `send_certreq` | `yes` for `cert`, `no` for `psk` | Asks the peer for its certificate |
| `include_rw_pool` | `yes` | Lets the VPN clients of this site use the connection |
| `local_cidr` | `vpn_gateway.local_cidr` | The internal network at this site |
| `nat` | `vpn_gateway.nat` | `yes` replaces the source address of traffic to the peer |
| `nat_source` | The internal address of this node | The new source address |
| `remote_nat` | `no` | `yes` tells that the peer uses `nat: yes` |
| `remote_nat_source` | | The `nat_source` address of the peer. It is necessary for `remote_nat: yes`. |
| `remote_peer_vpn_subnet` | | The network of the VPN clients at the other site |
| `remote_dns_server` | | The DNS servers at the other site. The first server is the primary server. |
| `remote_local_zone` | | The DNS zones at the other site |

The encryption fields are also optional. The two sites must use the same values.

| Field | Default | Function |
|-------|---------|----------|
| `ike_encryption`, `ike_integrity`, `ike_dh_group` | `aes256`, `sha256`, `14` | Encryption of phase 1 |
| `ike_lifetime` | `86400` | Seconds before new phase 1 keys |
| `ipsec_encryption`, `ipsec_integrity`, `ipsec_dh_group` | `aes256`, `sha256`, `14` | Encryption of phase 2 |
| `ipsec_lifetime` | `43200` | Seconds before new phase 2 keys |
| `nat_t` | `yes` | Puts IPsec packets in UDP packets |
| `ike_proposals`, `esp_proposals` | | A strongSwan proposal that replaces the fields above |

The node always uses IKEv2. It also uses perfect forward secrecy (PFS). To disable
PFS, set `esp_proposals: aes256-sha256`.

An example with all encryption fields:

```yaml
name: remote-gateway
host: gateway.example.com
remote_id: gateway.example.com
remote_cidr: 172.20.9.192/26
auth: cert
remote_ca: remote-ca.pem
remote_ca_pem: |
  -----BEGIN CERTIFICATE-----
  ...
ike_encryption: aes256
ike_integrity: sha256
ike_dh_group: 14
ike_lifetime: 86400
nat_t: yes
# IKE version: 2 (fixed — not a YAML field)
ipsec_encryption: aes256
ipsec_integrity: sha256
ipsec_dh_group: 14      # default enables PFS (no separate pfs: field)
ipsec_lifetime: 43200
# Default ESP proposal: aes256-sha256-modp2048 (PFS on)
```

## Commands

```bash
sudo manage_vpn_gateway_peer add /path/to/peer.yaml
sudo manage_vpn_gateway_peer list
sudo manage_vpn_gateway_peer remove <name>
sudo manage_vpn_gateway_peer apply
```

`apply` makes the strongSwan configuration, the firewall rules and the DNS rules
again. Then it starts the connections.

At its first start, a node also adds the peer files in
`/usr/local/etc/vpn-gw-peers/`. Terraform puts files there with the input
`vpn_gateway_peer_config_paths`.

## Symmetric connection

This is the default. The computers at each site can connect to the computers at
the other site.

The peer file on site A:

```yaml
name: site-b
host: bastion-b.example.com
remote_id: bastion-b.example.com
remote_cidr: 10.20.0.0/24
remote_peer_vpn_subnet: 192.168.111.0/24   # if B has road-warrior VPN
auth: cert
remote_ca: site-b-ca.pem
remote_ca_pem: |
  -----BEGIN CERTIFICATE-----
  ...
```

The peer file on site B:

```yaml
name: site-a
host: bastion-a.example.com
remote_id: bastion-a.example.com
remote_cidr: 10.10.0.0/24
remote_peer_vpn_subnet: 192.168.112.0/24   # if A has road-warrior VPN
auth: cert
remote_ca: site-a-ca.pem
remote_ca_pem: |
  -----BEGIN CERTIFICATE-----
  ...
```

| Node | `local_ts` | `remote_ts` |
|------|------------|-------------|
| A | Internal network and VPN clients of A | Internal network and VPN clients of B |
| B | Internal network and VPN clients of B | Internal network and VPN clients of A |

```mermaid
sequenceDiagram
  participant H as Host 10.10.0.5
  participant A as Node A
  participant T as IPsec connection
  participant B as Node B
  participant J as Host 10.20.0.10

  H->>A: dst 10.20.0.10
  A->>A: firewall permits the packet, without NAT
  A->>T: encrypt (local_ts → remote_ts)
  T->>B: encrypted packet
  B->>J: forward
  J-->>H: reply
```

## Connection with NAT

Use NAT when computers at one site must connect to the other site, but not the
opposite. The node at the first site replaces the source addresses with its own
address.

In this example, the OVH site uses NAT. The computers at OVH can connect to AWS.
The computers at AWS cannot connect to OVH.

On OVH, set `vpn_gateway_nat` to `true` in Terraform. The node then has this
configuration:

```yaml
vpn_gateway:
  enabled: yes
  protocol: ipsec
  local_id: test-uk1.ovh.appbricks.io
  local_cidr: 172.20.64.128/26
  nat: yes    # Terraform: vpn_gateway_nat; OVH test bastion
```

The peer file on OVH:

```yaml
name: aws-us-east-1
host: test-us-east-1.aws.appbricks.io
remote_id: test-us-east-1.aws.appbricks.io
remote_cidr: 172.20.9.192/26
auth: cert
remote_ca: aws-root-ca.pem
remote_ca_pem: |
  -----BEGIN CERTIFICATE-----
  ...
```

The peer file on AWS:

```yaml
name: ovh-uk1
host: test-uk1.ovh.appbricks.io
remote_id: test-uk1.ovh.appbricks.io
remote_cidr: 172.20.64.128/26
remote_nat: yes
remote_nat_source: 172.20.64.189
auth: cert
remote_ca: ovh-root-ca.pem
remote_ca_pem: |
  -----BEGIN CERTIFICATE-----
  ...
```

| Node | `local_ts` | `remote_ts` |
|------|------------|-------------|
| OVH | Only the node address (`/32`) | Internal network of AWS |
| AWS | Internal network of AWS | Only the OVH node address (`/32`) |

```mermaid
sequenceDiagram
  participant H as OVH computer 172.20.64.133
  participant OVH as OVH node
  participant T as IPsec connection
  participant AWS as AWS node
  participant J as AWS computer 172.20.9.249

  H->>OVH: dst 172.20.9.249
  OVH->>OVH: source becomes 172.20.64.189 (SNAT)
  OVH->>T: encrypt (local_ts /32 → AWS admin)
  T->>AWS: encrypted packet, source 172.20.64.189
  AWS->>J: forward
  J-->>OVH: reply to 172.20.64.189
  OVH-->>H: reply, with the original address
```

| From | To | Result |
|------|----|--------|
| OVH computers and VPN clients | AWS computers | Connection |
| AWS computers and VPN clients | OVH computers | No connection |

Always set `remote_nat` and `remote_nat_source` on the other site. Without them,
the connection operates, but the AWS configuration permits more addresses than
necessary.

`vpn_gateway_nat` does not depend on `bastion_as_nat`.

## VPN clients and other sites

A node can have VPN clients and peers at the same time. These are two different
IPsec connections:

| Item | VPN clients | Peer |
|------|-------------|------|
| strongSwan connection | `ikev2-eap-tls` | `vpn-gateway-<name>` |
| Addresses | All (`0.0.0.0/0`) | `local_ts` and `remote_ts` |
| Firewall table | `mycs_filter` | `mycs_vpn_gateway` |

To let the VPN clients of one site connect to the other site, do these steps:

1. Use a different VPN network at each site.
2. Set `remote_peer_vpn_subnet` in the two peer files.
3. Apply the peers again.

### Two sites use the same VPN network

In this case, the node ignores `remote_peer_vpn_subnet`. If it did not, the
connection to the other site would take the traffic of the local VPN clients. The
local clients would then have no DNS.

## Firewall and NAT rules

The table `inet mycs_vpn_gateway` accepts the traffic between the two sites. The
`postrouting` chain of `ip mycs_nat` has one of these rules for each peer:

| `nat` | Rule | Function |
|-------|------|----------|
| `no` | `vpn-gateway-nat-bypass` | Keeps the source address |
| `yes` | `vpn-gateway-nat-snat` | Replaces the source address with `nat_source` |

These rules must come before the usual NAT rule. To examine them:

```bash
nft -a list chain ip mycs_nat postrouting | grep vpn-gateway
```

## DNS between sites

If a peer file contains `remote_dns_server` and `remote_local_zone`, the node sends
the queries for these zones to the other site.

- DNSDist examines the other DNS server at regular intervals.
- If you give more than one server, DNSDist uses the second server when the first
  server does not answer.
- When the connection starts later, the node starts DNSDist again. The log is
  `/var/log/vpn-gateway-dnsdist-recheck.log`.

DNS operates only when the two sites have a peer file and a connection.

## Terraform inputs

| Input | Function |
|-------|----------|
| `vpn_gateway_enabled` | Enables the VPN gateway |
| `vpn_gateway_nat` | The default for `nat` |
| `vpn_gateway_peer_export_path` | Terraform writes a peer file for the other site to this path. |
| `vpn_gateway_peer_config_paths` | Peer files that Terraform puts on the node |
| `vpn_gateway_peer_file_contents` | The same, for contents that Terraform makes |
| `vpn_gateway_peer_cidrs` | AWS and OpenStack only. Networks of other sites that the cloud firewall permits. |

The recipes for `vpnb` do not use these inputs. Use the bootstrap modules directly,
as in `cloud/test/bastion/aws`.

The file from `vpn_gateway_peer_export_path` contains the data of this site. Copy it
to the other site. If this site uses NAT, remove the `#` before `remote_nat`:

```yaml
# nat: yes
# nat_source:
# remote_nat: yes
remote_nat_source: <exporter admin IP>
remote_dns_server: <exporter admin IP>:53
# or primary + backup (firstAvailable failover):
# remote_dns_server: 155.231.231.2:53, 155.231.231.3:53
remote_local_zone: test-us-east-1.local
```

## Problems

| Problem | What to examine |
|---------|-----------------|
| There is no connection | Run `apply`. Then read `journalctl -u strongswan`. |
| There is a connection, but no data | The `vpn-gateway` rules must be first in the `postrouting` chain. |
| Only one site can connect to the other site | This is correct for a connection with NAT. |
| VPN clients cannot connect to the other site | See [VPN clients and other sites](#vpn-clients-and-other-sites). |
| DNS queries to the other site time out | Run `apply` on the two sites. Then read `journalctl -u dnsdist`. |
| DNS shows that a name at the other site does not exist | Examine `remote_local_zone` and `/etc/dnsdist/dnsdist.conf`. |

The two sites must agree on the traffic selectors. Thus, always examine the
connection, not only the configuration files:

```bash
grep -E 'local_ts|remote_ts' /data/strongswan/etc/conf.d/peer-*.conf
swanctl --list-sas
sudo manage_vpn_gateway_peer apply
```

For more commands, see [Network problems](network.md#problems).

## Related pages

- [Client VPN](client-vpn.md)
- [Network on the node](network.md#connections-to-other-sites)
- [DNS on the node](dns.md)
- [Test deployments](../cloud/test-deployments.md)
