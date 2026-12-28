"""Package the Qt app with Zig 0.13, PySide6 Essentials and the Windows x64 runtime.

Usage: python windows/build.py --packages path/to/packages FogOfWar-Windows-x64.zip
An unpacked 38.3 RC1 runtime directory is also accepted without --packages.
The seal SVG supplies both the welcome image and the multi-size Windows icon.
"""

import argparse
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from shutil import copyfile
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

if __package__:
    from .seal import build_seal
    from .upstream import checked, packages
else:
    from seal import build_seal
    from upstream import checked, packages


WINDOWS = Path(__file__).resolve().parent
ROOT = WINDOWS.parent
APP_FILES = ("main.py", "fog.py", "grid.py", "grid_controls.py", "history.py", "marks.py",
             "comments.py", "notes.py", "exits.py", "effects.py", "effect_layer.py",
             "art_tools.py", "arcane_art.py", "element_art.py", "nature_art.py", "effect_panels.py",
             "prop_models.py", "prop_layer.py", "prop_controls.py",
             "effect_controls.py", "views.py", "spell_areas.py", "spell_layer.py", "spell_controls.py",
             "navigation.py", "monitors.py", "ruler.py", "session.py", "settings.py",
             "layer_dialog.py", "layer_order.py", "VERSION")
TAVERN = ("Бочка.webp", "Камин.png", "Ковёр.png", "Лютня.webp",
          "Скамья.webp", "Стол.png", "Стул.webp", "Ящик.png")
NOTICES = ("LICENSE", "README.md", "BUILD.md", "THIRD_PARTY_NOTICES", "licenses/Launcher.txt",
           "licenses/Python.txt", "licenses/Qt.txt", "licenses/QtForPython.txt")
RUNTIME_NOTICES = ("licenses/GPL-3.txt", "licenses/LGPL-3.txt", "windows/NOTICE.txt",
                   "windows/UPSTREAM.txt", "windows/WebP-NOTICE.txt")


def build_launcher(folder):
    resources = folder / "FogOfWar.res"
    exe = folder / "FogOfWar.exe"
    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    parts = version.split(".")
    if not 1 <= len(parts) <= 4 or any(not p.isdecimal() or int(p) > 65535 for p in parts):
        raise ValueError(f"Invalid Windows version: {version}")
    numbers = ",".join(parts + ["0"] * (4 - len(parts)))
    # Compile the exact icon going into the ZIP, even if a checkout has stale assets.
    for name in ("FogOfWar.rc", "FogOfWar.manifest"):
        copyfile(WINDOWS / name, folder / name)
    run(["zig", "rc", "/c", "65001", "/d", f"VERSION_NUMBERS={numbers}",
         "/d", f'VERSION_TEXT="{version}"', "/fo", resources, "FogOfWar.rc"],
        cwd=folder, check=True)
    run(["zig", "cc", "-target", "x86_64-windows-gnu", "-O2", "-Wall", "-s",
         "-municode", "-Wl,--subsystem,windows", "launcher.c", resources,
         "-lshell32", "-luser32", "-o", exe], cwd=WINDOWS, check=True)
    return exe


def runtime_files(folder, from_packages):
    # Pin only the inputs to this release. The application never checks these
    # hashes, so users can install their own ABI-compatible libraries.
    with ExitStack() as stack:
        archives = {}
        if from_packages:
            for name, digest, _ in packages("binary"):
                data = checked((folder / name).read_bytes(), digest, name)
                source = stack.enter_context(ZipFile(BytesIO(data)))
                for member in source.namelist():
                    archives[member] = source

        for line in (WINDOWS / "runtime.sha256").read_text(encoding="utf-8").splitlines():
            digest, name = line.split("  ", 1)
            data = archives[name].read(name) if from_packages else (folder / name).read_bytes()
            yield name, checked(data, digest, name)


def package(runtime, destination, from_packages=False):
    files = list(runtime_files(runtime, from_packages))
    with TemporaryDirectory() as work:
        logo, icon = build_seal(Path(work))
        exe = build_launcher(Path(work))
        with ZipFile(destination, "x", ZIP_DEFLATED) as archive:
            archive.write(exe, "FogOfWar/FogOfWar.exe")
            archive.write(logo, "FogOfWar/app/" + logo.name)
            archive.write(icon, "FogOfWar/app/" + icon.name)
            archive.write(ROOT / "Grid-test.png", "FogOfWar/Grid-test.png")
            for name in NOTICES:
                archive.write(ROOT / name, "FogOfWar/" + name)
            for name in RUNTIME_NOTICES:
                archive.write(ROOT / name, "FogOfWar/runtime/" + Path(name).name)
            for name in TAVERN:
                archive.write(ROOT / "Таверна" / name, "FogOfWar/Таверна/" + name)
            for name in APP_FILES:
                archive.write(ROOT / name, "FogOfWar/app/" + name)
            for name, data in files:
                archive.writestr("FogOfWar/runtime/" + name, data)
            archive.writestr("FogOfWar/runtime/python312._pth", b"python312.zip\r\n.\r\n..\\app\r\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", action="store_true", help="Read verified vendor ZIP and wheels")
    parser.add_argument("runtime", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    package(args.runtime, args.destination, args.packages)
