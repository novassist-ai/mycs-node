# DNS on the node

This document tells how the node supplies DNS to its clients.

- [Components](#components)
- [Configuration](#configuration)
- [What `configure_powerdns` does](#what-configure_powerdns-does)
- [Clients](#clients)
- [DNS zones of other sites](#dns-zones-of-other-sites)
- [Problems](#problems)

## Components

```mermaid
flowchart TB
  subgraph clients [Clients]
    LAN[LAN hosts]
    VPN[VPN clients]
  end

  subgraph bastion [Bastion admin IP]
    DD[DNSDist :53]
    AUTH[PowerDNS Authoritative<br/>127.0.0.1]
    REC[PowerDNS Recursor]
    PH[Pi-hole Docker]
  end

  subgraph upstream [Upstream]
    RES[config_server_dns_resolvers]
  end

  LAN --> DD
  VPN --> DD
  DD -->|local zones| AUTH
  DD -->|other queries| REC
  DD -->|filtered path| PH
  REC --> RES
  AUTH --> DB[(SQLite database)]
```

| Component | Function |
|-----------|----------|
| DNSDist | Gets all queries on port 53 of the internal address, and sends each query to the correct server |
| PowerDNS server | Answers queries for the internal zones. Its database is on the data volume. |
| PowerDNS recursor | Sends other queries to the external DNS servers |
| Pi-hole | Blocks names of advertisements and trackers. It runs in Docker. |

DNSDist examines the internal zones before it uses Pi-hole. This is necessary
because Pi-hole does not know the internal zones.

## Configuration

The `powerdns` section of `/etc/mycs/config.yml`:

| Value | Function |
|-------|----------|
| `dns_zones` | The internal zones |
| `dns_records` | Fixed records, in the form `name:address` |
| `allowed_subnets` | The networks that can send queries. This list must contain the VPN clients. |
| `ns_ip` | The address on which DNSDist listens |
| `api_port`, `api_key` | Access to the PowerDNS API |

`server.dns_resolvers` contains the external DNS servers.

## What `configure_powerdns` does

The script runs after `configure_docker`, because Pi-hole uses Docker.

1. It loads the Pi-hole Docker image.
2. It configures the PowerDNS server and the recursor.
3. It adds the zones and the records.
4. It configures DNSDist.
5. It starts Pi-hole and waits until Pi-hole answers.
6. It enables the DNS services.
7. It schedules the updates of the Pi-hole lists.

## Clients

| Client | How it gets the DNS server |
|--------|----------------------------|
| Computers in the internal network | From DHCP or Terraform |
| OpenVPN | From the server when it connects |
| IPsec | From the server when it connects |
| WireGuard | From the client configuration |

Ubuntu uses multicast DNS for `.local` names. Thus, an Ubuntu computer does not
ask the node for these names. To correct this, Terraform writes
`/etc/systemd/resolved.conf.d/bastion-dns.conf` on each jump box.

## DNS zones of other sites

A VPN gateway peer can supply the DNS zones of a different site. Set
`remote_dns_server` and `remote_local_zone` in the peer file. The command
`manage_vpn_gateway_peer` then adds the zones to DNSDist. See
[DNS between sites](vpn-gateway-design.md#dns-between-sites).

## Problems

| Problem | Cause | Solution |
|---------|-------|----------|
| No DNS answers | DNSDist does not listen on the internal address | Compare `ss -ulnp` with `powerdns.ns_ip`. |
| DNSDist does not start | `configure_powerdns` stopped before the end | Read `/var/log/configure_powerdns.log`. Correct the Pi-hole problem first. |
| VPN clients cannot find `.local` names | The network of the clients is not permitted | Make sure that `allowed_subnets` contains the VPN network. |
| An Ubuntu computer cannot find `.local` names | The computer uses multicast DNS | Examine `resolved.conf.d/bastion-dns.conf`. Run `resolvectl query <name>`. |
| DNS from a VPN client times out | The connection to a different site takes the traffic | See [Two sites use the same VPN network](vpn-gateway-design.md#two-sites-use-the-same-vpn-network). |
| Pi-hole does not start | Docker is not ready, or the data volume contains data of an old container | Run `docker rm -f pihole`. Then run the script again. |
| A record is missing | The record is not in the configuration | Examine `powerdns.dns_records`. |

### Examine the services

```bash
systemctl status pdns pdns-recursor dnsdist docker
docker ps | grep pihole
```

```bash
journalctl -u dnsdist -n 50 --no-pager
journalctl -u pdns-recursor -n 50 --no-pager
journalctl -u pdns -n 50 --no-pager
```

```bash
docker logs pihole
docker exec pihole pihole status
```

### Examine a name

On the node:

```bash
dig @127.0.0.1 jumpbox.test-uk1.local
dig @<admin_ip> jumpbox.test-uk1.local
```

On a VPN client:

```bash
dig @<bastion_admin_ip> jumpbox.test-uk1.local
nslookup jumpbox.test-uk1.local <bastion_admin_ip>
```

### Run the script again

```bash
sudo rm -f /usr/local/etc/.powerdns_installed
sudo /usr/local/lib/cloud-inceptor/configure_powerdns 2>&1 | tee /var/log/configure_powerdns.log
```
