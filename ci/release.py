"""Verify the rendered tree, then probe the same bytes after deployment."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

PAGES = {
    f"{lang}/{page}.html"
    for lang in ("en", "zh")
    for page in ("index", "dashboard", "evidence", "methodology")
}
PAGES.update({"index.html", "evidence.html", "methodology.html"})
PDF = {f"downloads/Bartizane-{lang}.pdf" for lang in ("en", "zh")}


def files(root):
    paths = set()
    for p in root.rglob("*"):
        if p.is_symlink():
            raise ValueError(f"Symlink: {p.name}")
        if p.is_file():
            paths.add(p.relative_to(root).as_posix())
    return paths


def digest(name, data):
    if not data:
        raise ValueError(f"Empty file: {name}")
    if name.endswith(".html"):
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def manifest(site, revision, run):
    output = site / "_site"
    expected = PAGES | PDF
    for folder in ("data", "assets"):
        paths = files(site / folder)
        if not paths:
            raise ValueError(f"Missing {folder}")
        expected = expected | {folder + "/" + p for p in paths}
    mismatch = files(output) ^ expected
    if mismatch:
        raise ValueError(f"Unexpected or missing output: {sorted(mismatch)}")
    hashes = {}
    for name in sorted(expected):
        data = (output / name).read_bytes()
        if name not in PAGES and data != (site / name).read_bytes():
            raise ValueError(f"Resource mismatch: {name}")
        hashes[name] = digest(name, data)
    return {"revision": revision, "run": run, "files": hashes}


def fetch(url):
    with urlopen(url, timeout=15) as response:
        if response.status != 200 or response.url != url:
            raise ValueError(f"Unexpected response at {url}")
        return response.read()


def probe(info, base, revision, run, read=fetch, pause=time.sleep):
    if (info["revision"], info["run"]) != (revision, run) or not info["files"]:
        raise ValueError("Wrong build identity")
    base = base.rstrip("/") + "/"
    for attempt in range(3):
        errors = {}
        for name, expected in info["files"].items():
            try:
                if digest(name, read(urljoin(base, name))) != expected:
                    errors[name] = "digest mismatch"
            except (OSError, URLError, ValueError) as exc:
                errors[name] = str(exc)
        if not errors:
            return
        print(f"Probe attempt {attempt + 1}: {errors}", flush=True)
        if attempt < 2:
            pause(30)
    raise RuntimeError(f"Live verification failed: {errors}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--manifest", type=Path, default=Path("manifest.json"))
    parser.add_argument("--url")
    args = parser.parse_args()
    if args.url:
        info = json.loads(args.manifest.read_bytes())
        probe(info, args.url, args.revision, args.run)
    else:
        info = manifest(Path("site"), args.revision, args.run)
        args.manifest.write_text(json.dumps(info, indent=2), encoding="utf8")
    print("PASS", args.revision, args.run, len(info["files"]), "files")
