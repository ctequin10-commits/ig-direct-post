import json
import os
import urllib.parse
import urllib.request

TOKEN_URL = "https://oauth2.googleapis.com/token"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos?part=status,snippet&id={video_id}"

CHANNELS = {
    "ledgerlore": "YOUTUBE_LEDGERLORE_REFRESH_TOKEN",
    "dez": "YOUTUBE_DEZ_REFRESH_TOKEN",
}


def access_token_for(channel: str) -> str:
    refresh_token = os.environ[CHANNELS[channel]]
    data = urllib.parse.urlencode({
        "client_id": os.environ["YOUTUBE_CLIENT_ID"],
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    with urllib.request.urlopen(req) as r:
        return json.load(r)["access_token"]


def main():
    channel = os.environ["CHECK_CHANNEL"]
    video_id = os.environ["CHECK_VIDEO_ID"]
    token = access_token_for(channel)
    req = urllib.request.Request(
        VIDEOS_URL.format(video_id=video_id),
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req) as r:
        body = json.load(r)
    items = body.get("items", [])
    if not items:
        print(f"No video found for id {video_id} on channel {channel}")
        return
    status = items[0]["status"]
    title = items[0]["snippet"]["title"]
    print(f"\"{title}\" ({video_id}): privacyStatus={status.get('privacyStatus')} publishAt={status.get('publishAt')}")


if __name__ == "__main__":
    main()
