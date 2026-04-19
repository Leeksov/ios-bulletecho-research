#!/usr/bin/env python3
"""
parse_bedm_dump.py — normalize the raw HTTP capture dump written by the
BEDevMenu tweak (see analysis/tweak/BEDM_HttpSniffer.mm) into a
human-readable form.

The tweak writes, for each captured transfer, three sibling files under
<Documents>/BEDevMenu/:
    NNNNNNNN.meta.json   {seq, url, status, req_bytes, resp_bytes, ts}
    NNNNNNNN.req.bin     raw request body (only present if non-empty)
    NNNNNNNN.resp.bin    raw response body

This script walks a dump directory and emits, for each capture, a text
file with:
  * resolved URL, status, timestamp (ISO 8601)
  * decompressed body (zlib/gzip unwrapped automatically)
  * content-type guess based on magic bytes / URL suffix
  * pretty-printed JSON and XML where applicable
  * raw wire decode (protoc --decode_raw style) for protobuf bodies
  * hex dump for everything else

Usage:
    ./parse_bedm_dump.py [dump_dir]          # defaults to ../../BEDevMenuDump
    ./parse_bedm_dump.py dump_dir out_dir    # explicit output
"""

from __future__ import annotations

import datetime as dt
import json
import os
import struct
import sys
import zlib
from pathlib import Path
from typing import Tuple

# ----------------------------------------------------------------------
# Content detection + decoders
# ----------------------------------------------------------------------


def _maybe_decompress(blob: bytes) -> Tuple[bytes, str | None]:
    """Try zlib (with and without gzip wrapper). Returns (decompressed,
    note) on success; (blob, None) if the body looks already plain."""
    if not blob:
        return blob, None
    # Deflate w/ zlib wrapper: first byte usually 0x78.
    try:
        out = zlib.decompress(blob)
        return out, f"zlib: {len(blob)} → {len(out)} bytes"
    except zlib.error:
        pass
    # gzip: magic 1f 8b.
    if len(blob) >= 2 and blob[:2] == b"\x1f\x8b":
        try:
            out = zlib.decompress(blob, 16 + zlib.MAX_WBITS)
            return out, f"gzip: {len(blob)} → {len(out)} bytes"
        except zlib.error:
            pass
    # raw deflate fallback.
    try:
        out = zlib.decompress(blob, -zlib.MAX_WBITS)
        return out, f"deflate: {len(blob)} → {len(out)} bytes"
    except zlib.error:
        pass
    return blob, None


def _sniff_kind(url: str, blob: bytes) -> str:
    """Best-effort content-kind sniffer: json | xml | png | jpg | tar |
    protobuf | binary. Magic bytes win over URL suffix (important when
    a body was decompressed from a `.json.zlib` URL)."""
    u = url.lower()
    # Magic-bytes first — authoritative if present.
    if blob.startswith(b"{") or blob.startswith(b"["):
        return "json"
    if b"<?xml" in blob[:40] or b"<Error>" in blob[:40]:
        return "xml"
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if blob.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(blob) > 262 and blob[257:262] == b"ustar":
        return "tar"
    # URL suffix as weaker hint.
    if u.endswith(".png"):
        return "png"
    if u.endswith(".jpg") or u.endswith(".jpeg"):
        return "jpg"
    if u.endswith(".json") or u.endswith(".json.zlib"):
        return "json"
    if u.endswith(".xml"):
        return "xml"
    if u.endswith(".tar.zlib") or u.endswith(".tar"):
        return "tar"
    # protobuf heuristic — wire-type of first tag byte is 0/1/2/5.
    if blob and (blob[0] & 0x7) in (0, 1, 2, 5) and len(blob) < 2_000_000:
        if not any(b in blob[:32] for b in (b"{", b"<", b"ustar")):
            return "protobuf"
    return "binary"


# ---- protobuf "raw" decode (no .proto required) ----------------------


