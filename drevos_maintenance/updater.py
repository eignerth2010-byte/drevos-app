"""Config-preserving Pi install/update, fixed publisher, verified bounded ZIP bundle."""
import argparse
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
from urllib.parse import urlsplit
import zipfile

MANIFEST = "https://raw.githubusercontent.com/eignerth2010-byte/drevos-app/main/pi-update.json"
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_UNPACKED = 24 * 1024 * 1024
PARTS = ("drevos_gateway", "drevos_maintenance", "cloud_agent", "systemd", "scripts", "cloud", "pyproject.toml", "LICENSE")


def manifest(raw):
    value = json.loads(raw)
    if not isinstance(value, dict) or set(value) != {"version", "url", "sha256"}:
        raise ValueError("Invalid Pi update manifest")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(value["version"])) or not re.fullmatch(r"[a-f0-9]{64}", str(value["sha256"])):
        raise ValueError("Invalid Pi update version/digest")
    url = urlsplit(value["url"])
    if (url.scheme != "https" or url.netloc != "github.com" or url.query or url.fragment
            or not re.fullmatch(r"/eignerth2010-byte/drevos-app/releases/download/v\d+\.\d+\.\d+(?:-preview\.\d+)?/drevos-pi-\d+\.\d+\.\d+\.zip", url.path)):
        raise ValueError("Use an official Drevos Pi release asset")
    return value


def download(url, limit, destination=None):
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, headers, new_url):
            parts = urlsplit(new_url)
            if parts.scheme != "https" or parts.hostname not in (
                    "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com") or parts.username or parts.password:
                raise ValueError("Unexpected update redirect")
            return super().redirect_request(request, response, code, message, headers, new_url)
    request = urllib.request.Request(url, headers={"User-Agent": "Drevos-Pi-Updater/1"})
    with urllib.request.build_opener(Redirect).open(request, timeout=30) as reply:
        content = reply.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Update download too large")
    if destination:
        Path(destination).write_bytes(content)
    return content


def unpack(archive, destination, expected):
    archive, destination = Path(archive), Path(destination)
    if archive.stat().st_size > MAX_ARCHIVE or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("Pi update checksum mismatch")
    with zipfile.ZipFile(archive) as bundle:
        files = bundle.infolist()
        if not files or len(files) > 400 or sum(item.file_size for item in files) > MAX_UNPACKED:
            raise ValueError("Pi update size limit")
        names = set()
        for item in files:
            path = PurePosixPath(item.filename)
            if (not path.parts or path.is_absolute() or any(p in ("", ".", "..") for p in path.parts)
                    or "\\" in item.filename or ":" in item.filename or item.filename in names
                    or path.parts[0] not in PARTS or (item.external_attr >> 16) & 0o170000 not in (0, 0o100000, 0o040000)):
                raise ValueError("Unsafe Pi update path")
            names.add(item.filename)
        # Manual extraction: never follow archive symlinks or special files.
        for item in files:
            target = destination.joinpath(*PurePosixPath(item.filename).parts)
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as output, bundle.open(item) as source:
                    shutil.copyfileobj(source, output, length=65536)
                target.chmod(0o644)
    if not (destination / "scripts/install-pi.py").is_file():
        raise ValueError("Pi installer missing")
    return destination


def run(args, *, check=True):
    return subprocess.run([str(a) for a in args], check=check, stdin=subprocess.DEVNULL)


def active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def link(target, name):
    name = Path(name)
    temporary = name.with_name(name.name + ".pending")
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(target, target_is_directory=Path(target).is_dir())
    os.replace(temporary, name)


def oven_idle(config):
    """Guard updates when a reachable oven reports an active heat/smoke/timer."""
    try:
        value = json.loads(config.read_text())
        bind = value.get("bind", "127.0.0.1")
        bind = "127.0.0.1" if bind == "0.0.0.0" else "[::1]" if bind == "::" else bind
        if not isinstance(bind, str) or any(c in bind for c in "/?#@\r\n"):
            raise ValueError("Invalid gateway address")
        request = urllib.request.Request(f"http://{bind}:{int(value.get('port',8756))}/api/v1/state",
            headers={"Authorization": "Bearer " + value["token"]})
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None
        with urllib.request.build_opener(NoRedirect).open(request, timeout=4) as reply:
            data = reply.read(16001)
        if len(data) > 16000:
            raise ValueError("Invalid gateway response")
        state = json.loads(data)
        return not (state.get("available") is True and any(state.get(field) is True
            for field in ("heizung_freigabe", "rauch_freigabe", "timer_laeuft", "automatik")))
    except (OSError, KeyError):
        # An offline/stopped gateway may still need a repair update. The update
        # itself never sends setpoints or output commands.
        return True


