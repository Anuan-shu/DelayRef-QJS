"""Record original archive versions and verify the extracted upstream inputs."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    archives = []
    for name, repository in [("quickjs-master.zip", "https://github.com/bellard/quickjs"),
                             ("octane-master.zip", "https://github.com/chromium/octane")]:
        path = ROOT / name
        files = []
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                if item.is_dir():
                    continue
                expected = hashlib.sha256(archive.read(item)).hexdigest()
                actual = ROOT / item.filename
                if not actual.is_file() or hashlib.sha256(actual.read_bytes()).hexdigest() != expected:
                    raise RuntimeError("Extracted input differs from ZIP: " + item.filename)
                files.append({"path": item.filename, "sha256": expected})
            archives.append({"archive": name, "repository": repository,
                             "commit_from_zip_comment": archive.comment.decode(),
                             "archive_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "files": files})
    target = ROOT / "benchmarks" / "SOURCE_LOCK.json"
    target.write_text(json.dumps({"archives": archives}, indent=2), encoding="utf-8")
    print("Verified original inputs:", sum(len(a["files"]) for a in archives))


if __name__ == "__main__":
    main()
