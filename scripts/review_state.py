#!/usr/bin/env python3
"""Shared state and identity helpers for resumable political review."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any


CHUNK_RESULT_SCHEMA = "proofreading-political.chunk.v1"
PROFILE_SCHEMA = "proofreading-political.profile.v1"


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_path(output_dir: str | Path) -> Path:
    return Path(output_dir) / "_document_text.txt"


def chunk_path(output_dir: str | Path, chunk: int) -> Path:
    return Path(output_dir) / "chunks" / f"_chunk_{chunk}.txt"


def source_sha256(output_dir: str | Path) -> str:
    return sha256_file(source_path(output_dir))


def chunk_sha256(output_dir: str | Path, chunk: int) -> str:
    return sha256_file(chunk_path(output_dir, chunk))


def load_json(path: str | Path, default: Any = None) -> Any:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def write_json_atomic(path: str | Path, data: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def chunk_result_path(output_dir: str | Path, review_type: str, chunk: int) -> Path:
    prefix = "political_chunk" if review_type == "phase2" else "political_online_chunk"
    return Path(output_dir) / "chunks" / f"{prefix}{chunk}.json"


def chunk_result_is_complete(
    path: str | Path,
    *,
    review_type: str,
    chunk: int,
    source_hash: str,
    chunk_hash: str,
) -> bool:
    """A schema-valid empty issue list is a completed review."""
    data = load_json(path)
    return bool(
        isinstance(data, dict)
        and data.get("schema") == CHUNK_RESULT_SCHEMA
        and data.get("review_type") == review_type
        and data.get("chunk") == chunk
        and data.get("source_sha256") == source_hash
        and data.get("chunk_sha256") == chunk_hash
        and isinstance(data.get("issues"), list)
    )


def chunk_result_legacy_format(path: str | Path) -> bool:
    """True when a result file exists but predates the hash-bound envelope.

    Legacy per-chunk outputs are bare ``{"issues": [...]}`` dicts — no
    schema/review_type/chunk/source_sha256/chunk_sha256 — so they cannot be
    proven to match the current source text.  They must be re-run (or
    explicitly adopted); callers surface them instead of silently rerunning.
    """
    data = load_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        return False
    return not (
        data.get("schema") == CHUNK_RESULT_SCHEMA
        and data.get("review_type")
        and data.get("chunk") is not None
        and data.get("source_sha256")
        and data.get("chunk_sha256")
    )


def profile_cache_is_valid(output_dir: str | Path, source_hash: str) -> bool:
    output = Path(output_dir)
    profile = output / "_online_book_profile.md"
    metadata = load_json(output / "_online_book_profile.meta.json")
    try:
        has_profile = bool(profile.read_text(encoding="utf-8").strip())
    except OSError:
        has_profile = False
    return bool(
        has_profile
        and isinstance(metadata, dict)
        and metadata.get("schema") == PROFILE_SCHEMA
        and metadata.get("source_sha256") == source_hash
    )


def normalized_query(query: str) -> str:
    text = unicodedata.normalize("NFKC", str(query or "")).lower()
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", text, flags=re.UNICODE)


def query_fingerprint(query: str) -> str:
    normalized = normalized_query(query)
    if not normalized:
        return ""
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def finding_query(issue: dict[str, Any]) -> str:
    query = str(issue.get("verification_query") or "").strip()
    if query:
        return query
    return str(issue.get("current") or "").strip()


def has_authoritative_source(issue: dict[str, Any]) -> bool:
    """Only concrete source URLs count; labels such as 'official' do not."""
    candidates: list[Any] = []
    source_urls = issue.get("source_urls") or []
    candidates.extend(source_urls if isinstance(source_urls, list) else [source_urls])
    candidates.append(issue.get("source_url"))
    for evidence in issue.get("evidence") or []:
        if isinstance(evidence, dict):
            candidates.append(evidence.get("url"))
    candidates.append(issue.get("reason"))
    return any(
        isinstance(value, str) and re.search(r"https?://\S+", value)
        for value in candidates
    )
