"""Make a VPN profile as the script ``create_ipsecvpn_user`` of a node does."""

from __future__ import annotations

import plistlib
import ssl
import subprocess
from pathlib import Path


def make_profile(directory: Path, *, server: str = "192.0.2.1", legacy: bool = False) -> bytes:
    """Return a ``.mobileconfig`` file for the VPN user ``user1``."""

    def openssl(*args: str) -> None:
        subprocess.run(["openssl", *args], cwd=directory, check=True, capture_output=True)

    new_key = ("-newkey", "rsa:2048", "-nodes")
    openssl("req", "-x509", *new_key, "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=CA")
    openssl("req", *new_key, "-keyout", "u.key", "-out", "u.csr", "-subj", "/CN=user1")
    openssl("x509", "-req", "-in", "u.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-out", "u.pem")
    export = ["pkcs12", "-export", "-inkey", "u.key", "-in", "u.pem", "-certfile", "ca.pem"]
    openssl(*export, *(["-legacy"] if legacy else []), "-passout", "pass:pw&1", "-out", "u.p12")
    return plistlib.dumps(
        {
            "PayloadContent": [
                {
                    "PayloadType": "com.apple.vpn.managed",
                    "IKEv2": {
                        "RemoteAddress": server,
                        "RemoteIdentifier": "node.example.com",
                        "LocalIdentifier": "user1",
                    },
                },
                {
                    "PayloadType": "com.apple.security.pkcs12",
                    "Password": "pw&1",
                    "PayloadContent": (directory / "u.p12").read_bytes(),
                },
                {
                    "PayloadType": "com.apple.security.root",
                    "PayloadContent": ssl.PEM_cert_to_DER_cert(
                        (directory / "ca.pem").read_text()
                    ),
                },
            ]
        }
    )