def _read_varint(buf: bytes, pos: int) -> Tuple[int, int]:
    n = 0
    shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        n |= (b & 0x7F) << shift
        if not (b & 0x80):
            return n, pos
        shift += 7
        if shift > 70:
            raise ValueError("varint too long")
    raise EOFError("varint truncated")


def _decode_raw(buf: bytes, depth: int = 0, max_depth: int = 4) -> str:
    """Minimal clone of `protoc --decode_raw` output. Truncates nested
    messages beyond `max_depth`."""
    out: list[str] = []
    pos = 0
    indent = "  " * depth
    while pos < len(buf):
        try:
            tag, pos = _read_varint(buf, pos)
        except (EOFError, ValueError) as e:
            out.append(f"{indent}<parse error: {e}>")
            break
        field = tag >> 3
        wtype = tag & 0x7
        try:
            if wtype == 0:  # varint
                v, pos = _read_varint(buf, pos)
                out.append(f"{indent}{field}: {v}")
            elif wtype == 1:  # 64-bit
                if pos + 8 > len(buf):
                    raise EOFError("fixed64 truncated")
                v = struct.unpack_from("<Q", buf, pos)[0]
                out.append(f"{indent}{field}: 0x{v:016x} (f64)")
                pos += 8
            elif wtype == 2:  # length-delimited
                ln, pos = _read_varint(buf, pos)
                if pos + ln > len(buf):
                    raise EOFError("length-delimited truncated")
                sub = buf[pos : pos + ln]
                pos += ln
                # Try UTF-8 text first; fall back to recursive decode.
                text = None
                try:
                    t = sub.decode("utf-8")
                    if all(
                        (0x20 <= ord(c) <= 0x7E)
                        or c in "\t\r\n"
                        for c in t
                    ):
                        text = t
                except UnicodeDecodeError:
                    pass
                if text is not None:
                    out.append(f'{indent}{field}: "{text}"')
                elif depth < max_depth and sub:
                    out.append(f"{indent}{field}: {{")
                    out.append(_decode_raw(sub, depth + 1, max_depth))
                    out.append(f"{indent}}}")
                else:
                    out.append(
                        f"{indent}{field}: <{len(sub)}B binary> "
                        f"{sub[:32].hex()}{'…' if len(sub) > 32 else ''}"
                    )
            elif wtype == 5:  # 32-bit
                if pos + 4 > len(buf):
                    raise EOFError("fixed32 truncated")
                v = struct.unpack_from("<I", buf, pos)[0]
                out.append(f"{indent}{field}: 0x{v:08x} (f32)")
                pos += 4
            else:
                out.append(f"{indent}<unknown wire type {wtype} @f{field}>")
                break
        except (EOFError, ValueError) as e:
            out.append(f"{indent}<decode error: {e}>")
            break
    return "\n".join(out)


# ---- hex dump --------------------------------------------------------


def _hexdump(blob: bytes, limit: int = 256) -> str:
    out = []
    for off in range(0, min(len(blob), limit), 16):
        chunk = blob[off : off + 16]
        hex_ = " ".join(f"{b:02x}" for b in chunk)
        ascii_ = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in chunk)
        out.append(f"{off:08x}  {hex_:<47s}  {ascii_}")
    if len(blob) > limit:
        out.append(f"... ({len(blob) - limit} more bytes)")
    return "\n".join(out)


# ----------------------------------------------------------------------
# Rendering one capture
# ----------------------------------------------------------------------


