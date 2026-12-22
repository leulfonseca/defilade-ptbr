#!/usr/bin/env python3
"""
Synthesize Tactical Radio PT-BR voice pack (West + East soldiers) using ElevenLabs v4 + FFmpeg.

Scope:
- 1,026 unique spoken West (`lines`) + East (`east`) tactical radio lines from `data/radio_pt_BR.json`.
- 39 non-verbal cues (screams, breathing, coughs, laughs) and Jimmy lines are omitted so the game
  plays original audio seamlessly via fallback.
- Output files are clean, tightly trimmed, normalized 16 kHz mono Ogg Vorbis clips because Defilade's
  RadioRig already applies real-time 4-stage military radio DSP (RadioMic -> RadioTx -> RadioRx -> RadioSpk).
- Uses a SHA-256 disk cache in `dist/voice_cache/radio/` so interrupted or repeated runs never
  spend duplicate ElevenLabs credits.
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
DIST_DIR = REPO_ROOT / "dist"
CACHE_DIR = DIST_DIR / "voice_cache" / "radio"
OUT_AUDIO_DIR = DIST_DIR / "audio_pt_BR"
OUT_RADIO_DIR = OUT_AUDIO_DIR / "radio"
OUT_CLIPS_DIR = OUT_RADIO_DIR / "clips"
DEFAULT_ZIP_PATH = DIST_DIR / "Defilade_ptBR_Vozes-v0.3.0.zip"

MODEL_ID = "eleven_v4"
LANGUAGE_CODE = "pt"
OUTPUT_FORMAT = "mp3_44100_128"

# Native PT-BR male soldier cast (rate=1.0, vetted for zero Spanish accent)
VOICE_WEST_1 = "sNOgqySaECh2Vh5sDQNY"  # Dantas (30s, medium-deep, slightly raspy sergeant)
VOICE_WEST_2 = "E9a8LlXPNWtyvvSoZzrb"  # Talis (young, medium-low, natural slightly raspy rifleman)
VOICE_EAST_1 = "O1fV5oaTW3cWjIyK8Kxa"  # Felipe (mature, deep, gravelly veteran)
VOICE_EAST_2 = "u4nnk7CtuMd84PLhiRN9"  # Cambero (44yo, mid-range commanding)
VOICE_EAST_HQ = "y3X5crcIDtFawPx7bcNq" # Eliel (existing East HQ voice for continuity)

TARGET_MEAN_DB = -16.5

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


def pick_voice(entry: dict[str, Any]) -> tuple[str, str]:
    """Deterministically assign a native PT-BR soldier voice to each unique radio line."""
    voices = set(entry.get("voices") or [])
    manifests = set(entry.get("manifests") or [])
    en = str(entry.get("en", ""))
    bit = hashlib.md5(en.encode("utf-8")).digest()[0] & 1

    if "east_hq" in voices:
        return VOICE_EAST_HQ, "eliel_ehq"
    if "lines" in manifests:
        return (VOICE_WEST_1, "dantas_w1") if bit == 0 else (VOICE_WEST_2, "talis_w2")
    # East soldiers
    has_s3 = "east_s3" in voices
    has_s12 = ("east_s1" in voices) or ("east_s2" in voices)
    if has_s3 and not has_s12:
        return VOICE_EAST_2, "cambero_e2"
    if has_s12 and not has_s3:
        return VOICE_EAST_1, "felipe_e1"
    return (VOICE_EAST_1, "felipe_e1") if bit == 0 else (VOICE_EAST_2, "cambero_e2")


def build_tts_text(entry: dict[str, Any]) -> str:
    """Smart 1-tag eleven_v4 delivery: clean calm_ack, single expressive tag for combat/orders."""
    pt = str(entry.get("pt_br", "")).strip()
    inton = str(entry.get("intonation", "calm_ack"))
    tags = entry.get("eleven_v4_tags") or []
    if inton == "calm_ack" or not tags:
        return pt
    return f"{tags[0]} {pt}".strip()


def build_jobs() -> tuple[list[dict[str, Any]], dict[str, str]]:
    data = json.loads(RADIO_JSON.read_text(encoding="utf-8"))
    jobs: list[dict[str, Any]] = []
    phrase_to_rel: dict[str, str] = {}

    idx = 0
    for entry in data.get("lines", []):
        if entry.get("is_nonverbal"):
            continue
        manifests = set(entry.get("manifests") or [])
        if "lines" not in manifests and "east" not in manifests:
            continue

        clip_keys: list[str] = []
        for cid in entry.get("clip_ids") or []:
            if cid.startswith("lines:") or cid.startswith("east:"):
                clip_keys.append(cid.split(":", 1)[1])
        if not clip_keys:
            continue

        voice_id, voice_label = pick_voice(entry)
        tts_text = build_tts_text(entry)
        inton = str(entry.get("intonation", "calm_ack"))
        stability = STABILITY_BY_INTONATION.get(inton, 0.50)

        clip_name = f"r_{idx:04d}.ogg"
        rel_path = f"clips/{clip_name}"
        for pk in clip_keys:
            phrase_to_rel[pk] = rel_path

        cache_key = hashlib.sha256(
            json.dumps(
                {
                    "v": 1,
                    "model": MODEL_ID,
                    "lang": LANGUAGE_CODE,
                    "voice": voice_id,
                    "text": tts_text,
                    "stability": stability,
                },
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

        jobs.append(
            {
                "idx": idx,
                "clip_name": clip_name,
                "rel_path": rel_path,
                "cache_key": cache_key,
                "voice_id": voice_id,
                "voice_label": voice_label,
                "text": tts_text,
                "pt_br": str(entry.get("pt_br", "")),
                "en": str(entry.get("en", "")),
                "intonation": inton,
                "stability": stability,
                "phrase_count": len(clip_keys),
            }
        )
        idx += 1

    return jobs, phrase_to_rel


def synthesize_cached(job: dict[str, Any], api_key: str) -> tuple[Path, bool]:
    """Return (mp3_path, was_cache_hit)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    mp3_path = CACHE_DIR / f"{job['cache_key']}.mp3"
    if mp3_path.exists() and mp3_path.stat().st_size > 1000:
        return mp3_path, True

    payload = json.dumps(
        {
            "text": job["text"],
            "model_id": MODEL_ID,
            "language_code": LANGUAGE_CODE,
            "voice_settings": {
                "stability": job["stability"],
                "similarity_boost": 0.78,
            },
        }
    ).encode("utf-8")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{job['voice_id']}?output_format={OUTPUT_FORMAT}"
    last_err: Exception | None = None
    for attempt in range(5):
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read()
            if len(raw) < 500:
                raise RuntimeError(f"Suspiciously small TTS response ({len(raw)} bytes)")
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
            raise RuntimeError(f"HTTP {e.code} for {job['clip_name']}: {body}") from e
        except Exception as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))

    raise RuntimeError(f"Failed TTS for {job['clip_name']} after retries: {last_err}")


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


