"""Verify the public inputs for the Windows build, or save them for offline use."""

import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen


WINDOWS = Path(__file__).resolve().parent


def packages(group):
    for line in (WINDOWS / "UPSTREAM.txt").read_text(encoding="ascii").splitlines():
        if line and not line.startswith("#"):
            kind, digest, url = line.split()
            if kind == group:
                yield url.rsplit("/", 1)[1], digest, url


def checked(data, digest, name):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch: {name}")
    return data


def fetch(group, destination):
    for name, digest, url in packages(group):
        target = destination / name if destination else None
        if target and target.exists():
            checked(target.read_bytes(), digest, name)
        else:
            with urlopen(url, timeout=120) as response:
                data = checked(response.read(), digest, name)
            if target:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(data)
        print(f"SHA-256 OK  {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("binary", "source"))
    parser.add_argument("destination", type=Path, nargs="?",
                        help="Omit to verify online availability without saving files.")
    args = parser.parse_args()
    fetch(args.group, args.destination)
