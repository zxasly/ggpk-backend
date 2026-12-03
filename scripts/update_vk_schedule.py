#!/usr/bin/env python3
"""Import the newest dated PDF attachment from the public GGPK VK wall."""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import fitz
import requests

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DATA = SITE / "data"
STATE = DATA / "latest.json"
PDF_OUT = DATA / "latest.pdf"
GROUP_ID = 216202806
API_VERSION = "5.199"
FILENAME_DATE_RE = re.compile(r"(?<!\d)(\d{1,2})[._-](\d{1,2})(?:[._-](20\d{2}))?(?!\d)")


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_pdf_attachments(post):
    for attachment in post.get("attachments", []):
        if attachment.get("type") == "doc":
            doc = attachment.get("doc") or {}
            title = str(doc.get("title") or "").strip()
            url = doc.get("url")
            ext = str(doc.get("ext") or "").lower()
            if not url or not (ext == "pdf" or title.lower().endswith(".pdf")):
                continue
            match = FILENAME_DATE_RE.search(title)
            if not match:
                print(f"PDF skipped (no date in title): {title}")
                continue
            day, month, year = match.groups()
            day, month = int(day), int(month)
            year = int(year) if year else datetime.now(timezone.utc).year
            try:
                schedule_date = datetime(year, month, day, tzinfo=timezone.utc)
            except ValueError:
                print(f"PDF skipped (invalid date in title): {title}")
                continue
            yield title, url, schedule_date


def main():
    token = os.environ.get("VK_ACCESS_TOKEN", "").strip()
    if not token:
        print("VK_ACCESS_TOKEN is not configured; keeping current schedule data.")
        return 0

    DATA.mkdir(parents=True, exist_ok=True)
    params = {
        "owner_id": -GROUP_ID,
        "count": 50,
        "filter": "owner",
        "access_token": token,
        "v": API_VERSION,
    }
    try:
        response = requests.get("https://api.vk.com/method/wall.get", params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            err = payload["error"]
            raise RuntimeError(f"VK API {err.get('error_code')}: {err.get('error_msg')}")
        posts = payload.get("response", {}).get("items", [])
        candidates = []
        pdf_seen = 0
        for post in posts:
            for attachment in post.get("attachments", []):
                if attachment.get("type") == "doc":
                    doc = attachment.get("doc") or {}
                    title = str(doc.get("title") or "").strip()
                    ext = str(doc.get("ext") or "").lower()
                    if ext == "pdf" or title.lower().endswith(".pdf"):
                        pdf_seen += 1
                        print(f"VK PDF found: {title!r}; post_id={post.get('id')}")
            for title, url, schedule_date in get_pdf_attachments(post):
                candidates.append((schedule_date.timestamp(), int(post.get("date") or 0), post, title, url))
        if not candidates:
            print(f"No dated PDF attachments found in latest 50 wall posts; PDF attachments seen: {pdf_seen}.")
            return 0

        # Prefer the PDF for today's college-local date. VK may publish tomorrow's
        # timetable today, so choosing the greatest filename date can hide today's changes.
        college_today = datetime.now(ZoneInfo("Europe/Moscow")).date()
        today_candidates = [row for row in candidates
                            if datetime.fromtimestamp(row[0], timezone.utc).date() == college_today]
        if today_candidates:
            chosen_pool = today_candidates
        else:
            # If no PDF is dated today, use the nearest upcoming schedule date;
            # never let a far-future attachment replace today's schedule.
            upcoming = [row for row in candidates
                        if datetime.fromtimestamp(row[0], timezone.utc).date() > college_today]
            chosen_pool = upcoming if upcoming else candidates
        if today_candidates:
            chosen_pool.sort(key=lambda row: row[1], reverse=True)
        else:
            chosen_pool.sort(key=lambda row: (row[0], row[1]), reverse=False)
        schedule_timestamp, post_timestamp, post, filename, pdf_url = chosen_pool[0]
        downloaded = requests.get(pdf_url, timeout=60, headers={"User-Agent": "GGPK-Schedule/1.0"})
        downloaded.raise_for_status()
        content = downloaded.content
        if not content.startswith(b"%PDF"):
            raise RuntimeError("The VK attachment did not return a valid PDF.")
        digest = hashlib.sha256(content).hexdigest()
        old = load_state()
        if digest == old.get("hash"):
            print(f"No changes: {filename} is already imported.")
            return 0

        document = fitz.open(stream=content, filetype="pdf")
        extracted = "\n\n".join(page.get_text("text", sort=True) for page in document).strip()
        document.close()
        if not extracted:
            print("PDF downloaded, but it contains no selectable text; OCR is not enabled.")
        group_match = re.search(r"const GROUPS_CATALOG\s*=\s*\[(.*?)\];", (SITE / "index.html").read_text(encoding="utf-8"), re.S)
        known_groups = re.findall(r"id:\s*'([^']+)'", group_match.group(1)) if group_match else []
        compact = re.sub(r"\s+", "", extracted).upper().replace("Ё", "Е")
        groups_found = [gid for gid in sorted(known_groups, key=len, reverse=True)
                        if re.sub(r"\s+", "", gid).upper().replace("Ё", "Е") in compact]

        PDF_OUT.write_bytes(content)
        result = {
            "updated": True,
            "hash": digest,
            "filename": filename,
            "post_id": post.get("id"),
            "post_url": f"https://vk.ru/wall-{GROUP_ID}_{post.get('id')}",
            "schedule_date": datetime.fromtimestamp(schedule_timestamp, timezone.utc).date().isoformat(),
            "post_date": datetime.fromtimestamp(post_timestamp, timezone.utc).isoformat(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "groups_found": groups_found,
            "text": extracted[:100000],
        }
        STATE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Imported {filename} (schedule date {result['schedule_date']}); recognized groups: {len(groups_found)}.")
        return 0
    except Exception as exc:
        print(f"VK import skipped due to an error: {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
