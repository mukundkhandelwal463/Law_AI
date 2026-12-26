"""Download the 6 missing BharatLaw AI v3 official bare acts & RBI circulars.

Saves verified PDFs (and extracted/HTML TXT sidecars where appropriate) directly into
data/raw/corpus/v3_missing_laws/ with SHA-256 provenance manifest.

Strictly compliant:
- Uses official India Code DSpace 9.1 JSON API (https://indiacode.gov.in/server/api/)
  and official Reserve Bank of India pages/PDFs (rbi.org.in / rbidocs.rbi.org.in).
- Strict TLS verification, polite rate limits, atomic .part writes, PDF header checks.
- Never bypasses CAPTCHAs, authentication, or anti-bot gates. If a portal blocks
  automated access or requires browser download, logs the exact official URL cleanly.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

API_BASE = "https://indiacode.gov.in/server/api"
PORTAL_BASE = "https://indiacode.gov.in"
USER_AGENT = "BharatLawAI-ResearchDownloader/1.0 (+polite-rate-limit)"

ACTS_CENTRAL_UUID = "69a0c1fb-7b22-4481-b16a-1dc59b5d02e6"
REPEALED_ACTS_UUID = "51639377-cbe3-4c6d-91bb-7823ed0ecd14"


@dataclass(frozen=True)
class ActTarget:
    key: str
    filename: str
    query: str
    must_contain_all: tuple[str, ...]
    reject_substrings: tuple[str, ...]
    scopes: tuple[str, ...]


ACT_TARGETS: tuple[ActTarget, ...] = (
    ActTarget(
        key="id_act_1947",
        filename="Industrial Disputes Act, 1947.pdf",
        query="Industrial Disputes Act, 1947",
        must_contain_all=("industrial disputes", "1947"),
        reject_substrings=("amendment", "validation", "banking", "miscellaneous"),
        scopes=(ACTS_CENTRAL_UUID, REPEALED_ACTS_UUID),
    ),
    ActTarget(
        key="ipc_1860",
        filename="Indian Penal Code, 1860.pdf",
        query="Indian Penal Code",
        must_contain_all=("indian penal code",),
        reject_substrings=("amendment", "bill", "ord", "rules", "regulation", "validation"),
        scopes=(REPEALED_ACTS_UUID, ACTS_CENTRAL_UUID),
    ),
    ActTarget(
        key="crpc_1973",
        filename="Code of Criminal Procedure, 1973.pdf",
        query="Code of Criminal Procedure, 1973",
        must_contain_all=("criminal procedure", "1973"),
        reject_substrings=("amendment", "bill", "ord", "rules", "regulation"),
        scopes=(REPEALED_ACTS_UUID, ACTS_CENTRAL_UUID),
    ),
    ActTarget(
        key="iea_1872",
        filename="Indian Evidence Act, 1872.pdf",
        query="Indian Evidence Act",
        must_contain_all=("evidence act",),
        reject_substrings=("amendment", "bill", "ord", "rules", "regulation", "bankers"),
        scopes=(REPEALED_ACTS_UUID, ACTS_CENTRAL_UUID),
    ),
)

RBI_TARGETS = (
    {
        "key": "rbi_ebt_2017",
        "filename": "RBI_DBR.No.Leg.BC.78_2017_Unauthorised_EBT.pdf",
        "txt_filename": "RBI_DBR.No.Leg.BC.78_2017_Unauthorised_EBT.txt",
        "page_urls": (
            "https://www.rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx?Id=10979",
            "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=11040&Mode=0",
        ),
        "match_keywords": ("limiting liability", "unauthorised electronic banking", "leg.bc.78"),
    },
    {
        "key": "rbi_ebt_2026_2027",
        "filename": "RBI_2026-27_167_DOR.MCS.REC.130_Fraudulent_EBT_Directions.pdf",
        "txt_filename": "RBI_2026-27_167_DOR.MCS.REC.130_Fraudulent_EBT_Directions.txt",
        "page_urls": (
            "https://www.rbi.org.in/Scripts/NotificationUser.aspx",
            "https://www.rbi.org.in/Scripts/BS_CircularIndexDisplay.aspx",
        ),
        "match_keywords": ("130/01-01-032/2026-27", "third amendment directions, 2026", "rbi/2026-27/167"),
    },
)


class _LinkAndTextParser(HTMLParser):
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
            self.links.append((self._href, " ".join(" ".join(self._label).split())))
            self._href = None
            self._label = []

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            self.text_parts.append(data)
        if self._href is not None:
            self._label.append(data)


def fetch_bytes(url: str, timeout: int = 60, retries: int = 3) -> bytes:
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise
    if last_err:
        raise last_err
    raise RuntimeError(f"Failed fetching {url}")


def fetch_json(url: str) -> dict:
    return json.loads(fetch_bytes(url).decode("utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_pdf(dest: Path, data: bytes) -> bool:
    if len(data) < 1000 or b"%PDF-" not in data[:1024]:
        return False
    part = dest.with_suffix(dest.suffix + ".part")
    part.write_bytes(data)
    part.replace(dest)
    return True


def meta_first(meta: dict, *keys: str) -> str:
    for k in keys:
        vals = meta.get(k)
        if isinstance(vals, list) and vals and vals[0].get("value"):
            return str(vals[0]["value"]).strip()
    return ""


def score_candidate(title: str, target: ActTarget) -> int:
    low = " ".join(title.lower().split())
    if not all(req in low for req in target.must_contain_all):
        return -100
    if any(bad in low for bad in target.reject_substrings):
        return -50
    score = 50
    if low.startswith((f"the {target.must_contain_all[0]}", target.must_contain_all[0])):
        score += 30
    if len(low) <= 45:
        score += 20
    if "1860" in low and target.key == "ipc_1860":
        score += 25
    if "1872" in low and target.key == "iea_1872":
        score += 25
    if "1974" in low and target.key == "crpc_1973":
        score += 10
    if "1973" in low and target.key == "crpc_1973":
        score += 25
    if "1947" in low and target.key == "id_act_1947":
        score += 25
    # Prefer shorter exact principal titles over long composite titles
    score -= max(0, len(low) - 35) // 4
    return score


def download_indiacode_target(target: ActTarget, dest_dir: Path) -> dict:
    dest = dest_dir / target.filename
    if dest.exists() and dest.stat().st_size > 10_000:
        print(f"[SKIP] Already exists: {dest.name} ({dest.stat().st_size:,} bytes)")
        return {"key": target.key, "status": "exists", "file": str(dest), "sha256": sha256_file(dest)}

    best: tuple[int, str, str, str] | None = None
    for scope in target.scopes:
        params = {"scope": scope, "query": target.query, "size": "50", "page": "0"}
        url = f"{API_BASE}/discover/search/objects?{urllib.parse.urlencode(params)}"
        try:
            sr = fetch_json(url).get("_embedded", {}).get("searchResult", {})
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            print(f"  [WARN] Search failed for {target.key} in scope {scope[:8]}: {exc}")
            continue
        for obj in sr.get("_embedded", {}).get("objects", []):
            item = obj.get("_embedded", {}).get("indexableObject", {})
            uuid = item.get("uuid", "")
            meta = item.get("metadata", {})
            title = meta_first(meta, "dc.title") or item.get("name") or ""
            sc = score_candidate(title, target)
            if sc > 0 and (best is None or sc > best[0]):
                best = (sc, uuid, title, scope)

    if best is None:
        print(f"[MISS] {target.key}: no clean principal Act match found via India Code API")
        return {"key": target.key, "status": "not_found", "manual_url": "https://www.indiacode.nic.in/"}

    sc, uuid, title, scope = best
    print(f"[{target.key}] Matched (score={sc}): {title} ({PORTAL_BASE}/items/{uuid})")
    try:
        bundles = fetch_json(f"{API_BASE}/core/items/{uuid}/bundles").get("_embedded", {}).get("bundles", [])
        pdf_bits: list[dict] = []
        txt_bits: list[dict] = []
        for b in bundles:
            bname = (b.get("name") or "").upper()
            href = b.get("_links", {}).get("bitstreams", {}).get("href")
            if not href or bname not in ("ORIGINAL", "TEXT"):
                continue
            bits = fetch_json(href).get("_embedded", {}).get("bitstreams", [])
            if bname == "ORIGINAL":
                pdf_bits.extend(x for x in bits if (x.get("name") or "").lower().endswith(".pdf"))
            elif bname == "TEXT":
                txt_bits.extend(bits)

        if not pdf_bits:
            print(f"  [MISS] {target.key}: matched item has no ORIGINAL PDF bitstream")
            return {"key": target.key, "status": "no_pdf", "item_url": f"{PORTAL_BASE}/items/{uuid}"}

        # Pick largest PDF if multiple exist (principal consolidated Act)
        pdf_bits.sort(key=lambda x: int(x.get("sizeBytes") or 0), reverse=True)
        pdf_url = pdf_bits[0]["_links"]["content"]["href"]
        pdf_bytes = fetch_bytes(pdf_url, timeout=120)
        if not atomic_write_pdf(dest, pdf_bytes):
            print(f"  [FAIL] {target.key}: downloaded content was not a valid PDF")
            return {"key": target.key, "status": "invalid_pdf", "url": pdf_url}

        txt_saved = ""
        if txt_bits:
            txt_bits.sort(key=lambda x: int(x.get("sizeBytes") or 0), reverse=True)
            txt_url = txt_bits[0]["_links"]["content"]["href"]
            try:
                txt_bytes = fetch_bytes(txt_url, timeout=90)
                txt_path = dest.with_suffix(".txt")
                txt_path.write_bytes(txt_bytes)
                txt_saved = str(txt_path)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                print(f"  [WARN] TXT sidecar skipped: {exc}")

        print(f"  [OK] Saved {dest.name} ({len(pdf_bytes) / 1e6:.2f} MB)")
        return {
            "key": target.key,
            "status": "downloaded",
            "title": title,
            "scope": scope,
            "source_url": pdf_url,
            "item_url": f"{PORTAL_BASE}/items/{uuid}",
            "file": str(dest),
            "txt_file": txt_saved,
            "size_bytes": len(pdf_bytes),
            "sha256": sha256_file(dest),
        }
    except (urllib.error.URLError, TimeoutError, ValueError, OSError, KeyError) as exc:
        print(f"  [FAIL] {target.key}: {exc}")
        return {"key": target.key, "status": "error", "error": str(exc)[:300]}


def _clean_html_text(raw_html: str) -> tuple[str, list[tuple[str, str]]]:
    parser = _LinkAndTextParser()
    parser.feed(raw_html)
    joined = html.unescape("".join(parser.text_parts))
    lines = [" ".join(ln.split()) for ln in joined.splitlines()]
    cleaned = "\n".join(ln for ln in lines if ln)
    return cleaned, parser.links


def download_rbi_target(cfg: dict, dest_dir: Path) -> dict:
    key = str(cfg["key"])
    pdf_dest = dest_dir / str(cfg["filename"])
    txt_dest = dest_dir / str(cfg["txt_filename"])
    if pdf_dest.exists() and pdf_dest.stat().st_size > 5_000:
        print(f"[SKIP] Already exists: {pdf_dest.name}")
        return {"key": key, "status": "exists", "file": str(pdf_dest), "sha256": sha256_file(pdf_dest)}

    kws = tuple(str(k).lower() for k in cfg["match_keywords"])
    visited: set[str] = set()
    queue = list(cfg["page_urls"])

    while queue:
        url = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            raw = fetch_bytes(url, timeout=60)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"  [WARN] {key}: failed fetching {url}: {exc}")
            continue

        # Direct PDF?
        if raw[:1024].find(b"%PDF-") != -1 and atomic_write_pdf(pdf_dest, raw):
            print(f"  [OK] {key}: saved PDF {pdf_dest.name} ({len(raw) / 1e3:.1f} KB)")
            return {
                "key": key,
                "status": "downloaded_pdf",
                "source_url": url,
                "file": str(pdf_dest),
                "size_bytes": len(raw),
                "sha256": sha256_file(pdf_dest),
            }

        text, links = _clean_html_text(raw.decode("utf-8", errors="ignore"))
        low_text = text.lower()

        # Check if this page itself is the target notification/circular
        hit_count = sum(1 for k in kws if k in low_text)
        if hit_count >= 2 or (key == "rbi_ebt_2017" and "leg.bc.78" in low_text and "limiting liability" in low_text):
            # Look for an official rbidocs PDF link on the page
            pdf_candidates = [
                urllib.parse.urljoin(url, href)
                for href, label in links
                if ".pdf" in href.lower() and ("rbidocs.rbi.org.in" in href.lower() or "rbi.org.in" in href.lower())
            ]
            # Prefer PDFs matching circular hints
            pdf_candidates.sort(
                key=lambda u: 0 if any(t in u.lower() for t in ("pdf", "130", "167", "nt", "leg", "ebt")) else 1
            )
            saved_pdf = False
            pdf_url_used = ""
            for purl in pdf_candidates[:6]:
                if any(bad in purl.lower() for bad in ("sitemap", "faq", "annual", "bulletin")):
                    continue
                try:
                    pbytes = fetch_bytes(purl, timeout=60)
                    if atomic_write_pdf(pdf_dest, pbytes):
                        saved_pdf = True
                        pdf_url_used = purl
                        break
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    print(f"    [WARN] PDF candidate failed ({purl}): {exc}")

            # Always save clean official HTML text sidecar if substantial (>2000 chars)
            if len(text) > 2000:
                txt_dest.write_text(
                    f"SOURCE_URL: {url}\n\n{text}\n",
                    encoding="utf-8",
                )
            if saved_pdf:
                print(f"  [OK] {key}: saved official PDF {pdf_dest.name} + TXT sidecar")
                return {
                    "key": key,
                    "status": "downloaded_pdf_and_txt",
                    "source_url": pdf_url_used,
                    "page_url": url,
                    "file": str(pdf_dest),
                    "txt_file": str(txt_dest) if txt_dest.exists() else "",
                    "size_bytes": pdf_dest.stat().st_size,
                    "sha256": sha256_file(pdf_dest),
                }
            if txt_dest.exists():
                print(f"  [OK] {key}: saved official HTML text {txt_dest.name} ({txt_dest.stat().st_size:,} bytes; no direct PDF link matched)")
                return {
                    "key": key,
                    "status": "downloaded_txt",
                    "page_url": url,
                    "txt_file": str(txt_dest),
                    "sha256": sha256_file(txt_dest),
                }

        # Otherwise follow matching notification links on the RBI index page (1 hop only)
        if len(visited) <= 4:
            for href, label in links:
                full = urllib.parse.urljoin(url, href)
                combo = (label + " " + href).lower()
                if "rbi.org.in" not in full.lower():
                    continue
                matches_target = any(k in combo for k in kws) or (
                    key == "rbi_ebt_2026_2027"
                    and (
                        "responsible business conduct" in combo
                        or "fraudulent" in combo
                        or "electronic banking" in combo
                    )
                    and "notificationuser.aspx?id=" in full.lower()
                )
                if matches_target and full not in visited and full not in queue:
                    queue.append(full)
                if len(queue) > 15:
                    break

    print(f"[MISS] {key}: could not auto-locate direct file on rbi.org.in — download manually from https://www.rbi.org.in/")
    return {"key": key, "status": "manual_needed", "manual_url": "https://www.rbi.org.in/"}


def _page_count(path: Path) -> int:
    try:
        import pypdfium2 as pdfium  # type: ignore[import-not-found]

        doc = pdfium.PdfDocument(str(path))
        try:
            return len(doc)
        finally:
            doc.close()
    except (OSError, ValueError, RuntimeError):
        return -1


def main() -> int:
    parser = argparse.ArgumentParser(description="Download the 6 missing v3 official bare acts & RBI circulars")
    parser.add_argument("--dest", default="data/raw/corpus/v3_missing_laws")
    args = parser.parse_args()

    dest_dir = Path(args.dest)
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    print("=== Fetching 4 India Code Principal Acts (DSpace 9.1 API) ===")
    for t in ACT_TARGETS:
        res = download_indiacode_target(t, dest_dir)
        if res.get("file") and Path(str(res["file"])).suffix.lower() == ".pdf":
            res["pages"] = _page_count(Path(str(res["file"])))
        results.append(res)
        time.sleep(1.0)

    print("\n=== Fetching 2 Official RBI EBT Circulars / Directions ===")
    for rcfg in RBI_TARGETS:
        res = download_rbi_target(rcfg, dest_dir)
        if res.get("file") and Path(str(res["file"])).suffix.lower() == ".pdf":
            res["pages"] = _page_count(Path(str(res["file"])))
        results.append(res)
        time.sleep(1.0)

    manifest_path = dest_dir / "fetch_manifest.json"
    manifest_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("\n=== Summary ===")
    for r in results:
        pg = f" pages={r['pages']}" if "pages" in r else ""
        print(f"  {r['key']:20s} -> {r['status']}{pg}")
    print(f"Manifest -> {manifest_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
