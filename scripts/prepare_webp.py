#!/usr/bin/env python3
"""Download originals and prepare verified WebP copies; never upload or replace media."""
from __future__ import annotations
import csv, hashlib, json, os, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
ORIGINALS = OUT / "originals"
WEBP = OUT / "webp"
MANIFEST = ROOT / "config" / "manifest.json"
MAX_EDGE = int(os.getenv("WEBP_MAX_EDGE", "2560"))
QUALITY = int(os.getenv("WEBP_QUALITY", "83"))

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def download(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent":"GardensOfPortugal-WebP-Preparation/1.0"})
    with urllib.request.urlopen(request, timeout=90) as response:
        content_type = response.headers.get("Content-Type", "")
        if response.status != 200 or "image/" not in content_type.lower():
            raise RuntimeError(f"Unexpected download response: HTTP {response.status}, {content_type}")
        with destination.open("wb") as target:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk: break
                target.write(chunk)

def verify_original(path, item):
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError("Original missing or empty")
    if item.get("expected_bytes") and path.stat().st_size != item["expected_bytes"]:
        raise RuntimeError(f"Original byte-size mismatch: got {path.stat().st_size}")
    try:
        with Image.open(path) as im: im.verify()
        with Image.open(path) as im:
            width, height = im.size
            if item.get("expected_width") and width != item["expected_width"]:
                raise RuntimeError(f"Original width mismatch: {width}")
            if item.get("expected_height") and height != item["expected_height"]:
                raise RuntimeError(f"Original height mismatch: {height}")
            return width, height
    except (UnidentifiedImageError, OSError) as exc:
        raise RuntimeError(f"Original image integrity check failed: {exc}") from exc

def make_webp(source, destination):
    with Image.open(source) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "transparency" in im.info else "RGB")
        im.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
        im.save(destination, "WEBP", quality=QUALITY, method=6, exact=True)

def verify_webp(path):
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError("WebP output missing or empty")
    try:
        with Image.open(path) as im:
            if im.format != "WEBP": raise RuntimeError(f"Unexpected format: {im.format}")
            im.verify()
        with Image.open(path) as im: return im.size
    except (UnidentifiedImageError, OSError) as exc:
        raise RuntimeError(f"WebP integrity check failed: {exc}") from exc

def main():
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    WEBP.mkdir(parents=True, exist_ok=True)
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows, failures = [], []
    for item in data["images"]:
        mid = item["media_id"]
        original = ORIGINALS / f"{mid}-original"
        target = WEBP / f"{mid}.webp"
        row = {"media_id":mid, "title":item["title"], "source_url":item["source_url"], "status":"FAILED"}
        try:
            if not original.exists(): download(item["source_url"], original)
            original_size = verify_original(original, item)
            original_bytes = original.stat().st_size
            make_webp(original, target)
            webp_size = verify_webp(target)
            webp_bytes = target.stat().st_size
            row.update({
                "status":"READY_FOR_VISUAL_REVIEW",
                "original_bytes":original_bytes, "webp_bytes":webp_bytes,
                "saving_percent":round((1-webp_bytes/original_bytes)*100,1),
                "original_dimensions":f"{original_size[0]}x{original_size[1]}",
                "webp_dimensions":f"{webp_size[0]}x{webp_size[1]}",
                "original_sha256":sha256(original), "webp_sha256":sha256(target),
                "webp_path":str(target.relative_to(ROOT)),
                "note":"Original preserved; no WordPress upload or content change performed."
            })
            print(f"OK media {mid}: {original_bytes:,} -> {webp_bytes:,} bytes")
        except Exception as exc:
            row["error"] = str(exc)
            failures.append((mid, str(exc)))
            print(f"FAILED media {mid}: {exc}", file=sys.stderr)
        rows.append(row)

    report = OUT / "report.csv"
    fields = sorted({key for row in rows for key in row})
    with report.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    ready = sum(row["status"] == "READY_FOR_VISUAL_REVIEW" for row in rows)
    lines = [
        "# WebP preparation report", "",
        f"- Batch: {data['batch']}", f"- Prepared: {ready}/{len(rows)}",
        f"- Maximum edge: {MAX_EDGE}px", f"- WebP quality: {QUALITY}", "",
        "## Safety", "",
        "- Original downloads are retained in output/originals/.",
        "- WebP copies are separate files in output/webp/.",
        "- No files were uploaded to WordPress.",
        "- No posts, pages, media references, or published images were changed.",
        "- READY_FOR_VISUAL_REVIEW means technical checks passed, not visual approval.", "",
        "| Media ID | Status | Original bytes | WebP bytes | Saving |",
        "|---:|---|---:|---:|---:|"
    ]
    for row in rows:
        saving = f"{row['saving_percent']}%" if "saving_percent" in row else "—"
        lines.append(f"| {row['media_id']} | {row['status']} | {row.get('original_bytes','—')} | {row.get('webp_bytes','—')} | {saving} |")
        if row.get("error"): lines.extend(["", f"Media {row['media_id']} error: {row['error']}"])
    (OUT / "SUMMARY.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"Prepared {ready}/{len(rows)}. See output/SUMMARY.md")
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
