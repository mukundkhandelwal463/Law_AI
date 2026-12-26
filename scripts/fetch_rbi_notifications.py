"""Compliant downloader for Reserve Bank of India Notifications (NotificationUser.aspx).

Parses official notification links from https://www.rbi.org.in/Scripts/NotificationUser.aspx
(or specific NotificationUser.aspx?Id=...&Mode=0 URLs passed via --urls), filters by keyword,
saves nav-trimmed verbatim TXT text, and attempts PDF download ONLY if the server returns
a genuine %PDF- response (never bypassing anti-bot gates, CAPTCHAs, or TLS).

If rbidocs.rbi.org.in blocks automated PDF downloads, the exact official PDF URL is recorded
in rbi_manifest.json for one-click browser download while keeping the official TXT text.

Examples:
    .venv\\Scripts\\python.exe scripts\\fetch_rbi_notifications.py
    .venv\\Scripts\\python.exe scripts\\fetch_rbi_notifications.py --keywords "customer protection,digital payments,fraudulent,electronic banking"
    .venv\\Scripts\\python.exe scripts\\fetch_rbi_notifications.py --urls "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=11040&Mode=0"
    .venv\\Scripts\\python.exe scripts\\fetch_rbi_notifications.py --all --max-items 15
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

INDEX_URL = "https://www.rbi.org.in/Scripts/NotificationUser.aspx"
USER_AGENT = "BharatLawAI-ResearchDownloader/1.0 (+polite-rate-limit)"

DEFAULT_KEYWORDS = (
    "customer protection",
    "digital payments",
    "electronic banking",
    "fraudulent",
    "limiting liability",
    "responsible business conduct",
)


class _RBIParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._label: list[str] = []
        self._skip = 0
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript"):
            self._skip += 1
        if t == "a":
            href = dict(attrs).get("href")
            if href:
                self._href = href.strip()
                self._label = []
        if t in ("p", "br", "tr", "div", "li", "h1", "h2", "h3", "h4"):
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript") and self._skip > 0:
            self._skip -= 1
        if t == "a" and self._href is not None:
            label = " ".join(" ".join(self._label).split())
            self.links.append((self._href, label))
            self._href = None
            self._label = []

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            self.text_parts.append(data)
        if self._href is not None:
            self._label.append(data)


def _fetch(url: str, *, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _safe_name(text: str, max_len: int = 110) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*–—]+', "-", text)
    cleaned = re.sub(r"\s+", "_", cleaned).strip(" ._-")
    return (cleaned or "rbi_notification")[:max_len]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _trim_rbi_nav(raw_text: str) -> str:
    """Strip RBI's repeated top menu and bottom year-archive sidebar from NotificationUser HTML."""
    lines = [" ".join(ln.split()) for ln in raw_text.splitlines()]
    lines = [ln for ln in lines if ln]

    start = 0
    for idx, ln in enumerate(lines):
        if ln == "Notifications" and idx > 15:
            # Keep advancing to the last "Notifications" heading (below the Home > Notifications breadcrumb)
            cand = idx + 1
            if cand < len(lines) and re.fullmatch(r"\(\d+\s*k?b\)", lines[cand], re.IGNORECASE):
                start = cand + 1
            elif idx > start:
                start = cand
        if ln == "Home" and idx > 40:
            # Stop scanning nav menus once body breadcrumb is reached (pick next Notifications)
            for j in range(idx + 1, min(idx + 10, len(lines))):
                if lines[j] == "Notifications":
                    start = j + 1
                    if start < len(lines) and re.fullmatch(r"\(\d+\s*k?b\)", lines[start], re.IGNORECASE):
                        start += 1
            break

    end = len(lines)
    for idx in range(start + 3, len(lines)):
        if re.fullmatch(r"20\d{2}", lines[idx]) and idx + 1 < len(lines) and lines[idx + 1] == "All Months":
            end = idx
            break
        if lines[idx] == "Top" and idx + 1 < len(lines) and "Back to previous page" in lines[idx + 1]:
            end = idx
            break

    body = "\n".join(lines[start:end]).strip()
    return body if len(body) >= 300 else "\n".join(lines).strip()


