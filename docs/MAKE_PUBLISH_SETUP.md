# Publishing Reels through Make.com

GitHub renders the video, Make.com posts it to the കുഞ്ഞുങ്ങൾക്കായി Page with its own Facebook
connection (no Meta developer app or Page token needed), then Make reports back to GitHub.

```
GitHub "Kids - Generate Video" (publish ticked)
  ├─ uploads KID001.mp4 + publish.json to Release "video-KID001" (public link)
  ├─ queue: rendered -> verification_pending   (so it is never handed over twice)
  └─ POST to Make webhook  {queue_id, title, description, video_url, ...}

Make scenario "Kids - Publish Reel"
  1 Webhooks: Custom webhook
  2 HTTP: Get a file                      (video_url)
  3 Facebook Pages: Publish a Reel        (Page = കുഞ്ഞുങ്ങൾക്കായി)
  4 HTTP: Make a request -> GitHub "Kids - Confirm Facebook Publish"  status=published
     (error handler on 3 -> same request with status=failed)

GitHub "Kids - Confirm Facebook Publish"
  └─ writes publishing_receipts/KID001.json, queue -> published / failed
```

## What to create

| # | Item | Where it is created | Where it is saved |
|---|---|---|---|
| 1 | Facebook Pages connection | Make (log in as an admin of കുഞ്ഞുങ്ങൾക്കായി) | Make connections |
| 2 | Custom webhook URL | Make module 1 | GitHub secret `MAKE_PUBLISH_WEBHOOK_URL` |
| 3 | Fine-grained GitHub token | GitHub → Settings → Developer settings | Make module 4 header |
| 4 | Publishing switch | — | GitHub variable `KIDS_PUBLISH_ENABLED` = `true` |

### 3. GitHub token for Make (lets Make call the confirm workflow)

GitHub (account with access to the repo) → **Settings → Developer settings → Personal access tokens →
Fine-grained tokens → Generate new token**

- Repository access: **Only select repositories → powershell4u-lang/kuttis**
- Permissions → Repository → **Actions: Read and write** (nothing else)
- Expiry: your choice (e.g. 1 year). Note the date and renew before it expires.

## Make scenario, module by module

### Module 1: Webhooks → Custom webhook
- **Add** a webhook named `kids-publish`. Copy the URL and save it as the GitHub secret
  `MAKE_PUBLISH_WEBHOOK_URL` (repo → Settings → Secrets and variables → Actions → Secrets).
- **Advanced → Data structure → Add → Generate from sample**, paste:

```json
{"queue_id":"KID001","title":"അ — അമ്മ","description":"caption text\n\n#കുഞ്ഞുങ്ങൾക്കായി","duration_seconds":33.4,"width":1080,"height":1920,"video_url":"https://github.com/powershell4u-lang/kuttis/releases/download/video-KID001/KID001.mp4","github_run_id":"1"}
```

### Module 2: HTTP → Get a file
- URL: `{{1.video_url}}`  (public link, no authentication; GitHub redirects to the file and Make follows it)

### Module 3: Facebook Pages → Publish a Reel
- Connection: create it here (item 1). Log in with a Facebook account that is an admin of the Page and
  allow Make to manage the Page.
- Page: **കുഞ്ഞുങ്ങൾക്കായി** (double-check it is not the PowerShell Academy Page).
- Video / file: the file from module 2 (file name `{{1.queue_id}}.mp4`, data from module 2).
- Description: `{{1.description}}`. Title (if offered): `{{1.title}}`.
- Right-click the module → **Add error handler → Resume/Ignore route** that runs module 4b below.

### Module 4: HTTP → Make a request (success)
- URL: `https://api.github.com/repos/powershell4u-lang/kuttis/actions/workflows/confirm-publish.yml/dispatches`
- Method: `POST`
- Headers:
  - `Authorization`: `Bearer <token from item 3>`
  - `Accept`: `application/vnd.github+json`
  - `X-GitHub-Api-Version`: `2022-11-28`
- Body type: Raw, content type `JSON (application/json)`:

```json
{"ref":"main","inputs":{"queue_id":"{{1.queue_id}}","status":"published","facebook_video_id":"{{3.id}}"}}
```
  (`{{3.id}}` = the ID output of *Publish a Reel*; pick it from the mapping panel.)
- GitHub answers `204 No Content` on success.

### Module 4b (error route): same request with
```json
{"ref":"main","inputs":{"queue_id":"{{1.queue_id}}","status":"failed"}}
```

Turn the scenario **ON** (scheduling: immediately as data arrives).

## First test

1. GitHub repo → Settings → Secrets and variables → Actions:
   secret `MAKE_PUBLISH_WEBHOOK_URL`, variable `KIDS_PUBLISH_ENABLED` = `true`.
2. Actions → **Kids - Generate Video** → Run workflow: `storyboards/KID001_alphabet_amma.json`,
   **use_queue** ticked, **publish** ticked.
3. Watch the Make scenario history, then the **Kids - Confirm Facebook Publish** run.
   `publishing_queue.json` should show KID001 `published` with the Facebook id, and
   `publishing_receipts/KID001.json` should exist.

## If something goes wrong

- KID001 stuck in `verification_pending`: open the Page. If the Reel is there, run
  **Kids - Confirm Facebook Publish** by hand with `published` and the video id. If not, run it with `failed`.
- A `failed` entry with a receipt is not re-queued automatically (duplicate protection). After checking
  the Page, delete `publishing_receipts/<id>.json` and set the entry back to `pending` in a commit.
- Pause everything: set variable `KIDS_PUBLISH_ENABLED` to `false`, or switch the Make scenario off.
