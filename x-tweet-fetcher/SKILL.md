---
name: x-tweet-fetcher
description: 无需登录或 X API Key 抓取 X/Twitter 推文逐字原文、引用帖原文、互动数据和配图原图，并处理沙箱代理拦截 pbs.twimg.com 的问题。当用户要某条推文/原帖全文、英文原文、逐字稿、推文截图里的文字、引用转帖原文，或只给出博主与话题关键词想找回原帖时使用。
disable-model-invocation: false
user-invocable: true
---

# X Tweet Fetcher

## Overview

Fetch verbatim X (Twitter) post text, quoted-post text, metrics, and attached images without an official API key. Never rely on WebFetch of `x.com/...` for post text — X's guest web page usually returns only a login shell ("Scan to get the app"), and Chinese aggregator/WeChat articles often paraphrase or expand rather than quote verbatim.

## Core Workflow

### 1. Locate the status ID (if user did not give a URL)

Skip this step if the user gave an `x.com`/`twitter.com` status link or numeric ID.

- Search with `WebSearch` (`mode="lite"`) using the author's handle plus distinctive keywords (e.g. `poteto "design-principles"`, or quote-post text from aggregator pages).
- If a third-party mirror/aggregator page references the tweet (e.g. `wink.run`, bilingual archive sites, quote tweets), fetch its HTML via Python `urllib.request` or `WebFetch` and regex-extract status IDs with `re.findall(r'status/(\d+)', html)`.
- Verify candidate IDs with the script below before quoting: confirm `author` handle and `created_at` timestamp match the expected person and time. Do not assume a status ID found on an aggregator page is the author's own post — it may be a quote tweet replying to it (the original tweet ID is then found inside `summary.json` under `quoted_tweet.id`).

### 2. Fetch text and images with the bundled script

Run:

```bash
python3 ~/.workbuddy/skills/x-tweet-fetcher/scripts/fetch_tweet.py "<tweet_url_or_id>" -o /tmp/x_tweet_work
```

What it does and returns:
- Calls `https://api.fxtwitter.com/<handle>/status/<id>` (fallback `https://api.fxtwitter.com/i/status/<id>` for bare IDs). This domain is reachable from the WorkBuddy Bash sandbox.
- Saves `summary.md` (verbatim main text + verbatim quoted text + metrics + local image paths), `summary.json`, and `raw.json` in the output directory.
- Downloads main-post photos as `photo_1.*` and quoted-post photos as `quoted_photo_1.*`.
  - Alternates direct (`pbs.twimg.com`) and `wsrv.nl` proxy URLs across up to 4 retry rounds, using both `curl` and `urllib`, and verifies image magic bytes before saving.
  - Why multi-round retries: both direct `502 Bad Gateway` on proxy CONNECT and `wsrv.nl` SSL EOF failures are intermittent in the WorkBuddy sandbox — a single retry is not enough.
  - wsrv.nl fallback images are returned at ~960px wide, which is readable for text cards; if tiny text is blurry, re-run the script to try direct `name=orig` again.

Useful flag: `--skip-images` for text-only lookups.

### 3. Read image content with ViewImage (do NOT guess or OCR poorly)

- After the script reports `IMAGE ...: <path>`, call `ViewImage` on each local image file to read text or inspect charts/screenshots directly.
- Transcribe image text faithfully, keeping layout structure (titles, callouts, numbered steps, and any `Tell your agent` / prompt boxes). Clearly label it as image content, distinct from tweet body text.

### 4. Present results with strict provenance boundaries

When answering the user, keep three layers strictly separate:
1. **Original author's verbatim text** (code block, unedited; give source URL, UTC + Beijing time, and approximate metrics with fetch time noted).
2. **Quoted/attached content** (quote-tweet author's text and/or text transcribed from attached images — explicitly name who created it, e.g. "this is Vox's infographic, not poteto's text").
3. **Secondary commentary / translations / expansions** (your own Chinese translation, or what a WeChat/blog article added). Never present blog expansions as part of the original tweet.

If the user wants to view the original images, copy them into a workspace subfolder and call `present_files` (do not rely on `https://pbs.twimg.com/...` links rendering inside the user's client if their network blocks it).

## Known Pitfalls (learned from real runs)

- **WebFetch on x.com URLs**: returns only app-promo shell, no tweet text. Always use FxTwitter JSON.
- **Twitter syndication/oEmbed endpoints** (`cdn.syndication.twimg.com/tweet-result`, `publish.twitter.com/oembed`): often blocked (503/502) in this environment. Skip them and go straight to FxTwitter.
- **Direct `pbs.twimg.com` downloads**: usually return proxy 502 in Bash sandbox. Also avoid trying random browser workarounds — WorkBuddy's built-in browser shares restricted egress and fails with `ERR_CONNECTION_RESET` on x.com/wsrv.nl. Use the bundled script's wsrv.nl fallback instead.
- **Manual wsrv.nl calls**: always fully percent-encode the inner image URL (`urllib.parse.quote("https://pbs.twimg.com/media/XXX.jpg", safe="")`) and do not append extra params like `&w=1800`. Partial encoding or extra params trigger `404` (origin 520) or TLS resets. The script already handles this.
- **Raw GitHub fallback**: `raw.githubusercontent.com` is often blocked by the sandbox proxy (`502` on CONNECT), whereas `api.github.com/repos/<owner>/<repo>/contents/<path>` with header `Accept: application/vnd.github.raw` works when searching community repos for code/text derivatives.
