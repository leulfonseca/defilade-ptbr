"""Build and package Defilade PT-BR mod bundle (Windows x64)."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path

import polib

from patterns import add_aar_aliases, runtime_patterns
from verify import run_verify

ROOT = Path(__file__).resolve().parent.parent
TUTORIAL_JSON = "Assets/Audio/tutorial/tutorial.json"

_TOKEN_RE = re.compile(r"%%|%[-+0]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[scdoxXfv]|\{[a-zA-Z0-9_]+\}|\[/?[a-zA-Z_]+(?:=[^\]]*)?\]")


def _upper_preserving_tokens(s: str) -> str:
    """Uppercase text while preserving printf specifiers, {named} slots, and BBCode tags."""
    out: list[str] = []
    pos = 0
    for m in _TOKEN_RE.finditer(s):
        out.append(s[pos : m.start()].upper())
        out.append(m.group(0))
        pos = m.end()
    out.append(s[pos:].upper())
    return "".join(out)


def inspect_pe_imports_and_marker(dll_path: Path) -> tuple[list[str], bool]:
    data = dll_path.read_bytes()
    has_marker = b"defilade_ptbr_loader_version" in data
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    num_sec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_sz = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dd_off = opt + (112 if magic == 0x20B else 96)
    imp_rva, _ = struct.unpack_from("<II", data, dd_off + 8)

    secs = []
    sec_off = opt + opt_sz
    for i in range(num_sec):
        s = sec_off + i * 40
        vsz, vrva, rsz, rptr = struct.unpack_from("<IIII", data, s + 8)
        secs.append((vrva, max(vsz, rsz), rptr))

    def rva2off(rva: int) -> int | None:
        for vrva, sz, rptr in secs:
            if vrva <= rva < vrva + sz:
                return rptr + (rva - vrva)
        return None

    off = rva2off(imp_rva)
    dlls: list[str] = []
    if off is not None:
        while True:
            fields = struct.unpack_from("<IIIII", data, off)
            if not any(fields):
                break
            noff = rva2off(fields[3])
            if noff is not None:
                end = data.index(b"\x00", noff)
                dlls.append(data[noff:end].decode("ascii", "replace"))
            off += 20
    return dlls, has_marker


def _gdc_rel(path: str) -> str:
    rel = path.replace("\\", "/")
    return rel[:-3] + ".gdc" if rel.endswith(".gd") else rel


def compile_lang_bundle(root: Path, lang: str = "pt_BR") -> tuple[dict, list[dict]]:
    po = polib.pofile(str(root / "data" / f"{lang}.po"))
    ui: dict[str, str] = {}
    tutorial_clips: dict[str, str] = {}
    for e in po:
        if e.obsolete or "fuzzy" in e.flags or not e.msgstr.strip():
            continue
        ctx = e.msgctxt or "ui"
        if ctx == "ui":
            ui[e.msgid] = e.msgstr
            continue
        if ctx.startswith("script:"):
            file = _gdc_rel(ctx[len("script:") :])
            if file == "scripts/ui/language.gdc":
                file = {"LEFT": "time", "LOST": "staff", "SQUAD": "net", "SQUADS": "net"}[e.msgid]
            elif file == "scripts/ui/campaign_base_panel.gdc" and e.msgid == "TRAIN":
                for key in ("cmp_base_train", "cmp_drawer"):
                    ui[key + "\u0004TRAIN"] = e.msgstr
            elif file == "scripts/ui/command_wheel.gdc":
                ui["order\u0004" + e.msgid] = e.msgstr
            ui[file + "\u0004" + e.msgid] = e.msgstr
            continue
        files = set()
        for file_path, line_or_key in e.occurrences:
            rel = file_path.replace("\\", "/")
            files.add(rel)
            if rel == TUTORIAL_JSON:
                m_clip = re.search(r"tutorial_clip:([^\s]+)", e.comment or "")
                if m_clip:
                    tutorial_clips[m_clip.group(1)] = e.msgstr
                elif line_or_key:
                    tutorial_clips[line_or_key] = e.msgstr
        if files == {TUTORIAL_JSON}:
            continue
        ui["script\u0004" + e.msgid] = e.msgstr
        if e.msgid == "TRAIN":
            ui["rail\u0004TRAIN"] = e.msgstr
            ui["cmp_train\u0004TRAIN"] = e.msgstr
        if "scripts/ui/aar_general.gd" in files and e.msgid.isupper() and (" " in e.msgid or e.msgid == "H-HOUR") and "%" not in e.msgid:
            ui.setdefault("scripts/ui/after_action.gdc\u0004" + e.msgid.capitalize(), e.msgstr.capitalize())
        if any(f.startswith("Assets/Campaign/book/") for f in files) and e.msgid.upper() != e.msgid:
            ui.setdefault("script\u0004" + e.msgid.upper(), _upper_preserving_tokens(e.msgstr))

    # Uppercase aliases for strings the game renders via to_upper()
    for k, v in list(ui.items()):
        ctx, sep, mid = k.rpartition("\u0004")
        up = mid.upper()
        if up != mid and not (not sep and "script\u0004" + up in ui):
            ui.setdefault(ctx + sep + up, _upper_preserving_tokens(v))

    add_aar_aliases(ui, "script\u0004", "scripts/ui/after_action.gdc\u0004")
    paused = ui.get("script\u0004%s paused the match")
    if paused and "a player" in ui:
        ui["scripts/ui/chat_box.gdc\u0004a player paused the match"] = paused.replace("%s", ui["a player"])

    raw_pats = json.loads((root / "data" / "patterns.json").read_text(encoding="utf-8"))
    pats = [p.bundle() for p in runtime_patterns(raw_pats, lang, po)]
    sinks = json.loads((root / "data" / "sinks.json").read_text(encoding="utf-8"))
    bundle: dict = {"lang": lang, "ui": ui, "sinks": sinks}
    if tutorial_clips:
        bundle["tutorial_clips"] = tutorial_clips
    return bundle, pats


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Defilade PT-BR mod package.")
    ap.add_argument("--version", default="v0.1.0")
    ap.add_argument("--allow-fuzzy", action="store_true")
    ap.add_argument("--skip-verify", action="store_true")
    args = ap.parse_args()

    if not args.skip_verify:
        fails, warns = run_verify(ROOT, allow_fuzzy=args.allow_fuzzy)
        if fails:
            for f in fails[:40]:
                print(f"FAIL {f}", file=sys.stderr)
            return 1
        print(f"[OK] Verification passed ({len(warns)} warnings)")

    loader_path = ROOT / "dist" / "hid.dll"
    if not loader_path.exists():
        print("[ERROR] dist/hid.dll not found. Run loader\\win\\build_win.bat first.", file=sys.stderr)
        return 1
    deps, has_marker = inspect_pe_imports_and_marker(loader_path)
    if not has_marker:
        print("[ERROR] dist/hid.dll missing defilade_ptbr_loader_version marker.", file=sys.stderr)
        return 1
    if [d.upper() for d in deps] != ["KERNEL32.DLL"]:
        print(f"[ERROR] Unexpected DLL dependencies (only KERNEL32.dll allowed): {deps}", file=sys.stderr)
        return 1
    print("[OK] dist/hid.dll verified (KERNEL32.dll only, marker present)")

    stage = ROOT / "dist" / "win64_stage"
    if stage.exists():
        shutil.rmtree(stage)
    mod_dst = stage / "defilade_ptbr"
    shutil.copytree(ROOT / "mod" / "defilade_ptbr", mod_dst)
    shutil.copy2(loader_path, stage / "hid.dll")
    installer_bat = ROOT / "Instalar_Defilade_PTBR.bat"
    if not installer_bat.exists():
        print("[ERROR] Instalar_Defilade_PTBR.bat not found at repository root.", file=sys.stderr)
        return 1
    shutil.copy2(installer_bat, stage / installer_bat.name)

    bundle, pats = compile_lang_bundle(ROOT, "pt_BR")
    (mod_dst / "messages_pt_BR.json").write_text(
        json.dumps(bundle, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )
    (mod_dst / "patterns_pt_BR.json").write_text(
        json.dumps(pats, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )
    n_script = sum(1 for k in bundle["ui"] if "\u0004" in k)
    n_tut = len(bundle.get("tutorial_clips", {}))
    print(f"[OK] Compiled pt_BR: ui={len(bundle['ui']) - n_script}, script={n_script}, tutorial={n_tut}, patterns={len(pats)}")

    shutil.copy2(ROOT / "LICENSE", mod_dst / "LICENSE")
    (mod_dst / "VERSION").write_text(args.version + "\n", encoding="utf-8", newline="\n")

    zip_name = f"Defilade_ptBR-win64-{args.version}.zip"
    zip_path = ROOT / "dist" / zip_name
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(stage).as_posix())

    digest = sha256_file(zip_path)
    (ROOT / "dist" / "SHA256SUMS.txt").write_text(f"{digest}  {zip_name}\n", encoding="utf-8", newline="\n")
    print(f"[OK] Built {zip_path} ({zip_path.stat().st_size / 1024:.1f} KB)")
    print(f"     SHA-256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