def process_to_ogg(mp3_path: Path, ogg_path: Path, side: str = "west", force: bool = False) -> float:
    """Apply authentic tactical military comms DSP (calibrated to pair with RadioRig's live buses) and encode 16 kHz mono Ogg Vorbis."""
    if not force and ogg_path.exists() and ogg_path.stat().st_size > 500:
        return 1.0

    mean_db, _ = probe_mean_db_and_dur(mp3_path)
    gain_db = max(-8.0, min(12.0, TARGET_MEAN_DB - mean_db))
    seed = int(hashlib.md5(ogg_path.name.encode("utf-8")).hexdigest()[:8], 16) % 99991

    ogg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_ogg = ogg_path.with_suffix(".tmp.ogg")

    def run_encode(trim: bool) -> float:
        trim_chain = (
            "silenceremove=start_periods=1:start_threshold=-42dB:start_duration=0.01,"
            "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_duration=0.02,areverse,"
            if trim else ""
        )
        if side == "east":
            # Tight gritty VHF military handset (R-168 / R-187 character)
            fc = (
                f"[0:a]aformat=sample_rates=16000:channel_layouts=mono,{trim_chain}"
                f"volume={gain_db:+.2f}dB,"
                "highpass=f=360:poles=2,highpass=f=360:poles=2,"
                "lowpass=f=2550:poles=2,lowpass=f=2550:poles=2,"
                "equalizer=f=220:t=q:w=1.1:g=-12.0,"
                "equalizer=f=640:t=q:w=1.2:g=4.5,"
                "equalizer=f=1750:t=q:w=1.1:g=5.5,"
                "acompressor=threshold=-22dB:ratio=4.8:attack=2:release=45:makeup=5dB,"
                "volume=7.5dB,asoftclip=type=tanh:threshold=0.36:output=1.0,"
                "highpass=f=340:poles=2,lowpass=f=2600:poles=2,"
                "alimiter=limit=-1.8dB:attack=2:release=35:level=false[v];"
                f"anoisesrc=color=white:sample_rate=16000:seed={seed},"
                "highpass=f=350:poles=2,lowpass=f=2550:poles=2,volume=0.022[n];"
                "[v][n]amix=inputs=2:duration=first:normalize=0,"
                "afade=t=in:st=0:d=0.008,volume=-1.5dB,"
                "alimiter=limit=-1.6dB:attack=2:release=35:level=false[out]"
            )
        else:
            # Crisp NATO tactical headset/PRR comms (PRC-148 character)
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
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(mp3_path),
                "-filter_complex",
                fc,
                "-map",
                "[out]",
                "-c:a",
                "libvorbis",
                "-q:a",
                "4",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(tmp_ogg),
            ],
            check=True,
        )
        _, out_dur = probe_mean_db_and_dur(tmp_ogg)
        return out_dur

    dur = run_encode(trim=True)
    if dur < 0.16 or not tmp_ogg.exists() or tmp_ogg.stat().st_size < 400:
        dur = run_encode(trim=False)

    tmp_ogg.replace(ogg_path)
    return dur


