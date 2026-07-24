#!/usr/bin/env python3
"""Rewrite the ledger's GitHub block with the repo's current open pull requests.

Run from anywhere:

    python3 dashboard/sync_dashboard.py

Reads and writes dashboard/ledger.html in place. Uses the unauthenticated
GitHub API, which works because the repo is public — if it is ever made
private this stops working and the script says so rather than failing quietly.
"""

import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

REPO = os.environ.get("LEDGER_REPO", "Mohsinicccc/redesigned-robot")
HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "ledger.html")

START = "/* ===== GITHUB DATA START — rewritten by the morning routine ===== */"
END = "/* ===== GITHUB DATA END ===== */"


def fetch_pulls(repo: str) -> list:
    """Open pull requests, newest first. Raises on anything unexpected."""
    url = "https://api.github.com/repos/{}/pulls?state=open&per_page=50".format(repo)
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ledger-sync",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)

    return [
        {
            "number": pr["number"],
            "title": pr["title"],
            "branch": pr["head"]["ref"],
            "url": pr["html_url"],
        }
        for pr in payload
    ]


def render_block(repo: str, pulls: list) -> str:
    data = {
        "synced": datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "repo": repo,
        "pulls": pulls,
    }
    body = json.dumps(data, indent=2)
    # Match the two-space indentation the surrounding script uses.
    body = "\n".join("  " + line for line in body.splitlines()).lstrip()
    return "{}\n  var GITHUB = {};\n  {}".format(START, body, END)


def main() -> int:
    if not os.path.exists(PAGE):
        print("error: {} not found".format(PAGE), file=sys.stderr)
        return 1

    try:
        pulls = fetch_pulls(REPO)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            print(
                "error: {} is not readable anonymously — it may have been made "
                "private. Give the routine a token, or make the repo public "
                "again.".format(REPO),
                file=sys.stderr,
            )
        else:
            print("error: GitHub returned {}".format(err.code), file=sys.stderr)
        return 1
    except urllib.error.URLError as err:
        print("error: could not reach GitHub ({})".format(err.reason), file=sys.stderr)
        return 1

    with open(PAGE, encoding="utf-8") as handle:
        page = handle.read()

    if START not in page or END not in page:
        print("error: the GitHub data markers are missing from the page", file=sys.stderr)
        return 1

    updated = re.sub(
        re.escape(START) + r".*?" + re.escape(END),
        lambda _: render_block(REPO, pulls),
        page,
        flags=re.S,
    )

    if updated == page:
        print("no change — the block already matches")
        return 0

    with open(PAGE, "w", encoding="utf-8") as handle:
        handle.write(updated)

    print("synced {} open pull request(s) from {}".format(len(pulls), REPO))
    for pr in pulls:
        print("  #{} {} ({})".format(pr["number"], pr["title"], pr["branch"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
