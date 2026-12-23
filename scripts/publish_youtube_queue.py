#!/usr/bin/env python3
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

QUEUE_DIR = Path("queue-youtube")
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
THUMBNAIL_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}"

CHANNELS = {
    "ledgerlore": "YOUTUBE_LEDGERLORE_REFRESH_TOKEN",
    "dez": "YOUTUBE_DEZ_REFRESH_TOKEN",
}

CLIENT_ID = os.environ.get("YOUTUBE_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET", "")


def access_token_for(channel: str) -> str:
    refresh_token = os.environ[CHANNELS[channel]]
    data = urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    with urllib.request.urlopen(req) as r:
        return json.load(r)["access_token"]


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
    if subprocess.run(["git", "pull", "--rebase"]).returncode != 0:
        return False
    return subprocess.run(["git", "push"]).returncode == 0


def save(path: Path, entry: dict):
    path.write_text(json.dumps(entry, indent=2) + "\n")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def wait_until_reachable(url: str, attempts: int = 6, delay_seconds: int = 20):
    """GitHub Pages can take a minute to deploy a just-pushed file; retry a 404/403
    a few times before giving up, so a fresh video isn't reported as missing."""
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, method="HEAD")
            urllib.request.urlopen(req)
            return
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code not in (403, 404) or attempt == attempts:
                raise
        print(f"video_url not reachable yet ({last_error.code}), retry {attempt}/{attempts} in {delay_seconds}s")
        time.sleep(delay_seconds)


def download(url: str) -> Path:
    wait_until_reachable(url)
    fd, name = tempfile.mkstemp()
    os.close(fd)
    out = Path(name)
    with urllib.request.urlopen(url) as resp, open(out, "wb") as f:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    return out


def start_resumable_upload(token: str, entry: dict, video_size: int) -> str:
    body = {
        "snippet": {
            "title": entry["title"],
            "description": entry.get("description", ""),
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": entry["publish_at"],
            "selfDeclaredMadeForKids": entry.get("made_for_kids", False),
        },
    }
    data = json.dumps(body).encode()
    req = urllib.request.Request(UPLOAD_URL, data=data, method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/*",
        "X-Upload-Content-Length": str(video_size),
    })
    with urllib.request.urlopen(req) as resp:
        return resp.headers["Location"]


def put_video(upload_url: str, token: str, video_path: Path) -> dict:
    size = video_path.stat().st_size
    with open(video_path, "rb") as f:
        data = f.read()
    req = urllib.request.Request(upload_url, data=data, method="PUT", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "video/*",
        "Content-Length": str(size),
    })
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def set_thumbnail(token: str, video_id: str, thumb_path: Path):
    content_type = mimetypes.guess_type(str(thumb_path))[0] or "image/jpeg"
    data = thumb_path.read_bytes()
    req = urllib.request.Request(
        THUMBNAIL_URL.format(video_id=video_id),
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": content_type,
            "Content-Length": str(len(data)),
        },
    )
    with urllib.request.urlopen(req):
        pass


def process_entry(path: Path):
    entry = json.loads(path.read_text())
    status = entry.get("status", "pending")
    if status in ("published", "failed"):
        return

    if status == "pending":
        entry["status"] = "claimed"
        entry["claimed_at"] = now_iso()
        save(path, entry)
        if not commit_and_push(path, f"claim {path.name}"):
            print(f"Lost the claim race on {path.name}; another run has it.")
            return
        status = "claimed"

    token = access_token_for(entry["channel"])

    try:
        if status == "claimed" and "video_id" not in entry:
            video_path = download(entry["video_url"])
            try:
                upload_url = start_resumable_upload(token, entry, video_path.stat().st_size)
                result = put_video(upload_url, token, video_path)
            finally:
                video_path.unlink(missing_ok=True)
            entry["video_id"] = result["id"]
            entry["status"] = "uploaded"
            save(path, entry)
            commit_and_push(path, f"uploaded {path.name}")
            status = "uploaded"

        if status == "uploaded":
            if entry.get("thumbnail_url"):
                thumb_path = download(entry["thumbnail_url"])
                try:
                    set_thumbnail(token, entry["video_id"], thumb_path)
                finally:
                    thumb_path.unlink(missing_ok=True)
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
