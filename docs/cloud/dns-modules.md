# DNS modules

[Documents](../README.md) / [Terraform code](README.md) / DNS modules

The modules in `cloud/modules/dns` make a public DNS zone and the DNS records of a node.

| Module | DNS service |
|--------|-------------|
| `modules/dns/aws` | AWS Route 53 |
| `modules/dns/google` | Google Cloud DNS |
| `modules/dns/azure` | Azure DNS |

Use a module when the cloud of the node has no DNS service, for example
OpenStack. The modules do not make private DNS zones. PowerDNS on the node
supplies the internal `.local` zones.

## Table of contents

- [Example](#example)
- [Inputs](#inputs)
- [Outputs](#outputs)
- [OpenStack](#openstack)
- [Related pages](#related-pages)

## Example

```hcl
module "dns" {
  source = "../../../modules/dns/aws"

  vpc_name     = "node-uk1"
  vpc_dns_zone = "uk1.example.com"

  bastion_public_ip    = "203.0.113.10"
  bastion_admin_itf_ip = "172.20.65.253"

  bastion_host_name        = "vpn"
  bastion_allow_public_ssh = true
  smtp_relay_host          = ""
}
```

## Inputs

| Input | Function |
|-------|----------|
| `vpc_name` | The name of the network, for tags |
| `vpc_dns_zone` | The full name of the new zone, without a dot at the end |
| `bastion_public_ip` | The public IP address of the node |
| `bastion_admin_itf_ip` | The internal IP address of the node, for the mail and administrator records |
| `bastion_host_name` | The host name of the administrator record. This input is optional. |
| `bastion_allow_public_ssh` | If this is `true`, the module does not make the administrator record. |
| `smtp_relay_host` | If you set this, the module makes the mail records. |
| `parent_dns_zone_name` | The parent zone. The default comes from `vpc_dns_zone`. |
| `azure_resource_group` | Azure only. The resource group. This input is necessary. |
| `google_parent_managed_zone_name` | Google only. The resource name of the parent zone. Set this if the resource name is different from the domain. |

## Outputs

| Output | Contents |
|--------|----------|
| `vpc_dns_public_zone_id`, `vpc_dns_public_zone_name` | The new zone |
| `vpc_dns_private_zone_id`, `vpc_dns_private_zone_name` | Always empty |
| `bastion_fqdn` | The full name of the node |

## OpenStack

`modules/bootstrap/openstack` uses `modules/dns/aws` when `attach_dns_zone` is
`true` and `dns_provider` is `aws`. For Google or Azure DNS, call the module from
your root module.

## Related pages

- [Modules](modules.md)
- [DNS on the node](../node/dns.md)
- [Test deployments](test-deployments.md)
