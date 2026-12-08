#!/usr/bin/env python3
"""Sync dist/site to the server through ks-deploy.php (uploaded once to the site root).

    KS_DEPLOY_KEY=... python3 deploy/deploy.py            # dry run: show what would change
    KS_DEPLOY_KEY=... python3 deploy/deploy.py --apply    # upload changed files (sha256-compared)

Only static files are sent; the endpoint refuses executable types. Files are sent in
chunks with a checksum, so large videos are safe on small PHP post limits.
"""
from __future__ import annotations
import base64, hashlib, json, os, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "dist" / "site"
ENDPOINT = os.environ.get("KS_DEPLOY_URL", "https://www.updates.sivaninvestgroup.com/ks-deploy.php")
KEY = os.environ.get("KS_DEPLOY_KEY", "")
CHUNK = 1_400_000  # raw bytes per request (~1.9 MB base64)
SKIP = {"htaccess-journal.conf"}  # merged into .htaccess separately


def call(op: str, **kw) -> dict:
    req = urllib.request.Request(ENDPOINT, data=json.dumps({"op": op, **kw}).encode(), method="POST",
                                 headers={"X-Deploy-Key": KEY, "Content-Type": "application/json",
                                          "User-Agent": "ks-deploy/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}", "body": e.read()[:300].decode("utf8", "replace")}


def put(rel: str, data: bytes) -> dict:
    sha = hashlib.sha256(data).hexdigest()
    chunks = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)] or [b""]
    res = {}
    for i, c in enumerate(chunks):
        last = i == len(chunks) - 1
        res = call("put", path=rel, b64=base64.b64encode(c).decode(), append=i > 0, final=last,
                   **({"sha256": sha} if last else {}))
        if res.get("error"):
            return res
    return res


def main(apply: bool) -> int:
    if not KEY:
        print("KS_DEPLOY_KEY is not set"); return 2
    ping = call("ping")
    print("ping:", ping)
    if not ping.get("ok"):
        return 1
    remote = {i["path"]: i["sha256"] for i in call("list", recursive=True, hash=True).get("items", []) if not i["dir"]}
    todo = []
    for f in sorted(SITE.rglob("*")):
        if f.is_dir() or f.name in SKIP:
            continue
        rel = f.relative_to(SITE).as_posix()
        if remote.get(rel) != hashlib.sha256(f.read_bytes()).hexdigest():
            todo.append(rel)
    print(f"{len(todo)} file(s) to upload")
    for rel in todo:
        if not apply:
            print("  would upload", rel); continue
        r = put(rel, (SITE / rel).read_bytes())
        print("  ", "OK " if r.get("ok") else "ERR", rel, "" if r.get("ok") else r)
        if not r.get("ok"):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main("--apply" in sys.argv))
