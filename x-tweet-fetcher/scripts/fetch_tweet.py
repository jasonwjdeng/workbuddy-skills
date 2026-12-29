#!/usr/bin/env python3
"""
Fetch an X (Twitter) post verbatim text, metadata, quoted post, and media images
without login or an official X API key.

Relies on the public FxTwitter API (api.fxtwitter.com) for tweet JSON and uses
wsrv.nl as an image proxy fallback when direct pbs.twimg.com downloads fail.

Pure Python standard library. Safe to run inside WorkBuddy's proxied sandbox.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

MAGIC_EXTS = [
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG", ".png"),
    (b"GIF8", ".gif"),
]


def http_get(url: str, timeout: int = 25, retries: int = 2) -> bytes:
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET failed for {url}: {last_err}")


def parse_input(raw: str) -> tuple[str | None, str]:
    raw = raw.strip()
    m = re.search(r"(?:x|twitter|fxtwitter|vxtwitter)\.com/([^/\s]+)/status(?:es)?/(\d+)", raw)
    if m:
        return m.group(1), m.group(2)
    if re.fullmatch(r"\d{5,25}", raw):
        return None, raw
    raise ValueError(f"Cannot parse a tweet handle/status ID from: {raw!r}")


def fetch_tweet_json(handle: str | None, status_id: str) -> dict:
    handles_to_try = [handle] if handle else []
    handles_to_try.append("i")  # FxTwitter resolves IDs regardless of handle in path
    last_err = None
    for h in handles_to_try:
        url = f"https://api.fxtwitter.com/{urllib.parse.quote(h)}/status/{status_id}"
        try:
            data = json.loads(http_get(url, timeout=25).decode("utf-8"))
            tw = data.get("tweet")
            if tw and tw.get("id"):
                return tw
            last_err = f"Unexpected payload: {str(data)[:200]}"
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise RuntimeError(f"Could not fetch tweet {status_id}: {last_err}")


def detect_ext(data: bytes) -> str | None:
    for magic, ext in MAGIC_EXTS:
        if data.startswith(magic):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def image_candidates(media_url: str) -> list[str]:
    """Return ordered download URLs (direct first, then wsrv.nl proxy)."""
    clean = media_url.split("?")[0]
    # Ensure clean has a static file extension for wsrv.nl; append .jpg if missing
    if not re.search(r"\.(jpg|jpeg|png|webp|gif)$", clean, re.I):
        clean_jpg = clean + ".jpg"
    else:
        clean_jpg = clean
    encoded_full = urllib.parse.quote(clean_jpg, safe="")
    # IMPORTANT: fully percent-encode the inner URL and do NOT append &w= etc.
    # Extra query params or partially-encoded URLs cause wsrv 404 / proxy TLS errors.
    return [
        f"{clean}?name=orig",
        f"https://wsrv.nl/?url={encoded_full}",
    ]


def curl_download(url: str) -> bytes:
    import subprocess
    r = subprocess.run(
        ["curl", "-sL", "--max-time", "30", "-A", UA, url],
        capture_output=True,
    )
    return r.stdout if r.returncode == 0 else b""


def download_media(url: str, out_prefix: Path) -> dict:
    """Retry across direct/proxy URLs and across urllib/curl clients.

    Both pbs.twimg.com (502 on proxy CONNECT) and wsrv.nl (transient SSL EOF)
    fail intermittently in sandboxed networks, so multi-round retries matter.
    """
    clean = url.split("?")[0]
    cands = [
        ("direct", f"{clean}?name=orig"),
        ("direct", clean),
        ("wsrv.nl", image_candidates(url)[1]),
    ]
    errors = []
    for rnd in range(4):
        for via, cand in cands:
            for fetcher_name, fetcher in [("curl", curl_download), ("urllib", lambda u: http_get(u, timeout=30, retries=0))]:
                try:
                    data = fetcher(cand)
                except Exception as e:  # noqa: BLE001
                    data = b""
                    errors.append(f"round {rnd} {fetcher_name} {via}: {e}")
                ext = detect_ext(data)
                if ext and len(data) >= 500:
                    out_path = out_prefix.with_suffix(ext)
                    out_path.write_bytes(data)
                    return {"ok": True, "path": str(out_path.resolve()), "via": f"{via}/{fetcher_name} (round {rnd + 1})", "bytes": len(data), "source_url": url}
                if not errors or "not an image" not in errors[-1]:
                    errors.append(f"round {rnd} {fetcher_name} {via}: not an image ({len(data)} bytes)")
        time.sleep(1.0 * (rnd + 1))
    return {"ok": False, "source_url": url, "errors": errors[-8:]}


def summarize_tweet(tw: dict) -> dict:
    author = tw.get("author") or {}
    media = (tw.get("media") or {}).get("all") or []
    q = tw.get("quote")
    return {
        "id": tw.get("id"),
        "url": tw.get("url"),
        "author": author.get("screen_name") or author.get("name"),
        "author_name": author.get("name"),
        "created_at": tw.get("created_at"),
        "text": tw.get("text"),
        "is_note_tweet": tw.get("is_note_tweet", False),
        "metrics": {
            "views": tw.get("views"),
            "likes": tw.get("likes"),
            "retweets": tw.get("retweets"),
            "replies": tw.get("replies"),
            "bookmarks": tw.get("bookmarks"),
        },
        "media_count": len(media),
        "media_urls": [m.get("url") for m in media if m.get("url")],
        "quoted_tweet": summarize_tweet(q) if isinstance(q, dict) and q.get("text") else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch X/Twitter verbatim text + images via FxTwitter and wsrv.nl")
    ap.add_argument("tweet", help="Tweet URL (x.com/user/status/ID) or bare numeric status ID")
    ap.add_argument("-o", "--outdir", help="Output directory (default: /tmp/x_tweet_<id>)")
    ap.add_argument("--skip-images", action="store_true", help="Only fetch text/metadata JSON")
    args = ap.parse_args()

    try:
        handle, status_id = parse_input(args.tweet)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    outdir = Path(args.outdir) if args.outdir else Path("/tmp") / f"x_tweet_{status_id}"
    outdir.mkdir(parents=True, exist_ok=True)

    try:
        tw = fetch_tweet_json(handle, status_id)
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    # Save raw JSON for any fields not surfaced in summary (links, facets, etc.)
    (outdir / "raw.json").write_text(json.dumps(tw, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = summarize_tweet(tw)

    downloads = []
    if not args.skip_images:
        for i, u in enumerate(summary["media_urls"], 1):
            downloads.append({"kind": "photo", "index": i, **download_media(u, outdir / f"photo_{i}")})
        q = tw.get("quote")
        if isinstance(q, dict):
            q_media = ((q.get("media") or {}).get("all")) or []
            for i, m in enumerate(q_media, 1):
                u = m.get("url")
                if u:
                    downloads.append({"kind": "quoted_photo", "index": i, **download_media(u, outdir / f"quoted_photo_{i}")})

    summary["downloaded_files"] = downloads
    (outdir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # Human/agent-friendly markdown digest with verbatim text
    lines = [
        f"# @{summary['author']} ({summary['author_name']})",
        f"- URL: {summary['url']}",
        f"- Created (UTC string from API): {summary['created_at']}",
        f"- Metrics: {json.dumps(summary['metrics'], ensure_ascii=False)}",
        f"- is_note_tweet: {summary['is_note_tweet']}",
        "",
        "## Verbatim text",
        "```text",
        summary["text"] or "",
        "```",
    ]
    qt = summary.get("quoted_tweet")
    if qt:
        lines += [
            "",
            f"## Quoted tweet by @{qt['author']} ({qt['url']})",
            f"Metrics: {json.dumps(qt['metrics'], ensure_ascii=False)}",
            "```text",
            qt["text"] or "",
            "```",
            f"Quoted media URLs ({len(qt['media_urls'])}): " + ", ".join(qt["media_urls"]),
        ]
    if downloads:
        lines += ["", "## Downloaded files"]
        for d in downloads:
            if d.get("ok"):
                lines.append(f"- {d['kind']} #{d['index']}: {d['path']} (via {d['via']}, {d['bytes']} bytes)")
            else:
                lines.append(f"- {d['kind']} #{d['index']}: FAILED -> {d['errors']}")

    md_path = outdir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"OK tweet_id={summary['id']} author=@{summary['author']} outdir={outdir.resolve()}")
    print(f"summary_md={md_path.resolve()}")
    for d in downloads:
        if d.get("ok"):
            print(f"IMAGE {d['kind']} {d['index']}: {d['path']} (via {d['via']})")
        else:
            print(f"IMAGE FAILED {d['kind']} {d['index']}: {d['errors']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