def _render_body(blob: bytes, url: str) -> str:
    if not blob:
        return "(empty body)"
    original_size = len(blob)
    decompressed, decomp_note = _maybe_decompress(blob)
    kind = _sniff_kind(url, decompressed)
    header = []
    if decomp_note:
        header.append(f"Transport: {decomp_note}")
    header.append(f"Content kind: {kind}")
    body: str
    if kind == "json":
        try:
            j = json.loads(decompressed)
            body = json.dumps(j, indent=2, ensure_ascii=False, sort_keys=True)
            if isinstance(j, dict) and len(j) > 30:
                body = (
                    f"[{len(j)} top-level keys]\n\n"
                    + body
                )
        except json.JSONDecodeError as e:
            body = f"<json parse error: {e}>\n\n" + _hexdump(decompressed)
    elif kind == "xml":
        body = decompressed.decode("utf-8", "replace")
    elif kind in ("png", "jpg", "tar"):
        body = f"<{kind} asset, {len(decompressed)} bytes>"
    elif kind == "protobuf":
        try:
            body = "decode_raw:\n" + _decode_raw(decompressed)
        except Exception as e:  # noqa
            body = f"<protobuf decode error: {e}>\n\n" + _hexdump(decompressed)
    else:  # binary
        body = _hexdump(decompressed, limit=512)
    return "\n".join(header) + "\n\n" + body


def _format_capture(meta: dict, req: bytes, resp: bytes) -> str:
    ts_raw = meta.get("ts")
    if isinstance(ts_raw, (int, float)):
        ts_iso = (
            dt.datetime.fromtimestamp(ts_raw, tz=dt.timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
    else:
        ts_iso = "?"
    lines = [
        f"seq:    {meta.get('seq')}",
        f"url:    {meta.get('url')}",
        f"status: {meta.get('status')}",
        f"bytes:  req={meta.get('req_bytes', 0)}  resp={meta.get('resp_bytes', 0)}",
        f"ts:     {ts_iso}",
        "",
    ]
    if req:
        lines += ["=== REQUEST BODY ===", _render_body(req, meta.get("url", "")), ""]
    lines += ["=== RESPONSE BODY ===", _render_body(resp, meta.get("url", ""))]
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Walk the dump
# ----------------------------------------------------------------------


def parse_dump(dump_dir: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    metas = sorted(dump_dir.glob("*.meta.json"))
    if not metas:
        print(f"No *.meta.json files in {dump_dir}", file=sys.stderr)
        return

    index_lines = [
        "# BEDevMenu dump index",
        "",
        f"Source: `{dump_dir}`",
        f"Generated: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}",
        "",
        "| seq | status | bytes (r/s) | url |",
        "|-----|--------|-------------|-----|",
    ]

    for meta_path in metas:
        base = meta_path.name.removesuffix(".meta.json")
        try:
            meta = json.loads(meta_path.read_text())
        except json.JSONDecodeError as e:
            print(f"skip {meta_path.name}: {e}", file=sys.stderr)
            continue
        req_path = dump_dir / f"{base}.req.bin"
        resp_path = dump_dir / f"{base}.resp.bin"
        req = req_path.read_bytes() if req_path.exists() else b""
        resp = resp_path.read_bytes() if resp_path.exists() else b""

        out_txt = out_dir / f"{base}.txt"
        out_txt.write_text(_format_capture(meta, req, resp))

        url = meta.get("url", "")
        url_disp = url if len(url) < 100 else url[:97] + "..."
        index_lines.append(
            f"| {meta.get('seq'):>3} | {meta.get('status')} "
            f"| {meta.get('req_bytes', 0)}/{meta.get('resp_bytes', 0)} "
            f"| [{url_disp}]({base}.txt) |"
        )

    (out_dir / "INDEX.md").write_text("\n".join(index_lines) + "\n")
    print(f"Wrote {len(metas)} capture(s) + INDEX.md to {out_dir}")


# ----------------------------------------------------------------------

def main() -> int:
    here = Path(__file__).resolve().parent
    default_dump = (here.parent.parent / "BEDevMenuDump").resolve()
    if len(sys.argv) >= 2:
        dump_dir = Path(sys.argv[1]).resolve()
    else:
        dump_dir = default_dump
    if len(sys.argv) >= 3:
        out_dir = Path(sys.argv[2]).resolve()
    else:
        out_dir = dump_dir / "parsed"
    if not dump_dir.is_dir():
        print(f"dump dir not found: {dump_dir}", file=sys.stderr)
        return 1
    parse_dump(dump_dir, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
