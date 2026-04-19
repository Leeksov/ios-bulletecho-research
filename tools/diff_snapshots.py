#!/usr/bin/env python3
"""
diff_snapshots.py — compare two config snapshots produced by the
BEDevMenu tweak (see analysis/tweak/BEDM_JsonSnapshot.mm) to catch
silent server-side balance changes.

The tweak writes, every 60 seconds while enabled, a TSV file under
<Documents>/BEDevMenu/snapshots/:
    snapshot-YYYYMMDD-HHMMSS.tsv

    <key>\\t<type>\\t<value>\\n
    (type = "float" / "int" / "bool", sorted by key)

This script diffs two such files and prints three sections: added,
removed, changed. Stdlib only.

Usage:
    diff_snapshots.py <snapshot-a.tsv> <snapshot-b.tsv>
    diff_snapshots.py                    # auto-pick two newest .tsv in
                                         # ../../BEDevMenuDump/parsed/ or
                                         # $CWD/snapshots/

Exit codes:
    0   no diffs
    1   one or more diffs
    2   usage / I/O error
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# TSV parsing
# ---------------------------------------------------------------------------
#
# The tweak escapes \\, \t, \n, \r in key/value cells. We invert that
# here so a key containing literal whitespace round-trips cleanly.


def _unescape(cell: str) -> str:
    out = []
    i = 0
    n = len(cell)
    while i < n:
        c = cell[i]
        if c == "\\" and i + 1 < n:
            nxt = cell[i + 1]
            if nxt == "\\":
                out.append("\\")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "n":
                out.append("\n")
            elif nxt == "r":
                out.append("\r")
            else:
                # Unknown escape — keep both chars verbatim rather than
                # silently eating data.
                out.append(c)
                out.append(nxt)
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _load(path: Path) -> Dict[str, Tuple[str, str]]:
    """Return {key: (type, value)}. Later occurrences win (shouldn't happen
    in practice — the tweak sorts + de-dupes — but be defensive)."""
    table: Dict[str, Tuple[str, str]] = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as e:
        print(f"diff_snapshots: cannot read {path}: {e}", file=sys.stderr)
        sys.exit(2)
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            # Tolerate stray junk lines rather than aborting — snapshot
            # files are append-only and a truncated trailing line is
            # possible if the tweak was SIGKILL'd mid-write.
            print(
                f"diff_snapshots: {path}:{lineno}: skipping malformed line",
                file=sys.stderr,
            )
            continue
        key   = _unescape(parts[0])
        tname = parts[1]
        value = _unescape("\t".join(parts[2:]))  # defensive rejoin
        table[key] = (tname, value)
    return table


# ---------------------------------------------------------------------------
# Diffing
# ---------------------------------------------------------------------------


def _diff(a: Dict[str, Tuple[str, str]],
          b: Dict[str, Tuple[str, str]]) -> Tuple[List[str], List[str],
                                                   List[Tuple[str, str, str]]]:
    a_keys = set(a)
    b_keys = set(b)
    added   = sorted(b_keys - a_keys)
    removed = sorted(a_keys - b_keys)
    changed: List[Tuple[str, str, str]] = []
    for k in sorted(a_keys & b_keys):
        (_, va) = a[k]
        (_, vb) = b[k]
        if va != vb:
            changed.append((k, va, vb))
    return added, removed, changed


def _print_report(path_a: Path, path_b: Path,
                  added: List[str], removed: List[str],
                  changed: List[Tuple[str, str, str]],
                  a: Dict[str, Tuple[str, str]],
                  b: Dict[str, Tuple[str, str]]) -> None:
    print(f"A = {path_a}")
    print(f"B = {path_b}")
    print()

    print(f"+ added    ({len(added)})")
    for k in added:
        _, v = b[k]
        print(f"    {k}\t{v}")

    print(f"- removed  ({len(removed)})")
    for k in removed:
        _, v = a[k]
        print(f"    {k}\t{v}")

    print(f"~ changed  ({len(changed)})")
    for k, va, vb in changed:
        print(f"    {k}   A={va}   B={vb}")


# ---------------------------------------------------------------------------
# Auto-pick two newest .tsv files
# ---------------------------------------------------------------------------


def _autopick() -> Tuple[Path, Path]:
    here = Path.cwd()
    candidates = [
        here / "snapshots",
        here.parent.parent / "BEDevMenuDump" / "parsed",
        # Walk back up from tools/ if the script is invoked from there:
        Path(__file__).resolve().parent.parent.parent / "BEDevMenuDump" / "parsed",
        Path(__file__).resolve().parent.parent.parent / "BEDevMenuDump" / "snapshots",
    ]
    chosen_dir = None
    for c in candidates:
        if c.is_dir():
            chosen_dir = c
            break
    if chosen_dir is None:
        print(
            "diff_snapshots: no snapshot dir found (looked under "
            "$CWD/snapshots/ and ../../BEDevMenuDump/parsed/).",
            file=sys.stderr,
        )
        sys.exit(2)

    tsvs = sorted(chosen_dir.glob("*.tsv"), key=lambda p: p.stat().st_mtime)
    if len(tsvs) < 2:
        print(
            f"diff_snapshots: need >=2 .tsv files in {chosen_dir}, "
            f"found {len(tsvs)}.",
            file=sys.stderr,
        )
        sys.exit(2)
    return tsvs[-2], tsvs[-1]


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------


def main(argv: List[str]) -> int:
    if len(argv) == 1:
        path_a, path_b = _autopick()
    elif len(argv) == 3:
        path_a = Path(argv[1])
        path_b = Path(argv[2])
    else:
        print(
            "usage: diff_snapshots.py <a.tsv> <b.tsv>\n"
            "       diff_snapshots.py            # auto-pick two newest",
            file=sys.stderr,
        )
        return 2

    a = _load(path_a)
    b = _load(path_b)
    added, removed, changed = _diff(a, b)
    _print_report(path_a, path_b, added, removed, changed, a, b)

    return 0 if not (added or removed or changed) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
