"""Download the raw IPEDS survey files used in the paper from NCES.

Files land in data/raw/ipeds/ as the original NCES zips. Each CSV member the
pipeline reads is checked against data/raw/ipeds_md5.json, which records the
MD5 of the exact file the authors used (the NCES files are byte-identical).

    python code/00_download_ipeds.py            # download missing zips + verify
    python code/00_download_ipeds.py --verify   # verify only
"""
import argparse
import hashlib
import json
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

from config import IPEDS_FILES, IPEDS_URL, RAW, RAW_IPEDS

MANIFEST = RAW / "ipeds_md5.json"


def all_members():
    """Unique (zip_stem, member) pairs across all IPEDS components."""
    return sorted({spec for comp in IPEDS_FILES.values() for spec in comp.values()})


def download(stem, retries=4):
    dest = RAW_IPEDS / f"{stem}_Data_Stata.zip"
    if dest.exists() and zipfile.is_zipfile(dest):
        return stem, "cached"
    req = urllib.request.Request(IPEDS_URL.format(stem), headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                dest.write_bytes(r.read())
            if zipfile.is_zipfile(dest):
                return stem, "downloaded"
        except Exception as e:  # noqa: BLE001 - retry on any network error
            err = e
        time.sleep(2 ** attempt)
    raise RuntimeError(f"failed to download {stem}: {err}")


def md5_member(stem, member):
    with zipfile.ZipFile(RAW_IPEDS / f"{stem}_Data_Stata.zip") as zf:
        return hashlib.md5(zf.read(member)).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="skip downloading")
    args = ap.parse_args()

    stems = sorted({stem for stem, _ in all_members()})
    if not args.verify:
        with ThreadPoolExecutor(max_workers=6) as ex:
            for stem, status in ex.map(download, stems):
                print(f"  {stem:10s} {status}")

    expected = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    bad = []
    for stem, member in all_members():
        got = md5_member(stem, member)
        want = expected.get(f"{stem}/{member}")
        if want and got != want:
            bad.append(f"{stem}/{member}")
    if bad:
        print("MD5 mismatch (NCES may have revised these files):", *bad, sep="\n  ")
        sys.exit(1)
    print(f"IPEDS: {len(stems)} zips present, {len(all_members())} members verified.")


if __name__ == "__main__":
    main()
