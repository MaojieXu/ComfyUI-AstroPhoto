"""Discover, validate and persist the configured Siril executable."""

import os
import platform
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from ._dependencies import errors, paths, storage_config
from .cli import SirilTemporaryDirectory, executable, run_cli
from .command_table import VERSION

VERSION_LINE = re.compile(r"(?im)^\s*siril(?:[- ]cli)?(?:\s+version)?\s+v?(\d+\.\d+\.\d+(?:[-+][\w.]+)?)\s*$")


class SoftwareService:
    def __init__(self, runtime):
        self.runtime = runtime
        self.root = runtime.root

    def current(self, *, check_enabled=True):
        try:
            software = storage_config.load_storage_settings(self.root).get("software", {})
            if check_enabled and software.get("siril_enabled", True) is not True:
                raise errors.StorageError("SIRIL_DISABLED")
            row = software.get("siril")
            if row is None:
                raise errors.StorageError("SIRIL_NOT_CONFIGURED")
            path, identity = executable(row["path"])
            if identity != row["fingerprint"] or row["version"] != VERSION:
                raise errors.StorageError("SIRIL_REVALIDATION_REQUIRED")
            return {**row, "path": str(path)}
        except (KeyError, TypeError, AttributeError) as exc:
            raise errors.StorageError("SIRIL_REVALIDATION_REQUIRED") from exc

    def status(self):
        try:
            settings = storage_config.load_storage_settings(self.root)
            enabled = settings.get("software", {}).get("siril_enabled", True) is True
            config = self.current(check_enabled=False)
            return {"os": platform.system(), "target_version": VERSION, "state": "ready",
                    "enabled": enabled, **{k: config[k] for k in ("path", "version", "verified_at")}}
        except errors.StorageError as exc:
            body = {"os": platform.system(), "target_version": VERSION, "state": exc.code, "enabled": False}
            try:
                software = storage_config.load_storage_settings(self.root).get("software", {})
                body["enabled"] = software.get("siril_enabled", True) is True
                saved = software.get("siril")
                if isinstance(saved, dict) and isinstance(saved.get("path"), str):
                    body["path"] = saved["path"]
            except (AttributeError, errors.StorageError):
                pass
            return body

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise errors.StorageError("INVALID_REQUEST")
        with self.runtime.workspaces.lock():
            if enabled:
                self.current(check_enabled=False)
            settings = storage_config.load_storage_settings(self.root)
            settings.setdefault("software", {})["siril_enabled"] = enabled
            storage_config.write_storage_settings(self.root, settings, settings["revision"])
        return self.status()

    def probe(self, value):
        from .processing import verify_cli

        path, identity = executable(value)

        def unchanged():
            if executable(str(path))[1] != identity:
                raise errors.StorageError("SIRIL_REVALIDATION_REQUIRED")

        with SirilTemporaryDirectory(dir=paths.checked_path(self.root / "runtime"), prefix="siril-probe-") as tmp:
            working = Path(tmp)
            output = run_cli(path, ["-v"], working, unchanged, timeout=8)
            match = VERSION_LINE.search(output)
            if not match:
                raise errors.StorageError("SIRIL_EXECUTABLE_INVALID")
            if match[1] != VERSION:
                raise errors.StorageError("SIRIL_VERSION_MISMATCH", f"Detected {match[1]}, expected {VERSION}",
                                   details={"detected": match[1], "expected": VERSION})
            verify_cli(path, working, unchanged)
        return {"path": str(path), "version": VERSION, "fingerprint": identity,
                "verified_at": datetime.now(timezone.utc).isoformat()}

    def save(self, value):
        row = self.probe(value)
        with self.runtime.workspaces.lock():
            if executable(row["path"])[1] != row["fingerprint"]:
                raise errors.StorageError("SIRIL_REVALIDATION_REQUIRED")
            settings = storage_config.load_storage_settings(self.root)
            software = settings.setdefault("software", {})
            software["siril"] = row
            software["siril_enabled"] = True
            storage_config.write_storage_settings(self.root, settings, settings["revision"])
        return self.status()

    def clear(self):
        with self.runtime.workspaces.lock():
            settings = storage_config.load_storage_settings(self.root)
            settings.get("software", {}).pop("siril", None)
            storage_config.write_storage_settings(self.root, settings, settings["revision"])
        return self.status()

    def discover(self):
        environ = {key.upper(): value for key, value in self.runtime.environ.items()} if os.name == "nt" else self.runtime.environ
        names = ("siril-cli.exe", "siril.exe") if os.name == "nt" else ("siril-cli", "siril")
        found = {}
        for name in names:
            for folder in environ.get("PATH", "").split(os.pathsep):
                if Path(folder).is_absolute() and (value := shutil.which(name, path=folder)):
                    found.setdefault(os.path.normcase(value), (value, "PATH"))
        directories = {
            "Windows": [Path(base) / folder / sub for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
                        if (base := environ.get(key)) for folder in ("Siril", "Siril/1.4.5",
                        "Programs/Siril") for sub in ("", "bin")],
            "Darwin": [Path("/Applications/Siril.app/Contents/MacOS"), Path.home() / "Applications/Siril.app/Contents/MacOS"],
            "Linux": [Path("/usr/bin"), Path("/usr/local/bin"), Path.home() / ".local/bin"],
        }
        for directory in directories.get(platform.system(), []):
            for name in names:
                path = directory / name
                if path.is_file():
                    found.setdefault(os.path.normcase(str(path)), (str(path), "standard"))
        results = []
        for value, origin in list(found.values())[:8]:
            try:
                row = self.probe(value)
                result = {"state": "ready", "version": row["version"]}
            except errors.StorageError as exc:
                result = {"state": exc.code, **(exc.details or {})}
            results.append({"path": value, "origin": origin, **result})
        return {"candidates": results, "state": "discovered" if results else "SIRIL_NOT_FOUND"}

