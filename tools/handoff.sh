#!/usr/bin/env bash
# Hand a rendered video to Make.com: GitHub Release asset + queue -> verification_pending + webhook.
# Usage: tools/handoff.sh <QUEUE_ID> <BUILD_DIR>
# Needs: GH_TOKEN, MAKE_PUBLISH_WEBHOOK_URL, GITHUB_REPOSITORY, git identity configured.
set -euo pipefail
QID="$1"
BUILD="$2"

test -n "${MAKE_PUBLISH_WEBHOOK_URL:-}" || { echo "Secret MAKE_PUBLISH_WEBHOOK_URL is missing"; exit 1; }
test -f "$BUILD/final.mp4" || { echo "No video at $BUILD/final.mp4"; exit 1; }

git fetch -q origin main
if git ls-tree -r --name-only origin/main -- "publishing_receipts/$QID.json" | grep -q .; then
  echo "A publishing receipt already exists for $QID; refusing to publish again."
  exit 1
fi

python -m kids.handoff package "$BUILD"
cp "$BUILD/final.mp4" "$BUILD/$QID.mp4"
TAG="video-$QID"
if gh release view "$TAG" >/dev/null 2>&1; then
  gh release upload "$TAG" "$BUILD/$QID.mp4" "$BUILD/publish.json" --clobber
else
  gh release create "$TAG" "$BUILD/$QID.mp4" "$BUILD/publish.json" --title "$QID" \
    --notes "Rendered video for $QID (handed to Make.com for Facebook publishing)." --target main
fi
VIDEO_URL="https://github.com/${GITHUB_REPOSITORY}/releases/download/$TAG/$QID.mp4"

# Mark the hand-over BEFORE calling Make, so a retry can never post the same video twice.
git checkout -q -B work origin/main
python -m kids.queue set "$QID" verification_pending
QID="$QID" python - <<'PY'
import os
from kids.queue import commit_and_push, QUEUE_FILE
commit_and_push([QUEUE_FILE], f"Handed {os.environ['QID']} to Make.com for publishing")
PY

python -m kids.handoff notify "$BUILD" "$VIDEO_URL"
echo "Handed $QID to Make.com: $VIDEO_URL"
bash tools/cleanup_release.sh "$QID"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  echo "- Handed $QID to Make.com: $VIDEO_URL" >> "$GITHUB_STEP_SUMMARY"
fi
