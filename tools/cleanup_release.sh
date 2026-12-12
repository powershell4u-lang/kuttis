#!/usr/bin/env bash
# Remove the public release (video-<ID>) once the queue says the Reel is published.
# Any stale or replayed Make request for that video then fails at the download step,
# so a published video can never be posted a second time.
# Usage: tools/cleanup_release.sh <QUEUE_ID>      (needs GH_TOKEN)
set -euo pipefail
QID="$1"
git fetch -q origin main
STATUS=$(git show origin/main:publishing_queue.json | python3 -c "import json,sys;q=json.load(sys.stdin);print(next(i['status'] for i in q['queue'] if i['id']==sys.argv[1]))" "$QID")
if [ "$STATUS" = "published" ]; then
  if gh release view "video-$QID" >/dev/null 2>&1; then
    gh release delete "video-$QID" --yes --cleanup-tag
    echo "Removed release video-$QID (published; replays can no longer download it)."
  fi
else
  echo "$QID is '$STATUS'; keeping release video-$QID."
fi
