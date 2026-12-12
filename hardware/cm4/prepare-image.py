"""Prepare a verified local Imager repository. Never open a block device."""

import hashlib
import json
import lzma
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def verify(stream, entry, prefix):
    digest = hashlib.sha256()
    size = 0
    while block := stream.read(1024 * 1024):
        size += len(block)
        digest.update(block)
    if size != entry[prefix + "_size"] or digest.hexdigest() != entry[prefix + "_sha256"]:
        raise SystemExit(f"{prefix} size or SHA-256 mismatch. Stop before flashing.")
    print(f"{prefix} OK  {digest.hexdigest()}")


def main():
    here = Path(__file__).resolve().parent
    repo = json.loads((here / "imager.json").read_text())
    (entry,) = repo["os_list"]
    cache = here.parents[1] / ".artifacts" / "cm4"
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / Path(entry["url"]).name
    manifest = cache / "cm4.rpi-imager-manifest"

    with TemporaryDirectory(dir=cache) as temp:
        source = archive
        if not archive.exists():
            source = Path(temp) / archive.name
            subprocess.run(["curl", "-fL", "--retry", "2", "-o", source, entry["url"]], check=True)
        with source.open("rb") as compressed:
            verify(compressed, entry, "image_download")
        with lzma.open(source) as extracted:
            verify(extracted, entry, "extract")
        if source != archive:
            source.replace(archive)
        entry["url"] = archive.as_uri()
        output = Path(temp) / manifest.name
        output.write_text(json.dumps(repo, indent=2) + "\n")
        output.replace(manifest)
    print(f"Open in Raspberry Pi Imager 2.x: {manifest}")


if __name__ == "__main__":
    main()
