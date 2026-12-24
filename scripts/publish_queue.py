#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

QUEUE_DIR = Path("queue")
GRAPH = "https://graph.facebook.com/v23.0"

ACCOUNTS = {
    "ledgerlore": ("IG_LEDGERLORE_TOKEN", "IG_LEDGERLORE_USER_ID"),
    "dez": ("IG_DEZ_TOKEN", "IG_DEZ_USER_ID"),
}


def account_creds(account):
    token_var, user_var = ACCOUNTS[account]
    return os.environ[token_var], os.environ[user_var]


def api_post(path, token, **params):
    url = f"{GRAPH}/{path}"
    data = urllib.parse.urlencode({**params, "access_token": token}).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = http_error_body(e)
        raise RuntimeError(f"HTTP {e.code} from {path}: {body}") from e


def api_get(path, token, **params):
    qs = urllib.parse.urlencode({**params, "access_token": token})
    url = f"{GRAPH}/{path}?{qs}"
    with urllib.request.urlopen(url) as r:
        return json.load(r)


def http_error_body(e: urllib.error.HTTPError) -> str:
    try:
        return e.read().decode()
    except Exception:
        return str(e)


def git(*args):
    return subprocess.run(["git", *args], check=True)


def commit_and_push(path: Path, message: str) -> bool:
    git("add", str(path))
    result = subprocess.run(["git", "commit", "-m", message])
    if result.returncode != 0:
        return False  # nothing changed
    pushed = subprocess.run(["git", "pull", "--rebase"])
    if pushed.returncode != 0:
        return False
    pushed = subprocess.run(["git", "push"])
    return pushed.returncode == 0


def save(path: Path, entry: dict):
    path.write_text(json.dumps(entry, indent=2) + "\n")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def wait_for_video_url(url: str, timeout_s: int = 120, interval_s: int = 10) -> bool:
    """GitHub Pages can take a minute or two to deploy a just-pushed video; Meta
    fetches video_url itself during container processing and gives up for good
    on a 404, so confirm the URL is live before ever creating the container."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req) as r:
                if r.status == 200:
                    return True
        except urllib.error.HTTPError as e:
            if e.code not in (404, 403):
                return True  # some other status; let Meta's own fetch report the real issue
        except urllib.error.URLError:
            pass
        time.sleep(interval_s)
    return False


def process_entry(path: Path):
    entry = json.loads(path.read_text())
    status = entry.get("status", "pending")
    if status in ("published", "failed"):
        return

    if status == "pending":
        if entry["publish_at"] > now_iso():
            return  # not due yet
        entry["status"] = "claimed"
        entry["claimed_at"] = now_iso()
        save(path, entry)
        if not commit_and_push(path, f"claim {path.name}"):
            print(f"Lost the claim race on {path.name}; another run has it.")
            return
        status = "claimed"

    token, ig_user_id = account_creds(entry["account"])

    try:
        if status == "claimed" and "container_id" not in entry:
            if not wait_for_video_url(entry["video_url"]):
                raise RuntimeError(f"video_url never became reachable: {entry['video_url']}")
            resp = api_post(
                f"{ig_user_id}/media",
                token,
                media_type="REELS",
                video_url=entry["video_url"],
                caption=entry.get("caption", ""),
            )
            entry["container_id"] = resp["id"]
            entry["status"] = "container_created"
            save(path, entry)
            commit_and_push(path, f"container created {path.name}")
            status = "container_created"

        if status == "container_created":
            container_id = entry["container_id"]
            for _ in range(30):
                info = api_get(container_id, token, fields="status_code,status")
                code = info.get("status_code")
                if code == "FINISHED":
                    break
                if code == "ERROR":
                    raise RuntimeError(f"Container processing failed: {info}")
                time.sleep(10)
            else:
                raise RuntimeError("Timed out waiting for container to finish processing")

            try:
                publish_resp = api_post(f"{ig_user_id}/media_publish", token, creation_id=container_id)
                entry["media_id"] = publish_resp["id"]
            except RuntimeError as e:
                if "already" in str(e).lower() and "publish" in str(e).lower():
                    # Resuming after a crash between publish and our status commit.
                    # Meta says it's already published; record that rather than retry blindly.
                    entry["media_id"] = "unknown-already-published"
                    entry["note"] = "media_publish reported already-published on resume; verify on Instagram"
                else:
                    raise

            entry["status"] = "published"
            entry["published_at"] = now_iso()
            save(path, entry)
            commit_and_push(path, f"published {path.name}")

    except Exception as e:
        entry["status"] = "failed"
        entry["error"] = str(e)
        save(path, entry)
        commit_and_push(path, f"failed {path.name}: {e}")
        raise


def main():
    failures = []
    for path in sorted(QUEUE_DIR.glob("*.json")):
        try:
            process_entry(path)
        except Exception as e:
            print(f"Error processing {path}: {e}", file=sys.stderr)
            failures.append(path.name)
    if failures:
        print(f"::error::Failed to publish: {', '.join(failures)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