def check_quota(api_key: str) -> tuple[int, int]:
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/user/subscription",
        headers={"xi-api-key": api_key},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        sub = json.loads(resp.read().decode("utf-8"))
    used = int(sub.get("character_count", 0))
    limit = int(sub.get("character_limit", 0))
    return used, limit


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
    ap = argparse.ArgumentParser(description="Build Tactical Radio PT-BR voice pack.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force-dsp", action="store_true")
    ap.add_argument("--zip-out", type=Path, default=DEFAULT_ZIP_PATH)
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()

    jobs, phrase_to_rel = build_jobs()
    by_voice: dict[str, int] = {}
    total_chars = 0
    uncached_chars = 0
    cached_count = 0
    for j in jobs:
        by_voice[j["voice_label"]] = by_voice.get(j["voice_label"], 0) + 1
        total_chars += len(j["text"])
        mp3 = CACHE_DIR / f"{j['cache_key']}.mp3"
        if mp3.exists() and mp3.stat().st_size > 1000:
            cached_count += 1
        else:
            uncached_chars += len(j["text"])

    print(f"JOBS: {len(jobs)} unique spoken lines -> {len(phrase_to_rel)} game phrase mappings")
    print(f"VOICES: {by_voice}")
    print(f"CHARS: total={total_chars} cached={cached_count}/{len(jobs)} to_spend={uncached_chars}")

    if args.dry_run:
        return 0

    api_key = get_api_key()
    if uncached_chars > 0 and not api_key:
        print("[ERROR] ELEVENLABS_API_KEY not found.", file=sys.stderr)
        return 1

    if api_key:
        used, limit = check_quota(api_key)
        rem = limit - used
        print(f"QUOTA BEFORE: used={used} limit={limit} remaining={rem}")
        if uncached_chars > rem:
            print(f"[ERROR] Need {uncached_chars} chars but only {rem} remaining!", file=sys.stderr)
            return 1

    OUT_CLIPS_DIR.mkdir(parents=True, exist_ok=True)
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
            ogg_path = OUT_CLIPS_DIR / job["clip_name"]
            side = "east" if job["voice_label"].endswith(("_e1", "_e2", "_ehq")) else "west"
            process_to_ogg(mp3_path, ogg_path, side=side, force=args.force_dsp)
            with lock:
                done += 1
                if was_hit:
                    hits += 1
                else:
                    api_calls += 1
                if done % 50 == 0 or done == len(jobs):
                    dt = time.time() - t0
                    print(
                        f"  [{done:4d}/{len(jobs)}] api={api_calls} cache={hits} errs={len(errors)} ({dt:.1f}s)",
                        flush=True,
                    )
        except Exception as e:
            with lock:
                done += 1
                errors.append(f"{job['clip_name']}: {e}")
                print(f"  [ERR] {job['clip_name']}: {e}", file=sys.stderr, flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(run_one, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()

    if errors:
        print(f"[ERROR] {len(errors)} clips failed:", file=sys.stderr)
        for e in errors[:20]:
            print(" ", e, file=sys.stderr)
        return 1

    # Write runtime phrase -> relative clip index
    index_obj = {
        "schema": 1,
        "clips": len(jobs),
        "phrases": len(phrase_to_rel),
        "map": phrase_to_rel,
    }
    (OUT_RADIO_DIR / "index.json").write_text(
        json.dumps(index_obj, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )
    print(f"[OK] Wrote {OUT_RADIO_DIR / 'index.json'} ({len(phrase_to_rel)} phrase mappings)")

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
