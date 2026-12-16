#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "huggingface-hub>=0.24",
#   "requests>=2.32",
# ]
# ///

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_url(url: str, output: Path, timeout: float) -> None:
    response = requests.get(url, stream=True, timeout=timeout)
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "")
    if content_type and "text/html" in content_type.lower():
        raise ValueError("URL returned HTML instead of a model file")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".download")
    try:
        with temporary.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)
        if temporary.stat().st_size == 0:
            raise ValueError("Downloaded model file is empty")
        temporary.replace(output)
    finally:
        if temporary.exists():
            temporary.unlink()


def download_huggingface(
    repo: str,
    filename: str,
    revision: str,
    output: Path,
    token: str | None,
) -> None:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise RuntimeError("huggingface-hub is required for --repo downloads") from exc

    downloaded = hf_hub_download(
        repo_id=repo,
        filename=filename,
        revision=revision,
        token=token,
    )
    source = Path(downloaded)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, output)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download an ONNX visual masking model into the project .models directory."
    )
    parser.add_argument("url", nargs="?", help="Direct model URL")
    parser.add_argument("--repo", help="Hugging Face repository ID, for example owner/repo")
    parser.add_argument("--hf-file", help="Filename inside the Hugging Face repository")
    parser.add_argument("--revision", default="main", help="Hugging Face revision")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=PROJECT_ROOT / ".models" / "card-mask.onnx",
    )
    parser.add_argument("--sha256", help="Expected SHA-256 hash for verification")
    parser.add_argument("--token", help="Hugging Face token for a private/gated model")
    parser.add_argument("--timeout", type=float, default=60.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.output.is_absolute():
        output = args.output.resolve()
    else:
        output = (PROJECT_ROOT / args.output).resolve()

    if args.repo:
        if not args.hf_file:
            print("ERROR: --hf-file is required with --repo", file=sys.stderr)
            return 2
        try:
            download_huggingface(
                args.repo,
                args.hf_file,
                args.revision,
                output,
                args.token,
            )
        except Exception as exc:
            print(f"ERROR: could not download model: {exc}", file=sys.stderr)
            return 1
    else:
        if not args.url:
            print("ERROR: provide a direct URL or --repo", file=sys.stderr)
            return 2
        try:
            download_url(args.url, output, args.timeout)
        except Exception as exc:
            print(f"ERROR: could not download model: {exc}", file=sys.stderr)
            return 1

    actual = sha256_file(output)
    if args.sha256 and actual.lower() != args.sha256.lower():
        print(
            f"ERROR: SHA-256 mismatch: expected {args.sha256.lower()}, got {actual}",
            file=sys.stderr,
        )
        output.unlink(missing_ok=True)
        return 1

    print(output)
    print(actual)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