def install(source, *, start=False, cloud=False):
    """Prepare everything before replacing active executables. Never send PLC commands."""
    source = Path(source).resolve()
    base = Path("/opt/drevos")
    config = Path("/etc/drevos/gateway.json")
    if config.exists() and not oven_idle(config):
        raise ValueError("Ofen aktiv: Update erst nach Ende des Vorgangs. / Oven active: update after the process ends.")
    if not config.exists() and not start:
        # A first installation stays stopped until the adapter/profile is checked.
        print("Erstinstallation: Ofendienst bleibt zunächst aus. / First install: serial service stays stopped.")
    run(["apt-get", "update"])
    run(["apt-get", "install", "-y", "python3-venv", "python3-serial", "python3-cryptography", "ca-certificates"])
    from .owner import atomic_json, load_config
    for user, home, groups in (("drevos", "/opt/drevos", "dialout"), ("drevos-cloud", "/opt/drevos-cloud", "")):
        if subprocess.run(["id", user], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            command = ["useradd", "--system", "--user-group", "--home-dir", home, "--shell", "/usr/sbin/nologin"]
            if groups:
                command += ["--groups", groups]
            run(command + [user])
    if subprocess.run(["getent", "group", "drevos-maintenance"], stdout=subprocess.DEVNULL).returncode:
        run(["groupadd", "--system", "drevos-maintenance"])
    run(["usermod", "-a", "-G", "drevos-maintenance", "drevos"])
    base.joinpath("releases").mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="0.2.0-", dir=base / "releases"))
    os.chmod(stage, 0o755)
    try:
        checkout = stage / "source"
        checkout.mkdir()
        for part in PARTS:
            origin, target = source / part, checkout / part
            if origin.is_dir():
                shutil.copytree(origin, target, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "node_modules", ".wrangler", "dist", "tests"))
            elif origin.is_file():
                shutil.copy2(origin, target)
        venv = stage / ".venv"
        run([sys.executable, "-m", "venv", "--system-site-packages", venv])
        pip = venv / "bin/pip"
        run([pip, "install", "websockets==17.4", "qrcode==8.2"])
        run([pip, "install", "--no-deps", checkout, checkout / "cloud_agent"])
        run([venv / "bin/python", "-c", "import drevos_gateway,drevos_maintenance,drevos_cloud,serial,cryptography,websockets"])
    except BaseException:
        # Stage is a known child created by this invocation, never an input path.
        shutil.rmtree(stage)
        raise
    if not config.exists():
        import glob
        import secrets
        config.parent.mkdir(parents=True, exist_ok=True)
        ports = glob.glob("/dev/serial/by-id/*")
        atomic_json(config, {"id": secrets.token_hex(12), "name": "Drevos Smoker", "profile": "drevos_fx3u_v1",
            "token": secrets.token_urlsafe(48), "serial_port": ports[0] if len(ports) == 1 else "/dev/serial/by-id/CHOOSE_YOUR_VERIFIED_ADAPTER",
            "bind": "127.0.0.1", "port": 8756, "allow_control": False})
        shutil.chown(config.parent, "drevos", "drevos")
        config.parent.chmod(0o700)
        shutil.chown(config, "drevos", "drevos")
    # Existing credentials, serial settings, mappings and write permission are untouched.
    current = base / "current"
    previous = current.resolve() if current.exists() else None
    units = ("drevos-gateway.service", "drevos-cloud.service", "drevos-maintenance.service",
             "drevos-native-poweroff.service", "drevos-native-poweroff.path")
    unit_dir = Path("/etc/systemd/system")
    backup = stage / "previous-units"
    backup.mkdir()
    for unit in units:
        if (unit_dir / unit).exists():
            shutil.copy2(unit_dir / unit, backup / unit)
    wrappers = {"drevos-update": "drevos-update", "drevos-maintenance": "drevos-maintenance", "drevos-cloud": "drevos-cloud"}
    for name in wrappers:
        wrapper = Path("/usr/local/bin") / name
        if wrapper.exists():
            shutil.copy2(wrapper, backup / name)
    was_active = {unit: active(unit) for unit in units}
    maintenance_enabled = subprocess.run(["systemctl", "is-enabled", "--quiet", "drevos-maintenance.service"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    try:
        link(stage, current)
        for unit in units:
            shutil.copy2(checkout / "systemd" / unit, unit_dir / unit)
        for name, executable in wrappers.items():
            wrapper = Path("/usr/local/bin") / name
            wrapper.write_text(f'#!/bin/sh\nexec /opt/drevos/current/.venv/bin/{executable} "$@"\n')
            wrapper.chmod(0o755)
        run(["systemctl", "daemon-reload"])
        run(["systemctl", "enable", "drevos-maintenance.service"])
        from .cli import owner_request
        try:
            maintenance_live = owner_request({"action": "status"}).get("active") is True
        except (OSError, ValueError):
            maintenance_live = False
        for unit in ("drevos-gateway.service", "drevos-cloud.service"):
            if was_active[unit]:
                run(["systemctl", "restart", unit])
        if start:
            settings = load_config(config)
            if not Path(settings["serial_port"]).exists():
                raise ValueError("Select the verified serial adapter in /etc/drevos/gateway.json first")
            run(["systemctl", "enable", "--now", "drevos-gateway.service", "drevos-native-poweroff.path"])
        if cloud:
            cloud_dir = Path("/etc/drevos-cloud")
            cloud_dir.mkdir(mode=0o700, exist_ok=True)
            if not (cloud_dir / "config.json").exists():
                relay = json.loads((checkout / "cloud/endpoint.json").read_text())["relay"]
                run([venv / "bin/drevos-cloud", "--init", "--relay", relay])
            for path in (cloud_dir, cloud_dir / "config.json", cloud_dir / "pairing.json"):
                shutil.chown(path, "drevos-cloud", "drevos-cloud")
                path.chmod(0o700 if path.is_dir() else 0o600)
            run(["systemctl", "enable", "--now", "drevos-cloud.service"])
        if maintenance_live:
            Path("/run/drevos-maintenance/restart.pending").touch(mode=0o600)
            print("Wartungsdienst wird nach Sitzungsende erneuert. / Maintenance restart deferred until session ends.")
        else:
            run(["systemctl", "restart", "drevos-maintenance.service"])
    except BaseException:
        if previous:
            link(previous, current)
        else:
            current.unlink(missing_ok=True)
        for unit in units:
            if (backup / unit).exists():
                shutil.copy2(backup / unit, unit_dir / unit)
            else:
                (unit_dir / unit).unlink(missing_ok=True)
        for name in wrappers:
            wrapper = Path("/usr/local/bin") / name
            if (backup / name).exists():
                shutil.copy2(backup / name, wrapper)
            else:
                wrapper.unlink(missing_ok=True)
        run(["systemctl", "daemon-reload"], check=False)
        if not maintenance_enabled:
            run(["systemctl", "disable", "drevos-maintenance.service"], check=False)
        for unit, running in was_active.items():
            if running:
                run(["systemctl", "restart", unit], check=False)
        raise
    print("Pi aktualisiert. Konfiguration und Kopplung erhalten. / Pi updated; configuration and pairing preserved.")
    print("Werte prüfen: sudo drevos-maintenance verify")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Drevos Pi update (no PLC writes)")
    parser.add_argument("--source", help="Install a locally reviewed Drevos Pi source directory")
    parser.add_argument("--start", action="store_true", help="Start a first, verified serial gateway")
    parser.add_argument("--cloud", action="store_true", help="Add standalone app pairing")
    args = parser.parse_args(argv)
    if os.name != "posix" or os.geteuid() != 0:
        parser.error("Run on the Raspberry Pi with sudo")
    import fcntl
    lock_path = Path("/run/lock/drevos-update.lock")
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.source:
                install(args.source, start=args.start, cloud=args.cloud)
            else:
                value = manifest(download(MANIFEST, 4096))
                with tempfile.TemporaryDirectory(prefix="drevos-pi-update-") as temporary:
                    root = Path(temporary)
                    archive = root / "pi.zip"
                    download(value["url"], MAX_ARCHIVE, archive)
                    source = root / "source"
                    source.mkdir()
                    unpack(archive, source, value["sha256"])
                    install(source, start=args.start, cloud=args.cloud)
            return 0
        except ValueError as error:
            if str(error).startswith("Ofen aktiv:"):
                print(str(error), file=sys.stderr)
            else:
                print("Drevos: Updateprüfung fehlgeschlagen. / Update validation failed.", file=sys.stderr)
            return 1
        except (OSError, subprocess.CalledProcessError, zipfile.BadZipFile):
            print("Drevos: Update abgebrochen. Vorhandene Konfiguration nicht überschrieben. / Update stopped; existing configuration was not overwritten.", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
