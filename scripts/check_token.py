#!/usr/bin/env python3
import json
import os
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v23.0"

ACCOUNTS = {
    "ledgerlore": ("IG_LEDGERLORE_TOKEN", "IG_LEDGERLORE_USER_ID"),
    "dez": ("IG_DEZ_TOKEN", "IG_DEZ_USER_ID"),
}


def check(name, token_var, user_var):
    token = os.environ.get(token_var)
    user_id = os.environ.get(user_var)
    if not token or not user_id:
        print(f"{name}: missing {token_var} or {user_var}")
        return
    qs = urllib.parse.urlencode({"fields": "username", "access_token": token})
    url = f"{GRAPH}/{user_id}?{qs}"
    try:
        with urllib.request.urlopen(url) as r:
            data = json.load(r)
        print(f"{name}: OK, token valid for @{data.get('username')}")
    except Exception as e:
        print(f"{name}: FAILED - {e}")


def main():
    for name, (token_var, user_var) in ACCOUNTS.items():
        check(name, token_var, user_var)


if __name__ == "__main__":
    main()
