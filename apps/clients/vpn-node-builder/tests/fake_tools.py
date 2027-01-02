"""Replacements for terraform and the cloud CLIs, for tests of the full dashboard."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

TERRAFORM = r"""
import json, os, pathlib, sys, time
args = [a for a in sys.argv[1:] if not a.startswith("-chdir")]
home = pathlib.Path(os.environ["FAKE_HOME"])
with (home / "calls").open("a") as f:
    f.write("terraform " + " ".join(args) + "\n")
if args[0] == "init":
    pathlib.Path(os.environ["TF_DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    print("Terraform has been successfully initialized!")
elif args[0] == "state":
    state = home / "terraform.tfstate"
    print(state.read_text() if state.exists() else "")
elif args[0] == "output":
    print((home / "output.json").read_text())
else:
    for number in range(int(os.environ.get("FAKE_LINES", "60"))):
        print(f"\033[1m{args[0]} line {number}\033[0m", flush=True)
        time.sleep(float(os.environ.get("FAKE_DELAY", "0")))
    while (home / "wait").exists():
        time.sleep(0.02)
    if (home / "fail").exists():
        print("Error: the cloud said no [red]")
        sys.exit(1)
    print(f"{args[0].capitalize()} complete!")
"""

AWS = r"""
import json, os, pathlib, sys
home = pathlib.Path(os.environ["FAKE_HOME"])
args = sys.argv[1:]
with (home / "calls").open("a") as f:
    f.write("aws " + " ".join(args) + "\n")
state = home / "state"
if "describe-regions" in args:
    print(json.dumps(["eu-west-1", "eu-west-2", "us-east-1"]))
elif "describe-instances" in args:
    print(json.dumps({"Reservations": [{"Instances": [{"State": {"Name": state.read_text()}}]}]}))
elif "stop-instances" in args:
    state.write_text("stopped")
elif "start-instances" in args:
    state.write_text("running")
"""

SSH = r"""
import sys
print("ssh to", sys.argv[-1], flush=True)
try:
    print("got", input(), flush=True)
except KeyboardInterrupt:
    print("ssh interrupted", flush=True)
"""


def make_project(root: Path, cookbook: Path, *, node: bool = True) -> tuple[Path, dict[str, str]]:
    """Make a project with a node in us-east-1. Return it and its environment."""
    home = root / "home"
    bin_dir = root / "bin"
    project = root / "my-nodes"
    for path in (home, bin_dir, project):
        path.mkdir(parents=True)
    for name, code in {"terraform": TERRAFORM, "aws": AWS, "ssh": SSH}.items():
        (bin_dir / name).write_text(f"#!{sys.executable}\n{code}")
    for name in ("az", "gcloud", "jq"):
        (bin_dir / name).write_text("#!/bin/sh\nexit 1\n")
    for path in bin_dir.iterdir():
        path.chmod(0o755)
    (home / "state").write_text("running")
    (home / "calls").touch()
    instance = {
        "id": "i-1",
        "name": "bastion",
        "public_ip": "192.0.2.1",
        "ssh_user": "admin",
        "ssh_key": "KEY",
        "root_user": "root",
        "root_passwd": "s3cret-admin",
    }
    output = json.dumps(
        {
            "cb_managed_instances": {"value": [instance]},
            "cb_vpn_type": {"value": "ipsec"},
            "cb_node_version": {"value": "0.10.0"},
        }
    )
    (home / "output.json").write_text(output)
    (project / "cloud-creds.sh").write_text("export AWS_ACCESS_KEY=a\nexport AWS_SECRET_KEY=b\n")
    (project / "build-vars.sh").write_text(
        "export TF_VAR_vpn_type=ipsec\nexport TF_VAR_configure_admin_network=true\n"
    )
    if node:
        run_dir = project / ".workspace" / "run" / "sandbox" / "aws" / "us-east-1"
        run_dir.mkdir(parents=True)
        (run_dir / "output.json").write_text(output)
    environ = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_HOME": str(home),
        "VPNB_COOKBOOK_PATH": str(cookbook),
        "VPNB_SKIP_EULA": "1",
        "VPNB_WORKSPACE_NAME": "my-nodes",
    }
    return project, environ
