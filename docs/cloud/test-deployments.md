# Test deployments

[Documents](../README.md) / [Terraform code](README.md) / Test deployments

The directory `cloud/test` contains root modules for developers. They deploy a node directly with Terraform, without `vpnb`. Use them to test functions that the recipes do not use, for example the [VPN gateway](../node/vpn-gateway.md) and the jump box.

> **Caution:** These deployments have fixed passwords and DNS names. Use them only in a test account. Destroy the node after the test.

## Table of contents

- [Deployments](#deployments)
- [Deploy a test node on AWS](#deploy-a-test-node-on-aws)
- [Network addresses](#network-addresses)
- [Connect two sites](#connect-two-sites)
- [Peering](#peering)
- [Related pages](#related-pages)

## Deployments

| Directory | Deploys | State |
|---|---|---|
| `bastion/aws` | An IPsec node with a VPN gateway | S3, key `test/cloud-inceptor` |
| `bastion/azure` | A node on Azure | Azure storage, container `inceptor` |
| `bastion/google` | A node on Google | Google storage, prefix `test/cloud-inceptor` |
| `bastion/openstack` | A node on OpenStack, for example OVHcloud | A local file |
| `peering/aws` | A connection between two AWS nodes | S3, key `test/cloud-peering` |

## Deploy a test node on AWS

1. Set your AWS credentials and the region:

   ```bash
   export AWS_ACCESS_KEY_ID=...
   export AWS_SECRET_ACCESS_KEY=...
   export AWS_DEFAULT_REGION=us-east-1
   ```

2. Set the node image:

   ```bash
   export TF_VAR_bastion_image_name=mycs-node-image_dev
   export TF_VAR_bastion_image_owner=244289018343
   ```

3. Initialize Terraform. The bucket must exist. The [peering test](#peering) needs the name `tfstate-<region>`.

   ```bash
   cd cloud/test/bastion/aws
   terraform init -backend-config="bucket=tfstate-$AWS_DEFAULT_REGION"
   ```

4. Show the plan, and then deploy the node:

   ```bash
   terraform plan
   terraform apply
   ```

Terraform writes the SSH keys and the CA certificate to the hidden directory `.<region>`.

To log in to the node, use the administrator and the SSH port of the node:

```bash
ssh -i .us-east-1/bastion-admin-ssh-key.pem <admin_user>@<node_address>
```

To destroy the node, run `terraform destroy`.

## Network addresses

Each region has its own address range. Thus, you can connect two test nodes, and their networks do not overlap. The variable `regional_vpc_cidr` in `vars.tf` contains the ranges.

| Deployment | First range | Example |
|---|---|---|
| AWS, Azure and Google | `172.20.0.0/22` | The next region gets `172.20.4.0/22` |
| OpenStack | `172.20.64.0/22`, for `UK1` | `GRA9` gets `172.20.68.0/22` |

The ranges of two different clouds can be the same. Examine them before you connect nodes of different clouds.

To add a region, add the next free range to `regional_vpc_cidr`.

## Connect two sites

The AWS and OpenStack deployments contain the configuration for a connection between two sites. The steps are:

1. Deploy the two nodes. Each deployment writes a peer file for the other site.
2. Complete the peer file, and copy it to the other node.
3. Apply the peer file with `manage_vpn_gateway_peer`.

[VPN gateway](../node/vpn-gateway.md) contains the full procedure.

## Peering

`peering/aws` reads the state of two AWS test nodes, and connects their networks with the module `peer-node/aws`. Set `peer_node_ingress_region` and `peer_node_egress_region`.

> **Known limit:** This test cannot run with the AWS provider of `versions.json`. See [Peer node](modules.md#peer-node).

## Related pages

- [Modules](modules.md)
- [VPN gateway](../node/vpn-gateway.md)
- [Image build](../image/README.md)
