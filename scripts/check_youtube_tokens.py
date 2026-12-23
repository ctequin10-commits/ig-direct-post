import os
import sys
import urllib.request
import urllib.parse
import json

TOKEN_URL = "https://oauth2.googleapis.com/token"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true"

CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]

CHANNELS = {
    "Ledger Lore": os.environ["YOUTUBE_LEDGERLORE_REFRESH_TOKEN"],
    "Dez Side Quests": os.environ["YOUTUBE_DEZ_REFRESH_TOKEN"],
}


def get_access_token(refresh_token):
    data = urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    with urllib.request.urlopen(req) as resp:
        body = json.loads(resp.read())
    return body["access_token"]


def get_channel_info(access_token):
    req = urllib.request.Request(
        CHANNELS_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(req) as resp:
        body = json.loads(resp.read())
    items = body.get("items", [])
    if not items:
        return None
    return items[0]["snippet"]["title"], items[0]["id"]


def main():
    ok = True
    for label, refresh_token in CHANNELS.items():
        try:
            access_token = get_access_token(refresh_token)
            info = get_channel_info(access_token)
        except Exception as exc:
            print(f"{label} secret: FAILED to get a channel ({type(exc).__name__})")
            ok = False
            continue

        if info is None:
            print(f"{label} secret: FAILED (no channel returned for this token)")
            ok = False
        else:
            title, channel_id = info
            print(f"{label} secret -> channel \"{title}\" ({channel_id})")

    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
