#!/usr/bin/env python3
"""Validate a launcher-compatible PEHR ZIP, then verify its R2 copy.

Never uploads data, modifies the live stable channel, or updates a repository.
Python 3.9+; standard library only.
"""
import argparse
import hashlib
import json
import re
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

BLOCK_SIZE = 8 * 1024 * 1024
GAME_URL = "https://downloads.grandmishap.com"
NOTES_URL = "https://grandmishap.com/haunted-heists.html#patch-notes"


def fingerprint(stream, max_bytes=None):
    digest = hashlib.sha256()
    size = 0
    while True:
        block = stream.read(BLOCK_SIZE)
        if not block:
            break
        size += len(block)
        if max_bytes is not None and size > max_bytes:
            raise ValueError("Response exceeds the expected package size")
        digest.update(block)
    return size, digest.hexdigest()


def check_config(config_path, version):
    text = config_path.read_text(encoding="utf-8-sig")
    versions = re.findall(r"(?m)^ProjectVersion\s*=\s*([^\r\n]+)", text)
    if len(versions) != 1 or versions[0].strip() != version:
        raise ValueError("ProjectVersion does not match the intended public version. "
                         "Set the correct Unreal ProjectVersion and repackage from the approved RC.")


def inspect_archive(path):
    with zipfile.ZipFile(path) as archive:
        files = set()
        for entry in archive.infolist():
            name = entry.filename.replace("\\", "/")
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith("/") or ":" in name or ".." in parts
                    or "\\" in entry.filename):
                raise ValueError("Unsafe ZIP entry: " + entry.filename)
            if entry.is_dir():
                continue
            normalized = name.casefold()
            if normalized in files:
                raise ValueError("Duplicate ZIP path: " + name)
            if normalized.endswith((".pdb", ".debug", ".dmp")):
                raise ValueError("Debug symbols or dump found in distribution ZIP: " + name)
            files.add(normalized)
        if "ghostsvsthieves.exe" not in files:
            raise ValueError("Root GhostsVsThieves.exe is required by the current launcher. "
                             "Use the launcher-compatible Windows build, not a Steam-only renamed executable.")
        if not any(f.startswith("ghostsvsthieves/binaries/win64/")
                   and f.endswith("-shipping.exe") for f in files):
            raise ValueError("Expected Win64 Shipping game binary is missing")
        if not any(f.startswith("ghostsvsthieves/content/paks/") and f.endswith(".pak")
                   for f in files):
            raise ValueError("Packaged game PAK is missing")
        bad_file = archive.testzip()
        if bad_file is not None:
            raise ValueError("ZIP CRC failed: " + bad_file)


def verify_public(url, expected_size, expected_sha):
    request = urllib.request.Request(url, headers={
        "Accept-Encoding": "identity",
        "User-Agent": "PEHR-Release-Verification/1.0",
        "Cache-Control": "no-cache",
    })
    # Stream the complete public object without writing a second multi-GB file.
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("Expected HTTP 200 from the exact versioned public URL")
        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("Unexpected content encoding")
        length = response.headers.get("Content-Length")
        if length is not None and int(length) != expected_size:
            raise ValueError("Remote Content-Length does not match local ZIP")
        size, sha = fingerprint(response, max_bytes=expected_size)
    if size != expected_size or sha != expected_sha:
        raise ValueError("Public R2 object differs from the local ZIP (size/SHA-256 mismatch)")


def build_manifest(version, size, sha, published_at=None):
    return {
        "schemaVersion": 1,
        "gameId": "pehr",
        "gameName": "Paranormal Estates: Haunted Robberies",
        "channel": "stable",
        "enabled": True,
        "version": version,
        "publishedAt": published_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "minimumLauncherVersion": "0.1.0",
        "package": {
            "url": f"{GAME_URL}/PEHR_{version}.zip",
            "sha256": sha,
            "sizeBytes": size,
            "format": "zip",
        },
        "releaseNotesUrl": NOTES_URL,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", required=True, type=Path, dest="zip_path",
                        help="Existing PEHR_0.7.0.zip containing the contents of the packaged Windows folder")
    parser.add_argument("--version", default="0.7.0")
    parser.add_argument("--project-config", required=True, type=Path,
                        help="Config/DefaultGame.ini from the exact RC used to package the build")
    parser.add_argument("--verify-public", action="store_true",
                        help="Read the entire public R2 object and generate a verified candidate manifest")
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
        parser.error("Version must look like 0.7.0")
    expected_name = f"PEHR_{args.version}.zip"
    if args.zip_path.name != expected_name:
        parser.error(f"Package must be named {expected_name}")
    try:
        check_config(args.project_config, args.version)
        print("Checking ZIP layout, Shipping binary and CRC...", file=sys.stderr)
        inspect_archive(args.zip_path)
        print("Calculating size and SHA-256...", file=sys.stderr)
        with args.zip_path.open("rb") as stream:
            size, sha = fingerprint(stream)
        url = f"{GAME_URL}/{expected_name}"
        print(json.dumps({"version": args.version, "path": str(args.zip_path.resolve()),
                          "sizeBytes": size, "sha256": sha, "publicUrl": url}, indent=2))
        if not args.verify_public:
            print("Local validation only. Upload the versioned ZIP to R2, then run again with "
                  "--verify-public. No manifest was written.", file=sys.stderr)
            return
        print("Verifying full public R2 download against local ZIP...", file=sys.stderr)
        verify_public(url, size, sha)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = args.output_dir / f"stable-{args.version}.candidate.json"
        # Exclusive creation avoids replacing existing evidence or a live channel.
        with output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(build_manifest(args.version, size, sha), stream, indent=2)
            stream.write("\n")
        print(f"Verified manifest candidate: {output.resolve()}")
        print("Nothing was published. Review the candidate and release gates before copying it "
              "to channels/haunted-robberies/stable.json.", file=sys.stderr)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        print(f"RELEASE BLOCKED: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
