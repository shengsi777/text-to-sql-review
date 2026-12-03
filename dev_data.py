"""Fetch pinned development inputs, or check the existing local copies."""
import argparse
import hashlib
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
DEV_IDS = tuple(range(10))
FILES = {
    "mini_dev_sqlite.jsonl": (
        "https://huggingface.co/datasets/birdsql/bird_mini_dev/resolve/5b256b5a9c17478f06ed6912612e9a14d17065c8/data/mini_dev_sqlite.jsonl",
        "926af2a0d1b47e5d0d15a7aa8a34d4721007f4550a881555b6a89496b54a2606",
    ),
    "california_schools.sqlite": (
        "https://huggingface.co/datasets/prem-research/birdbench/resolve/main/validation/dev_databases/california_schools/california_schools.sqlite",
        "986817d793479801ed55133e55aa27e335422c0cd3866b54a3d6317b7c5f09c1",
    ),
}


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {path}")


def prepare(check_only):
    for name, (url, digest) in FILES.items():
        path = RAW / name
        if path.exists() or check_only:
            verify(path, digest)
        else:
            RAW.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=RAW, delete=False) as tmp:
                pending = Path(tmp.name)
            try:
                with urlopen(url, timeout=60) as response:
                    pending.write_bytes(response.read())
                verify(pending, digest)
                os.replace(pending, path)
            finally:
                pending.unlink(missing_ok=True)
        print(f"Verified {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    prepare(parser.parse_args().check)
