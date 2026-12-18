"""Defilade PT-BR quality gate verification.

Checks:
1. UTF-8 without BOM and LF line endings on data files
2. No duplicate (msgctxt, msgid) keys in data/pt_BR.po
3. Placeholder parity (%s/%d/%.1f order & type, {name} set)
4. BBCode tag parity
5. Edge whitespace and newline count parity
6. Valid msgctxt and script occurrences
7. data/patterns.json regex compilation, anchors, and match/no_match test cases
8. Auto-generated patterns compile cleanly
9. Non-idempotent English/PT-BR exact key collision check
10. data/sinks.json structure validation
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import polib

from patterns import PatternSet, add_aar_aliases, expand, runtime_patterns

ROOT = Path(__file__).resolve().parent.parent

PRINTF_RE = re.compile(r"%%|%[-+0]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[scdoxXfv]")
BRACE_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
BBCODE_RE = re.compile(r"\[/?([a-zA-Z_]+)(?:=[^\]]*)?\]")


def extract_placeholders(s: str) -> tuple[list[str], list[str]]:
    pcts = [m.group(0) for m in PRINTF_RE.finditer(s) if m.group(0) != "%%"]
    braces = [m.group(1) for m in BRACE_RE.finditer(s)]
    return pcts, braces


def extract_bbcode_tags(s: str) -> list[str]:
    tags: list[str] = []
    for m in BBCODE_RE.finditer(s):
        raw = m.group(0)
        name = m.group(1).lower()
        tags.append(("/" + name) if raw.startswith("[/") else name)
    return tags


def edge_ws(s: str) -> tuple[str, str]:
    return s[: len(s) - len(s.lstrip())], s[len(s.rstrip()) :]


def check_encoding_and_lf(path: Path, fails: list[str]) -> None:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        fails.append(f"[encoding] {path.relative_to(ROOT)} has UTF-8 BOM")
    if b"\r\n" in raw:
        fails.append(f"[eol] {path.relative_to(ROOT)} has CRLF, expected LF")


def run_verify(root: Path = ROOT, allow_fuzzy: bool = False) -> tuple[list[str], list[str]]:
    fails: list[str] = []
    warns: list[str] = []

    po_path = root / "data" / "pt_BR.po"
    pat_path = root / "data" / "patterns.json"
    sinks_path = root / "data" / "sinks.json"

    for req in (po_path, pat_path, sinks_path):
        if not req.exists():
            fails.append(f"[missing] {req.relative_to(root)}")
    if fails:
        return fails, warns

    for p in (po_path, pat_path, sinks_path):
        check_encoding_and_lf(p, fails)

    po = polib.pofile(str(po_path))
    seen: dict[tuple[str, str], polib.POEntry] = {}
    for e in po:
        if e.obsolete:
            continue
        k = (e.msgctxt or "", e.msgid)
        if k in seen:
            fails.append(f"[duplicate] ctx={k[0]!r} msgid={k[1]!r}")
        seen[k] = e

    exact: dict[str, str] = {}
    for k, e in sorted(seen.items(), key=lambda kv: kv[0][0] == "ui"):
        if e.msgstr and k[0] in ("ui", "script"):
            exact[k[1]] = e.msgstr
    add_aar_aliases(exact)

    empty_count = 0
    for (ctx, msgid), entry in seen.items():
        msgstr = entry.msgstr
        base_ctx, _, ctx_file = ctx.partition(":")
        if base_ctx not in ("ui", "script") or (base_ctx == "ui" and ctx_file):
            fails.append(f"[msgctxt] unsupported ctx={ctx!r}: {msgid!r}")
        elif ctx_file and not any(fp.replace("\\", "/") == ctx_file for fp, _ in entry.occurrences):
            fails.append(f"[msgctxt] file {ctx!r} not in occurrences: {msgid!r}")

        if base_ctx == "script" and not entry.occurrences:
            fails.append(f"[occurrences] script entry missing source file: {msgid!r}")

        if "fuzzy" in entry.flags:
            msg = f"[fuzzy] {msgid!r}"
            (warns if allow_fuzzy else fails).append(msg)

        if not msgstr.strip():
            empty_count += 1
            continue

        if edge_ws(msgid) != edge_ws(msgstr):
            fails.append(f"[ws] edge whitespace mismatch: {msgid!r} -> {msgstr!r}")
        if msgid.count("\n") != msgstr.count("\n"):
            fails.append(f"[nl] newline count mismatch: {msgid!r} -> {msgstr!r}")

        s_pct, s_br = extract_placeholders(msgid)
        d_pct, d_br = extract_placeholders(msgstr)
        if s_pct != d_pct:
            fails.append(f"[printf] {s_pct} != {d_pct}: {msgid!r} -> {msgstr!r}")
        if sorted(s_br) != sorted(d_br):
            fails.append(f"[brace] {s_br} != {d_br}: {msgid!r} -> {msgstr!r}")

        if extract_bbcode_tags(msgid) != extract_bbcode_tags(msgstr):
            fails.append(f"[bbcode] tag mismatch: {msgid!r} -> {msgstr!r}")

        if "$" in msgstr and "$" not in msgid:
            warns.append(f"[dollar] '$' in msgstr skips auto-pattern: {msgid!r} -> {msgstr!r}")

    if empty_count:
        warns.append(f"[untranslated] {empty_count} empty entries")

    # Non-idempotent collision check (if a PT-BR output equals an English key that translates to something else)
    collisions = 0
    for k, v in exact.items():
        if v != k and v in exact and exact[v] != v:
            collisions += 1
            warns.append(f"[collision] {k!r} -> {v!r} collides with English key {v!r} -> {exact[v]!r}")

    # Validate patterns.json + runtime patterns
    raw_pats = json.loads(pat_path.read_text(encoding="utf-8"))
    if not isinstance(raw_pats, list):
        fails.append("[patterns] data/patterns.json must be a JSON array")
        return fails, warns

    all_pats = runtime_patterns(raw_pats, "pt_BR", po)
    pset = PatternSet(all_pats)

    for idx, item in enumerate(raw_pats):
        pid = item.get("id", f"#{idx}")
        rx_s = item.get("regex", "")
        repl = item.get("replace_pt_BR", "")
        if not rx_s.startswith("^") or not rx_s.endswith("$"):
            fails.append(f"[pattern:{pid}] regex must be anchored ^...$: {rx_s!r}")
            continue
        try:
            rx = re.compile(rx_s)
        except re.error as ex:
            fails.append(f"[pattern:{pid}] invalid regex: {ex}")
            continue
        if not repl:
            fails.append(f"[pattern:{pid}] missing replace_pt_BR")
            continue

        tests = item.get("tests") or {}
        for case in tests.get("match") or []:
            inp = case["in"]
            m = rx.search(inp)
            if not m:
                fails.append(f"[pattern:{pid}] match test did not match regex: {inp!r}")
                continue
            out = expand(repl, m, lambda s: pset.resolve(s, exact, 1))
            if not out:
                fails.append(f"[pattern:{pid}] match test expanded to empty ($TN miss?): {inp!r}")
                continue
            if "pt_BR" in case and out != case["pt_BR"]:
                fails.append(f"[pattern:{pid}] expected {case['pt_BR']!r}, got {out!r} for {inp!r}")
        for nm in tests.get("no_match") or []:
            m = rx.search(nm)
            if m:
                out = expand(repl, m, lambda s: pset.resolve(s, exact, 1))
                if out:
                    fails.append(f"[pattern:{pid}] no_match test unexpectedly matched: {nm!r} -> {out!r}")

    # Validate sinks.json structure
    sinks = json.loads(sinks_path.read_text(encoding="utf-8"))
    for k in ("calls", "file_calls", "hooks", "files"):
        if k not in sinks:
            fails.append(f"[sinks] missing key {k!r}")

    return fails, warns


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Defilade PT-BR translation data.")
    ap.add_argument("--allow-fuzzy", action="store_true")
    args = ap.parse_args()
    fails, warns = run_verify(ROOT, allow_fuzzy=args.allow_fuzzy)
    for w in warns[:30]:
        print(f"WARN {w}")
    if len(warns) > 30:
        print(f"... ({len(warns) - 30} more warnings)")
    for f in fails[:50]:
        print(f"FAIL {f}", file=sys.stderr)
    if len(fails) > 50:
        print(f"... ({len(fails) - 50} more failures)", file=sys.stderr)
    if fails:
        print(f"FAILED: {len(fails)} error(s), {len(warns)} warning(s)", file=sys.stderr)
        return 1
    print(f"OK: 0 errors, {len(warns)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
