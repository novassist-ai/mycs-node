# Router

[Documents](../README.md) / Router

`vpnb` can connect a home router to a VPN node. Then all devices in the home network use the VPN, and they do not need a VPN client.

```mermaid
flowchart LR
  PC[Computer] --> R
  TV[Television] --> R
  PH[Telephone] --> R[OpenWrt router]
  R ==>|IPsec tunnel| N[VPN node]
  N --> I((Internet))
```

| Page | Read it to |
|---|---|
| [User guide](user-guide.md) | Set up a router and connect it to a node |
| [Design](design.md) | Understand or change the router connection |

## Table of contents

- [Requirements](#requirements)
- [Related pages](#related-pages)

## Requirements

- The router uses OpenWrt, for example a GL.iNet router.
- The router has SSH with the user `root`.
- The node uses IPsec. OpenVPN and WireGuard nodes are not supported.
- Each project has a maximum of one router.

## Related pages

- [Troubleshooting](../vpnb/troubleshooting.md#router)
- [Client VPN](../node/client-vpn.md)
- [Architecture](../architecture/README.md)
