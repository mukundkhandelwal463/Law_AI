"""Audit and collect missing official bare acts & RBI directions for BharatLaw AI v3.

Never bypasses CAPTCHAs or paywalls. For portals requiring interactive search/CAPTCHA
(India Code / eGazette / RBI dynamic pages), this script checks what is already stored
locally under data/raw/corpus/ (and optional --db) and emits a clean manual checklist
with exact official source URLs + SHA-256 verification once downloaded into --dest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LawTarget:
    key: str
    domain: str
    title: str
    keywords: tuple[str, ...]
    official_url: str
    notes: str


V3_TARGETS: tuple[LawTarget, ...] = (
    LawTarget(
        key="dv_act_2005",
        domain="family",
        title="Protection of Women from Domestic Violence Act, 2005",
        keywords=("domestic violence", "43 of 2005"),
        official_url="https://www.indiacode.nic.in/",
        notes="Search 'Domestic Violence Act, 2005' -> download official PDF into dest.",
    ),
    LawTarget(
        key="hma_1955",
        domain="family",
        title="Hindu Marriage Act, 1955",
        keywords=("hindu marriage act", "25 of 1955"),
        official_url="https://www.indiacode.nic.in/",
        notes="Include Sections 24 and 25 maintenance provisions.",
    ),
    LawTarget(
        key="hama_1956",
        domain="family",
        title="Hindu Adoptions and Maintenance Act, 1956",
        keywords=("adoptions and maintenance", "78 of 1956"),
        official_url="https://www.indiacode.nic.in/",
        notes="Include Section 18 (maintenance of wife).",
    ),
    LawTarget(
        key="family_courts_1984",
        domain="family",
        title="Family Courts Act, 1984",
        keywords=("family courts act", "66 of 1984"),
        official_url="https://www.indiacode.nic.in/",
        notes="Covers jurisdiction & forum for maintenance petitions.",
    ),
    LawTarget(
        key="mv_act_1988",
        domain="motor_accident",
        title="Motor Vehicles Act, 1988 (with 2019 Amendment Act)",
        keywords=("motor vehicles act", "59 of 1988", "32 of 2019"),
        official_url="https://www.indiacode.nic.in/",
        notes="Download consolidated Act + Motor Vehicles (Amendment) Act, 2019 (Act 32 of 2019).",
    ),
    LawTarget(
        key="ir_code_2020",
        domain="labour",
        title="Industrial Relations Code, 2020",
        keywords=("industrial relations code", "35 of 2020"),
        official_url="https://www.indiacode.nic.in/",
        notes="Pair with commencement notification PDF from egazette.gov.in.",
    ),
    LawTarget(
        key="id_act_1947",
        domain="labour",
        title="Industrial Disputes Act, 1947",
        keywords=("industrial disputes act", "14 of 1947"),
        official_url="https://www.indiacode.nic.in/",
        notes="Retain for pre-commencement / transition comparison.",
    ),
    LawTarget(
        key="code_on_wages_2019",
        domain="labour",
        title="Code on Wages, 2019",
        keywords=("code on wages", "29 of 2019"),
        official_url="https://www.indiacode.nic.in/",
        notes="Pair with commencement notification from egazette.gov.in.",
    ),
    LawTarget(
        key="rbi_ebt_2017",
        domain="cyber_banking",
        title="RBI Customer Protection — Limiting Liability in Unauthorised EBT (2017)",
        keywords=("unauthorised electronic banking", "limiting liability", "dbr.no.leg.bc.78"),
        official_url="https://www.rbi.org.in/",
        notes="Circular DBR.No.Leg.BC.78/09.07.005/2017-18 (6 July 2017).",
    ),
    LawTarget(
        key="rbi_ebt_2026_2027",
        domain="cyber_banking",
        title="RBI Updated Fraudulent EBT Directions (2026 / 2027)",
        keywords=("fraudulent ebt", "customer protection", "compensation directions", "responsible_business_conduct", "13543"),
        official_url="https://www.rbi.org.in/",
        notes="Save official PDF only — verify exact commencement & transition clause from RBI text.",
    ),
    LawTarget(
        key="ipc_1860",
        domain="criminal_pre2024",
        title="Indian Penal Code, 1860 (pre-2024-07-01 reference)",
        keywords=("indian penal code", "45 of 1860"),
        official_url="https://www.indiacode.nic.in/",
        notes="Required verbatim for pre-1 July 2024 offences.",
    ),
    LawTarget(
        key="crpc_1973",
        domain="criminal_pre2024",
        title="Code of Criminal Procedure, 1973 (pre-2024-07-01 reference)",
        keywords=("code of criminal procedure", "2 of 1974"),
        official_url="https://www.indiacode.nic.in/",
        notes="Required verbatim for pre-1 July 2024 procedures & Sec. 125 comparisons.",
    ),
    LawTarget(
        key="iea_1872",
        domain="criminal_pre2024",
        title="Indian Evidence Act, 1872 (pre-2024-07-01 reference)",
        keywords=("indian evidence act", "1 of 1872"),
        official_url="https://www.indiacode.nic.in/",
        notes="Required verbatim for pre-1 July 2024 trials & Sec. 27 comparisons.",
    ),
)


def _scan_files(roots: list[Path]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in (".pdf", ".txt", ".md"):
                continue
            found.append((p.name.lower(), str(p)))
    return found


def _scan_db_titles(db_path: Path | None) -> list[str]:
    if not db_path or not db_path.exists():
        return []
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute("SELECT lower(title) FROM documents").fetchall()
        return [str(r[0]) for r in rows if r and r[0]]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit missing v3 official bare acts & circulars")
    parser.add_argument("--dest", default="data/raw/corpus/v3_missing_laws")
    parser.add_argument("--db", default="data/offline/bharatlaw_offline.db")
    parser.add_argument("--manifest", default="data/raw/corpus/v3_missing_laws/manifest.json")
    args = parser.parse_args()

    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    scan_roots = [
        dest,
        Path("data/raw/corpus/acts_central"),
        Path("data/raw/corpus/repealed_acts"),
        Path("data/raw/corpus/notifications"),
        Path("IndiaCode_Acts"),
        Path("Amendments"),
    ]
    files = _scan_files(scan_roots)
    db_titles = _scan_db_titles(Path(args.db))

    present_count = 0
    missing: list[dict[str, str]] = []
    present: list[dict[str, str]] = []

    print("=== BharatLaw AI v3 Official Source Audit ===")
    for t in V3_TARGETS:
        hit_file = next(
            (
                fp
                for name, fp in files
                if any(kw in name for kw in t.keywords)
                and not (t.key in ("crpc_1973", "ipc_1860", "iea_1872", "id_act_1947") and "amendment" in name)
            ),
            None,
        )
        hit_db = next(
            (
                dt
                for dt in db_titles
                if any(kw in dt for kw in t.keywords)
                and not (
                    t.key in ("crpc_1973", "ipc_1860", "iea_1872", "id_act_1947")
                    and "amendment" in dt
                )
            ),
            None,
        )
        if hit_file or hit_db:
            present_count += 1
            loc = hit_file or f"sqlite:{hit_db}"
            print(f"[OK]      {t.domain:16s} | {t.title} -> {loc}")
            present.append({"key": t.key, "domain": t.domain, "title": t.title, "location": loc})
        else:
            print(f"[MISSING] {t.domain:16s} | {t.title}")
            print(f"          Source: {t.official_url} — {t.notes}")
            missing.append(
                {
                    "key": t.key,
                    "domain": t.domain,
                    "title": t.title,
                    "official_url": t.official_url,
                    "notes": t.notes,
                }
            )

    local_hashes = {
        p.name: _sha256_file(p)
        for p in sorted(dest.glob("*"))
        if p.is_file() and p.suffix.lower() in (".pdf", ".txt")
    }
    manifest_path = Path(args.manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "present_count": present_count,
                "missing_count": len(missing),
                "present": present,
                "missing": missing,
                "dest_sha256": local_hashes,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSummary: {present_count} present | {len(missing)} missing")
    print(f"Drop manually downloaded official PDFs into: {dest.resolve()}")
    print(f"Manifest saved -> {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
