# ig-direct-post

Posts Reels straight to Instagram for Ledger Lore (@ledgerlore.history) and Dez Side
Quests (@dezsidequests) using Meta's Instagram Graph API, no third-party tool in the
posting path.

This repo is public because GitHub Pages (used to host video files at a public URL
Meta's API can fetch) and unmetered GitHub Actions minutes both require a public repo
on the free plan. Anything placed in `queue/` or `videos/` is visible before it posts —
don't put anything here you wouldn't want seen early.

## How it works

1. A video file is committed to `videos/` and pushed (GitHub Pages then serves it at
   `https://ctequin10-commits.github.io/ig-direct-post/videos/<file>`).
2. A queue entry is added to `queue/` (see format below) with `status: "pending"` and
   a `publish_at` time.
3. The `publish.yml` workflow runs every 15 minutes (and on manual dispatch). For each
   due entry it:
   - commits a `"claimed"` status before calling Meta at all, so a crash or overlapping
     run can never cause a double-post,
   - creates a media container (`status: "container_created"`, saves `container_id`),
   - polls the container until Meta finishes processing the video,
   - calls `media_publish` on that same `container_id`,
   - commits `"published"` (or `"failed"` with the error) back to the queue file.
4. If a run is interrupted after claiming but before publishing, the next run resumes
   from the saved `container_id` instead of creating a new container or blindly
   re-publishing — Meta's own retry-safe two-step pattern.

## Queue entry format (`queue/<name>.json`)

```json
{
  "account": "ledgerlore",
  "video_url": "https://ctequin10-commits.github.io/ig-direct-post/videos/example.mp4",
  "caption": "Caption text for the Reel",
  "publish_at": "2026-12-24T17:00:00+00:00",
  "status": "pending"
}
```

- `account`: `"ledgerlore"` or `"dez"` — selects which secrets to use.
- `publish_at`: ISO 8601, UTC. The entry is skipped until this time has passed.
- `status`: starts as `"pending"`. The workflow moves it through
  `claimed` → `container_created` → `published` (or `failed`).

## Secrets (GitHub → Settings → Secrets and variables → Actions)

- `IG_LEDGERLORE_TOKEN`, `IG_LEDGERLORE_USER_ID`
- `IG_DEZ_TOKEN`, `IG_DEZ_USER_ID`

These are system-user access tokens from a Unified Login configuration in the Meta
developer dashboard, generated with "Access token expiration: Never" — they don't need
a refresh workflow. They do stop working if the app is removed from its business
portfolio or an Instagram account moves to a different portfolio.

## Failure visibility

Any Graph API failure (invalid/expired token included) makes the workflow run fail,
which shows up in this repo's Actions tab and triggers GitHub's own failure-notification
email to the repo owner. The failing queue entry's `status` is set to `"failed"` with
the error message, so it's never silently retried.
