"""Resumable, strictly 90 GB capped downloader for the latest 25 High Courts judgments.

Source: AWS Open Data — Indian High Court Judgments (CC BY 4.0, Dattam Labs)
S3 URI: s3://indian-high-court-judgments/data/tar/ (--no-sign-request, ap-south-1)

Pulls NEWEST years first (e.g., 2026 -> 2025 -> 2024 ...) round-robin across all 25 High Courts,
checks each archive's exact byte size BEFORE downloading, stops cleanly at --max-gb (default 90 GB),
saves progress in manifest.json so runs are safely resumable, and writes CC BY 4.0 ATTRIBUTION.txt.

Usage:
  python scripts/download_hc_latest_90gb.py --dry-run
  python scripts/download_hc_latest_90gb.py --dest D:\\BharatLaw_HC_90GB --max-gb 90
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

BUCKET = "s3://indian-high-court-judgments"
REGION = "ap-south-1"
PREFIX = "data/tar"

ATTRIBUTION_TEXT = (
    "Indian High Court Judgments — AWS Open Data Registry\n"
    "Curated by Dattam Labs (https://registry.opendata.aws/indian-high-court-judgments)\n"
    "Licence: Creative Commons Attribution 4.0 International (CC BY 4.0)\n"
    "Source: s3://indian-high-court-judgments/ (--no-sign-request, ap-south-1)\n"
)


def _aws_ls(s3_uri: str, *, recursive: bool = False, timeout: int = 180) -> str:
    aws_bin = shutil.which("aws")
    if aws_bin is None:
        raise RuntimeError(
            "AWS CLI ('aws') not found on PATH. Install with: pip install awscli"
        )
    cmd = [aws_bin, "s3", "ls", s3_uri, "--no-sign-request", "--region", REGION]
    if recursive:
        cmd.append("--recursive")
    last_err = ""
    for attempt in range(1, 5):
        try:
            proc = subprocess.run(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode == 0:
                return proc.stdout
            last_err = proc.stderr.strip()[:300]
        except subprocess.TimeoutExpired:
            last_err = f"timed out after {timeout}s"
        if attempt < 4:
            wait_s = min(30, 3 * (2 ** (attempt - 1)))
            print(
                f"  [retry {attempt}/4] aws s3 ls failed ({last_err}); waiting {wait_s}s...",
                flush=True,
            )
            time.sleep(wait_s)
    raise RuntimeError(f"aws s3 ls failed ({s3_uri}): {last_err}")


def _aws_cp(s3_uri: str, local_path: Path, expected_size: int) -> tuple[bool, str]:
    """Download with 5 retries, backoff & atomic .part rename. Never corrupts target .tar."""
    aws_bin = shutil.which("aws")
    if aws_bin is None:
        raise RuntimeError("AWS CLI ('aws') not found on PATH.")
    local_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = local_path.with_name(f"{local_path.name}.part")
    last_err = ""

    for attempt in range(1, 6):
        if part_path.exists():
            part_path.unlink(missing_ok=True)
        try:
            proc = subprocess.run(
                [
                    aws_bin,
                    "s3",
                    "cp",
                    s3_uri,
                    str(part_path),
                    "--no-sign-request",
                    "--region",
                    REGION,
                ],
                shell=False,
                capture_output=True,
                text=True,
                timeout=1800,
                check=False,
            )
            if proc.returncode == 0 and part_path.exists():
                got_size = part_path.stat().st_size
                if got_size == expected_size:
                    part_path.replace(local_path)
                    return True, ""
                last_err = f"size mismatch (got {got_size}, expected {expected_size})"
            else:
                last_err = proc.stderr.strip()[:280] or f"exit {proc.returncode}"
        except subprocess.TimeoutExpired:
            last_err = "timed out after 1800s"

        part_path.unlink(missing_ok=True)
        if attempt < 5:
            wait_s = min(30, 3 * (2 ** (attempt - 1)))
            print(
                f"  [retry {attempt}/5] network hiccup ({last_err[:120]}); waiting {wait_s}s...",
                flush=True,
            )
            time.sleep(wait_s)

    return False, last_err


def _list_subdirs(s3_uri: str) -> list[str]:
    out = _aws_ls(s3_uri.rstrip("/") + "/")
    dirs = []
    for line in out.splitlines():
        m = re.search(r"PRE\s+([^/\s]+)/", line)
        if m:
            dirs.append(m.group(1))
    return dirs


def _list_year_tar_files(year: int) -> dict[str, list[tuple[str, int, str]]]:
    """Return {court_dir: [(rel_key, size_bytes, s3_uri), ...]} via one recursive listing."""
    out = _aws_ls(f"{BUCKET}/{PREFIX}/year={year}/", recursive=True, timeout=180)
    by_court: dict[str, list[tuple[str, int, str]]] = {}
    pat = re.compile(
        r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\s+(\d+)\s+(data/tar/(year=\d{4}/(court=[^/\s]+)/[^/\s]+/\S+\.tar))$"
    )
    for line in out.splitlines():
        m = pat.match(line.strip())
        if not m:
            continue
        size_b = int(m.group(1))
        full_key = m.group(2)
        rel_key = m.group(3)
        c_dir = m.group(4)
        by_court.setdefault(c_dir, []).append((rel_key, size_b, f"{BUCKET}/{full_key}"))
    for items in by_court.values():
        items.sort(key=lambda item: item[0], reverse=True)
    return dict(sorted(by_court.items()))


def _folder_size_bytes(dest: Path) -> int:
    if not dest.exists():
        return 0
    return sum(p.stat().st_size for p in dest.rglob("*.tar") if p.is_file())


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download latest 25 High Court judgment archives capped strictly at 90 GiB."
    )
    parser.add_argument(
        "--dest",
        default="data/hc_latest_90gb",
        help="Destination folder (default: data/hc_latest_90gb).",
    )
    parser.add_argument(
        "--max-gb",
        type=float,
        default=90.0,
        help="Hard cap in GiB (default: 90.0).",
    )
    parser.add_argument(
        "--min-year",
        type=int,
        default=2020,
        help="Earliest year to scan while filling up to max-gb (default: 2020).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Plan & print archives without downloading.",
    )
    args = parser.parse_args()

    max_bytes = int(args.max_gb * (1024**3))
    dest = Path(args.dest).resolve()
    if not args.dry_run:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "ATTRIBUTION.txt").write_text(ATTRIBUTION_TEXT, encoding="utf-8")

    manifest_path = dest / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"downloaded": {}, "updated_at": None, "max_gb": args.max_gb}

    used_bytes = _folder_size_bytes(dest)
    print(
        f"Destination: {dest} | Hard cap: {args.max_gb:.1f} GiB | "
        f"Already downloaded: {used_bytes / (1024**3):.2f} GiB"
    )

    year_dirs = _list_subdirs(f"{BUCKET}/{PREFIX}")
    years = sorted(
        (int(y.split("=")[1]) for y in year_dirs if re.fullmatch(r"year=\d{4}", y)),
        reverse=True,
    )
    years = [y for y in years if y >= args.min_year]
    print(f"Scanning years (newest first): {years}")

    downloaded_count = 0
    planned_bytes = used_bytes

    for yr in years:
        if planned_bytes >= max_bytes:
            break
        print(f"\nScanning year={yr} across all High Courts (single recursive listing)...", flush=True)
        by_court = _list_year_tar_files(yr)
        print(f"Year {yr}: found {len(by_court)} High Court folder(s) with .tar archives", flush=True)

        # Round-robin across ALL 25 High Courts so every court gets balanced coverage!
        court_queues: dict[str, list[tuple[str, int, Path]]] = {
            c_dir: [(s3_uri, size_b, dest / rel_key) for rel_key, size_b, s3_uri in items]
            for c_dir, items in by_court.items()
            if items
        }

        while court_queues and planned_bytes < max_bytes:
            empty_courts: list[str] = []
            for c_dir, q in list(court_queues.items()):
                if not q:
                    empty_courts.append(c_dir)
                    continue
                s3_uri, size_b, local_f = q.pop(0)
                rel_key = str(local_f.relative_to(dest)).replace("\\", "/")
                if local_f.exists() and local_f.stat().st_size == size_b:
                    manifest["downloaded"][rel_key] = size_b
                    continue
                if planned_bytes + size_b > max_bytes:
                    print(
                        f"Cap reached ({(planned_bytes + size_b) / (1024**3):.2f} GiB > "
                        f"{args.max_gb:.1f} GiB) — stopping cleanly before {rel_key}."
                    )
                    if not args.dry_run:
                        manifest["updated_at"] = datetime.now(UTC).isoformat()
                        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                    print(
                        f"Summary: {'planned' if args.dry_run else 'downloaded'} {downloaded_count} "
                        f"new archive(s), total={planned_bytes / (1024**3):.2f} GiB."
                    )
                    return 0

                if args.dry_run:
                    print(
                        f"[DRY RUN] {rel_key} ({size_b / (1024**2):.1f} MB) -> "
                        f"{(planned_bytes + size_b) / (1024**3):.2f}/{args.max_gb:.1f} GiB",
                        flush=True,
                    )
                    planned_bytes += size_b
                    downloaded_count += 1
                else:
                    print(
                        f"Downloading {rel_key} ({size_b / (1024**2):.1f} MB) -> "
                        f"{(planned_bytes + size_b) / (1024**3):.2f}/{args.max_gb:.1f} GiB",
                        flush=True,
                    )
                    ok, err = _aws_cp(s3_uri, local_f, size_b)
                    failed_map = manifest.setdefault("failed", {})
                    if ok:
                        manifest["downloaded"][rel_key] = size_b
                        failed_map.pop(rel_key, None)
                        planned_bytes += size_b
                        downloaded_count += 1
                    else:
                        print(
                            f"  [SKIPPED] {rel_key} after 5 retries ({err[:140]}). "
                            "Rerun later to pick it up.",
                            flush=True,
                        )
                        failed_map[rel_key] = err[:240]
                    manifest["updated_at"] = datetime.now(UTC).isoformat()
                    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            for ec in empty_courts:
                court_queues.pop(ec, None)

    if not args.dry_run:
        manifest["updated_at"] = datetime.now(UTC).isoformat()
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"Done: {'planned' if args.dry_run else 'downloaded'} {downloaded_count} "
        f"new archive(s), total={planned_bytes / (1024**3):.2f} GiB."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrupted safely — rerun the same command to resume.", file=sys.stderr)
        raise SystemExit(130) from None
