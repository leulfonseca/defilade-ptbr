"""Assemble data/pt_BR.po from data/defilade.pot and batch translation outputs."""
from __future__ import annotations

import json
from pathlib import Path

import polib

ROOT = Path(__file__).resolve().parent.parent
POT_PATH = ROOT / "data" / "defilade.pot"
PO_OUT = ROOT / "data" / "pt_BR.po"
BATCH_DIR = ROOT / "data" / "pt_BR_batches"

DISAMBIGUATED = {
    ("script:scripts/ui/campaign_base_panel.gd", "TRAIN"): "TREINAR",
    ("script:scripts/ui/command_wheel.gd", "FREE"): "LIVRE",
    ("script:scripts/ui/command_wheel.gd", "HOLD"): "SEGURAR",
    ("script:scripts/ui/language.gd", "LEFT"): "RESTANDO",
    ("script:scripts/ui/language.gd", "LOST"): "PERDIDOS",
    ("script:scripts/ui/language.gd", "SQUAD"): "ESQUADRÃO",
    ("script:scripts/ui/language.gd", "SQUADS"): "ESQUADRÕES",
    ("script:scripts/ui/perf_loads_page.gd", "CLEAR"): "LIMPAR",
    ("script:scripts/ui/royale_pact_panel.gd", "END"): "ENCERRAR",
    ("script:scripts/ui/trench_bar.gd", "FIRE"): "FOGO",
    ("script:scripts/weapons/scope_view.gd", "OVER"): "ACIMA",
}

# Avoid non-idempotent collisions with English keys (OUT->FORA, SET->MONTADO, TEN->DEZ)
# and keep compact HUD/button labels crisp so they fit cleanly inside tactical cards.
OVERRIDES = {
    "OCT": "OUT.",
    "SEP": "SET.",
    "LT": "TEN.",
    "KIA": "ABATIDO",
    "RECALL": "RECOLHER",
    "MOUNT ON TOP": "SUBIR ACIMA",
    "GET OFF": "DESCER",
    "POP SMOKE": "FUMAÇA",
    "DEPLOY ATGM": "MONTAR ATGM",
    "MG TEAM": "EQUIPE MG",
    "AT TEAM": "EQUIPE AT",
    "RECON TEAM": "EQUIPE RECON",
    "RECON SQUAD": "ESQ. RECON",
    "RIFLE SQUAD": "ESQ. FUZILEIROS",
    "MECH SQUAD": "ESQ. MECANIZADO",
    "HEAVY MG": "MG PESADA",
    "COAXIAL MG": "MG COAXIAL",
    "MG %d M": "MG %d M",
    "MAIN BATTLE TANK": "TANQUE PRINCIPAL",
    "GUNSHIP": "HELI. DE ATAQUE",
    "SUPPLY DROP": "CARGA AÉREA",
    "SUPPLY DUMP": "DEP. SUPRIMENTOS",
    "FUEL DEPOT": "DEP. COMBUSTÍVEL",
    "AMMO DUMP": "DEP. MUNIÇÃO",
    "CAMO NET": "REDE CAMUFL.",
    "MINE DROP": "MINAS AÉREAS",
    "TANK TRAPS": "ANTITANQUE",
    "TANK TRENCH": "TRINCH. TANQUE",
    "RALLY POINT": "PONTO DE REUNIÃO",
    "BUILD UP": "ACÚMULO",
    "RECON OUT": "RECON ENVIADO",
    "AIRCREW": "TRIP. AÉREA",
}


def main() -> int:
    translations = json.loads((BATCH_DIR / "translations.json").read_text(encoding="utf-8"))
    verbatim = json.loads((BATCH_DIR / "verbatim.json").read_text(encoding="utf-8"))
    merged = {**verbatim, **translations, **OVERRIDES}

    po = polib.pofile(str(POT_PATH))
    po.metadata["Language"] = "pt_BR"
    po.metadata["Language-Team"] = "Portuguese (Brazil)"
    po.metadata["Plural-Forms"] = "nplurals=2; plural=(n > 1);"

    translated = 0
    missing = 0
    for e in po:
        if e.obsolete:
            continue
        ctx = e.msgctxt or "ui"
        if (ctx, e.msgid) in DISAMBIGUATED:
            e.msgstr = DISAMBIGUATED[(ctx, e.msgid)]
            translated += 1
        elif e.msgid in merged:
            e.msgstr = merged[e.msgid]
            translated += 1
        else:
            e.msgstr = e.msgid
            missing += 1

    text = str(po).replace("\r\n", "\n")
    PO_OUT.write_bytes(text.encode("utf-8"))
    print(f"Wrote {PO_OUT}: {translated} translated, {missing} fallback-to-source (total {len(po)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
