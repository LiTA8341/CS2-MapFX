"""Build the Windows release. Never collect a resource folder from the working tree."""

import hashlib
import importlib.metadata
import subprocess
import sys
import zipfile
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

from mapfx import __version__

ROOT = Path(__file__).resolve().parent
SUFFIXES = (
    ".vpk",
    ".dem",
    ".vmat",
    ".vtex",
    ".vmdl",
    ".vpcf",
    ".vmap",
    ".vmesh",
    ".vpost",
    ".vphys",
    ".vents",
    ".vdata",
    ".vwrld",
    ".vsky",
    ".vagrp",
    ".vsnd",
    ".vmap_c",
    ".xz",
    ".delta",
    ".bsp",
    ".vtf",
    ".vmt",
)
FORBIDDEN = SUFFIXES + tuple(x + "_c" for x in SUFFIXES)


def audit(names):
    for filename in names:
        key = filename.lower().replace("\\", "/")
        if key.endswith(FORBIDDEN) or key.startswith(
            ("maps/", "materials/", "particles/", "models/", "mapfx/index.json")
        ):
            raise ValueError(f"Unexpected game content in build: {key}")


def notice(project, filename):
    dist = importlib.metadata.distribution(project)
    return next(dist.locate_file(path) for path in dist.files if path.name == filename)


def main():
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Use CPython 3.12 for Windows.")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--noupx",
            "--name",
            "MapFX",
            "--hidden-import",
            "zstandard.backend_c",
            "main.py",
        ],
        cwd=ROOT,
        check=True,
    )
    bundle = ROOT / "dist"
    exe = bundle / "MapFX.exe"
    audit(CArchiveReader(str(exe)).toc)
    name = f"MapFX-v{__version__}-windows-x64"
    archive = bundle / (name + ".zip")
    system = Path(sys.base_prefix)
    contents = {
        "MapFX.exe": exe,
        "README.md": ROOT / "README.md",
        "LICENSE": ROOT / "LICENSE",
        "licenses/Python.txt": system / "LICENSE.txt",
        "licenses/Tcl-Tk.txt": system / "tcl/tk8.6/license.terms",
        "licenses/python-zstandard.txt": notice("zstandard", "LICENSE"),
        "licenses/Zstandard.txt": ROOT / "licenses/Zstandard.txt",
        "licenses/PyInstaller.txt": notice("pyinstaller", "COPYING.txt"),
    }
    audit(contents)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for key, path in contents.items():
            z.write(path, name + "/" + key)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() or set(z.namelist()) != {name + "/" + k for k in contents}:
            raise RuntimeError("Unexpected ZIP contents")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (bundle / "SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive, digest)


if __name__ == "__main__":
    main()
