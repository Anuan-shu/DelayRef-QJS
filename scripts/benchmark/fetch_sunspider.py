"""Fetch the official SunSpider 1.0.1 inputs at a fixed WebKit commit."""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "benchmarks" / "SunSpider"
API = "https://api.github.com/repos/WebKit/WebKit"
PREFIX = "PerformanceTests/SunSpider"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "QuickJS-GC-research-setup"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    metadata = json.loads(fetch(API + "/commits/main"))
    commit = metadata["sha"]
    files = []
    # This suite and its upstream runner are sufficient; no WebKit build is needed.
    for subdir in ("tests/sunspider-1.0.1", "resources"):
        entries = json.loads(fetch(f"{API}/contents/{PREFIX}/{subdir}?ref={commit}"))
        for entry in entries:
            if entry["type"] != "file":
                continue
            data = fetch(entry["download_url"])
            blob_sha = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            if blob_sha != entry["sha"]:
                raise RuntimeError("Git blob integrity mismatch: " + entry["path"])
            relative = Path(subdir) / entry["name"]
            target = DEST / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            files.append({"path": relative.as_posix(), "sha256": hashlib.sha256(data).hexdigest(),
                          "git_blob_sha": blob_sha, "url": entry["download_url"]})
            print("Downloaded", relative.as_posix(), flush=True)
    manifest = {"repository": "https://github.com/WebKit/WebKit", "commit": commit,
                "suite": "sunspider-1.0.1", "files": files}
    (DEST / "SOURCE.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Pinned WebKit commit:", commit, flush=True)


if __name__ == "__main__":
    main()
