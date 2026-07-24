# The daily ledger

A personal dashboard: one focus for the day, open loops, habit streaks, and goals.
Published as a private Claude artifact rather than served from here.

`ledger.html` is the page. `sync_dashboard.py` rewrites the block of GitHub data
embedded in it.

## Why the page has two kinds of state

Anything you type — loops, habits, goals — lives in your browser's local storage. A
scheduled agent running in the cloud cannot reach that, so it would clobber your edits
if it tried to manage the same list.

So the page keeps them apart:

| Section | Source | Written by |
| --- | --- | --- |
| From GitHub | the `GITHUB` block baked into the page | the morning routine |
| Everything else | browser local storage | you |

The two never touch, so a sync can never overwrite something you typed.

## Syncing by hand

```bash
python3 dashboard/sync_dashboard.py
```

This reads the repo's open pull requests from the public GitHub API and rewrites the
`GITHUB` block in `ledger.html` between its two marker comments. Point it at a different
repo with `LEDGER_REPO=owner/name`.

It uses no credentials, which works only while the repo is public. If the repo is made
private the script fails with an explanation rather than silently writing an empty list.

After syncing, republish `ledger.html` to the existing artifact URL — publishing it as a
new file would mint a different URL and orphan the bookmark.
