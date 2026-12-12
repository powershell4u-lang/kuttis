# Full automation and Make.com publishing

## The whole flow

```
GitHub "Kids - Daily Pipeline"   (daily 10:00 IST when KIDS_DAILY_ENABLED=true, or Run workflow)
 1 plan     first pending topic -> Gemini writes the storyboard -> validator checks it
            (up to 2 corrections; topics the illustrations cannot show are skipped as failed + reason)
 2 produce  "Kids - Generate Video": pending -> processing -> render -> verify -> rendered
            -> MP4 uploaded to GitHub Release video-<ID> -> verification_pending
            -> POST to Make webhook and WAIT for Make's reply (max 180 s)

Make scenario "Kids - Publish Reel"
 1 Webhooks: Custom webhook
 2 HTTP: Get a file                    (video_url)
 3 Facebook Pages: Publish a Reel      (Page = കുഞ്ഞുങ്ങൾക്കായി)
 4 Webhooks: Webhook response          {"status":"published","video_id":"<id from 3>"}
   error route on 3 -> Webhooks: Webhook response {"status":"failed","error":"..."}

Back in GitHub (same run): receipt publishing_receipts/<ID>.json, queue -> published (or failed)
```

No GitHub token is needed in Make. If Make does not answer within 180 s, the topic stays
`verification_pending`; check the Page and run **Kids - Confirm Facebook Publish** by hand.

## What has to exist

| Item | Where | Saved as |
|---|---|---|
| Make webhook URL | Make module 1 | GitHub secret `MAKE_PUBLISH_WEBHOOK_URL` |
| Facebook Pages connection | Make module 3 (log in as Page admin) | Make |
| Gemini API key (free tier) | aistudio.google.com → Get API key | GitHub secret `GEMINI_API_KEY` |
| Publishing switch | — | GitHub variable `KIDS_PUBLISH_ENABLED` = `true` |
| Daily schedule switch | — | GitHub variable `KIDS_DAILY_ENABLED` = `true` (leave unset to run only by hand) |
| Optional model choice | — | GitHub variable `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) |

## Make modules 4 and the error route (Webhook response)

**Module 4: Webhooks → Webhook response** (after Publish a Reel)
- Status: `200`
- Body:
  ```json
  {"status":"published","video_id":"VID"}
  ```
  Replace `VID` (keep the quotes) with the ID output of module 3.
- Custom headers (Show advanced settings): `Content-Type` = `application/json`

**Error route:** right-click module 3 → Add error handler → **Ignore**. Insert
**Webhooks → Webhook response** before Ignore:
- Status: `200`
- Body: `{"status":"failed","error":"publish failed"}`
- Header `Content-Type` = `application/json`

Delete the old HTTP "Make a request" modules (the GitHub token is no longer used).
Scheduling: **Immediately as data arrives**, scenario **ON**.

## Duplicate protection inside Make (important)

Never use **Run once** on this scenario: it replays whatever is still queued on the webhook.

1. **Freshness filter.** Click the dotted line between module 1 (Webhook) and the HTTP download
   module → **Set up a filter**: Label `fresh only`; Condition `1. sent_at` — operator
   **Datetime operators: Later than** — value `{{addMinutes(now; -15)}}`. Requests older than
   15 minutes are dropped instead of posted.
2. **No stored replays.** Scenario **⋯ → Settings**: turn **Allow storing of incomplete executions** OFF.
3. **Empty leftovers.** Left sidebar **Webhooks → kids-publish → ⋯ → Queue**: delete queued items.
   Scenario page → **Incomplete executions** tab: delete any entries.

GitHub also removes the public video file once a Reel is confirmed published, so a replay of an
old request fails at the download step.

## Workflows

| Workflow | Use |
|---|---|
| Kids - Daily Pipeline | Everything for the next topic (scheduled or Run workflow) |
| Kids - Generate Video | Render one storyboard (`KID002` etc.); tick publish to post as well |
| Kids - Publish Video | Post a video that is already `rendered` (after reviewing it) |
| Kids - Confirm Facebook Publish | Record a result by hand (published + Reel id, or failed) |
| Kids - Test Make Webhook | Send sample data so Make learns the fields |

## Problems

- `verification_pending` and no result: open the Page. Reel there → Confirm workflow with `published`
  and the id from `facebook.com/reel/<id>`. Not there → Confirm with `failed`.
- `failed` with "needs illustrations": new artwork is required before that topic can be made. After
  adding it, set the entry back to `pending`.
- Pause everything: variable `KIDS_PUBLISH_ENABLED` = `false`, or switch the Make scenario off.
