"""The OpenWrt router of a project.

- ``router.sh``: the part that runs on the router.
- ``ssh``: runs ``router.sh`` on the router.
- ``config``: the local files of the router, in ``.workspace/router``.
- ``profile``: makes a strongSwan configuration from the VPN profile of a node.

``operations/router.py`` has the operations that the user can start.
"""
