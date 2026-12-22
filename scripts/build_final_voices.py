#!/usr/bin/env python3
"""
Synthesize the final two PT-BR voice layers to reach 100% spoken coverage in Defilade:
1. Jimmy Tactical Radio (`377` unique new lines -> `447` phrase mappings in `radio/index.json`)
2. 3D Battlefield Shouts (`157` spoken lines x 2 factions West+East = `314` dry + `314` wet `.ogg` clips)

Uses SHA-256 disk caching in `dist/voice_cache/` so zero ElevenLabs credits are ever wasted,
and builds the complete unified Voice Pack `dist/Defilade_ptBR_Vozes-v0.4.0.zip`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
RADIO_JSON = DATA_DIR / "radio_pt_BR.json"
SHOUTS_JSON = DATA_DIR / "shouts_pt_BR.json"
DIST_DIR = REPO_ROOT / "dist"
CACHE_DIR = DIST_DIR / "voice_cache" / "final_v4"
OUT_AUDIO_DIR = DIST_DIR / "audio_pt_BR"
OUT_RADIO_DIR = OUT_AUDIO_DIR / "radio"
OUT_RADIO_CLIPS = OUT_RADIO_DIR / "clips"
OUT_SHOUTS_DIR = OUT_AUDIO_DIR / "shouts"
DEFAULT_ZIP_PATH = DIST_DIR / "Defilade_ptBR_Vozes-v0.4.0.zip"

MODEL_ID = "eleven_v4"
LANGUAGE_CODE = "pt"
OUTPUT_FORMAT = "mp3_44100_128"

# Native PT-BR male cast (rate=1.0)
VOICE_JIMMY_1 = "hlq7K86mwNAjLpvQ9uMz"  # Davi (young, deep confident native PT-BR)
VOICE_JIMMY_2 = "E9a8LlXPNWtyvvSoZzrb"  # Talis (young, slightly raspy native PT-BR)
VOICE_WEST_1  = "sNOgqySaECh2Vh5sDQNY"  # Dantas (sargento Oeste)
VOICE_WEST_2  = "E9a8LlXPNWtyvvSoZzrb"  # Talis (fuzileiro Oeste)
VOICE_EAST_1  = "O1fV5oaTW3cWjIyK8Kxa"  # Felipe (veterano Leste)
VOICE_EAST_2  = "u4nnk7CtuMd84PLhiRN9"  # Cambero (comandante Leste)

STABILITY_BY_INTONATION: dict[str, float] = {
    "calm_ack": 0.65,
    "firm_order": 0.55,
    "tactical_report": 0.55,
    "stealth_low": 0.58,
    "relieved_kill": 0.52,
    "casual_banter": 0.52,
    "angry_frustrated": 0.46,
    "exhausted_breathy": 0.46,
    "urgent_combat": 0.42,
    "shouting_danger": 0.30,
    "panicked_medic": 0.30,
}

STABILITY_BY_TAG: dict[str, float] = {
    "[shouting]": 0.30,
    "[panicked]": 0.28,
    "[urgent]": 0.40,
    "[frustrated]": 0.45,
    "[exhausted]": 0.46,
    "[relieved]": 0.50,
    "[firm]": 0.52,
    "[focused]": 0.55,
}

_MEAN_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
_DUR_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def get_api_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key and sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as k:
                key, _ = winreg.QueryValueEx(k, "ELEVENLABS_API_KEY")
                key = str(key).strip()
        except OSError:
            pass
    return key


def check_quota(api_key: str) -> tuple[int, int]:
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/user/subscription",
        headers={"xi-api-key": api_key},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        sub = json.loads(resp.read().decode("utf-8"))
    return int(sub.get("character_count", 0)), int(sub.get("character_limit", 0))


def probe_mean_db_and_dur(path: Path) -> tuple[float, float]:
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    mean_db = -18.0
    m = _MEAN_RE.search(res.stderr)
    if m:
        mean_db = float(m.group(1))
    dur = 1.0
    dm = _DUR_RE.search(res.stderr)
    if dm:
        dur = int(dm.group(1)) * 3600 + int(dm.group(2)) * 60 + float(dm.group(3))
    return mean_db, dur


def build_jobs() -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str]]:
    # Load existing radio index (West + East) so we preserve all 1,850 mappings and add Jimmy
    idx_path = OUT_RADIO_DIR / "index.json"
    existing_map: dict[str, str] = {}
    if idx_path.exists():
        existing_map = json.loads(idx_path.read_text(encoding="utf-8")).get("map", {})

    jobs: list[dict[str, Any]] = []
    jimmy_phrases: dict[str, str] = {}

    # 1. Jimmy radio lines (377 unique new + 13 shared with East -> map all 447 jimmy clip_ids)
    rdata = json.loads(RADIO_JSON.read_text(encoding="utf-8"))
    j_idx = 0
    for entry in rdata.get("lines", []):
        if entry.get("is_nonverbal"):
            continue
        manifests = set(entry.get("manifests") or [])
        if "jimmy" not in manifests:
            continue

        j_keys = [cid.split(":", 1)[1] for cid in (entry.get("clip_ids") or []) if cid.startswith("jimmy:")]
        if not j_keys:
            continue

        # If this exact line was already synthesized for East/West, reuse its existing clip!
        reused_rel = None
        for cid in entry.get("clip_ids") or []:
            if cid.startswith("lines:") or cid.startswith("east:"):
                pk = cid.split(":", 1)[1]
                if pk in existing_map:
                    reused_rel = existing_map[pk]
                    break
        if reused_rel:
            for jk in j_keys:
                jimmy_phrases[jk] = reused_rel
            continue

        pt = str(entry.get("pt_br", "")).strip()
        inton = str(entry.get("intonation", "calm_ack"))
        tags = entry.get("eleven_v4_tags") or []
        tts_text = pt if (inton == "calm_ack" or not tags) else f"{tags[0]} {pt}".strip()
        stability = STABILITY_BY_INTONATION.get(inton, 0.50)

        bit = hashlib.md5(str(entry.get("en", "")).encode("utf-8")).digest()[0] & 1
        voice_id = VOICE_JIMMY_1 if bit == 0 else VOICE_JIMMY_2
        clip_name = f"j_{j_idx:04d}.ogg"
        rel_path = f"clips/{clip_name}"
        for jk in j_keys:
            jimmy_phrases[jk] = rel_path

        cache_key = hashlib.sha256(
            json.dumps(
                {"v": 1, "kind": "radio", "model": MODEL_ID, "lang": LANGUAGE_CODE, "voice": voice_id, "text": tts_text, "stability": stability},
                sort_keys=True, ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

        jobs.append({
            "kind": "jimmy_radio",
            "id": clip_name,
            "cache_key": cache_key,
            "voice_id": voice_id,
            "text": tts_text,
            "stability": stability,
            "out_ogg": OUT_RADIO_CLIPS / clip_name,
        })
        j_idx += 1

    # 2. 3D Battlefield Shouts (157 spoken lines x 2 sides West + East = 314 dry + 314 wet)
    sdata = json.loads(SHOUTS_JSON.read_text(encoding="utf-8"))
    for line_id, info in sorted(sdata["lines"].items()):
        pt = str(info["pt"]).strip()
        tag = str(info.get("tag", "[shouting]")).strip()
        tts_text = f"{tag} {pt}".strip() if tag else pt
        stability = STABILITY_BY_TAG.get(tag, 0.35)
        bit = hashlib.md5(line_id.encode("utf-8")).digest()[0] & 1

        for side, v0, v1 in [
            ("west", VOICE_WEST_1, VOICE_WEST_2),
            ("east", VOICE_EAST_1, VOICE_EAST_2),
        ]:
            voice_id = v0 if bit == 0 else v1
            cache_key = hashlib.sha256(
                json.dumps(
                    {"v": 1, "kind": "shout", "side": side, "model": MODEL_ID, "lang": LANGUAGE_CODE, "voice": voice_id, "text": tts_text, "stability": stability},
                    sort_keys=True, ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()

            jobs.append({
                "kind": "shout",
                "id": f"{side}/{line_id}",
                "side": side,
                "line_id": line_id,
                "cache_key": cache_key,
                "voice_id": voice_id,
                "text": tts_text,
                "stability": stability,
                "out_dry": OUT_SHOUTS_DIR / side / f"{line_id}_dry.ogg",
                "out_wet": OUT_SHOUTS_DIR / side / f"{line_id}_wet.ogg",
            })

    return jobs, existing_map, jimmy_phrases


def synthesize_cached(job: dict[str, Any], api_key: str) -> tuple[Path, bool]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    mp3_path = CACHE_DIR / f"{job['cache_key']}.mp3"
    if mp3_path.exists() and mp3_path.stat().st_size > 1000:
        return mp3_path, True

    payload = json.dumps({
        "text": job["text"],
        "model_id": MODEL_ID,
        "language_code": LANGUAGE_CODE,
        "voice_settings": {"stability": job["stability"], "similarity_boost": 0.78},
    }).encode("utf-8")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{job['voice_id']}?output_format={OUTPUT_FORMAT}"
    last_err: Exception | None = None
    for attempt in range(5):
        req = urllib.request.Request(
            url, data=payload,
            headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read()
            if len(raw) < 500:
                raise RuntimeError(f"Small TTS response ({len(raw)}B)")
            tmp = mp3_path.with_suffix(".tmp")
            tmp.write_bytes(raw)
            tmp.replace(mp3_path)
            return mp3_path, False
        except urllib.error.HTTPError as e:
            last_err = e
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:240]
            except Exception:
                pass
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {e.code} for {job['id']}: {body}") from e
        except Exception as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"TTS failed for {job['id']}: {last_err}")


def encode_radio_ogg(mp3_path: Path, ogg_path: Path, force: bool = False) -> None:
    if not force and ogg_path.exists() and ogg_path.stat().st_size > 500:
        return
    mean_db, _ = probe_mean_db_and_dur(mp3_path)
    gain_db = max(-8.0, min(12.0, -16.5 - mean_db))
    seed = int(hashlib.md5(ogg_path.name.encode("utf-8")).hexdigest()[:8], 16) % 99991
    ogg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = ogg_path.with_suffix(".tmp.ogg")

    def run(trim: bool) -> float:
        trim_chain = (
            "silenceremove=start_periods=1:start_threshold=-42dB:start_duration=0.01,"
            "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_duration=0.02,areverse,"
            if trim else ""
        )
        fc = (
            f"[0:a]aformat=sample_rates=16000:channel_layouts=mono,{trim_chain}"
            f"volume={gain_db:+.2f}dB,"
            "highpass=f=330:poles=2,highpass=f=330:poles=2,"
            "lowpass=f=2850:poles=2,lowpass=f=2850:poles=2,"
            "equalizer=f=210:t=q:w=1.1:g=-11.0,"
            "equalizer=f=1450:t=q:w=1.15:g=4.8,"
            "equalizer=f=2200:t=q:w=1.25:g=3.5,"
            "acompressor=threshold=-22dB:ratio=4.2:attack=2:release=45:makeup=4.5dB,"
            "volume=6.0dB,asoftclip=type=tanh:threshold=0.44:output=1.0,"
            "highpass=f=320:poles=2,lowpass=f=2900:poles=2,"
            "alimiter=limit=-1.8dB:attack=2:release=35:level=false[v];"
            f"anoisesrc=color=white:sample_rate=16000:seed={seed},"
            "highpass=f=330:poles=2,lowpass=f=2850:poles=2,volume=0.014[n];"
            "[v][n]amix=inputs=2:duration=first:normalize=0,"
            "afade=t=in:st=0:d=0.008,volume=-1.5dB,"
            "alimiter=limit=-1.6dB:attack=2:release=35:level=false[out]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mp3_path), "-filter_complex", fc, "-map", "[out]",
            "-c:a", "libvorbis", "-q:a", "4", "-ar", "16000", "-ac", "1", str(tmp),
        ], check=True)
        return probe_mean_db_and_dur(tmp)[1]

    dur = run(trim=True)
    if dur < 0.16 or tmp.stat().st_size < 400:
        run(trim=False)
    tmp.replace(ogg_path)


def encode_shout_pair(mp3_path: Path, dry_ogg: Path, wet_ogg: Path, force: bool = False) -> None:
    if not force and dry_ogg.exists() and dry_ogg.stat().st_size > 500 and wet_ogg.exists() and wet_ogg.stat().st_size > 500:
        return
    mean_db, _ = probe_mean_db_and_dur(mp3_path)
    gain_db = max(-8.0, min(12.0, -15.5 - mean_db))
    dry_ogg.parent.mkdir(parents=True, exist_ok=True)
    tmp_dry = dry_ogg.with_suffix(".tmp.ogg")
    tmp_wet = wet_ogg.with_suffix(".tmp.ogg")

    def run_dry(trim: bool) -> float:
        parts = [
            "aformat=sample_rates=48000:channel_layouts=mono",
            "highpass=f=100:poles=2",
        ]
        if trim:
            parts.extend([
                "silenceremove=start_periods=1:start_threshold=-42dB:start_duration=0.01",
                "areverse",
                "silenceremove=start_periods=1:start_threshold=-42dB:start_duration=0.02",
                "areverse",
            ])
        parts.extend([
            f"volume={gain_db:+.2f}dB",
            "acompressor=threshold=-18dB:ratio=2.5:attack=4:release=60:makeup=2dB",
            "alimiter=limit=-1.2dB:attack=2:release=40:level=false",
            "afade=t=in:st=0:d=0.008",
        ])
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mp3_path), "-af", ",".join(parts),
            "-c:a", "libvorbis", "-q:a", "4", "-ar", "48000", "-ac", "1", str(tmp_dry),
        ], check=True)
        return probe_mean_db_and_dur(tmp_dry)[1]

    dur = run_dry(trim=True)
    if dur < 0.15 or tmp_dry.stat().st_size < 400:
        run_dry(trim=False)
    tmp_dry.replace(dry_ogg)

    # Generate matching 32 kHz mono outdoor open-field wet reflection tail from dry_ogg
    wet_af = (
        "aformat=sample_rates=32000:channel_layouts=mono,"
        "apad=pad_dur=1.4,"
        "highpass=f=180:poles=2,lowpass=f=4200:poles=2,"
        "aecho=0.8:0.85:45|95|165|260|390:0.48|0.36|0.25|0.16|0.09,"
        "aecho=0.8:0.80:73|148|235|340:0.35|0.22|0.12|0.06,"
        "lowpass=f=3200:poles=2,afade=t=in:st=0:d=0.015,"
        "alimiter=limit=-2.0dB:attack=3:release=50:level=false"
    )
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(dry_ogg), "-af", wet_af,
        "-c:a", "libvorbis", "-q:a", "3", "-ar", "32000", "-ac", "1", str(tmp_wet),
    ], check=True)
    tmp_wet.replace(wet_ogg)


def build_combined_zip(zip_path: Path) -> tuple[int, str]:
    files = sorted(p for p in OUT_AUDIO_DIR.rglob("*") if p.is_file())
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for p in files:
            arc = "defilade_ptbr/audio_pt_BR/" + p.relative_to(OUT_AUDIO_DIR).as_posix()
            zf.write(p, arc)
    h = hashlib.sha256()
    with zip_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return len(files), h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Synthesize Jimmy radio + 3D Battlefield Shouts PT-BR.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force-dsp", action="store_true")
    ap.add_argument("--radio-only", action="store_true")
    ap.add_argument("--zip-out", type=Path, default=DEFAULT_ZIP_PATH)
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()

    jobs, existing_map, jimmy_phrases = build_jobs()
    if args.radio_only:
        jobs = [j for j in jobs if j["kind"] == "jimmy_radio"]
    n_jimmy = sum(1 for j in jobs if j["kind"] == "jimmy_radio")
    n_shouts = sum(1 for j in jobs if j["kind"] == "shout")
    ch_jimmy = sum(len(j["text"]) for j in jobs if j["kind"] == "jimmy_radio")
    ch_shouts = sum(len(j["text"]) for j in jobs if j["kind"] == "shout")
    uncached = sum(len(j["text"]) for j in jobs if not (CACHE_DIR / f"{j['cache_key']}.mp3").exists())

    print(f"JIMMY:  {n_jimmy} new clips ({len(jimmy_phrases)} phrase mappings) | tagged_chars={ch_jimmy}")
    print(f"SHOUTS: {n_shouts} clips (dry+wet pairs = {n_shouts*2} .ogg) | tagged_chars={ch_shouts}")
    print(f"TOTAL:  {len(jobs)} TTS jobs | tagged_chars={ch_jimmy + ch_shouts} | uncached_tagged={uncached}")

    if args.dry_run:
        return 0

    api_key = get_api_key()
    if uncached > 0 and not api_key:
        print("[ERROR] ELEVENLABS_API_KEY missing.", file=sys.stderr)
        return 1

    if api_key:
        used, limit = check_quota(api_key)
        rem = limit - used
        print(f"QUOTA BEFORE: used={used} limit={limit} remaining={rem}")
        if uncached > rem:
            print(f"[ERROR] Tagged chars ({uncached}) exceed remaining ({rem})!", file=sys.stderr)
            return 1

    lock = threading.Lock()
    done = 0
    hits = 0
    api_calls = 0
    errors: list[str] = []
    t0 = time.time()

    def run_one(job: dict[str, Any]) -> None:
        nonlocal done, hits, api_calls
        try:
            mp3_path, was_hit = synthesize_cached(job, api_key)
            if job["kind"] == "jimmy_radio":
                encode_radio_ogg(mp3_path, job["out_ogg"], force=args.force_dsp)
            else:
                encode_shout_pair(mp3_path, job["out_dry"], job["out_wet"], force=args.force_dsp)
            with lock:
                done += 1
                if was_hit:
                    hits += 1
                else:
                    api_calls += 1
                if done % 50 == 0 or done == len(jobs):
                    print(f"  [{done:3d}/{len(jobs)}] api={api_calls} cache={hits} errs={len(errors)} ({time.time()-t0:.1f}s)", flush=True)
        except Exception as e:
            with lock:
                done += 1
                errors.append(f"{job['id']}: {e}")
                print(f"  [ERR] {job['id']}: {e}", file=sys.stderr, flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(run_one, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    if errors:
        print(f"[ERROR] {len(errors)} jobs failed:", file=sys.stderr)
        for e in errors[:20]:
            print(" ", e, file=sys.stderr)
        return 1

    # Merge Jimmy into radio/index.json
    merged_map = dict(existing_map)
    merged_map.update(jimmy_phrases)
    total_radio_clips = len(list(OUT_RADIO_CLIPS.glob("*.ogg")))
    (OUT_RADIO_DIR / "index.json").write_text(
        json.dumps({"schema": 1, "clips": total_radio_clips, "phrases": len(merged_map), "map": merged_map}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n",
    )
    print(f"[OK] Updated radio/index.json ({total_radio_clips} clips, {len(merged_map)} phrase mappings)")

    if api_key:
        used, limit = check_quota(api_key)
        print(f"QUOTA AFTER: used={used} limit={limit} remaining={limit - used}")

    if not args.no_zip:
        n_files, sha = build_combined_zip(args.zip_out)
        mb = args.zip_out.stat().st_size / (1024 * 1024)
        print(f"[OK] Built {args.zip_out} ({n_files} files, {mb:.2f} MiB, SHA-256={sha})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
