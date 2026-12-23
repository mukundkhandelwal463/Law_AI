"""Unified, resumable, compliant downloader for BharatLaw AI legal training & RAG corpus.

Saves PDFs + official extracted TXT sidecars + SHA-256 provenance manifest under data/raw/corpus/
(which is gitignored via data/raw/ in .gitignore).

Strictly obeys BharatLaw AI data-rights rules:
- Uses official APIs & CC BY 4.0 open archives (India Code DSpace 9.1 API, AWS Open Data SC/HC,
  Law Commission of India public-domain PDFs, Hugging Face Apache-2.0 BNS/BNSS/BSA JSONL).
- Never bypasses CAPTCHAs, authentication, SSL verification, or ToS.
- Never scrapes SCC Online, Manupatra, Indian Kanoon, commercial books, or news sites.
- Creates clearly documented folders for manual-only / browser-only portals (eCourts, e-SCR,
  e-Gazette, Legislative Dept, Digital Sansad, PRS, IGNOU eGyanKosh).

Examples:
    python ml/download_corpus.py --list
    python ml/download_corpus.py --sources constitution,acts_central --limit 5
    python ml/download_corpus.py --sources repealed_acts --query "Indian Penal Code" --limit 5
    python ml/download_corpus.py --sources law_commission --limit 10
    python ml/download_corpus.py --sources sc_aws --sc-years 2023,2024
    python ml/download_corpus.py --sources hc_aws --hc-year 2024 --hc-court 27_1
    python ml/download_corpus.py --sources hf_bns
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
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
REQUEST_TIMEOUT = 60
MAX_RETRIES = 3

MANIFEST_FIELDS = [
    "source",
    "source_type",
    "authority_level",
    "title",
    "issued_date",
    "source_url",
    "local_pdf",
    "local_txt",
    "size_bytes",
    "sha256",
    "licence_note",
    "status",
]


@dataclass(frozen=True)
class SourceSpec:
    key: str
    mode: str  # "auto" or "manual"
    source_type: str
    authority_level: str
    licence_note: str
    description: str
    collection_uuid: str = ""
    manual_urls: tuple[str, ...] = ()


SOURCES: dict[str, SourceSpec] = {
    # --- Automated via India Code DSpace 9.1 official JSON API ---
    "acts_central": SourceSpec(
        key="acts_central",
        mode="auto",
        source_type="legislation",
        authority_level="primary",
        licence_note="Official Central Acts (indiacode.gov.in DSpace 9.1 API)",
        description="848 Central Acts (BNS, BNSS, BSA, Contract, NI, Companies, IT, DPDP, etc.)",
        collection_uuid="69a0c1fb-7b22-4481-b16a-1dc59b5d02e6",
    ),
    "constitution": SourceSpec(
        key="constitution",
        mode="auto",
        source_type="constitution",
        authority_level="primary",
        licence_note="Official Constitution of India (indiacode.gov.in)",
        description="Constitution of India collection on India Code",
        collection_uuid="d5475e8d-1998-4ac8-8694-82f941074bb7",
    ),
    "act_amendments": SourceSpec(
        key="act_amendments",
        mode="auto",
        source_type="legislation",
        authority_level="primary",
        licence_note="Official Act Amendments (indiacode.gov.in)",
        description="Central Act Amendments collection on India Code",
        collection_uuid="27f13a58-d595-4aef-9d90-1d1170f1460e",
    ),
    "notifications": SourceSpec(
        key="notifications",
        mode="auto",
        source_type="government_notification",
        authority_level="primary",
        licence_note="Official Central Notifications (indiacode.gov.in)",
        description="Commencement & amendment notifications (e.g., BNS/BNSS/BSA 1 July 2024)",
        collection_uuid="2dc61937-74ce-4961-a098-7446a07d1063",
    ),
    "ordinances": SourceSpec(
        key="ordinances",
        mode="auto",
        source_type="legislation",
        authority_level="primary",
        licence_note="Official Central Ordinances (indiacode.gov.in)",
        description="Central Ordinances collection on India Code",
        collection_uuid="7995193c-db7f-42b5-9ed4-0f7b816bedc4",
    ),
    "rules": SourceSpec(
        key="rules",
        mode="auto",
        source_type="legislation",
        authority_level="primary",
        licence_note="Official Central Rules (indiacode.gov.in)",
        description="Central subordinate Rules collection on India Code",
        collection_uuid="da7bfea8-3973-4961-b873-d99e9f48512f",
    ),
    "regulations": SourceSpec(
        key="regulations",
        mode="auto",
        source_type="legislation",
        authority_level="primary",
        licence_note="Official Central Regulations (indiacode.gov.in)",
        description="Central Regulations collection on India Code",
        collection_uuid="a263e968-8733-4776-af8e-7aab521858e4",
    ),
    "repealed_acts": SourceSpec(
        key="repealed_acts",
        mode="auto",
        source_type="legislation",
        authority_level="primary",
        licence_note="Official Repealed Acts (indiacode.gov.in)",
        description="4,634 Repealed Acts — use --query (e.g. 'Indian Penal Code') or --limit",
        collection_uuid="51639377-cbe3-4c6d-91bb-7823ed0ecd14",
    ),
    # --- Automated public-domain PDFs / open data ---
    "law_commission": SourceSpec(
        key="law_commission",
        mode="auto",
        source_type="commentary",
        authority_level="secondary",
        licence_note="Public-domain Law Commission of India reports",
        description="PDF links published on lawcommissionofindia.nic.in/law-commission-reports/",
    ),
    "sc_aws": SourceSpec(
        key="sc_aws",
        mode="auto",
        source_type="judgment",
        authority_level="primary",
        licence_note="CC BY 4.0 — Dattam Labs / AWS Open Data (retain attribution)",
        description="Supreme Court judgments TARs by explicit --sc-years (e.g. 2023,2024)",
    ),
    "hc_aws": SourceSpec(
        key="hc_aws",
        mode="auto",
        source_type="judgment",
        authority_level="primary",
        licence_note="CC BY 4.0 — Dattam Labs / AWS Open Data (retain attribution)",
        description="High Court judgments TARs for ONE --hc-year + --hc-court at a time",
    ),
    "hf_bns": SourceSpec(
        key="hf_bns",
        mode="auto",
        source_type="legislation",
        authority_level="supplementary",
        licence_note="Apache 2.0 (verify HF card before commercial redistribution)",
        description="All 8,502 rows of GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA combined JSONL + TXT",
    ),
    # --- Manual / browser-only portals (never bypass CAPTCHA/SSL/WAF) ---
    "ecourts": SourceSpec(
        key="ecourts",
        mode="manual",
        source_type="judgment",
        authority_level="primary",
        licence_note="Official court portal — manual CAPTCHA download only",
        description="eCourts Judgment Search & NJDG (never automate CAPTCHAs)",
        manual_urls=("https://judgments.ecourts.gov.in/", "https://njdg.ecourts.gov.in/"),
    ),
    "sc_escr": SourceSpec(
        key="sc_escr",
        mode="manual",
        source_type="judgment",
        authority_level="primary",
        licence_note="Official Supreme Court of India / e-SCR copies",
        description="Landmark Constitution Bench PDFs not already in AWS SC archives",
        manual_urls=("https://www.sci.gov.in/", "https://scr.sci.gov.in/"),
    ),
    "egazette": SourceSpec(
        key="egazette",
        mode="manual",
        source_type="government_notification",
        authority_level="primary",
        licence_note="Official Gazette of India (browser download; Python stdlib hits NIC SSL error)",
        description="Commencement & amendment Gazettes (e.g. 1 July 2024 notification)",
        manual_urls=("https://egazette.gov.in/",),
    ),
    "legislative": SourceSpec(
        key="legislative",
        mode="manual",
        source_type="legislation",
        authority_level="primary",
        licence_note="Legislative Dept (browser download; Python stdlib hits NIC SSL error)",
        description="Cross-check Constitution & enacted Acts PDFs",
        manual_urls=("https://legislative.gov.in/",),
    ),
    "parliament": SourceSpec(
        key="parliament",
        mode="manual",
        source_type="parliamentary_record",
        authority_level="primary",
        licence_note="Parliament of India / Digital Sansad (historical context)",
        description="Constituent Assembly Debates & committee PDFs (JS SPA portal)",
        manual_urls=("https://sansad.in", "https://elibrary.sansad.in"),
    ),
    "prs": SourceSpec(
        key="prs",
        mode="manual",
        source_type="commentary",
        authority_level="secondary",
        licence_note="Verify PRS Legislative Research terms before commercial redistribution",
        description="Bill texts & legislative briefs",
        manual_urls=("https://prsindia.org",),
    ),
    "ignou_notes": SourceSpec(
        key="ignou_notes",
        mode="manual",
        source_type="legal_book",
        authority_level="secondary",
        licence_note="Verify IGNOU eGyanKosh terms before commercial redistribution",
        description="Free study units e.g. BPSC-102, MPS-102 (script connections reset by host)",
        manual_urls=("http://egyankosh.ac.in",),
    ),
}

DEFAULT_AUTO_SOURCES = ("constitution", "acts_central", "notifications", "law_commission", "hf_bns")


class _PdfLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_map = dict(attrs)
            href = attr_map.get("href")
            if href:
                self._href = href.strip()
                self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            label = " ".join(" ".join(self._text).split())
            self.links.append((self._href, label))
            self._href = None
            self._text = []


def clean_filename(name: str, max_len: int = 130) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return (cleaned or "document")[:max_len]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_valid_pdf(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1000:
        return False
    with path.open("rb") as f:
        return b"%PDF-" in f.read(1024)


def fetch_bytes(url: str) -> bytes:
    last_err: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                wait_s = 3 * attempt
                print(f"  HTTP {exc.code}, retrying in {wait_s}s...")
                time.sleep(wait_s)
                continue
            raise
        except Exception as exc:
            last_err = exc
            if attempt < MAX_RETRIES:
                wait_s = 3 * attempt
                print(f"  {type(exc).__name__}, retrying in {wait_s}s...")
                time.sleep(wait_s)
                continue
            raise
    if last_err is not None:
        raise last_err
    raise RuntimeError(f"Failed to fetch {url}")


def fetch_json(url: str) -> dict:
    return json.loads(fetch_bytes(url).decode("utf-8"))


def meta_first(metadata: dict, *keys: str) -> str:
    for key in keys:
        vals = metadata.get(key)
        if isinstance(vals, list) and vals:
            val = vals[0].get("value")
            if val is not None and str(val).strip():
                return str(val).strip()
    return ""


def append_manifest(manifest_path: Path, row: dict) -> None:
    exists = manifest_path.exists()
    with manifest_path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def download_indiacode_collection(
    spec: SourceSpec,
    out_root: Path,
    manifest_path: Path,
    *,
    limit: int | None,
    delay: float,
    query: str | None,
    save_txt: bool,
) -> int:
    pdf_dir = out_root / spec.key / "PDFs"
    txt_dir = out_root / spec.key / "TXT"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    if save_txt:
        txt_dir.mkdir(parents=True, exist_ok=True)

    page = 0
    total_pages: int | None = None
    saved = 0
    seen_items = 0
    print(f"\n[{spec.key}] India Code DSpace collection {spec.collection_uuid}")

    while total_pages is None or page < total_pages:
        params = {
            "scope": spec.collection_uuid,
            "size": "50",
            "page": str(page),
            "sort": "dc.date.issued,DESC",
        }
        if query:
            params["query"] = query
        list_url = f"{API_BASE}/discover/search/objects?{urllib.parse.urlencode(params)}"
        sr = fetch_json(list_url)["_embedded"]["searchResult"]
        total_elements = sr["page"]["totalElements"]
        total_pages = sr["page"]["totalPages"]
        if page == 0:
            print(f"  Matches found: {total_elements} ({total_pages} pages)")
            if spec.key == "repealed_acts" and not query and limit is None:
                print("  Tip: use --query 'Indian Penal Code' or --limit to avoid downloading all 4,634 repealed Acts.")

        objects = sr.get("_embedded", {}).get("objects", [])
        if not objects:
            break

        for obj in objects:
            if limit is not None and seen_items >= limit:
                return saved
            item = obj["_embedded"]["indexableObject"]
            uuid = item["uuid"]
            meta = item.get("metadata", {})
            title = meta_first(meta, "dc.title") or item.get("name") or uuid
            issued = meta_first(meta, "dc.date.issued", "dc.date.enacted")
            detail_url = f"{PORTAL_BASE}/items/{uuid}"
            seen_items += 1
            print(f"  [{seen_items}/{limit or total_elements}] {title}")

            try:
                bundles = fetch_json(f"{API_BASE}/core/items/{uuid}/bundles").get("_embedded", {}).get("bundles", [])
                pdf_bits: list[dict] = []
                txt_bits: list[dict] = []
                for b in bundles:
                    bname = (b.get("name") or "").upper()
                    b_href = b.get("_links", {}).get("bitstreams", {}).get("href")
                    if not b_href or bname not in ("ORIGINAL", "TEXT"):
                        continue
                    bits = fetch_json(b_href).get("_embedded", {}).get("bitstreams", [])
                    if bname == "ORIGINAL":
                        pdf_bits.extend(x for x in bits if (x.get("name") or "").lower().endswith(".pdf"))
                    elif bname == "TEXT" and save_txt:
                        txt_bits.extend(bits)

                if not pdf_bits:
                    append_manifest(
                        manifest_path,
                        {
                            "source": spec.key,
                            "source_type": spec.source_type,
                            "authority_level": spec.authority_level,
                            "title": title,
                            "issued_date": issued,
                            "source_url": detail_url,
                            "local_pdf": "",
                            "local_txt": "",
                            "size_bytes": 0,
                            "sha256": "",
                            "licence_note": spec.licence_note,
                            "status": "no_pdf",
                        },
                    )
                    continue

                for idx, bit in enumerate(pdf_bits, start=1):
                    pdf_url = bit["_links"]["content"]["href"]
                    short_id = hashlib.md5(pdf_url.encode("utf-8")).hexdigest()[:8]
                    suffix = f"_part{idx}" if len(pdf_bits) > 1 else ""
                    pdf_path = pdf_dir / f"{clean_filename(title)}{suffix}_{short_id}.pdf"
                    txt_path_str = ""

                    if idx == 1 and txt_bits:
                        cand = txt_dir / f"{clean_filename(title)}_{short_id}.txt"
                        if not cand.exists():
                            try:
                                cand.write_bytes(fetch_bytes(txt_bits[0]["_links"]["content"]["href"]))
                            except (urllib.error.URLError, TimeoutError, OSError):
                                cand = None
                        if cand and cand.exists():
                            txt_path_str = str(cand)

                    if is_valid_pdf(pdf_path):
                        raw = pdf_path.read_bytes()
                        status = "already_downloaded"
                    else:
                        raw = fetch_bytes(pdf_url)
                        if b"%PDF-" not in raw[:1024]:
                            status = "invalid_pdf"
                        else:
                            pdf_path.write_bytes(raw)
                            status = "downloaded"
                            saved += 1

                    print(f"    -> {status}: {pdf_path.name} ({len(raw):,} bytes)")
                    append_manifest(
                        manifest_path,
                        {
                            "source": spec.key,
                            "source_type": spec.source_type,
                            "authority_level": spec.authority_level,
                            "title": title,
                            "issued_date": issued,
                            "source_url": pdf_url,
                            "local_pdf": str(pdf_path) if status in ("downloaded", "already_downloaded") else "",
                            "local_txt": txt_path_str,
                            "size_bytes": len(raw),
                            "sha256": sha256_bytes(raw) if status in ("downloaded", "already_downloaded") else "",
                            "licence_note": spec.licence_note,
                            "status": status,
                        },
                    )
            except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
                print(f"    ERROR: {exc}")
                append_manifest(
                    manifest_path,
                    {
                        "source": spec.key,
                        "source_type": spec.source_type,
                        "authority_level": spec.authority_level,
                        "title": title,
                        "issued_date": issued,
                        "source_url": detail_url,
                        "local_pdf": "",
                        "local_txt": "",
                        "size_bytes": 0,
                        "sha256": "",
                        "licence_note": spec.licence_note,
                        "status": f"error: {type(exc).__name__}",
                    },
                )
            if delay > 0:
                time.sleep(delay)
        page += 1
    return saved


def download_law_commission(
    spec: SourceSpec, out_root: Path, manifest_path: Path, *, limit: int | None, delay: float
) -> int:
    pdf_dir = out_root / spec.key / "PDFs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    index_url = "https://lawcommissionofindia.nic.in/law-commission-reports/"
    found: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    commission_pages: list[str] = []

    print(f"\n[{spec.key}] Discovering Law Commission report pages (1st–22nd Commissions)...")
    try:
        index_html = fetch_bytes(index_url).decode("utf-8", "ignore")
        idx_parser = _PdfLinkParser()
        idx_parser.feed(index_html)
        for href, _ in idx_parser.links:
            abs_url = urllib.parse.urljoin(index_url, href)
            if (
                re.search(r"lawcommissionofindia\.nic\.in/report_[a-z]+/?$", abs_url, re.IGNORECASE)
                and abs_url not in commission_pages
            ):
                commission_pages.append(abs_url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"  Could not scan {index_url}: {exc}")

    print(f"  Commission subpages found: {len(commission_pages)}")
    for sub_url in commission_pages:
        try:
            html = fetch_bytes(sub_url).decode("utf-8", "ignore")
            parser = _PdfLinkParser()
            parser.feed(html)
            for href, label in parser.links:
                abs_url = urllib.parse.urljoin(sub_url, href)
                if abs_url.lower().split("?")[0].endswith(".pdf") and abs_url not in seen_urls:
                    seen_urls.add(abs_url)
                    found.append((abs_url, label or Path(urllib.parse.urlparse(abs_url).path).stem))
            if limit is not None and len(found) >= limit:
                break
            if delay > 0:
                time.sleep(min(delay, 0.5))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"  Could not scan {sub_url}: {exc}")

    print(f"  Actual report PDF links discovered: {len(found)}")
    saved = 0
    for idx, (url, label) in enumerate(found, start=1):
        if limit is not None and idx > limit:
            break
        short_id = hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
        out_path = pdf_dir / f"{clean_filename(label, 100)}_{short_id}.pdf"
        try:
            if is_valid_pdf(out_path):
                raw = out_path.read_bytes()
                status = "already_downloaded"
            else:
                raw = fetch_bytes(url)
                if b"%PDF-" not in raw[:1024]:
                    status = "invalid_pdf"
                else:
                    out_path.write_bytes(raw)
                    status = "downloaded"
                    saved += 1
            print(f"  [{idx}] {status}: {out_path.name} ({len(raw):,} bytes)")
            append_manifest(
                manifest_path,
                {
                    "source": spec.key,
                    "source_type": spec.source_type,
                    "authority_level": spec.authority_level,
                    "title": label,
                    "issued_date": "",
                    "source_url": url,
                    "local_pdf": str(out_path) if status in ("downloaded", "already_downloaded") else "",
                    "local_txt": "",
                    "size_bytes": len(raw),
                    "sha256": sha256_bytes(raw) if status in ("downloaded", "already_downloaded") else "",
                    "licence_note": spec.licence_note,
                    "status": status,
                },
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"  [{idx}] ERROR: {exc}")
        if delay > 0:
            time.sleep(delay)
    return saved


def download_sc_aws(spec: SourceSpec, out_root: Path, manifest_path: Path, *, sc_years: list[int]) -> int:
    aws = shutil.which("aws")
    if not aws:
        print("\n[sc_aws] AWS CLI not found. Install AWS CLI v2 to pull CC BY 4.0 SC archives.")
        return 0
    if not sc_years:
        print("\n[sc_aws] Pass --sc-years (e.g. --sc-years 2023,2024). Refusing to sync all 75 years blindly.")
        return 0
    dest = out_root / spec.key
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "ATTRIBUTION.txt").write_text(
        "Indian Supreme Court Judgments Open Archive\n"
        "Maintained by Dattam Labs on AWS Open Data\n"
        "Licence: CC BY 4.0\n"
        "Source: s3://indian-supreme-court-judgments/\n"
        "Registry: https://registry.opendata.aws/indian-supreme-court-judgments\n",
        encoding="utf-8",
    )
    saved = 0
    for yr in sc_years:
        tar_path = dest / f"sc_{yr}.tar"
        s3_uri = f"s3://indian-supreme-court-judgments/data/tar/year={yr}/english/english.tar"
        if tar_path.exists() and tar_path.stat().st_size > 1000:
            print(f"\n[sc_aws] Already downloaded: {tar_path.name}")
            status = "already_downloaded"
        else:
            print(f"\n[sc_aws] Downloading {s3_uri} -> {tar_path}")
            res = subprocess.run([aws, "s3", "cp", s3_uri, str(tar_path), "--no-sign-request"], check=False)
            status = "downloaded" if res.returncode == 0 and tar_path.exists() else f"error_exit_{res.returncode}"
            if status == "downloaded":
                saved += 1
        append_manifest(
            manifest_path,
            {
                "source": spec.key,
                "source_type": spec.source_type,
                "authority_level": spec.authority_level,
                "title": f"Supreme Court Judgments ({yr}, English TAR)",
                "issued_date": str(yr),
                "source_url": s3_uri,
                "local_pdf": str(tar_path) if tar_path.exists() else "",
                "local_txt": "",
                "size_bytes": tar_path.stat().st_size if tar_path.exists() else 0,
                "sha256": "",
                "licence_note": spec.licence_note,
                "status": status,
            },
        )
    return saved


def download_hc_aws(
    spec: SourceSpec, out_root: Path, manifest_path: Path, *, hc_year: int | None, hc_court: str | None
) -> int:
    aws = shutil.which("aws")
    if not aws:
        print("\n[hc_aws] AWS CLI not found. Install AWS CLI v2 to pull CC BY 4.0 HC archives.")
        return 0
    if not hc_year or not hc_court:
        print(
            "\n[hc_aws] Refusing bulk 1.43 TiB sync! Specify BOTH --hc-year YYYY and --hc-court CODE "
            "(e.g. --hc-year 2024 --hc-court 27_1 for Bombay HC)."
        )
        return 0
    dest = out_root / spec.key / f"year={hc_year}" / f"court={hc_court}"
    dest.mkdir(parents=True, exist_ok=True)
    (out_root / spec.key / "ATTRIBUTION.txt").write_text(
        "Indian High Court Judgments Open Archive\n"
        "Maintained by Dattam Labs on AWS Open Data\n"
        "Licence: CC BY 4.0\n"
        "Source: s3://indian-high-court-judgments/\n"
        "Registry: https://registry.opendata.aws/indian-high-court-judgments\n",
        encoding="utf-8",
    )
    s3_uri = f"s3://indian-high-court-judgments/data/tar/year={hc_year}/court={hc_court}/"
    print(f"\n[hc_aws] Syncing {s3_uri} -> {dest}")
    res = subprocess.run(
        [aws, "s3", "sync", s3_uri, str(dest), "--no-sign-request", "--exclude", "*", "--include", "*.tar"],
        check=False,
    )
    status = "downloaded" if res.returncode == 0 else f"error_exit_{res.returncode}"
    append_manifest(
        manifest_path,
        {
            "source": spec.key,
            "source_type": spec.source_type,
            "authority_level": spec.authority_level,
            "title": f"High Court Judgments ({hc_court}, {hc_year})",
            "issued_date": str(hc_year),
            "source_url": s3_uri,
            "local_pdf": str(dest),
            "local_txt": "",
            "size_bytes": 0,
            "sha256": "",
            "licence_note": spec.licence_note,
            "status": status,
        },
    )
    return 1 if status == "downloaded" else 0


def download_hf_bns(spec: SourceSpec, out_root: Path, manifest_path: Path) -> int:
    dest = out_root / spec.key
    dest.mkdir(parents=True, exist_ok=True)
    jsonl_path = dest / "bns_bnss_bsa_combined_legal_qa.jsonl"
    txt_path = dest / "bns_bnss_bsa_combined_legal_qa.txt"
    url = (
        "https://huggingface.co/datasets/GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA/"
        "resolve/main/bns_bnss_bsa_combined_legal_qa.jsonl"
    )
    print(f"\n[{spec.key}] Downloading full combined JSONL (all 8,502 rows, bypasses CastError)...")

    if not jsonl_path.exists() or jsonl_path.stat().st_size < 1000:
        downloaded = False
        try:
            from huggingface_hub import hf_hub_download  # type: ignore[import-not-found]

            cached = hf_hub_download(
                repo_id="GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA",
                filename="bns_bnss_bsa_combined_legal_qa.jsonl",
                repo_type="dataset",
            )
            shutil.copyfile(cached, jsonl_path)
            downloaded = True
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            print(f"  hf_hub_download unavailable/failed ({type(exc).__name__}); trying direct HTTPS...")
        if not downloaded:
            try:
                jsonl_path.write_bytes(fetch_bytes(url))
                downloaded = True
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                print(
                    f"  ERROR: Could not download from huggingface.co ({type(exc).__name__}: {exc}).\n"
                    "  If your ISP resets huggingface.co locally, download bns_bnss_bsa_combined_legal_qa.jsonl "
                    f"from Kaggle/browser and place it at {jsonl_path}."
                )
                return 0

    rows = 0
    with jsonl_path.open(encoding="utf-8") as fin, txt_path.open("w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            act = r.get("act") or "BNS/BNSS/BSA"
            sec = r.get("section_number") or r.get("sectionnumber") or ""
            title = r.get("section_title") or ""
            q = r.get("question") or ""
            a = r.get("answer") or ""
            fout.write(f"### {act} Section {sec}: {title}\nQ: {q}\nA: {a}\n\n")
            rows += 1

    print(f"  -> Converted {rows:,} rows -> {txt_path.name}")
    raw = jsonl_path.read_bytes()
    append_manifest(
        manifest_path,
        {
            "source": spec.key,
            "source_type": spec.source_type,
            "authority_level": spec.authority_level,
            "title": f"GSMS-B Indian-Legal-QA-BNS-BNSS-BSA ({rows} rows)",
            "issued_date": "2023",
            "source_url": url,
            "local_pdf": str(jsonl_path),
            "local_txt": str(txt_path),
            "size_bytes": len(raw),
            "sha256": sha256_bytes(raw),
            "licence_note": spec.licence_note,
            "status": "downloaded",
        },
    )
    return rows


def setup_manual_folder(spec: SourceSpec, out_root: Path) -> None:
    folder = out_root / spec.key
    folder.mkdir(parents=True, exist_ok=True)
    readme = folder / "README.txt"
    urls = "\n".join(f"- {u}" for u in spec.manual_urls)
    readme.write_text(
        f"Source: {spec.key} ({spec.authority_level} / {spec.source_type})\n"
        f"Description: {spec.description}\n"
        f"Licence / Compliance Note: {spec.licence_note}\n\n"
        f"Manual Download URLs:\n{urls}\n\n"
        "Place downloaded PDF or TXT files in this folder so Kaggle / BharatLaw RAG "
        "tags them with the exact authority_level and source_type above.\n",
        encoding="utf-8",
    )


def print_sources() -> None:
    print(f"{'KEY':<18} {'MODE':<8} {'AUTH':<14} {'TYPE':<24} DESCRIPTION")
    print("-" * 105)
    for spec in SOURCES.values():
        print(f"{spec.key:<18} {spec.mode:<8} {spec.authority_level:<14} {spec.source_type:<24} {spec.description}")


def main() -> int:
    parser = argparse.ArgumentParser(description="BharatLaw AI unified legal corpus downloader")
    parser.add_argument("--list", action="store_true", help="List all supported sources and exit")
    parser.add_argument(
        "--sources",
        default=",".join(DEFAULT_AUTO_SOURCES),
        help="Comma-separated source keys (or 'all_manual' to create manual folders)",
    )
    parser.add_argument("--out-dir", default="data/raw/corpus", help="Output root directory (gitignored)")
    parser.add_argument("--limit", type=int, default=None, help="Max items per automated source")
    parser.add_argument("--query", default=None, help="Filter India Code search query (great for repealed_acts)")
    parser.add_argument("--delay", type=float, default=1.0, help="Polite delay in seconds between items")
    parser.add_argument("--no-txt", action="store_true", help="Skip official .txt sidecars on India Code")
    parser.add_argument("--sc-years", default="", help="Comma-separated years for sc_aws (e.g. 2023,2024)")
    parser.add_argument("--hc-year", type=int, default=None, help="Single year for hc_aws (e.g. 2024)")
    parser.add_argument("--hc-court", default=None, help="Single court code for hc_aws (e.g. 27_1)")
    args = parser.parse_args()

    if args.list:
        print_sources()
        return 0

    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    manifest_path = out_root / "manifest.csv"

    # Always prepare manual checklist folders cleanly
    for spec in SOURCES.values():
        if spec.mode == "manual":
            setup_manual_folder(spec, out_root)

    keys = [k.strip() for k in args.sources.split(",") if k.strip()]
    if keys == ["all_manual"]:
        print(f"Created manual-source folders with README.txt under {out_root}")
        return 0

    sc_years = [int(y.strip()) for y in args.sc_years.split(",") if y.strip().isdigit()]

    try:
        for key in keys:
            spec = SOURCES.get(key)
            if not spec:
                print(f"Unknown source '{key}'. Run with --list to see valid keys.")
                continue
            if spec.mode == "manual":
                print(f"\n[{key}] Manual-only source. Open {out_root / key / 'README.txt'} for URLs.")
                continue
            if spec.collection_uuid:
                download_indiacode_collection(
                    spec,
                    out_root,
                    manifest_path,
                    limit=args.limit,
                    delay=args.delay,
                    query=args.query,
                    save_txt=not args.no_txt,
                )
            elif key == "law_commission":
                download_law_commission(spec, out_root, manifest_path, limit=args.limit, delay=args.delay)
            elif key == "sc_aws":
                download_sc_aws(spec, out_root, manifest_path, sc_years=sc_years)
            elif key == "hc_aws":
                download_hc_aws(spec, out_root, manifest_path, hc_year=args.hc_year, hc_court=args.hc_court)
            elif key == "hf_bns":
                download_hf_bns(spec, out_root, manifest_path)
    except KeyboardInterrupt:
        print("\nInterrupted cleanly — manifest saved; re-run anytime to resume.")

    print(f"\nDone. Provenance manifest: {manifest_path}")
    print(f"Manual source folders prepared under: {out_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
