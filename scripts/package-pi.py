#!/usr/bin/env python3
"""Produce the small, credential-free Pi release and SHA-256 update manifest."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, default=Path("dist-pi"))
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
args.output.mkdir(parents=True, exist_ok=True)
archive = args.output / "drevos-pi-0.2.0.zip"
files = [root / "pyproject.toml", root / "LICENSE", root / "cloud/endpoint.json"]
for part in ("drevos_gateway", "drevos_maintenance", "cloud_agent/drevos_cloud", "systemd", "scripts"):
    files += [file for file in (root / part).rglob("*") if file.is_file()
              and not any(p in ("__pycache__", ".venv", "node_modules") for p in file.parts)
              and file.suffix not in (".pyc", ".dpapi")]
files += [root / "cloud_agent/pyproject.toml", root / "cloud_agent/LICENSE"]
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
    for file in sorted(set(files)):
        name = file.relative_to(root).as_posix()
        if file.is_symlink() or file.stat().st_size > 512000:
            raise SystemExit("Unexpected Pi source file")
        item = zipfile.ZipInfo(name, date_time=(2026, 12, 7, 0, 0, 0))
        item.external_attr = 0o100644 << 16
        content = file.read_bytes().replace(b"\r\n", b"\n")
        bundle.writestr(item, content, compress_type=zipfile.ZIP_DEFLATED)
manifest = {"version": "0.2.0", "url": "https://github.com/eignerth2010-byte/drevos-app/releases/download/v0.7.0-preview.1/drevos-pi-0.2.0.zip",
            "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}
(args.output / "pi-update.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(archive, manifest["sha256"])
