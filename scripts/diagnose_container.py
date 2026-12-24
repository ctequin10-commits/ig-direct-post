#!/usr/bin/env python3
"""One-off diagnostic: attempt a real media-container creation call and print
Meta's full error body, since our normal script only recorded the generic
"HTTP Error 400: Bad Request" with no detail. Creates no commits, publishes
nothing. Usage: python3 diagnose_container.py <account> <video_url> <caption>
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v23.0"

ACCOUNTS = {
    "ledgerlore": ("IG_LEDGERLORE_TOKEN", "IG_LEDGERLORE_USER_ID"),
    "dez": ("IG_DEZ_TOKEN", "IG_DEZ_USER_ID"),
}


def main():
    account, video_url, caption = sys.argv[1], sys.argv[2], sys.argv[3]
    token_var, user_var = ACCOUNTS[account]
    token = os.environ[token_var]
    ig_user_id = os.environ[user_var]

    params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "access_token": token,
    }
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"{GRAPH}/{ig_user_id}/media", data=data, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            print("SUCCESS:", json.load(r))
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"HTTP {e.code} error body:")
        print(body)


if __name__ == "__main__":
    main()
