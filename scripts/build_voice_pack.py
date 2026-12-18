#!/usr/bin/env python3
"""
Synthesize the PT-BR voice pack v0.2.0 for Defilade using ElevenLabs v4 + FFmpeg DSP.

Phase 1 scope:
- Tutorial (10 clips): tut_01.ogg .. tut_10.ogg (32 kHz mono briefing-mic DSP) + synced tutorial_pt_BR.json
- West HQ (99 lines x 2 takes x radio/_post = 396 .ogg files, 48 kHz mono VHF military radio DSP)
- East HQ (99 lines x 2 takes x radio/_post = 396 .ogg files, 48 kHz mono VHF military radio DSP)
Total: 406 TTS generations -> 802 DSP-processed .ogg files + 1 tutorial manifest = 803 zip entries.

Uses a SHA-256 disk cache in dist/voice_cache/ so interrupted or repeated runs
never spend duplicate ElevenLabs credits.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import random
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
PO_PATH = DATA_DIR / "pt_BR.po"
EAST_PT_PATH = DATA_DIR / "hq_east_pt_BR.json"
DIST_DIR = REPO_ROOT / "dist"
CACHE_DIR = DIST_DIR / "voice_cache"
OUT_DIR = DIST_DIR / "audio_pt_BR"
DEFAULT_ZIP_PATH = DIST_DIR / "Defilade_ptBR_Vozes-v0.2.0.zip"

MODEL_ID = "eleven_v4"
LANGUAGE_CODE = "pt"
OUTPUT_FORMAT = "mp3_44100_128"

VOICE_TUTORIAL = "acdKA5HckGxoxxvy40dA"  # Nassif (native PT-BR tactical/documentary instructor)
VOICE_WEST_HQ = "onwK4e9ZLuTAKqWW03F9"   # Daniel (authoritative broadcast/command, cached)
VOICE_EAST_HQ = "y3X5crcIDtFawPx7bcNq"   # Eliel (native PT-BR deep gravelly commanding)

TUTORIAL_DELIVERY_PREFIX = "[serious] [calm] "
TUTORIAL_TARGET_RAW_MEAN_DB = -14.5

# Forensic military DSP filtergraphs calibrated against Defilade's original EN assets.
# Each profile uses FFmpeg -filter_complex with -map [out] and libvorbis -q:a 5 -ac 1.
# Both HCxxx_k.ogg (direct radio) and HCxxx_k_post.ogg (command-post speaker) play on
# Godot's unfiltered HqVoice bus, so both receive authentic VHF military radio processing.
DSP_PROFILES: dict[str, dict[str, Any]] = {
    "tutorial": {
        "sample_rate": 32000,
        "channels": 1,
        "vorbis_quality": 5,
        "map": "[out]",
        "filter_complex": (
            "[0:a]aformat=sample_rates=32000:channel_layouts=mono,{pre_gain}"
            "highpass=f=245:poles=2,equalizer=f=185:t=q:w=1.1:g=-16.5,"
            "equalizer=f=520:t=q:w=1.15:g=8.5,equalizer=f=1100:t=q:w=1.2:g=-1.5,"
            "treble=g=-7.5:f=2600:t=q:w=0.6,lowpass=f=11000:poles=2,"
            "acompressor=threshold=-20dB:ratio=2.8:attack=5:release=85:makeup=3dB,"
            "equalizer=f=1600:t=q:w=0.9:g=2.5,volume=3.2dB,"
            "asoftclip=type=tanh:threshold=0.74:output=1.0,"
            "equalizer=f=1600:t=q:w=0.9:g=-2.5,lowpass=f=11500:poles=2,"
            "volume=1.5dB,alimiter=limit=-1.1dB:attack=2:release=50:level=false[v];"
            "anoisesrc=color=pink:sample_rate=32000:seed={seed},"
            "highpass=f=240:poles=2,highpass=f=240:poles=2,lowpass=f=11000:poles=2,"
            "equalizer=f=480:t=q:w=1.0:g=6.0,volume=0.025[n];"
            "[v][n]amix=inputs=2:duration=first:normalize=0,afade=t=in:st=0:d=0.02[out]"
        ),
    },
    "hq_west_radio": {
        "sample_rate": 48000,
        "channels": 1,
        "vorbis_quality": 5,
        "map": "[out]",
        "filter_complex": (
            "[0:a]aformat=sample_rates=48000:channel_layouts=mono,{pre_gain}"
            "volume=2.0dB,highpass=f=240:poles=2,lowpass=f=3600:poles=2,"
            "acompressor=threshold=-24dB:ratio=4.5:attack=3:release=55:makeup=5dB,"
            "equalizer=f=1800:t=q:w=0.9:g=5.5,volume=13.5dB,"
            "asoftclip=type=tanh:threshold=0.28:output=1.0,"
            "equalizer=f=1800:t=q:w=0.9:g=-3.0,"
            "highpass=f=305:poles=2,highpass=f=305:poles=2,"
            "lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,"
            "equalizer=f=185:t=q:w=1.15:g=-15.0,equalizer=f=530:t=q:w=1.15:g=10.5,"
            "equalizer=f=1250:t=q:w=1.25:g=-11.0,equalizer=f=2000:t=q:w=1.35:g=8.5,"
            "alimiter=limit=-1.0dB:attack=2:release=40:level=false[v];"
            "anoisesrc=color=white:sample_rate=48000:seed={seed},"
            "highpass=f=300:poles=2,highpass=f=300:poles=2,"
            "lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,"
            "equalizer=f=550:t=q:w=1.0:g=3.0,volume=0.048[n];"
            "[v][n]amix=inputs=2:duration=first:normalize=0,"
            "afade=t=in:st=0:d=0.015,volume=-3.2dB,"
            "alimiter=limit=-4.7dB:attack=2:release=40:level=false[out]"
        ),
    },
    "hq_west_post": {
        "sample_rate": 48000,
        "channels": 1,
        "vorbis_quality": 5,
        "map": "[out]",
        "filter_complex": (
            "[0:a]aformat=sample_rates=48000:channel_layouts=mono,{pre_gain}"
            "volume=2.0dB,highpass=f=240:poles=2,lowpass=f=3600:poles=2,"
            "acompressor=threshold=-24dB:ratio=4.5:attack=3:release=55:makeup=5dB,"
            "equalizer=f=1800:t=q:w=0.9:g=5.5,volume=13.5dB,"
            "asoftclip=type=tanh:threshold=0.28:output=1.0,"
            "equalizer=f=1800:t=q:w=0.9:g=-3.0,"
            "highpass=f=305:poles=2,highpass=f=305:poles=2,"
            "lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,"
            "equalizer=f=185:t=q:w=1.15:g=-15.0,equalizer=f=530:t=q:w=1.15:g=10.5,"
            "equalizer=f=1250:t=q:w=1.25:g=-11.0,equalizer=f=2000:t=q:w=1.35:g=8.5,"
            "alimiter=limit=-1.0dB:attack=2:release=40:level=false[v];"
            "anoisesrc=color=white:sample_rate=48000:seed={seed},"
            "highpass=f=300:poles=2,highpass=f=300:poles=2,"
            "lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,lowpass=f=2540:poles=2,"
            "equalizer=f=550:t=q:w=1.0:g=3.0,volume=0.056[n];"
            "[v][n]amix=inputs=2:duration=first:normalize=0,"
            "afade=t=in:st=0:d=0.015,apad=pad_dur=0.38,asplit=2[dry][w0];"
            "[w0]aecho=1.0:0.88:11|23|41|67|101|149:0.55|0.42|0.31|0.20|0.11|0.05,"
            "aecho=1.0:0.88:17|37|73|127|197:0.45|0.30|0.17|0.08|0.03,"
            "lowpass=f=2300:poles=2,volume=0.22[wet];"
            "[dry][wet]amix=inputs=2:duration=first:normalize=0,volume=-3.6dB,"
            "alimiter=limit=-4.7dB:attack=2:release=40:level=false[out]"
        ),
    },
    "hq_east_radio": {
        "sample_rate": 48000,
        "channels": 1,
        "vorbis_quality": 5,
        "map": "[out]",
        "filter_complex": (
            "[0:a]aformat=sample_rates=48000:channel_layouts=mono,{pre_gain}"
            "volume=-2.5dB,highpass=f=240:poles=2,lowpass=f=3600:poles=2,"
            "acompressor=threshold=-24dB:ratio=3.2:attack=3:release=55:makeup=5dB,"
            "equalizer=f=1800:t=q:w=0.9:g=6.5,volume=12.5dB,"
            "asoftclip=type=tanh:threshold=0.30:output=1.0,"
            "equalizer=f=1800:t=q:w=0.9:g=-3.5,"
            "highpass=f=275:poles=2,highpass=f=275:poles=2,"
            "lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,"
            "equalizer=f=180:t=q:w=1.15:g=-12.0,equalizer=f=265:t=q:w=1.5:g=6.5,"
            "equalizer=f=400:t=q:w=1.4:g=-4.5,equalizer=f=630:t=q:w=1.1:g=8.0,"
            "equalizer=f=1220:t=q:w=1.3:g=-9.5,equalizer=f=1680:t=q:w=1.35:g=4.5,"
            "alimiter=limit=-1.0dB:attack=2:release=40:level=false[v];"
            "anoisesrc=color=white:sample_rate=48000:seed={seed},"
            "highpass=f=300:poles=2,highpass=f=300:poles=2,"
            "lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,"
            "equalizer=f=550:t=q:w=1.0:g=3.0,volume=0.032[n];"
            "[v][n]amix=inputs=2:duration=first:normalize=0,"
            "afade=t=in:st=0:d=0.015,volume=-2.0dB,"
            "alimiter=limit=-4.7dB:attack=2:release=40:level=false[out]"
        ),
    },
    "hq_east_post": {
        "sample_rate": 48000,
        "channels": 1,
        "vorbis_quality": 5,
        "map": "[out]",
        "filter_complex": (
            "[0:a]aformat=sample_rates=48000:channel_layouts=mono,{pre_gain}"
            "volume=-2.5dB,highpass=f=240:poles=2,lowpass=f=3600:poles=2,"
            "acompressor=threshold=-24dB:ratio=3.2:attack=3:release=55:makeup=5dB,"
            "equalizer=f=1800:t=q:w=0.9:g=6.5,volume=12.5dB,"
            "asoftclip=type=tanh:threshold=0.30:output=1.0,"
            "equalizer=f=1800:t=q:w=0.9:g=-3.5,"
            "highpass=f=275:poles=2,highpass=f=275:poles=2,"
            "lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,"
            "equalizer=f=180:t=q:w=1.15:g=-12.0,equalizer=f=265:t=q:w=1.5:g=6.5,"
            "equalizer=f=400:t=q:w=1.4:g=-4.5,equalizer=f=630:t=q:w=1.1:g=8.0,"
            "equalizer=f=1220:t=q:w=1.3:g=-9.5,equalizer=f=1680:t=q:w=1.35:g=4.5,"
            "alimiter=limit=-1.0dB:attack=2:release=40:level=false[v];"
            "anoisesrc=color=white:sample_rate=48000:seed={seed},"
            "highpass=f=300:poles=2,highpass=f=300:poles=2,"
            "lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,lowpass=f=2760:poles=2,"
            "equalizer=f=550:t=q:w=1.0:g=3.0,volume=0.038[n];"
            "[v][n]amix=inputs=2:duration=first:normalize=0,"
            "afade=t=in:st=0:d=0.015,apad=pad_dur=0.38,asplit=2[dry][w0];"
            "[w0]aecho=1.0:0.88:11|23|41|67|101|149:0.55|0.42|0.31|0.20|0.11|0.05,"
            "aecho=1.0:0.88:17|37|73|127|197:0.45|0.30|0.17|0.08|0.03,"
            "lowpass=f=2300:poles=2,volume=0.22[wet];"
            "[dry][wet]amix=inputs=2:duration=first:normalize=0,volume=-2.4dB,"
            "alimiter=limit=-4.7dB:attack=2:release=40:level=false[out]"
        ),
    },
}

# Original tutorial clip descriptors (from res://Assets/Audio/tutorial/tutorial.json)
TUTORIAL_CLIPS: list[dict[str, Any]] = [
    {
        "file": "tut_01.ogg",
        "orig_duration": 18.0,
        "en": "Welcome back, Commander. Those little soldiers out there duck, dig, panic, drag their mates out of danger, all on their own. You don't aim their rifles. Your job is harder. Keep them armed and pointed the right way. Now let's go.",
        "cues": [
            {"t": 0.27, "target": "none"},
            {"t": 2.54, "target": "world:men"},
            {"t": 10.4, "target": "world:men"},
        ],
    },
    {
        "file": "tut_02.ogg",
        "orig_duration": 14.0,
        "en": "This number is supply. It's your only currency. It buys everything. Bases, buildings, soldiers, tanks. Run out and you're finished. So watch it nervously. Constantly.",
        "cues": [
            {"t": 0.52, "target": "ui:supply"},
        ],
    },
    {
        "file": "tut_03.ogg",
        "orig_duration": 21.0,
        "en": "It all starts with a forward base. Press B, or open the BASE tab and pick a spot. But nothing pops out of the ground. You're putting down pegs and tape, and your men have to walk over and dig by hand. One man with a shovel? Takes forever. A whole section? Much quicker. Send the lads!",
        "cues": [
            {"t": 0.08, "target": "ui:tab_base"},
            {"t": 4.65, "target": "ui:card_fob"},
            {"t": 6.28, "target": "world:base"},
            {"t": 13.71, "target": "world:men"},
            {"t": 19.67, "target": "world:men"},
        ],
    },
    {
        "file": "tut_04.ogg",
        "orig_duration": 17.0,
        "en": "Finish your base and you get two things: a road back to the edge of the map, and a free supply lorry. It drives in, drops its load, watch the number tick up, and heads back for more. That road is your lifeline. Treat it like one.",
        "cues": [
            {"t": 0.59, "target": "world:base"},
            {"t": 3.46, "target": "world:road"},
            {"t": 6.62, "target": "world:lorry"},
            {"t": 9.78, "target": "ui:supply"},
            {"t": 13.22, "target": "world:road"},
        ],
    },
    {
        "file": "tut_05.ogg",
        "orig_duration": 24.0,
        "en": "Want more money? Click a base and buy another lorry. Up to three per base. But lorries can be shot, and a dead lorry loses its whole load. Worse, if the enemy cuts a road or takes a base, everything beyond it goes dark. No lorries, no ammo. So guard your roads, and cut theirs.",
        "cues": [
            {"t": 0.34, "target": "ui:supply"},
            {"t": 1.93, "target": "ui:lorry_button"},
            {"t": 6.54, "target": "world:lorry"},
            {"t": 10.66, "target": "world:road"},
            {"t": 17.07, "target": "ui:supply"},
            {"t": 19.58, "target": "world:road"},
            {"t": 20.95, "target": "ui:radar"},
        ],
    },
    {
        "file": "tut_06.ogg",
        "orig_duration": 19.0,
        "en": "Where you build matters. A base near the objective flags earns far more per load than one hiding at the back. But the further forward you go, the easier you are cut off. Bases can't be crammed together either, and each one costs more than the last. Greed is good... until it isn't.",
        "cues": [
            {"t": 0.22, "target": "world:flags"},
            {"t": 6.02, "target": "world:base"},
            {"t": 7.87, "target": "world:flags"},
            {"t": 11.1, "target": "world:spacing"},
            {"t": 13.81, "target": "ui:card_fob"},
            {"t": 16.13, "target": "none"},
        ],
    },
    {
        "file": "tut_07.ogg",
        "orig_duration": 17.0,
        "en": "The barracks trains infantry. The factory rolls out vehicles. Research unlocks big toys, like tanks and marksmen. And the helipad gets you a Hind gunship, which is exactly as fun as it sounds. Who builds all this? Your men. By hand. Again.",
        "cues": [
            {"t": 1.08, "target": "ui:card_barracks"},
            {"t": 3.59, "target": "ui:card_factory"},
            {"t": 4.93, "target": "ui:card_research"},
            {"t": 9.26, "target": "ui:card_helipad"},
            {"t": 13.39, "target": "world:men"},
        ],
    },
    {
        "file": "tut_08.ogg",
        "orig_duration": 20.0,
        "en": "Ammo is not money, and you never spend it. Your men refill their magazines from the crates at the base, and their lorries keep those crates stocked. You also have an ammo truck. You can bring this to the front line, and it will automatically bring you ammo from the forward operating base closest to it.",
        "cues": [
            {"t": 0.68, "target": "world:crates"},
            {"t": 9.09, "target": "ui:ammo_button"},
            {"t": 11.8, "target": "world:ammo_truck"},
            {"t": 16.7, "target": "world:crates"},
        ],
    },
    {
        "file": "tut_09.ogg",
        "orig_duration": 17.0,
        "en": "See a town? Put your men on the square with no enemy nearby. And as soon as it's yours, every town you hold boosts every delivery you get. Then dig in. The defence tab has trenches, wire, mines and machine guns. Or right-click a house with men selected, and fortify it with sandbags.",
        "cues": [
            {"t": 0.04, "target": "world:town"},
            {"t": 5.38, "target": "ui:town_banner"},
            {"t": 8.22, "target": "ui:tab_def"},
            {"t": 12.61, "target": "world:house"},
        ],
    },
    {
        "file": "tut_10.ogg",
        "orig_duration": 22.0,
        "en": "Lose your final base and you lose the match. An empty base gets captured fast, but when your men are standing on it, nobody's taking it. So never leave home unguarded. Forget something? Hit the question mark any time. Now go build a base, and make the enemy's lorries very, very late. Good luck, Commander.",
        "cues": [
            {"t": 0.37, "target": "world:base"},
            {"t": 6.11, "target": "world:men"},
            {"t": 11.04, "target": "ui:help"},
            {"t": 14.1, "target": "ui:tab_base"},
            {"t": 18.68, "target": "ui:tutorial"},
        ],
    },
]

# Original West HQ lines (from scripts/fx/hq_voice.gdc const WORDS)
WEST_HQ_WORDS: dict[str, str] = {
    "HC001": "All units, advance.",
    "HC002": "All units, attack.",
    "HC003": "Hold your positions.",
    "HC004": "All units, fall back.",
    "HC005": "Regroup at the rally point.",
    "HC006": "Secure the area.",
    "HC007": "Flank them.",
    "HC008": "Cease fire, cease fire.",
    "HC009": "Get ready. We move soon.",
    "HC010": "Good work, all of you.",
    "HC011": "Take that point.",
    "HC012": "Push now, they're breaking.",
    "HC013": "Stay together. Nobody goes in alone.",
    "HC014": "Recon, find out what's there.",
    "HC015": "Armor, move up.",
    "HC016": "Artillery, fire on the marked area.",
    "HC059": "Forward base going up.",
    "HC060": "Forward base established.",
    "HC061": "Our forward base is under attack.",
    "HC062": "We've lost a forward base.",
    "HC063": "Main base under attack.",
    "HC064": "Our main base is lost.",
    "HC065": "That's our last base. Hold it.",
    "HC066": "Enemy base destroyed.",
    "HC067": "Enemy forward base spotted.",
    "HC092": "Manpower is running low.",
    "HC093": "We're out of manpower.",
    "HC124": "We've taken a prisoner.",
    "HC125": "One of ours has been captured.",
    "HC126": "The prisoner talked. Enemy base located.",
    "HC127": "Intel leaked. They know where our base is.",
    "HC128": "Our men are free.",
    "HC129": "Prisoner exchange complete.",
    "HC130": "Enemy wave incoming.",
    "HC131": "Wave cleared.",
    "HC132": "Hold the line.",
    "HC133": "Fall back to the next point.",
    "HC134": "Last point. Hold it.",
    "HC135": "Reserves are running out.",
    "HC136": "Setup time. Dig in.",
    "HC137": "The zone is closing.",
    "HC138": "Get inside the zone.",
    "HC139": "You're outside the zone.",
    "HC140": "A team has been wiped out.",
    "HC141": "Town captured.",
    "HC142": "We have lost the town.",
    "HC143": "We've broken through.",
    "HC144": "The pocket is closed.",
    "HC145": "H-hour. All units, go.",
    "HC146": "The operation is called off.",
    "HC147": "The attack has stalled.",
    "HC148": "The front is holding.",
    "HC149": "Our army is breaking.",
    "HC150": "The war is won.",
    "HC151": "The war is lost.",
    "HC152": "One side is out of the fight.",
    "HC153": "The enemy is taking our forward base.",
    "HC154": "The enemy is taking our main base.",
    "HC155": "Barracks under attack.",
    "HC156": "Factory under attack.",
    "HC157": "Research block under attack.",
    "HC158": "Helipad under attack.",
    "HC159": "Medic tent under attack.",
    "HC160": "Docks under attack.",
    "HC161": "Missile silo under attack.",
    "HC162": "Supply truck under fire.",
    "HC163": "Enemy air strike inbound.",
    "HC164": "Warning. Enemy missile launch detected.",
    "HC174": "Outpost going up.",
    "HC175": "Trench to the outpost is through.",
    "HC176": "Outpost established.",
    "HC177": "Our outpost is under attack.",
    "HC178": "Our outpost is badly damaged.",
    "HC179": "The sandbag block at our outpost is blown open.",
    "HC180": "Our outpost has been destroyed.",
    "HC181": "The enemy is taking our outpost.",
    "HC182": "Outpost held.",
    "HC183": "The enemy has taken our outpost.",
    "HC184": "We've retaken our outpost.",
    "HC185": "Enemy outpost spotted.",
    "HC186": "Taking the enemy outpost.",
    "HC187": "Enemy outpost captured. Their ammo is ours.",
    "HC188": "The captured outpost is cut off. Take its forward base.",
    "HC189": "The captured outpost is linked up.",
    "HC190": "Enemy outpost destroyed.",
    "HC191": "Our outpost is cut off.",
    "HC192": "Our outpost is linked up again.",
    "HC193": "Outpost fully stocked.",
    "HC194": "Outpost ammo is running low.",
    "HC195": "Our outpost is out of ammo.",
    "HC196": "The forward base has no ammo to spare.",
    "HC197": "We've lost a runner.",
    "HC198": "The outpost has no runners left.",
    "HC199": "Runner ready.",
    "HC200": "Medevacs ready.",
    "HC201": "Outpost gun manned.",
    "HC202": "Observer in position.",
    "HC203": "Mortar crew in position.",
    "HC204": "Drone pilot in position.",
}


def parse_po(po_path: Path) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    """Parse data/pt_BR.po into (msgid->msgstr, (msgctxt, msgid)->msgstr)."""
    entries: dict[str, str] = {}
    ctx_entries: dict[tuple[str, str], str] = {}

    def unesc(s: str) -> str:
        return (
            s.replace('\\"', '"')
            .replace("\\n", "\n")
            .replace("\\t", "\t")
            .replace("\\\\", "\\")
        )

    text = po_path.read_text(encoding="utf-8")
    for blk in text.split("\n\n"):
        msgctxt: str | None = None
        msgid: str | None = None
        msgstr: str | None = None
        cur: str | None = None
        for raw_line in blk.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("msgctxt "):
                cur = "ctx"
                msgctxt = unesc(line[8:].strip()[1:-1])
            elif line.startswith("msgid "):
                cur = "id"
                msgid = unesc(line[6:].strip()[1:-1])
            elif line.startswith("msgstr "):
                cur = "str"
                msgstr = unesc(line[7:].strip()[1:-1])
            elif line.startswith('"') and line.endswith('"'):
                part = unesc(line[1:-1])
                if cur == "ctx" and msgctxt is not None:
                    msgctxt += part
                elif cur == "id" and msgid is not None:
                    msgid += part
                elif cur == "str" and msgstr is not None:
                    msgstr += part
        if msgid and msgstr:
            if msgctxt:
                ctx_entries[(msgctxt, msgid)] = msgstr
            if msgid not in entries:
                entries[msgid] = msgstr
    return entries, ctx_entries


def cache_key(
    voice_id: str,
    model_id: str,
    text: str,
    take_index: int,
    with_timestamps: bool,
) -> str:
    payload = json.dumps(
        [voice_id, model_id, text, take_index, with_timestamps],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def elevenlabs_tts(
    api_key: str,
    voice_id: str,
    text: str,
    with_timestamps: bool,
    max_retries: int = 6,
) -> tuple[bytes, dict[str, Any] | None]:
    """Call ElevenLabs TTS endpoint with exponential backoff on 429/5xx."""
    suffix = "/with-timestamps" if with_timestamps else ""
    url = (
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}{suffix}"
        f"?output_format={OUTPUT_FORMAT}"
    )
    body = json.dumps(
        {
            "text": text,
            "model_id": MODEL_ID,
            "language_code": LANGUAGE_CODE,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json" if with_timestamps else "audio/mpeg",
    }

    last_err: Exception | None = None
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                raw = resp.read()
            if with_timestamps:
                parsed = json.loads(raw.decode("utf-8"))
                audio_b64 = parsed.get("audio_base64")
                if not audio_b64:
                    raise RuntimeError("ElevenLabs /with-timestamps response missing audio_base64")
                mp3_bytes = base64.b64decode(audio_b64)
                align = parsed.get("alignment") or parsed.get("normalized_alignment")
                return mp3_bytes, {"alignment": align, "normalized_alignment": parsed.get("normalized_alignment")}
            return raw, None
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {e.code}: {err_body}")
            if e.code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                delay = min(30.0, (1.5 ** attempt) * 1.2 + random.uniform(0.2, 0.8))
                time.sleep(delay)
                continue
            raise last_err
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last_err = e
            if attempt + 1 < max_retries:
                delay = min(30.0, (1.5 ** attempt) * 1.2 + random.uniform(0.2, 0.8))
                time.sleep(delay)
                continue
            raise
    assert last_err is not None
    raise last_err


def get_or_synthesize(
    api_key: str | None,
    voice_id: str,
    text: str,
    take_index: int,
    with_timestamps: bool,
) -> tuple[Path, dict[str, Any] | None, bool]:
    """Return (cached_mp3_path, meta_or_none, was_cache_hit)."""
    ck = cache_key(voice_id, MODEL_ID, text, take_index, with_timestamps)
    mp3_path = CACHE_DIR / f"{ck}.mp3"
    meta_path = CACHE_DIR / f"{ck}.json"

    if mp3_path.exists() and mp3_path.stat().st_size > 256:
        if not with_timestamps:
            return mp3_path, None, True
        if meta_path.exists() and meta_path.stat().st_size > 10:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            return mp3_path, meta, True

    if not api_key:
        raise RuntimeError(
            "ELEVENLABS_API_KEY is not set and audio is not in dist/voice_cache/."
        )

    mp3_bytes, meta = elevenlabs_tts(api_key, voice_id, text, with_timestamps)
    if len(mp3_bytes) < 256:
        raise RuntimeError(f"Suspiciously small MP3 ({len(mp3_bytes)} bytes) for text: {text[:40]!r}")
    atomic_write_bytes(mp3_path, mp3_bytes)
    if with_timestamps:
        atomic_write_text(meta_path, json.dumps(meta or {}, ensure_ascii=False))
    return mp3_path, meta, False


def deterministic_seed(tag: str) -> int:
    """Return a deterministic positive integer seed for per-clip radio static."""
    return int(hashlib.sha256(tag.encode("utf-8")).hexdigest()[:7], 16)


def probe_mean_volume_db(path: Path) -> float | None:
    """Measure mean_volume in dB via FFmpeg volumedetect."""
    cmd = ["ffmpeg", "-v", "info", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr)
    return float(m.group(1)) if m else None


def encode_ogg_from_mp3(
    mp3_path: Path,
    out_ogg: Path,
    profile_name: str,
    seed_tag: str,
    pre_gain_db: float = 0.0,
) -> None:
    """Encode cached MP3 to Ogg Vorbis with a calibrated military DSP filtergraph (atomic write)."""
    profile = DSP_PROFILES[profile_name]
    seed = deterministic_seed(seed_tag)
    pre_gain = f"volume={pre_gain_db:.2f}dB," if abs(pre_gain_db) >= 0.05 else ""
    filter_complex = profile["filter_complex"].format(seed=seed, pre_gain=pre_gain)

    out_ogg.parent.mkdir(parents=True, exist_ok=True)
    tmp_ogg = out_ogg.with_name(f"{out_ogg.stem}.{os.getpid()}.{threading.get_ident()}.tmp.ogg")
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(mp3_path),
        "-filter_complex",
        filter_complex,
        "-map",
        str(profile["map"]),
        "-c:a",
        "libvorbis",
        "-q:a",
        str(profile["vorbis_quality"]),
        "-ar",
        str(profile["sample_rate"]),
        "-ac",
        str(profile["channels"]),
        str(tmp_ogg),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg failed for {out_ogg.name} ({profile_name}): {res.stderr.strip()}")
        os.replace(tmp_ogg, out_ogg)
    finally:
        if tmp_ogg.exists():
            try:
                tmp_ogg.unlink()
            except OSError:
                pass


def probe_duration(path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def alignment_to_words(
    pt_text: str,
    meta: dict[str, Any] | None,
    duration: float,
) -> list[dict[str, Any]]:
    """Convert ElevenLabs character alignment to Defilade words [{w, t, d}]."""
    align = None
    if meta:
        align = meta.get("alignment") or meta.get("normalized_alignment")

    words: list[dict[str, Any]] = []
    if (
        isinstance(align, dict)
        and isinstance(align.get("characters"), list)
        and isinstance(align.get("character_start_times_seconds"), list)
        and isinstance(align.get("character_end_times_seconds"), list)
        and len(align["characters"]) > 0
        and len(align["characters"]) == len(align["character_start_times_seconds"])
        and len(align["characters"]) == len(align["character_end_times_seconds"])
    ):
        chars = align["characters"]
        starts = align["character_start_times_seconds"]
        ends = align["character_end_times_seconds"]

        buf: list[str] = []
        w_start: float | None = None
        w_end: float | None = None
        in_tag = False
        for ch, s, e in zip(chars, starts, ends):
            c = str(ch)
            if c == "[":
                if buf and w_start is not None and w_end is not None:
                    words.append({
                        "w": "".join(buf),
                        "t": round(max(0.0, float(w_start)), 2),
                        "d": round(max(float(w_end) - float(w_start), 0.06), 2),
                    })
                    buf = []
                    w_start = None
                    w_end = None
                in_tag = True
                continue
            if in_tag:
                if c == "]":
                    in_tag = False
                continue
            if c.isspace():
                if buf and w_start is not None and w_end is not None:
                    words.append({
                        "w": "".join(buf),
                        "t": round(max(0.0, float(w_start)), 2),
                        "d": round(max(float(w_end) - float(w_start), 0.06), 2),
                    })
                    buf = []
                    w_start = None
                    w_end = None
            else:
                if w_start is None:
                    w_start = float(s)
                w_end = float(e)
                buf.append(c)
        if buf and w_start is not None and w_end is not None:
            words.append({
                "w": "".join(buf),
                "t": round(max(0.0, float(w_start)), 2),
                "d": round(max(float(w_end) - float(w_start), 0.06), 2),
            })

    if not words:
        # Proportional fallback if alignment is absent
        clean_pt = re.sub(r"\[[^\]]*\]", " ", pt_text)
        tokens = clean_pt.split()
        total_chars = max(1, sum(len(tok) for tok in tokens))
        cursor = 0.1
        usable = max(0.5, duration - 0.2)
        for tok in tokens:
            d = usable * (len(tok) / total_chars)
            words.append({"w": tok, "t": round(cursor, 2), "d": round(max(d, 0.06), 2)})
            cursor += d

    # Clamp monotonic starts within duration
    prev_t = 0.0
    for w in words:
        t = max(prev_t, min(float(w["t"]), max(0.0, duration - 0.06)))
        d = max(0.06, min(float(w["d"]), max(0.06, duration - t)))
        w["t"] = round(t, 2)
        w["d"] = round(d, 2)
        prev_t = w["t"]
    return words


def build_chunks(words: list[dict[str, Any]], max_words: int = 12) -> list[list[int]]:
    """Group word indices into natural subtitle chunks matching Defilade's style."""
    sentences: list[list[int]] = []
    cur: list[int] = []
    for idx, w in enumerate(words):
        cur.append(idx)
        token = str(w["w"]).rstrip('"\')»')
        if token.endswith((".", "!", "?", ":")):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)

    chunks: list[list[int]] = []
    for sent in sentences:
        if len(sent) <= max_words:
            chunks.append(sent)
            continue
        # Split long sentence cleanly at commas near the middle or <= max_words
        remaining = list(sent)
        while len(remaining) > max_words:
            target = min(max_words, max(6, len(remaining) // 2))
            # Search for comma break in [4 .. max_words-1] closest to target
            comma_positions = [
                pos + 1
                for pos in range(3, min(len(remaining), max_words))
                if str(words[remaining[pos]]["w"]).endswith((",", ";", "—", "-"))
            ]
            if comma_positions:
                split_at = min(comma_positions, key=lambda p: abs(p - target))
            else:
                split_at = target
            chunks.append(remaining[:split_at])
            remaining = remaining[split_at:]
        if remaining:
            chunks.append(remaining)
    return chunks


def rescale_cues(
    orig_cues: list[dict[str, Any]],
    orig_dur: float,
    new_dur: float,
) -> list[dict[str, Any]]:
    scale = new_dur / orig_dur if orig_dur > 0 else 1.0
    out: list[dict[str, Any]] = []
    for cue in orig_cues:
        t = round(float(cue["t"]) * scale, 2)
        t = max(0.0, min(t, round(max(0.0, new_dur - 0.05), 2)))
        out.append({"t": t, "target": str(cue["target"])})
    return out


def fetch_subscription(api_key: str) -> dict[str, Any] | None:
    try:
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/user/subscription",
            headers={"xi-api-key": api_key},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def package_voice_zip(out_dir: Path, zip_path: Path) -> tuple[int, int, str]:
    """Package dist/audio_pt_BR/ into defilade_ptbr/audio_pt_BR/... zip atomically."""
    files = sorted(p for p in out_dir.rglob("*") if p.is_file())
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = zip_path.with_name(f"{zip_path.name}.{os.getpid()}.tmp")
    try:
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for f in files:
                arcname = f"defilade_ptbr/audio_pt_BR/{f.relative_to(out_dir).as_posix()}"
                zf.write(f, arcname=arcname)
        os.replace(tmp_zip, zip_path)
    finally:
        if tmp_zip.exists():
            try:
                tmp_zip.unlink()
            except OSError:
                pass
    data = zip_path.read_bytes()
    return len(files), len(data), hashlib.sha256(data).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Defilade PT-BR voice pack.")
    ap.add_argument(
        "--only",
        choices=("all", "tutorial", "west", "east"),
        default="all",
        help="Subset to build (default: all)",
    )
    ap.add_argument("--workers", type=int, default=3, help="Max concurrent TTS workers (default: 3)")
    ap.add_argument("--limit", type=int, default=0, help="Optional cap on tasks (for testing)")
    ap.add_argument("--dry-run", action="store_true", help="Show counts and cache status without calling API")
    ap.add_argument(
        "--zip-out",
        default=str(DEFAULT_ZIP_PATH),
        help=f"Output voice pack zip path (default: {DEFAULT_ZIP_PATH})",
    )
    ap.add_argument("--no-zip", action="store_true", help="Skip packaging the output zip archive")
    args = ap.parse_args()

    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip() or None
    entries, ctx_entries = parse_po(PO_PATH)
    east_pt: dict[str, str] = json.loads(EAST_PT_PATH.read_text(encoding="utf-8"))

    # Resolve all texts upfront and assert 100% translation coverage
    tut_jobs: list[dict[str, Any]] = []
    for clip in TUTORIAL_CLIPS:
        pt = entries.get(clip["en"])
        if not pt:
            raise SystemExit(f"Missing PT-BR tutorial translation in {PO_PATH} for {clip['file']}")
        tut_jobs.append({**clip, "pt": pt, "tts_text": f"{TUTORIAL_DELIVERY_PREFIX}{pt}"})

    west_jobs: list[dict[str, Any]] = []
    for hid in sorted(WEST_HQ_WORDS.keys()):
        en = WEST_HQ_WORDS[hid]
        pt = ctx_entries.get(("scripts/fx/hq_voice.gdc", en)) or entries.get(en)
        if not pt:
            raise SystemExit(f"Missing PT-BR West HQ translation in {PO_PATH} for {hid}: {en}")
        for take in (1, 2):
            west_jobs.append({"hid": hid, "take": take, "pt": pt, "stem": f"{hid}_{take}"})

    east_jobs: list[dict[str, Any]] = []
    for hid in sorted(WEST_HQ_WORDS.keys()):
        for take in (1, 2):
            key = f"{hid}_{take}"
            pt = east_pt.get(key)
            if not pt:
                raise SystemExit(f"Missing PT-BR East HQ translation in {EAST_PT_PATH} for {key}")
            east_jobs.append({"hid": hid, "take": take, "pt": pt, "stem": key})

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    run_tut = args.only in ("all", "tutorial")
    run_west = args.only in ("all", "west")
    run_east = args.only in ("all", "east")

    if args.dry_run:
        tut_chars = sum(len(j["tts_text"]) for j in tut_jobs) if run_tut else 0
        west_chars = sum(len(j["pt"]) for j in west_jobs) if run_west else 0
        east_chars = sum(len(j["pt"]) for j in east_jobs) if run_east else 0
        print(
            f"[dry-run] tutorial={len(tut_jobs) if run_tut else 0} ({tut_chars} chars), "
            f"west={len(west_jobs) if run_west else 0} ({west_chars} chars), "
            f"east={len(east_jobs) if run_east else 0} ({east_chars} chars), "
            f"total_chars={tut_chars + west_chars + east_chars}"
        )
        return 0

    sub_before = fetch_subscription(api_key) if api_key else None
    if sub_before:
        rem_b = sub_before.get("character_limit", 0) - sub_before.get("character_count", 0)
        print(f"[elevenlabs] Starting credits: used={sub_before.get('character_count')} / limit={sub_before.get('character_limit')} (remaining={rem_b})")

    stats_lock = threading.Lock()
    stats = {"api_calls": 0, "cache_hits": 0, "chars_billed": 0}
    t0 = time.time()

    # 1. Tutorial clips (10 clips with timestamps)
    if run_tut:
        selected_tut = tut_jobs[: args.limit] if args.limit > 0 else tut_jobs
        tut_out_dir = OUT_DIR / "tutorial"
        tut_out_dir.mkdir(parents=True, exist_ok=True)

        def process_tut(job: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            mp3_path, meta, hit = get_or_synthesize(
                api_key=api_key,
                voice_id=VOICE_TUTORIAL,
                text=job["tts_text"],
                take_index=1,
                with_timestamps=True,
            )
            raw_mean = probe_mean_volume_db(mp3_path)
            pre_gain_db = (
                max(0.0, min(14.0, TUTORIAL_TARGET_RAW_MEAN_DB - raw_mean))
                if raw_mean is not None
                else 0.0
            )
            out_ogg = tut_out_dir / job["file"]
            encode_ogg_from_mp3(
                mp3_path,
                out_ogg,
                profile_name="tutorial",
                seed_tag=f"tutorial:{job['file']}",
                pre_gain_db=pre_gain_db,
            )
            dur = round(probe_duration(out_ogg), 2)
            words = alignment_to_words(job["pt"], meta, dur)
            chunks = build_chunks(words)
            cues = rescale_cues(job["cues"], float(job["orig_duration"]), dur)
            clip_obj = {
                "file": job["file"],
                "duration": dur,
                "words": words,
                "chunks": chunks,
                "cues": cues,
            }
            with stats_lock:
                if hit:
                    stats["cache_hits"] += 1
                else:
                    stats["api_calls"] += 1
                    stats["chars_billed"] += len(job["tts_text"])
            tag = "cache" if hit else "api"
            print(
                f"[tutorial] {job['file']} ({tag}) dur={dur:.2f}s gain=+{pre_gain_db:.1f}dB "
                f"words={len(words)} chunks={len(chunks)} cues={len(cues)}",
                flush=True,
            )
            return job["file"], clip_obj

        results_map: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [pool.submit(process_tut, j) for j in selected_tut]
            for fut in as_completed(futs):
                fname, clip_obj = fut.result()
                results_map[fname] = clip_obj

        if len(results_map) == len(TUTORIAL_CLIPS):
            ordered_clips = [results_map[c["file"]] for c in TUTORIAL_CLIPS]
            tut_json_path = tut_out_dir / "tutorial_pt_BR.json"
            atomic_write_text(
                tut_json_path,
                json.dumps({"clips": ordered_clips}, ensure_ascii=False, indent=1) + "\n",
            )
            print(f"[tutorial] Wrote {tut_json_path} ({len(ordered_clips)} clips)", flush=True)

    # 2. HQ helper
    def run_hq_batch(
        label: str,
        voice_id: str,
        jobs: list[dict[str, Any]],
        subdir: str,
        radio_profile: str,
        post_profile: str,
    ) -> None:
        selected = jobs[: args.limit] if args.limit > 0 else jobs
        hq_dir = OUT_DIR / "hq" / subdir
        hq_dir.mkdir(parents=True, exist_ok=True)
        total = len(selected)
        done_count = 0
        batch_hits = 0
        batch_api = 0

        def process_hq(job: dict[str, Any]) -> tuple[str, bool]:
            mp3_path, _, hit = get_or_synthesize(
                api_key=api_key,
                voice_id=voice_id,
                text=job["pt"],
                take_index=job["take"],
                with_timestamps=False,
            )
            radio_ogg = hq_dir / f"{job['stem']}.ogg"
            post_ogg = hq_dir / f"{job['stem']}_post.ogg"
            encode_ogg_from_mp3(
                mp3_path,
                radio_ogg,
                profile_name=radio_profile,
                seed_tag=f"{label}:{job['stem']}:radio",
            )
            encode_ogg_from_mp3(
                mp3_path,
                post_ogg,
                profile_name=post_profile,
                seed_tag=f"{label}:{job['stem']}:post",
            )
            with stats_lock:
                if hit:
                    stats["cache_hits"] += 1
                else:
                    stats["api_calls"] += 1
                    stats["chars_billed"] += len(job["pt"])
            return job["stem"], hit

        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [pool.submit(process_hq, j) for j in selected]
            for fut in as_completed(futs):
                stem, hit = fut.result()
                done_count += 1
                if hit:
                    batch_hits += 1
                else:
                    batch_api += 1
                if done_count % 25 == 0 or done_count == total:
                    print(
                        f"[{label}] {done_count}/{total} takes done (last={stem}, {'cache' if hit else 'api'})",
                        flush=True,
                    )
        print(f"[{label}] summary: cache_hits={batch_hits}/{total} api_calls={batch_api}/{total}", flush=True)

    if run_west:
        run_hq_batch("hq/west", VOICE_WEST_HQ, west_jobs, "west", "hq_west_radio", "hq_west_post")
    if run_east:
        run_hq_batch("hq/east", VOICE_EAST_HQ, east_jobs, "east", "hq_east_radio", "hq_east_post")

    if args.only == "all" and args.limit == 0 and not args.no_zip:
        zip_path = Path(args.zip_out)
        n_files, n_bytes, sha = package_voice_zip(OUT_DIR, zip_path)
        print(
            f"[zip] Wrote {zip_path} ({n_files} files, {n_bytes:,} bytes, sha256={sha})",
            flush=True,
        )

    elapsed = time.time() - t0
    print(
        f"[done] elapsed={elapsed:.1f}s api_calls={stats['api_calls']} "
        f"cache_hits={stats['cache_hits']} chars_sent={stats['chars_billed']}",
        flush=True,
    )

    sub_after = fetch_subscription(api_key) if api_key else None
    if sub_after:
        rem_a = sub_after.get("character_limit", 0) - sub_after.get("character_count", 0)
        delta = (
            sub_after.get("character_count", 0) - sub_before.get("character_count", 0)
            if sub_before
            else 0
        )
        print(
            f"[elevenlabs] Ending credits: used={sub_after.get('character_count')} / "
            f"limit={sub_after.get('character_limit')} (remaining={rem_a}, session_delta={delta})",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
