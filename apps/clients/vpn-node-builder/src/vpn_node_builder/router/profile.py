"""Make the strongSwan configuration of a router from the profile of a node.

The node makes a ``.mobileconfig`` profile for each IPsec user. It contains all
that a client needs: the address of the node, the names, the certificate and
the key of the user, and the CA.
"""

from __future__ import annotations

import os
import plistlib
import re
import ssl
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vpn_node_builder.core.errors import VpnNodeBuilderError

_PASSWORD_ENV = "VPNB_P12_PASSWORD"
# A value that is safe between quotes in swanctl.conf.
_SAFE_VALUE = re.compile(r"[^\"\\\n\r#{}]+")
_PEM = re.compile(r"-----BEGIN ([A-Z ]+)-----.*?-----END \1-----", re.DOTALL)

# These must agree with image/scripts/config/configure_strongswan.
_IKE_PROPOSALS = (
    "aes256gcm16-prfsha256-ecp521,aes256gcm16-prfsha384-ecp521,"
    "aes256gcm16-prfsha384-ecp384,aes128gcm16-prfsha256-ecp256"
)
_ESP_PROPOSALS = "aes256gcm16-ecp521,aes256gcm16-ecp384,aes128gcm16-ecp256"

_INTERFACE_ID = 30317  # Also in router.sh.


@dataclass(frozen=True)
class RouterProfile:
    """The identity of one VPN user, and the node that accepts it."""

    server: str
    server_id: str
    user: str
    certificate: str
    ca: str
    key: str = field(repr=False)

    def connection(self, name: str) -> str:
        """Return the file for ``/etc/swanctl/conf.d``."""
        return f"""# vpnb makes this file. Do not change it.
connections {{
  {name} {{
    version = 2
    remote_addrs = {self.server}
    vips = 0.0.0.0
    proposals = {_IKE_PROPOSALS}
    encap = yes
    dpd_delay = 30s
    rekey_time = 20h
    keyingtries = 1
    if_id_in = {_INTERFACE_ID}
    if_id_out = {_INTERFACE_ID}
    send_cert = always
    local {{
      auth = pubkey
      certs = {name}.pem
      id = "{self.user}"
    }}
    remote {{
      auth = pubkey
      cacerts = {name}.pem
      id = "{self.server_id}"
    }}
    children {{
      {name} {{
        remote_ts = 0.0.0.0/0
        esp_proposals = {_ESP_PROPOSALS}
        rekey_time = 10h
        updown = /etc/vpnb/updown
      }}
    }}
  }}
}}"""


def read_profile(content: bytes) -> RouterProfile:
    """Read a ``.mobileconfig`` file."""
    try:
        payloads = {
            payload["PayloadType"]: payload
            for payload in plistlib.loads(content)["PayloadContent"]
        }
        vpn: dict[str, Any] = payloads["com.apple.vpn.managed"]["IKEv2"]
        identity = payloads["com.apple.security.pkcs12"]
        ca = ssl.DER_cert_to_PEM_cert(payloads["com.apple.security.root"]["PayloadContent"])
        names = [vpn["RemoteAddress"], vpn["RemoteIdentifier"], vpn["LocalIdentifier"]]
        p12, password = identity["PayloadContent"], identity["Password"]
    except Exception as exc:  # noqa: BLE001 - plistlib raises many types of errors
        raise VpnNodeBuilderError("The VPN profile of the node is not correct.") from exc
    if not all(isinstance(name, str) and _SAFE_VALUE.fullmatch(name) for name in names):
        raise VpnNodeBuilderError("The VPN profile of the node has a name that is not correct.")
    server, server_id, user = names
    certificate, key = _open_pkcs12(p12, password)
    return RouterProfile(server, server_id, user, certificate, ca.strip(), key)


def _open_pkcs12(content: bytes, password: str) -> tuple[str, str]:
    """Return the certificate and the private key as PEM."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "user.p12"
        path.write_bytes(content)
        command = ["openssl", "pkcs12", "-in", str(path), "-clcerts", "-nodes"]
        command += ["-passin", f"env:{_PASSWORD_ENV}"]
        environ = {**os.environ, _PASSWORD_ENV: password}
        # The node uses old algorithms for macOS. OpenSSL 3 needs an option for them, which
        # older versions do not have.
        for options in (["-legacy"], []):
            try:
                result = subprocess.run(
                    [*command, *options], env=environ, check=False, capture_output=True, text=True
                )
            except FileNotFoundError as exc:
                raise VpnNodeBuilderError('The program "openssl" is not installed.') from exc
            blocks = {match[1]: match[0] for match in _PEM.finditer(result.stdout)}
            key = next((text for kind, text in blocks.items() if kind.endswith("PRIVATE KEY")), "")
            if result.returncode == 0 and key and "CERTIFICATE" in blocks:
                return blocks["CERTIFICATE"], key
    raise VpnNodeBuilderError("Could not read the certificate in the VPN profile of the node.")
