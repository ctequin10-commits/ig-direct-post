# YouTube upload queue

One JSON file per video, picked up by `scripts/publish_youtube_queue.py` via
the "Publish YouTube queue" workflow. Separate from `queue/` (Instagram).

Schema:

```json
{
  "channel": "ledgerlore",
  "video_url": "https://.../video.mp4",
  "title": "Video title",
  "description": "Video description",
  "publish_at": "2026-12-25T18:00:00Z",
  "thumbnail_url": "https://.../cover.jpg",
  "status": "pending"
}
```

- `channel`: `ledgerlore` or `dez`.
- `video_url` / `thumbnail_url`: public HTTPS URLs (thumbnail optional).
- `publish_at`: ISO 8601 UTC. The video uploads as private immediately and
  YouTube flips it to public at this time on its own (do not use
  `privacyStatus: public` with `publishAt` together — that publishes
  instantly, ignoring the time).
- `status`: start at `pending`. The script claims (commits `claimed`) before
  calling the API, so a rerun can't double-upload. Progresses through
  `claimed` -> `uploaded` -> `published`, or `failed` with an `error` field.
