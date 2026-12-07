#!/usr/bin/env python3
"""One-time bootstrap for existing Pis without drevos-update (standard library only)."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

if os.name != "posix" or os.geteuid() != 0:
    raise SystemExit("Run on the Pi with sudo python3 setup-pi.py")
url = "https://raw.githubusercontent.com/eignerth2010-byte/drevos-app/main/pi-update.json"
with urllib.request.urlopen(url, timeout=30) as reply:
    raw = reply.read(4097)
if len(raw) > 4096:
    raise SystemExit("Invalid Pi manifest")
value = json.loads(raw)
if not re.fullmatch(r"https://github\.com/eignerth2010-byte/drevos-app/releases/download/v\d+\.\d+\.\d+(?:-preview\.\d+)?/drevos-pi-\d+\.\d+\.\d+\.zip", value["url"]):
    raise SystemExit("Unexpected Pi release address")
with tempfile.TemporaryDirectory(prefix="drevos-setup-") as temporary:
    root = Path(temporary)
    archive = root / "pi.zip"
    with urllib.request.urlopen(value["url"], timeout=30) as reply:
        content = reply.read(8 * 1024 * 1024 + 1)
    if len(content) > 8 * 1024 * 1024 or hashlib.sha256(content).hexdigest() != value["sha256"]:
        raise SystemExit("Pi release checksum mismatch")
    archive.write_bytes(content)
    source = root / "source"
    source.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if len(entries) > 400 or sum(item.file_size for item in entries) > 24 * 1024 * 1024:
            raise SystemExit("Pi release size limit")
        seen = set()
        for item in entries:
            path = PurePosixPath(item.filename)
            if not path.parts or path.is_absolute() or ".." in path.parts or "\\" in item.filename or ":" in item.filename or item.filename in seen or (item.external_attr >> 16) & 0o170000 not in (0, 0o100000, 0o040000):
                raise SystemExit("Unsafe Pi release path")
            seen.add(item.filename)
        for item in entries:
            target = source.joinpath(*PurePosixPath(item.filename).parts)
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as output, bundle.open(item) as incoming:
                    shutil.copyfileobj(incoming, output, length=65536)
    raise SystemExit(subprocess.run([sys.executable, source / "scripts/install-pi.py", *sys.argv[1:]], check=False).returncode)