def _extract_page(url: str) -> tuple[str, list[tuple[str, str]], list[str]]:
    raw_html = _fetch(url).decode("utf-8", errors="ignore")
    parser = _RBIParser()
    parser.feed(raw_html)
    plain = html.unescape("".join(parser.text_parts))
    cleaned = _trim_rbi_nav(plain)
    pdfs = sorted(
        {
            urllib.parse.urljoin(url, href)
            for href, _ in parser.links
            if ".pdf" in href.lower()
            and "rbi.org.in" in urllib.parse.urljoin(url, href).lower()
            and not any(bad in href.lower() for bad in ("accessibility", "utkarsh", "vision"))
        }
    )
    return cleaned, parser.links, pdfs


def _fetch_one(url: str, label: str, dest: Path) -> dict[str, object]:
    id_match = re.search(r"Id=(\d+)", url, re.IGNORECASE)
    item_id = id_match.group(1) if id_match else hashlib.sha256(url.encode("utf-8")).hexdigest()[:8]
    try:
        cleaned, _links, pdf_urls = _extract_page(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"  [FAIL] {item_id} {label[:70]}: {exc}")
        return {"id": item_id, "title": label, "page_url": url, "status": "error", "error": str(exc)[:200]}

    title = label.strip() or (cleaned.splitlines()[0][:120] if cleaned else f"rbi_{item_id}")
    stem = f"RBI_{item_id}_{_safe_name(title)}"
    txt_path = dest / f"{stem}.txt"
    txt_path.write_text(f"SOURCE_URL: {url}\nTITLE: {title}\n\n{cleaned}\n", encoding="utf-8")

    pdf_saved = ""
    pdf_url_main = pdf_urls[0] if pdf_urls else ""
    for purl in pdf_urls[:3]:
        try:
            pdata = _fetch(purl, timeout=45)
            if len(pdata) >= 1000 and b"%PDF-" in pdata[:1024]:
                p_out = dest / f"{stem}.pdf"
                part = p_out.with_suffix(".pdf.part")
                part.write_bytes(pdata)
                part.replace(p_out)
                pdf_saved = str(p_out)
                pdf_url_main = purl
                break
        except (urllib.error.URLError, TimeoutError, OSError):
            continue

    status = "saved_pdf_and_txt" if pdf_saved else "saved_txt_only"
    print(f"  [OK] {status:17s} | {title[:78]} ({txt_path.stat().st_size:,} B txt)")
    if not pdf_saved and pdf_url_main:
        print(f"       Browser PDF link: {pdf_url_main}")
    return {
        "id": item_id,
        "title": title,
        "page_url": url,
        "pdf_url": pdf_url_main,
        "txt_file": str(txt_path),
        "pdf_file": pdf_saved,
        "txt_sha256": _sha256_file(txt_path),
        "status": status,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch official RBI Notifications (HTML TXT + valid PDFs)")
    parser.add_argument("--dest", default="data/raw/corpus/v3_missing_laws")
    parser.add_argument("--keywords", default=",".join(DEFAULT_KEYWORDS))
    parser.add_argument("--urls", default="", help="Comma-separated exact NotificationUser.aspx?Id=... URLs")
    parser.add_argument("--all", action="store_true", help="Ignore keyword filter and fetch top --max-items")
    parser.add_argument("--max-items", type=int, default=20)
    parser.add_argument("--delay", type=float, default=1.0)
    args = parser.parse_args()

    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []

    if args.urls.strip():
        targets = [(u.strip(), "") for u in args.urls.split(",") if u.strip()]
        print(f"=== Fetching {len(targets)} explicit RBI notification URL(s) ===")
    else:
        kws = tuple(k.strip().lower() for k in args.keywords.split(",") if k.strip())
        print(f"=== Scanning {INDEX_URL} ===")
        try:
            _text, links, _pdfs = _extract_page(INDEX_URL)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"[FAIL] Could not fetch index page: {exc}")
            return 1

        seen: set[str] = set()
        targets = []
        for href, label in links:
            full = urllib.parse.urljoin(INDEX_URL, href)
            if "notificationuser.aspx?id=" not in full.lower() or full in seen:
                continue
            if not label or len(label) < 8:
                continue
            if args.all or any(kw in label.lower() for kw in kws):
                seen.add(full)
                targets.append((full, label))
            if len(targets) >= args.max_items:
                break
        print(f"Matched {len(targets)} notification(s) (keywords={'ALL' if args.all else kws})")

    for url, label in targets:
        results.append(_fetch_one(url, label, dest))
        if args.delay > 0:
            time.sleep(args.delay)

    manifest = dest / "rbi_manifest.json"
    manifest.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved {len(results)} entry/entries -> {manifest.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
