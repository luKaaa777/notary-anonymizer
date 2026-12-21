"""Describes and signs a release for the installed apps' hourly update check.

    UPDATE_SIGNING_KEY="<PEM>" python packaging/sign_release.py dist 1.2.3

Writes dist/latest.json (version, installer name, its SHA-256) and
dist/latest.json.sig (Ed25519 signature, base64). The apps hold only the public key.
"""

import base64
import hashlib
import json
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization

folder, version = Path(sys.argv[1]), sys.argv[2]
installer = folder / f"Anonimizator-Setup-{version}.exe"
key = serialization.load_pem_private_key(os.environ["UPDATE_SIGNING_KEY"].encode(), None)
manifest = json.dumps({
    "version": version,
    "file": installer.name,
    "sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
    "size": installer.stat().st_size,
}, indent=1).encode()
(folder / "latest.json").write_bytes(manifest)
(folder / "latest.json.sig").write_bytes(base64.b64encode(key.sign(manifest)))
print(manifest.decode())
