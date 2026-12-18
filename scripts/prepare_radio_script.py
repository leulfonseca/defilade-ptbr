#!/usr/bin/env python3
"""
Extract, translate, analyze intonation, and annotate ALL tactical radio lines
for Defilade PT-BR using ElevenLabs v4 inline expressive audio tags.

Zero ElevenLabs API credits are spent by this script.

Inputs:
  - Dumped radio manifests (`lines__lines.json`, `lines__east.json`, `lines__jimmy.json`)
    via `--dump-dir` (or automatically via `--probe` running headless Defilade.exe)
  - `data/pt_BR.po` (reuses existing West radio translations, polished for spoken TTS)
  - `data/hq_east_pt_BR.json` (reuses existing East HQ translations)

Outputs:
  - `data/radio_pt_BR.json` (UTF-8 JSON with full summary, intonation profiles, and 1,442 unique lines)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import polib

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
PO_PATH = DATA_DIR / "pt_BR.po"
HQ_EAST_PATH = DATA_DIR / "hq_east_pt_BR.json"
OUT_PATH = DATA_DIR / "radio_pt_BR.json"

DEFAULT_GAME_DIR = Path(r"D:\Games\Steam\steamapps\common\Defilade")

# ---------------------------------------------------------------------------
# Intonation Profiles (normalized delivery taxonomy for ElevenLabs v4)
# ---------------------------------------------------------------------------
INTONATION_PROFILES: dict[str, dict[str, Any]] = {
    "calm_ack": {
        "description": "Routine radio confirmations, unit ready checks, greetings, ranks, composed status.",
        "default_tags": ["[calm]"],
        "stability_hint": 0.65,
    },
    "firm_order": {
        "description": "Authoritative tactical commands, HQ directives, crew fire orders, CQB/prisoner control.",
        "default_tags": ["[firm]"],
        "stability_hint": 0.55,
    },
    "tactical_report": {
        "description": "Focused field reports: reloading, ammo/fuel status, clearing rooms, repairs, spotting.",
        "default_tags": ["[focused]"],
        "stability_hint": 0.55,
    },
    "urgent_combat": {
        "description": "Active firefight callouts: contact, flanking, covering fire, armor/sniper/RPG spotted.",
        "default_tags": ["[urgent]"],
        "stability_hint": 0.42,
    },
    "shouting_danger": {
        "description": "Extreme immediate danger: incoming grenades/artillery/drones, burning vehicle, mayday, close ambush.",
        "default_tags": ["[shouting]", "[urgent]"],
        "stability_hint": 0.30,
    },
    "panicked_medic": {
        "description": "Wounded in pain, man down, calling/treating casualties, buddy killed, desperate surrender.",
        "default_tags": ["[panicked]", "[urgent]"],
        "stability_hint": 0.28,
    },
    "stealth_low": {
        "description": "Hushed alertness, hearing suspicious noises, quiet watch, low-voice reconnaissance.",
        "default_tags": ["[whispering]", "[tense]"],
        "stability_hint": 0.60,
    },
    "relieved_kill": {
        "description": "Target/armor eliminated, great shot praise, victory, survived close call, patched up.",
        "default_tags": ["[relieved]"],
        "stability_hint": 0.50,
    },
    "angry_frustrated": {
        "description": "Annoyed spam responses, impossible/blocked orders, jammed weapon, losses, cold/heat complaints.",
        "default_tags": ["[frustrated]"],
        "stability_hint": 0.45,
    },
    "casual_banter": {
        "description": "Squadmate idle chatter, questions, lighthearted replies, friendly banter.",
        "default_tags": ["[casual]"],
        "stability_hint": 0.58,
    },
    "exhausted_breathy": {
        "description": "Non-verbal vocalizations & physical cues: breathing, coughing, groans, grunts, screams, laughs, sighs.",
        "default_tags": ["[breathy]", "[exhausted]"],
        "stability_hint": 0.25,
    },
}

# ---------------------------------------------------------------------------
# Non-verbal cues: map exact EN text -> (pt_br subtitle, eleven_v4_tags, eleven_v4_text)
# These NEVER read stage directions aloud (no "(RESPIRANDO)", no "RESPIRAÇÃO EXAUSTA")!
# ---------------------------------------------------------------------------
NONVERBAL_CUES: dict[str, tuple[str, list[str], str]] = {
    "(battle cry)": ("Grito de guerra", ["[shouting]", "[fierce]"], "[shouting] [fierce] Aaaah!"),
    "(breathing)": ("Respiração ofegante", ["[breathing heavily]"], "[breathing heavily] Hah... hah..."),
    "(coughs)": ("Tosse", ["[coughs]"], "[coughs]"),
    "(cries out)": ("Grito de dor", ["[groans]", "[in pain]"], "[groans] [in pain] Aaaah!"),
    "(dying)": ("Gemido agonizante", ["[groans]", "[weakly]"], "[groans] [weakly] Uuugh... aah..."),
    "(effort)": ("Esforço físico", ["[grunts]"], "[grunts] Hngh!"),
    "(gasps)": ("Arfar surpreso", ["[gasps]"], "[gasps]"),
    "(groans)": ("Gemido de dor", ["[groans]", "[in pain]"], "[groans] [in pain] Uuugh..."),
    "(laughs)": ("Risada", ["[chuckles]"], "[chuckles]"),
    "(laughs, nervous)": ("Risada nervosa", ["[nervous laugh]"], "[nervous laugh] Heh... heh..."),
    "(laughs, short)": ("Riso curto", ["[chuckles]"], "[chuckles] Heh."),
    "(screams)": ("Grito", ["[screams]"], "[screams] Aaaaah!"),
    "(sighs)": ("Suspiro", ["[sighs]"], "[sighs]"),
    "(sings about his leg)": (
        "Ai, minha perna... levaram minha perna...",
        ["[singing]", "[exhausted]"],
        "[groans] [singing] Ai, minha perna... acertaram minha perna...",
    ),
    "(struggling)": ("Esforço intenso", ["[grunts]", "[strained]"], "[grunts] [strained] Hngh... agh!"),
    "Annoyed": ("Argh...", ["[frustrated]", "[groans]"], "[frustrated] [groans] Argh..."),
    "Attention Cough": ("Pigarro de atenção", ["[clears throat]"], "[clears throat]"),
    "Battle Cry": ("Aaaah!", ["[shouting]", "[fierce]"], "[shouting] [fierce] Aaaaah!"),
    "Breathing Deep Breath": ("Respiração profunda", ["[deep breath]"], "[deep breath]"),
    "Breathing Exhausted": ("Respiração exausta", ["[breathing heavily]", "[exhausted]"], "[breathing heavily] [exhausted] Hah... hah..."),
    "Breathing Exhausted Loop": ("Respiração exausta contínua", ["[breathing heavily]", "[exhausted]"], "[breathing heavily] [exhausted] Hah... hah... hah..."),
    "Breathing Running": ("Respiração correndo", ["[panting]"], "[panting] Hah... hah..."),
    "Breathing Running Loop": ("Respiração correndo contínua", ["[panting]"], "[panting] Hah... hah... hah..."),
    "Choking": ("Engasgo", ["[coughs]", "[gasping]"], "[coughs] [gasping] Agh..."),
    "Coughing Long": ("Tosse longa", ["[coughs]"], "[coughs] [coughs]"),
    "Coughing Short": ("Tosse curta", ["[coughs]"], "[coughs]"),
    "Death": ("Gemido mortal", ["[groans]", "[weakly]"], "[groans] [weakly] Aaaah... ugh..."),
    "Effort": ("Esforço", ["[grunts]"], "[grunts] Hngh!"),
    "Exhale": ("Exalação", ["[exhales]"], "[exhales]"),
    "Hmmm": ("Hmmm...", ["[thoughtful]"], "[thoughtful] Hmmm..."),
    "Jumping": ("Impulso de salto", ["[grunts]"], "[grunts] Hup!"),
    "Laughter": ("Risada", ["[laughs]"], "[laughs]"),
    "Lifting": ("Esforço levantando", ["[grunts]", "[strained]"], "[grunts] [strained] Hngh!"),
    "Pain": ("Aaaah!", ["[groans]", "[in pain]"], "[groans] [in pain] Aaaah!"),
    "Scream": ("Aaaaah!", ["[screams]"], "[screams] Aaaaah!"),
    "Sharp Pain": ("Agh!", ["[gasps]", "[in pain]"], "[gasps] [in pain] Agh!"),
    "Sigh": ("Suspiro", ["[sighs]"], "[sighs]"),
    "Surprised": ("Arfar surpreso", ["[gasps]"], "[gasps]"),
    "Thinking": ("Hmmm...", ["[thoughtful]"], "[thoughtful] Hmmm..."),
}

# ---------------------------------------------------------------------------
# Context fixes & TTS polish overrides for lines already in data/pt_BR.po
# (fixes UI homonyms like Clear->LIMPAR, Going up->EM CONSTRUÇÃO, etc.)
# ---------------------------------------------------------------------------
PO_POLISH_OVERRIDES: dict[str, str] = {
    "Aaah That Hurts": "Aaaah, isso dói!",
    "Aaah The Pain": "Aaaah, que dor!",
    "Air!": "Aeronave!",
    "Back! Back!": "Recua! Recua!",
    "Backblast clear!": "Retaguarda livre!",
    "Behind us.": "Atrás de nós!",
    "Bounding!": "Avançando por lanços!",
    "Breach": "Romper!",
    "Charge": "À carga!",
    "Charge!": "À carga!",
    "Clear": "Limpo!",
    "Clear.": "Limpo.",
    "Cover!": "Cobertura!",
    "Dismount!": "Desembarcar!",
    "Down!": "Abaixem-se!",
    "Drop!": "Bombas soltas!",
    "Easy": "Moleza!",
    "Empty!": "Vazio!",
    "Fall Back Fall Back": "Recuem! Recuem!",
    "Fire In The Hole": "Atenção, explosão!",
    "Fire in the hole!": "Atenção, explosão!",
    "Forward!": "Avançar!",
    "Freeze": "Parado!",
    "Freeze!": "Parado!",
    "Get Down": "Abaixem-se!",
    "Go": "Vai!",
    "Go Go Go": "Vai, vai, vai!",
    "Going down.": "Descendo.",
    "Going up.": "Subindo.",
    "Grenade.": "Granada!",
    "Hang On I Got You": "Aguenta aí, eu te seguro!",
    "He's in!": "Ele tá dentro!",
    "I Cant Lose Him": "Não consigo despistá-lo!",
    "I Need Support A S A P": "Preciso de apoio imediato!",
    "Im Coming For You": "Estou indo te buscar!",
    "Incoming!": "Fogo a caminho!",
    "Incoming.": "Fogo a caminho!",
    "Launch.": "Lançamento!",
    "Lock And Load": "Carregar e preparar!",
    "Mayday Mayday": "Mayday! Mayday!",
    "Medic": "Médico!",
    "Medic.": "Médico!",
    "Missile away!": "Míssil lançado!",
    "Mortar!": "Morteiro!",
    "Mount!": "Embarcar!",
    "Move": "Mexam-se!",
    "Move Out": "Avancem!",
    "Noooooo": "Nãããão!",
    "On the move!": "Em movimento!",
    "Oorah": "Hurra!",
    "Over.": "Câmbio.",
    "Reload": "Recarregando!",
    "Rocket man!": "Lança-foguetes!",
    "Smoke!": "Fumaça!",
    "Sniper": "Sniper!",
    "Sniper.": "Sniper!",
    "Status": "Situação?",
    "Tank!": "Tanque!",
    "Throwing grenade!": "Lançando granada!",
    "Tripwire.": "Armadilha de fio!",
    "Under fire.": "Sob fogo!",
    "Victory!": "Vitória!",
    "Wait": "Espera!",
    "Weapons Hot": "Armas liberadas!",
    "Working.": "Engajando.",
    "Wounded.": "Ferido!",
}

# ---------------------------------------------------------------------------
# All 713 new PT-BR translations (east.json, jimmy.json, and 12 lines.json entries)
# Every single entry crafted for natural, punchy Brazilian Portuguese military comms.
# ---------------------------------------------------------------------------
NEW_TRANSLATIONS: dict[str, str] = {
    "(sighs) Going.": "Indo.",
    "A bit closer and...": "Mais um pouco e já era...",
    "A little more! Heave!": "Mais um pouco! Puxa!",
    "AT back is clear!": "Retaguarda do AT livre!",
    "About time.": "Já era hora.",
    "After me!": "Atrás de mim!",
    "Again? Fine, we go.": "De novo? Tá bom, vamos lá.",
    "Ah, stoppage.": "Ah, pane na arma.",
    "Air defense is working!": "Defesa antiaérea atuando!",
    "Air raid.": "Ataque aéreo!",
    "Air target.": "Alvo aéreo.",
    "Alive... I'm fine.": "Tô vivo... tô bem.",
    "Alive?": "Tá vivo?",
    "All here? Forward!": "Todos aqui? Avançar!",
    "All is normal.": "Tudo normal.",
    "Almost there.": "Quase lá.",
    "Already going.": "Já estou indo.",
    "Already working.": "Já estamos engajando.",
    "Alright! He's in!": "Beleza! Ele tá dentro!",
    "Alright, alright, I am going.": "Tá bom, tá bom, já tô indo.",
    "Ammo here.": "Munição aqui.",
    "Ammunition is empty, going to fill up.": "Munição zerada, indo reabastecer.",
    "Ammunition is gone.": "Acabou a munição.",
    "Ammunition running out.": "Munição acabando.",
    "Ammunition spent, going to rearm.": "Munição esgotada, voltando para rearmar.",
    "And heave!": "E puxa!",
    "Answer them!": "Devolvam o fogo!",
    "Anyone got a mag?": "Alguém tem um carregador?",
    "Applying tourniquet!": "Aplicando torniquete!",
    "Are those ours? Do not shoot!": "São dos nossos? Não atirem!",
    "Are you good?": "Você tá bem?",
    "Area clear.": "Área limpa.",
    "Armor piercing, at the tank!": "Perfurante, no tanque!",
    "Armor!": "Blindado!",
    "Armor, armor.": "Blindado, blindado.",
    "Armored car on the line.": "Carro blindado na escuta.",
    "Artillery is hitting us.": "A artilharia tá caindo em cima de nós!",
    "Ascending.": "Subindo.",
    "Assault group in place!": "Grupo de assalto em posição!",
    "Assault group, left!": "Grupo de assalto, esquerda!",
    "Assault group, right!": "Grupo de assalto, direita!",
    "At the window!": "Na janela!",
    "BMP on the line.": "BMP na escuta.",
    "BTR on the line.": "BTR na escuta.",
    "Back in the area.": "De volta na área.",
    "Back! Get back!": "Pra trás! Recuem!",
    "Back! Pull back!": "Pra trás! Recuar!",
    "Back, back!": "Recua, recua!",
    "Beautiful!": "Belo disparo!",
    "Behind me, clear!": "Atrás de mim, livre!",
    "Bird over us.": "Aeronave sobre nós.",
    "Bird!": "Aeronave!",
    "Bleeding stopped.": "Sangramento estancado.",
    "Blue on Blue!": "Fogo amigo!",
    "Born lucky.": "Nasci com sorte.",
    "Breaking contact.": "Rompendo contato.",
    "Bridge layer on the line.": "Lança-ponte na escuta.",
    "Building clear.": "Prédio limpo.",
    "CQC.": "Combate aproximado.",
    "Call it off! We go back!": "Cancela! Voltamos!",
    "Cannot drive through here.": "Não dá pra passar por aqui.",
    "Cargo on the way.": "Carga a caminho.",
    "Catch the rope!": "Pega a corda!",
    "Cease fire now.": "Cessar fogo agora.",
    "Cease fire! Friendlies!": "Cessar fogo! Aliados!",
    "Changing magazine!": "Trocando carregador!",
    "Changing mags.": "Trocando carregador.",
    "Charge is set.": "Carga armada.",
    "Check fire! Friendlies!": "Segurem o fogo! Aliados!",
    "Clean!": "Limpo!",
    "Clean, further!": "Limpo, sigam!",
    "Clear. Next one.": "Limpo. Próximo.",
    "Clear. Next phase.": "Limpo. Próxima etapa.",
    "Clear. Next.": "Limpo. Próximo.",
    "Clearing mines.": "Desarmando minas.",
    "Climbing on top.": "Subindo em cima.",
    "Close fight!": "Combate de perto!",
    "Closing in.": "Fechando distância.",
    "Come on on me!": "Venham comigo!",
    "Come on! Keep pulling!": "Vamos! Continua puxando!",
    "Come on! Move! Friendly's are free!": "Vamos! Mexam-se! Os aliados estão livres!",
    "Come on! Stay with me now!": "Vamos! Fica comigo agora!",
    "Come on, come on!": "Vamos, vamos!",
    "Coming in to land.": "Aproximando para pouso.",
    "Coming through.": "Dá passagem.",
    "Coming to you.": "Indo até vocês.",
    "Congratulations.": "Parabéns.",
    "Consolidating here.": "Consolidando posição aqui.",
    "Contact, behind.": "Contato, retaguarda.",
    "Contact, front.": "Contato, frente.",
    "Contact, left.": "Contato, esquerda.",
    "Contact, right.": "Contato, direita.",
    "Contact, they are in the houses.": "Contato, estão nas casas.",
    "Contact, they are in the trench.": "Contato, estão na trincheira.",
    "Contact, tree line.": "Contato, linha de árvores.",
    "Cover him! Get him out!": "Cubram ele! Tirem ele daí!",
    "Cover us! We pull him out!": "Cubram a gente! Vamos puxar ele!",
    "Crew is ready.": "Tripulação pronta.",
    "Descending. Descending.": "Descendo. Descendo.",
    "Did You Hear Something 1?": "Você ouviu alguma coisa?",
    "Did You Hear Something 2?": "Você ouviu alguma coisa?",
    "Did You Hear That 1?": "Você ouviu isso?",
    "Did You Hear That 2?": "Você ouviu isso?",
    "Dismount off the vic!": "Desembarquem do veículo!",
    "Do not move!": "Não se mexa!",
    "Do not shoot!": "Não atire!",
    "Doc. Get over here.": "Médico! Vem pra cá!",
    "Doc. I need you here.": "Médico! Preciso de você aqui!",
    "Doc. Over here.": "Médico! Aqui!",
    "Don't go to sleep!": "Não dorme!",
    "Don't leave me.": "Não me deixa aqui.",
    "Don't let them lift their heads!": "Não deixem eles levantarem a cabeça!",
    "Don't shoot me!": "Não atira em mim!",
    "Done here, moving on.": "Pronto aqui, seguindo.",
    "Done, it is burning.": "Feito, tá pegando fogo.",
    "Down, grenade!": "Ao chão, granada!",
    "Down, quick!": "Abaixa, rápido!",
    "Driver, forward.": "Motorista, avante.",
    "Drone above us!": "Drone em cima de nós!",
    "Drone above!": "Drone acima!",
    "Drone, engaging.": "Drone, engajando.",
    "Drop it! Drop your weapon!": "Larga! Larga a arma!",
    "Drop it! Drop your weapons!": "Larguem! Larguem as armas!",
    "Drop the weapon now!": "Larga a arma agora!",
    "Enemy air raid.": "Ataque aéreo inimigo!",
    "Enemy air.": "Aeronave inimiga!",
    "Enemy aircraft.": "Aeronave inimiga.",
    "Enemy armor is bearing down on us!": "Blindado inimigo vindo pra cima de nós!",
    "Enemy armor!": "Blindado inimigo!",
    "Enemy arti!": "Artilharia inimiga!",
    "Enemy bird.": "Aeronave inimiga.",
    "Enemy box.": "Blindado inimigo.",
    "Enemy chopper.": "Helicóptero inimigo.",
    "Enemy contact!": "Contato inimigo!",
    "Enemy drone!": "Drone inimigo!",
    "Enemy front.": "Inimigo à frente.",
    "Enemy gem seed!": "Inimigo com RPG!",
    "Enemy helicopter.": "Helicóptero inimigo.",
    "Enemy helo.": "Helicóptero inimigo!",
    "Enemy in front!": "Inimigo à frente!",
    "Enemy infantry, coming at us.": "Infantaria inimiga vindo pra cima.",
    "Enemy is coming at you.": "Inimigo indo na direção de vocês.",
    "Enemy marksman!": "Atirador de elite inimigo!",
    "Enemy mines. Wait.": "Minas inimigas. Esperem.",
    "Enemy movement. Next, treeline over.": "Movimento inimigo. Naquela linha de árvores, câmbio.",
    "Enemy sharpshot!": "Atirador inimigo!",
    "Enemy sniper!": "Sniper inimigo!",
    "Enemy tank!": "Tanque inimigo!",
    "Enemy tank.": "Tanque inimigo.",
    "Enemy to the rear.": "Inimigo na retaguarda.",
    "Enemy's right there.": "O inimigo tá bem ali.",
    "Enemy, window.": "Inimigo, janela.",
    "Engaging the air target.": "Engajando o alvo aéreo.",
    "Engine is warm, waiting.": "Motor aquecido, aguardando.",
    "Enough! I'm done!": "Chega! Eu desisto!",
    "Everybody out, lads!": "Todo mundo pra fora, rapaziada!",
    "Everyone is whole, moving on.": "Todos inteiros, seguindo em frente.",
    "Excavator on the line.": "Escavadeira na escuta.",
    "FPV overhead!": "Drone FPV em cima!",
    "FPV!": "FPV!",
    "Fan out!": "Espalhem-se!",
    "Few shells left.": "Poucos projéteis restantes.",
    "Finally.": "Finalmente.",
    "Fire on him!": "Fogo nele!",
    "Fire until dry. Use your bayonets if you have to.": "Atirem até secar! Usem baionetas se precisar!",
    "Fire! Putting it out!": "Fogo! Apagando o incêndio!",
    "Flaking left!": "Flanqueando pela esquerda!",
    "Flaking right!": "Flanqueando pela direita!",
    "Flash.": "Clarão!",
    "Forward! Forward!": "Avante! Avante!",
    "Forward. Fire at will.": "Avante. Fogo à vontade.",
    "Frag out.": "Granada lançada!",
    "Frag that room.": "Joga granada naquela sala.",
    "Frag the room.": "Granada na sala.",
    "Freezing cold.": "Frio de rachar.",
    "Friendlies! Check your fire!": "Aliados! Segurem o fogo!",
    "Friendly KIA.": "Aliado abatido.",
    "Friendly down.": "Aliado caído.",
    "Friendly's broken out! Let's move!": "Os aliados escaparam! Vamos!",
    "Friendly's egressing! Covering fire!": "Aliados saindo! Fogo de cobertura!",
    "Friendly's gone.": "Perdemos um aliado.",
    "From behind!": "Pelas costas!",
    "From the left!": "Pela esquerda!",
    "From the right!": "Pela direita!",
    "From where?!": "De onde?!",
    "Fuel is low.": "Combustível baixo.",
    "Fuel's low.": "Combustível no fim.",
    "Full ammunition load.": "Carga completa de munição.",
    "Full load ready.": "Carga completa pronta.",
    "Gather here!": "Reúnam-se aqui!",
    "Get a hold of that rope!": "Segura essa corda!",
    "Get down! Get down!": "Abaixem-se! Abaixem-se!",
    "Get down. Get down. Get down. Get down.": "Abaixa! Abaixa! Abaixa! Abaixa!",
    "Get in the trench.": "Entrem na trincheira!",
    "Get on your knees!": "De joelhos!",
    "Get out the victor!": "Saiam do veículo!",
    "Get this guy off me!": "Tira esse cara de cima de mim!",
    "Get up and return fire.": "Levantem e revidem o fogo!",
    "Get up and return fire. Return fire.": "Levantem e revidem o fogo! Revidem o fogo!",
    "Get your hands up!": "Mãos ao alto!",
    "Give me some cover!": "Me dá cobertura!",
    "Give them cover while they exfil!": "Deem cobertura enquanto eles saem!",
    "Go ahead, I hear you.": "Prossiga, na escuta.",
    "Go i got you!": "Vai, eu te cubro!",
    "Go i've got you!": "Vai, tô te cobrindo!",
    "Go now i got you!": "Vai agora, eu te cubro!",
    "Go, I've got them!": "Vai, eu seguro eles!",
    "Go, go, go.": "Vai, vai, vai!",
    "Go, go, let's go.": "Vai, vai, vamos lá!",
    "Going down a floor.": "Descendo um andar.",
    "Going forward, breaking through.": "Avançando, rompendo a linha.",
    "Going to him.": "Indo até ele.",
    "Going to the area.": "Seguindo para a área.",
    "Going up a floor.": "Subindo um andar.",
    "Good hit, it is done.": "Bom impacto, já era.",
    "Good hit.": "Belo acerto.",
    "Good lad!": "Bom garoto!",
    "Good luck out there.": "Boa sorte lá fora.",
    "Good shooting!": "Belo tiro!",
    "Got him, he is done.": "Peguei, ele já era.",
    "Grad on the line.": "Grad na escuta.",
    "Great Work Sargent": "Ótimo trabalho, sargento!",
    "Great shot, mate!": "Belo tiro, parceiro!",
    "Grenade in the room!": "Granada na sala!",
    "Grenade, get down!": "Granada, abaixem-se!",
    "Grenade, lie down!": "Granada, ao chão!",
    "Grenade, take cover!": "Granada, cobertura!",
    "Gunner, fire!": "Artilheiro, fogo!",
    "Gunner, infantry, machine gun!": "Artilheiro, infantaria, metralhadora!",
    "Gunner, target, carrier!": "Artilheiro, alvo, blindado!",
    "Gunner, target, tank!": "Artilheiro, alvo, tanque!",
    "HEAT round, at the carrier!": "Munição anticarro, no blindado!",
    "Half of us are left.": "Só sobrou metade de nós.",
    "Hand to hand.": "Corpo a corpo!",
    "Hands behind the head!": "Mãos atrás da cabeça!",
    "Hang tight! I'm coming against you, mate!": "Aguenta firme! Tô indo te buscar, parceiro!",
    "He's dead!": "Ele morreu!",
    "He's done!": "Já era pra ele!",
    "He's down and gone.": "Ele caiu... já era.",
    "He's gone.": "Ele se foi.",
    "He's in! He's safe!": "Ele tá dentro! Tá seguro!",
    "He's right there.": "Ele tá bem ali!",
    "Heavy machine gun, at the infantry, fire!": "Metralhadora pesada, na infantaria, fogo!",
    "Help me. Please.": "Me ajuda. Por favor.",
    "Hey! Hey! Stay awake! Stay with me!": "Ei! Ei! Fica acordado! Fica comigo!",
    "High explosive, at the house!": "Alto explosivo, na casa!",
    "Hind on the line, listening.": "Hind na escuta, pode falar.",
    "Hit the dirt!": "Ao chão!",
    "Hit, going down!": "Atingido, estamos caindo!",
    "Hit. Target destroyed.": "Acerto. Alvo destruído.",
    "Hold here!": "Segurem aqui!",
    "Hold it down! Apply pressure!": "Segura firme! Faz pressão!",
    "Hold on! I'm coming!": "Aguenta aí! Tô indo!",
    "Hold on! I'm on my way!": "Aguenta aí! Tô a caminho!",
    "Hold on! You've got to stay with me! Squeeze my hand!": "Aguenta firme! Você tem que ficar comigo! Aperta minha mão!",
    "Hold on, lads!": "Aguentem firme, rapaziada!",
    "Hold on, we are coming to help.": "Aguenta aí, estamos indo ajudar.",
    "Hold this position!": "Mantenham esta posição!",
    "Hold, I'm coming!": "Aguenta, tô indo!",
    "Holding the point.": "Mantendo o ponto.",
    "Holding the position.": "Mantendo a posição.",
    "Holding, no losses.": "Mantendo, sem baixas.",
    "Hostile armor!": "Blindado hostil!",
    "Hostile drone!": "Drone hostil!",
    "Hostile tank!": "Tanque hostil!",
    "Hostiles in front of us.": "Hostis à nossa frente.",
    "Hostiles in that treeline.": "Hostis naquela linha de árvores.",
    "How Are You 1?": "Como você está?",
    "How Are You 2?": "Como você está?",
    "How Is It Going 1?": "Como estão as coisas?",
    "How Is It Going 2?": "Como estão as coisas?",
    "How are you holding up?": "Como você tá aguentando?",
    "Hundred millimeter, high explosive, at the house!": "Cem milímetros, alto explosivo, na casa!",
    "I am fine.": "Estou bem.",
    "I am hit!": "Fui atingido!",
    "I can't get up.": "Não consigo levantar.",
    "I can't move.": "Não consigo me mexer.",
    "I can't move. Why can't I move?": "Não consigo me mexer. Por que não consigo me mexer?!",
    "I could sleep.": "Eu bem que dormia agora.",
    "I do not know myself.": "Nem eu mesmo sei.",
    "I give up! I surrender!": "Eu desisto! Eu me rendo!",
    "I got a stoppage.": "Minha arma travou.",
    "I got him!": "Peguei ele!",
    "I have a wife and children!": "Eu tenho esposa e filhos!",
    "I have kids at home! Don't do it!": "Eu tenho filhos em casa! Não faz isso!",
    "I have no weapon!": "Estou sem arma!",
    "I hit him.": "Acertei ele.",
    "I need a fresh mag.": "Preciso de um carregador novo.",
    "I need a fresh mag. I need a fresh mag. I need a fresh mag. Anyone got a magazine?": "Preciso de carregador! Preciso de carregador! Alguém tem um carregador sobrando?!",
    "I need some cover!": "Preciso de cobertura!",
    "I owe you.": "Te devo essa.",
    "I said it was a bad idea.": "Eu disse que era má ideia.",
    "I see the enemy, working.": "Avistei o inimigo, engajando.",
    "I see the target. Working.": "Alvo à vista. Engajando.",
    "I take command. Follow me.": "Assumo o comando. Sigam-me.",
    "I want to go home.": "Eu quero ir pra casa.",
    "I will live.": "Eu vou sobreviver.",
    "I will not let you down.": "Não vou decepcionar.",
    "I'll bandage it myself!": "Eu mesmo faço o curativo!",
    "I'll bring more, lads.": "Vou trazer mais, rapaziada.",
    "I'm alright! I'm patching myself up!": "Tô bem! Tô fazendo o curativo!",
    "I'm bleeding out here!": "Tô sangrando muito aqui!",
    "I'm bleeding out! Help me stop the bleeding!": "Tô perdendo muito sangue! Me ajuda a estancar!",
    "I'm bounding!": "Avançando por lanços!",
    "I'm flaking left!": "Flanqueando pela esquerda!",
    "I'm flaking the right!": "Flanqueando pela direita!",
    "I'm good! I'm better now! I'm patching!": "Tô bem! Já tô melhor! Tô fazendo o curativo!",
    "I'm hit.": "Fui atingido.",
    "I'm hit. I'm hit.": "Fui atingido! Fui atingido!",
    "I'm hit. I've been hit.": "Fui atingido! Me acertaram!",
    "I'm hit. I've been lit up. I've been hit.": "Fui atingido! Me metralharam! Fui atingido!",
    "I'm holding you!": "Tô te segurando!",
    "I'm moving in.": "Estou entrando.",
    "I'm moving!": "Estou me movendo!",
    "I'm not a combatant! I'm not armed!": "Não sou combatente! Não tô armado!",
    "I'm not armed! I'm unarmed!": "Não tô armado! Tô desarmado!",
    "I'm okay! I'm patching myself!": "Tô bem! Tô me enfaixando!",
    "I'm on my last mag.": "Tô no último carregador.",
    "I'm out of rounds.": "Acabou minha munição.",
    "I'm out.": "Tô sem munição.",
    "I'm reloading.": "Estou recarregando.",
    "I'm taking fire!": "Estou levando fogo!",
    "I'm throwing a frag over.": "Lançando granada!",
    "I'm under fire!": "Estou sob fogo!",
    "I'm wounded.": "Estou ferido.",
    "I've got a jam.": "Minha arma emperrou.",
    "I've got a tourniquet! This is going to hurt a bit, mate!": "Tô com o torniquete! Isso vai doer um pouco, parceiro!",
    "I've got you! I'm here! I'm here now!": "Te peguei! Tô aqui! Já tô aqui!",
    "I've got you! I've got you!": "Tô contigo! Tô contigo!",
    "Impossible, commander.": "Impossível, comandante.",
    "Incoming mortars!": "Morteiros chegando!",
    "Into the trench.": "Pra trincheira!",
    "Into the vehicles!": "Para os veículos!",
    "Is that all of 'em?": "Foram todos?",
    "Is that all you've got?": "É só isso que vocês têm?",
    "Is that all?": "É só isso?",
    "Is that friendly?": "Aquilo é aliado?",
    "Is that ours?!": "Aquilo é nosso?!",
    "Is that us?": "Somos nós ali?",
    "It caught me!": "Me acertou!",
    "It is the job.": "Faz parte do serviço.",
    "It will blow now!": "Vai explodir agora!",
    "It's jammed.": "Emperrou.",
    "It's raining mortars!": "Tá chovendo morteiro!",
    "Junior Lieutenant.": "Segundo-tenente.",
    "Junior Sergeant.": "Terceiro-sargento.",
    "Keep the pressure on that wound!": "Mantém a pressão no ferimento!",
    "Keep their heads down.": "Mantenham a cabeça deles baixa.",
    "Keep them pinned.": "Mantenham eles presos.",
    "Kneel!": "Ajoelhe-se!",
    "Kub on the line.": "Kub na escuta.",
    "Lance Corporal.": "Anspeçada.",
    "Landing.": "Pousando.",
    "Last mag.": "Último carregador.",
    "Last magazine!": "Último carregador!",
    "Launch at me! Flares!": "Disparo contra mim! Flares!",
    "Launch! The load is gone.": "Disparo! Salva completa!",
    "Launching missile.": "Lançando míssil.",
    "Launching the missile.": "Lançando o míssil.",
    "Leave the vehicle!": "Abandonem o veículo!",
    "Leaving, they will find us now.": "Saindo daqui, vão nos localizar agora.",
    "Left side, left side.": "Lado esquerdo, lado esquerdo.",
    "Left, left side!": "Esquerda, lado esquerdo!",
    "Left, they're on the left.": "Esquerda, estão à esquerda.",
    "Let loose on that target.": "Descarga total naquele alvo.",
    "Let's go.": "Vamos lá.",
    "Let's move!": "Vamos, mexam-se!",
    "Listen to me! I need you to press harder! Alright?": "Me escuta! Preciso que aperte mais forte! Tá entendendo?!",
    "Listening, commander.": "Na escuta, comandante.",
    "Listening, over.": "Na escuta, câmbio.",
    "Listening.": "Na escuta.",
    "Load fired.": "Salva disparada.",
    "Loading in.": "Embarcando.",
    "Long night.": "Noite longa.",
    "Look at me! Don't sleep!": "Olha pra mim! Não dorme!",
    "Look out, he's right there.": "Cuidado, ele tá bem ali!",
    "MT-LB on the line.": "MT-LB na escuta.",
    "Machine gun, work them!": "Metralhadora, manda brasa neles!",
    "Make up your mind already.": "Decida-se logo.",
    "Make way. Coming through.": "Abram caminho. Passando.",
    "Man wounded!": "Homem ferido!",
    "Mate. Don't just leave me here.": "Parceiro... não me deixa aqui.",
    "Medic here!": "Médico aqui!",
    "Medic, I'm going.": "Sou médico, estou indo.",
    "Mines are laid.": "Minas plantadas.",
    "Minus one!": "Menos um!",
    "Minus one.": "Menos um.",
    "Missile ready to launch.": "Míssil pronto para lançamento.",
    "Missile, at the tank!": "Míssil, no tanque!",
    "Mom! Mom!": "Mãe! Mãe!",
    "Mom! Mom! Help!": "Mãe! Mãe! Socorro!",
    "Mom! Mom! Help! Please!": "Mãe! Mãe! Socorro! Por favor!",
    "Mortar on the house, now.": "Morteiro naquela casa, agora!",
    "Mortar on us.": "Morteiro em cima de nós!",
    "Mount up let's get moving!": "Embarquem, vamos rodar!",
    "Move! Keep walking!": "Anda! Continua andando!",
    "Movement in the treeline.": "Movimento na linha de árvores.",
    "Movement in the trees!": "Movimento nas árvores!",
    "Movement, treeline.": "Movimento, árvores.",
    "Moving around to their right!": "Contornando pela direita deles!",
    "Moving down a floor.": "Descendo um andar.",
    "Moving in.": "Entrando.",
    "Moving out.": "Partindo.",
    "Moving there.": "Indo pra lá.",
    "Moving to their left!": "Contornando pela esquerda deles!",
    "Moving up a floor.": "Subindo um andar.",
    "Moving, eyes open.": "Em movimento, olhos abertos.",
    "Mushroom.": "Nuvem cogumelo!",
    "My ammo is spent.": "Minha munição acabou.",
    "My arm.": "Meu braço!",
    "My arm. They've got the arm.": "Meu braço! Acertaram meu braço!",
    "My children wait for me!": "Meus filhos me esperam!",
    "My ears are ringing.": "Meus ouvidos tão zumbindo.",
    "My ears.": "Meus ouvidos!",
    "My ears. I can't think.": "Meus ouvidos... não consigo pensar!",
    "My feet are falling off.": "Meus pés tão congelando.",
    "My hearing's munted.": "Minha audição foi pro espaço.",
    "My kids! They're waiting for me! Back home! Please!": "Meus filhos! Eles tão me esperando em casa! Por favor!",
    "My leg's munted.": "Minha perna tá destruída.",
    "My leg.": "Minha perna!",
    "My room's clear.": "Minha sala tá limpa.",
    "Need a medic.": "Preciso de um médico!",
    "Need ammunition.": "Preciso de munição.",
    "Need artillery on the tree line.": "Preciso de artilharia na linha de árvores!",
    "Need reinforcements.": "Preciso de reforços.",
    "Need repair.": "Preciso de reparo.",
    "Neutralised!": "Neutralizado!",
    "Next room over.": "Próxima sala.",
    "Next room.": "Próxima sala.",
    "Next room. Next room. To the next room.": "Próxima sala! Próxima sala! Pra próxima sala!",
    "No way through.": "Sem passagem.",
    "No way, it is blocked.": "Não dá, tá bloqueado.",
    "No! No!": "Não! Não!",
    "No! No! No, no, no!": "Não! Não! Não, não, não!",
    "No, come on now! Stay with me!": "Não, vamos lá! Fica comigo!",
    "No, no. I can't move.": "Não, não... não consigo me mexer.",
    "No. No. Please help me.": "Não, não... por favor, me ajuda.",
    "No... no!": "Não... não!",
    "Nothing, I imagined it.": "Nada, coisa da minha cabeça.",
    "Now place your hands onto the back of your head!": "Agora coloca as mãos atrás da cabeça!",
    "Nuke flash.": "Clarão nuclear!",
    "Old mate's been hit.": "Nosso companheiro foi atingido!",
    "On me!": "Comigo!",
    "On the line.": "Na escuta.",
    "On the right, on the right.": "À direita, à direita.",
    "On the rooftop.": "No telhado.",
    "On your knees! Now!": "De joelhos! Agora!",
    "One killed.": "Um abatido dos nossos.",
    "One, two, heave!": "Um, dois, puxa!",
    "Organizing the defense.": "Organizando a defesa.",
    "Our BMP is ready.": "Nosso BMP está pronto.",
    "Packing up, leaving.": "Recolhendo tudo, saindo.",
    "Please! I have a kid!": "Por favor! Eu tenho um filho!",
    "Please. Please help me.": "Por favor... por favor, me ajuda.",
    "Press the wound!": "Aperta o ferimento!",
    "Pressing them!": "Pressionando eles!",
    "Pull back to us.": "Recuem para a nossa posição.",
    "Pull back!": "Recuar!",
    "Pull me out!": "Me puxa daqui!",
    "Pull! Pull!": "Puxa! Puxa!",
    "Pulling back, cover us.": "Recuando, cubram a gente!",
    "Push push on them!": "Pressiona, pressiona eles!",
    "Push push through!": "Avança, rompe a linha!",
    "Push push!": "Avança, avança!",
    "Put pressure on it!": "Faz pressão nisso!",
    "Put rounds on him.": "Mete chumbo nele.",
    "Put rounds on that hostile.": "Fogo naquele hostil.",
    "Put your hands behind your head!": "Mãos atrás da cabeça!",
    "Put your hands up!": "Levanta as mãos!",
    "Putting fire on them.": "Mandando fogo neles.",
    "Putting up smoke.": "Levantando cortina de fumaça.",
    "Quick. In the trench.": "Rápido! Pra trincheira!",
    "RPG gunner.": "Atirador de RPG!",
    "RPG, RPG incoming!": "RPG! RPG vindo!",
    "Reach for the rope!": "Alcança a corda!",
    "Ready to move.": "Pronto para mover.",
    "Ready, waiting.": "Pronto, aguardando.",
    "Received, changing position.": "Copiado, mudando de posição.",
    "Received, falling back.": "Copiado, recuando.",
    "Received.": "Copiado.",
    "Receiving.": "Na escuta.",
    "Reloading. Cover me.": "Recarregando! Me cubram!",
    "Repaired, moving.": "Reparado, em movimento.",
    "Requesting artillery.": "Solicitando artilharia.",
    "Requesting aviation.": "Solicitando apoio aéreo.",
    "Returning to the pad.": "Retornando para a base.",
    "Right, right side.": "Direita, lado direito.",
    "Room clean!": "Sala limpa!",
    "Room clear.": "Sala limpa.",
    "Room secured.": "Sala assegurada.",
    "Round the left!": "Contorna pela esquerda!",
    "Round the right!": "Contorna pela direita!",
    "Running across!": "Atravessando correndo!",
    "Salvo!": "Salva!",
    "Scorching.": "Calor infernal.",
    "Senior Lieutenant.": "Primeiro-tenente.",
    "Senior Sergeant.": "Primeiro-sargento.",
    "Shift fire.": "Desloquem o fogo.",
    "Shift your fire.": "Desloquem o fogo.",
    "Shot!": "Disparo!",
    "Shot.": "Disparo.",
    "Smoke deployed, go when it's up!": "Fumaça lançada, avancem quando subir!",
    "Smoke is up, go.": "Fumaça subiu, vai.",
    "Smoke popped, go when it's up!": "Fumaça no chão, avancem quando cobrir!",
    "Smoke, go when it's up!": "Fumaça, avancem quando subir!",
    "Smoke, going out!": "Fumaça saindo!",
    "Smoke, then we go!": "Fumaça, e depois a gente vai!",
    "Sniper working, keep your heads down.": "Sniper ativo, abaixem as cabeças!",
    "Sniper, up high!": "Sniper, lá no alto!",
    "Spread out fight cover!": "Espalhem-se, busquem cobertura!",
    "Spread out move away!": "Espalhem-se, afastem-se!",
    "Squad is ready.": "Esquadrão pronto.",
    "Stack up on me.": "Em fila comigo.",
    "Stack up.": "Formem fila.",
    "Stay frosty, gents.": "Fiquem atentos, rapazes.",
    "Stay sharp, fellas.": "Olho vivo, pessoal.",
    "Stay sharp.": "Fiquem alertas.",
    "Stay with me! Stay with me!": "Fica comigo! Fica comigo!",
    "Stop it! I'm done! I'm done!": "Para! Eu desisto! Eu desisto!",
    "Stop! Don't shoot!": "Para! Não atira!",
    "Stop! I surrender!": "Para! Eu me rendo!",
    "Stop! Take it easy! I'm done!": "Para! Calma! Eu desisto!",
    "Stop. Don't leave me.": "Para... não me deixa aqui.",
    "Stop. Enemy tripwire.": "Alto! Armadilha de fio inimiga.",
    "Stop. Mines.": "Alto! Minas!",
    "Stoppage.": "Pane na arma.",
    "Storming them.": "Invadindo a posição deles!",
    "Supply truck.": "Caminhão de suprimentos.",
    "Suppressing hostile.": "Suprimindo hostil.",
    "Suppressing shooter.": "Suprimindo atirador.",
    "Suppressing target.": "Suprimindo alvo.",
    "Swapping magazine.": "Trocando carregador.",
    "Switching mag.": "Trocando carregador.",
    "T-90 on the line.": "T-90 na escuta.",
    "TOS on the line.": "TOS na escuta.",
    "Taking apart the wreck.": "Desmontando os destroços.",
    "Taking command.": "Assumindo o comando.",
    "Tanks aren't afraid of mud!": "Tanque não tem medo de lama!",
    "Target hit, stop.": "Alvo atingido, cessar.",
    "Thanks for pulling me out.": "Valeu por me puxar de lá.",
    "That was lucky, eh?": "Essa foi na sorte, hein?",
    "The BTR is ready.": "O BTR está pronto.",
    "The arm!": "Meu braço!",
    "The armor held.": "A blindagem aguentou.",
    "The box is finished.": "O blindado já era.",
    "The building is ready.": "A construção está pronta.",
    "The driver is wounded!": "O motorista foi ferido!",
    "The engine is damaged.": "O motor foi danificado.",
    "The gun is damaged.": "O canhão foi danificado.",
    "The leg!": "Minha perna!",
    "The ninety is ready.": "O T-90 está pronto.",
    "The position is ours! Wait for them!": "A posição é nossa! Esperem por eles!",
    "The position is ours.": "A posição é nossa.",
    "The tank is burning.": "O tanque tá pegando fogo!",
    "The track is torn off, we cannot move.": "A esteira estourou, não conseguimos mover!",
    "The way is clear.": "O caminho está livre.",
    "The weapon's jammed.": "A arma emperrou.",
    "The wheels are shot through!": "Fuzilaram os pneus!",
    "The wire is up.": "O arame está montado.",
    "Their sniper is out there.": "Tem sniper deles por aí.",
    "There he is, close!": "Olha ele ali, perto!",
    "Thermobaric, on the square.": "Termobárica no quadrante.",
    "They are pinned! Go!": "Eles estão presos! Avancem!",
    "They are shooting at me!": "Estão atirando em mim!",
    "They got him!": "Pegaram ele!",
    "They got to him!": "Pegaram ele!",
    "They have us pinned.": "Eles nos prenderam sob fogo!",
    "They run! After them!": "Estão correndo! Atrás deles!",
    "They're behind us.": "Estão atrás de nós!",
    "They're free! Let's move!": "Estão livres! Vamos!",
    "They're on the roof.": "Estão no telhado.",
    "They're pulling back. We got them this time.": "Estão recuando. Desta vez pegamos eles.",
    "They're to the right.": "Estão à direita.",
    "They've got my leg.": "Acertaram minha perna!",
    "Thirty millimeter, at the infantry!": "Trinta milímetros, na infantaria!",
    "This is messed up. Get me out of here.": "Isso tá feio. Me tira daqui.",
    "This room's clear.": "Esta sala tá limpa.",
    "Throwing a smoke!": "Lançando fumaça!",
    "Throwing back grenade!": "Devolvendo a granada!",
    "To the last bullet!": "Até a última bala!",
    "To the last round.": "Até o último cartucho.",
    "To the vehicles.": "Para os veículos.",
    "To your last magazine.": "Até o último carregador.",
    "Too quiet.": "Quieto demais.",
    "Too steep, we cannot climb it.": "Íngreme demais, não dá pra subir.",
    "Took him out!": "Derrubei ele!",
    "Toss a frag in there.": "Joga uma granada lá dentro.",
    "Toss a nade in there.": "Manda uma granada lá dentro.",
    "Tossing a frag.": "Lançando granada.",
    "Tossing it back!": "Devolvendo!",
    "Tourniquet is on.": "Torniquete colocado.",
    "Tourniquet! Now!": "Torniquete! Agora!",
    "Trench clear.": "Trincheira limpa.",
    "Trench is ready.": "Trincheira pronta.",
    "Tripwire trap.": "Armadilha de fio.",
    "Troops, get out!": "Tropa, desembarcar!",
    "Troops, out!": "Tropa, pra fora!",
    "Understood, building.": "Entendido, construindo.",
    "Understood, hitting them.": "Entendido, abrindo fogo.",
    "Understood, holding the line.": "Entendido, mantendo a linha.",
    "Understood, moving out.": "Entendido, partindo.",
    "Understood, out.": "Entendido, desligo.",
    "Understood, we stay here.": "Entendido, ficamos aqui.",
    "Understood, we will hold it.": "Entendido, vamos segurar.",
    "Understood, working.": "Entendido, engajando.",
    "Up on the roof!": "Lá no telhado!",
    "Up on the victor!": "Subam no veículo!",
    "Victory! The enemy is beaten.": "Vitória! O inimigo foi derrotado.",
    "Victory! The enemy is retreating.": "Vitória! O inimigo está recuando.",
    "Wait for the command.": "Aguardem o comando.",
    "Waiting for orders.": "Aguardando ordens.",
    "Waiting for the command.": "Aguardando comando.",
    "Walk!": "Anda!",
    "Walk! Step forward!": "Anda! Um passo à frente!",
    "Walk, do not stop.": "Anda, não pare.",
    "Way To Go Sargent": "Mandou bem, sargento!",
    "We are burning!": "Estamos pegando fogo!",
    "We are cut off.": "Fomos isolados!",
    "We are going.": "Estamos indo.",
    "We are here.": "Estamos aqui.",
    "We are hit!": "Fomos atingidos!",
    "We are hit, going down.": "Fomos atingidos, estamos caindo!",
    "We are ready, we are ready.": "Estamos prontos, estamos prontos.",
    "We are stuck.": "Estamos atolados.",
    "We are taking fire.": "Estamos levando fogo!",
    "We are under fire!": "Estamos sob fogo!",
    "We break away! Smoke!": "Recuando! Fumaça!",
    "We cannot cross here.": "Não dá pra atravessar aqui.",
    "We cannot go there.": "Não conseguimos ir pra lá.",
    "We cannot lift our heads.": "Não conseguimos levantar a cabeça!",
    "We cannot reach it.": "Não conseguimos alcançar.",
    "We cover from here!": "Nós cobrimos daqui!",
    "We cover you.": "Nós cobrimos vocês.",
    "We got ammo here.": "Temos munição aqui.",
    "We got spare rounds over here.": "Temos munição reserva por aqui.",
    "We have losses.": "Tivemos baixas.",
    "We have wounded.": "Temos feridos.",
    "We hear you, we hear you.": "Estamos te ouvindo, estamos te ouvindo.",
    "We hold here, death before retreat.": "Seguramos aqui, morte antes da retirada!",
    "We lost the position.": "Perdemos a posição.",
    "We make our stand here.": "Resistimos aqui!",
    "We need air support.": "Precisamos de apoio aéreo!",
    "We pass through!": "Estamos rompendo!",
    "We pull back!": "Estamos recuando!",
    "We ride on the armor.": "Vamos em cima do blindado.",
    "We stand to the end!": "Resistimos até o fim!",
    "We stop here.": "Paramos aqui.",
    "We wait for the rest!": "Esperamos o resto!",
    "We wait.": "Esperamos.",
    "We will do it.": "Vamos fazer isso.",
    "We will not hold.": "Não vamos aguentar!",
    "We will see.": "Veremos.",
    "We'll crush them.": "Vamos esmagar eles.",
    "We'll get it done.": "Vamos dar conta.",
    "We're clear.": "Estamos limpos.",
    "We're going to stack up and move in tight.": "Vamos formar fila e entrar fechado.",
    "We're holding here, not one step back.": "Seguramos aqui, nenhum passo atrás!",
    "We're staying here, no going back.": "Ficamos aqui, sem volta!",
    "We've dug in.": "Estamos entrincheirados.",
    "We've got a man down.": "Temos um homem caído!",
    "Weapon down!": "Larga a arma!",
    "Weapons jammed.": "Arma emperrada.",
    "Well, let's go.": "Bom, vamos lá.",
    "Well, look at you.": "Ora, olha só pra você.",
    "Well, welcome aboard.": "Bem, seja bem-vindo a bordo.",
    "What are the orders?": "Quais são as ordens?",
    "What do you need?": "O que precisa?",
    "What is funny?": "Qual é a graça?",
    "What is the plan?": "Qual é o plano?",
    "When do they feed us?": "Quando é que sai o rancho?",
    "Where are we going?": "Pra onde estamos indo?",
    "Where did they come from?": "De onde eles vieram?!",
    "Where's it coming from?": "De onde tá vindo?",
    "Where's that coming from?": "De onde tá vindo isso?",
    "Where's that fire coming from?": "De onde tá vindo esse fogo?!",
    "Where's the medic?": "Cadê o médico?!",
    "Who has a magazine?!": "Quem tem um carregador?!",
    "Who is firing?!": "Quem tá atirando?!",
    "Who is shooting?": "Quem tá atirando?",
    "Who's shooting?": "Quem tá atirando?",
    "Will This Work 1?": "Isso vai funcionar?",
    "Will This Work 2?": "Isso vai funcionar?",
    "Will we be lucky today?": "Será que damos sorte hoje?",
    "Will you give us a task or what?": "Vai passar uma missão ou não?",
    "Working the square until they cancel it.": "Saturando o quadrante até ordenarem parar.",
    "Working the target.": "Engajando o alvo.",
    "Working with rockets.": "Disparando foguetes.",
    "Working with the gun.": "Engajando com o canhão.",
    "Working. Out.": "Em ação. Desligo.",
    "Wounded! I'm wounded!": "Ferido! Estou ferido!",
    "Wounded, pulling him out.": "Ferido, puxando ele pra fora.",
    "Yeah, I'm all good.": "Sim, tô legal.",
    "Yeah, I'm alright. Cheers.": "Sim, tô bem. Valeu.",
    "Yeah, yeah, you can say I'm good. I'm alright.": "Sim, sim, pode dizer que tô bem. Tô inteiro.",
    "Yeah, yeah. I'm good.": "Sim, sim. Tô bem.",
    "Yes, moving out.": "Sim, partindo.",
    "You alright, mate?": "Tá bem, parceiro?",
    "You alright?": "Você tá bem?",
    "You alright? I've got you, mate!": "Tá bem? Tô contigo, parceiro!",
    "You are covered!": "Você está coberto!",
    "You earned it.": "Você mereceu.",
    "Your backblast is clear!": "Sua retaguarda está livre!",
}

# Acronyms to keep uppercase during sentence-case conversion of ALL CAPS PO strings
KEEP_UPPER_WORDS = {
    "RPG", "T-90", "BMP", "BTR", "MT-LB", "TOS", "QG", "AT", "AA", "ATGM",
    "FPV", "CQC", "MG", "OK", "MLRS", "HEAT", "KIA", "POW", "UAV", "CAS",
}

# Map jimmy unmapped BSxxx groups -> canonical combat category
BS_GROUP_TO_CATEGORY: dict[str, str] = {
    "BS007": "contact",
    "BS008": "contact",
    "BS009": "contact",
    "BS016": "friendly_fire",
    "BS030": "spread_out",
    "BS032": "dismount",
    "BS037": "shift_fire",
    "BS038": "cease_fire",
    "BS044": "ammo_supply",
    "BS045": "weapon_jam",
    "BS046": "weapon_jam",
    "BS050": "grenade_return",
    "BS067": "hazard_mines",
    "BS068": "hazard_mines",
    "BS069": "nuke_flash",
    "BS069B": "nuke_flash",
    "BS075S": "wounded_delirious",
    "BS077": "wounded_plea",
    "BS079": "wounded_plea",
    "BS083": "wounded_plea",
    "BS090B": "covering",
    "BS094": "evac_safe",
    "BS100": "concussed",
    "BS101": "cqb_breach",
    "BS105": "cqb_breach",
    "BS106": "cqb_breach",
    "BS107": "cqb_breach",
    "BS108": "cqb_breach",
    "BS109": "clear",
    "BS110": "cqb_breach",
    "BS111": "cqb_breach",
    "BS112": "contact_close",
    "BS113": "melee_grapple",
    "BS117": "captor",
    "BS119": "captor",
    "BS125": "pow_rescue",
}

# Priority order when a line belongs to multiple moments (most emotionally salient first)
CATEGORY_PRIORITY: list[str] = [
    "heli_mayday", "crew_burning", "nuke_flash", "grenade_in", "melee_grapple",
    "friendly_fire", "wounded_delirious", "wounded_plea", "concussed",
    "hit", "man_down", "buddy_dead", "surrender", "drag", "medic_treat", "medic_coming",
    "ally_hit", "crew_hit", "heavy_fire", "taking_fire", "incoming", "heli_evade",
    "contact_close", "sniper", "rpg", "armour", "air", "hazard_mines", "grenade_return",
    "battle_cry", "last_stand", "need_air", "need_backup", "need_support",
    "grenade_out", "rocket_out", "smoke_out", "cover_me", "covering",
    "contact_left", "contact_right", "contact", "warn_ahead",
    "assault", "suppress", "flank", "pow_rescue", "spread_out",
    "hq_cease", "hq_fall_back", "hq_attack", "hq_flank", "hq_advance",
    "hq_hold", "hq_secure", "hq_regroup", "hq_ready", "hq_well_done",
    "captor", "cease_fire", "shift_fire", "dismount", "cqb_breach",
    "fall_back", "regroup", "hold", "lead_new", "crew_fire",
    "weapon_jam", "ammo_out", "ammo_low", "reload", "low_fuel", "need_repair",
    "objective_lost", "status_bad", "cant", "ride_hit",
    "armour_kill", "kill", "kill_reply", "marksman", "victory", "objective_taken",
    "evac_safe", "close_call", "back_up", "promo_sergeant", "promo", "promo_thanks",
    "too_easy", "thanks",
    "clear", "engineer", "crew_repair", "crew_ready", "heli_land", "lost", "ammo_supply",
    "ack_attack", "ack_secure", "ack_hold", "ack_mount", "ack_move", "moving", "coming", "set",
    "q_heard", "a_heard", "who",
    "select_spam", "move_spam", "annoyed", "idle_cold", "idle_hot",
    "status_ask", "status_ok", "select", "over", "joined", "reinforced",
    "welcome_back", "welcome", "welcome_reply", "good_luck", "lead_ok",
    "greet_morning", "greet_day", "greet_evening", "greet_night",
    "almost_there", "almost_reply",
    "q_how", "a_how", "q_plan", "a_plan", "q_lucky", "a_lucky", "q_hey", "a_hey",
    "laugh_ask", "laugh_answer", "ride_ask", "ride_in", "ride_tell", "idle",
    "breath", "cough", "sigh", "laugh", "scream", "pain", "death", "effort",
    "thinking", "surprised", "attention",
]
_CAT_RANK = {c: i for i, c in enumerate(CATEGORY_PRIORITY)}


def base_moment(m: str) -> str:
    """Strip @vehicle suffix from east.json moments like `ack_attack@t90`."""
    return m.split("@", 1)[0]


def to_sentence_case_pt(text: str, en_ref: str, primary_cat: str, heat: float | None) -> str:
    """Convert ALL-CAPS PO strings into natural PT-BR sentence casing & punctuation for TTS."""
    s = text.strip()
    if not s:
        return s

    # Only re-case if the string is predominantly ALL CAPS
    letters = [c for c in s if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.85:
        lower = s.lower()
        # Capitalize first alpha char and after . ! ?
        chars = list(lower)
        cap_next = True
        for i, ch in enumerate(chars):
            if cap_next and ch.isalpha():
                chars[i] = ch.upper()
                cap_next = False
            elif ch in ".!?":
                cap_next = True
        s = "".join(chars)
        # Restore acronyms
        for acr in KEEP_UPPER_WORDS:
            s = re.sub(rf"\b{re.escape(acr.lower())}\b", acr, s, flags=re.IGNORECASE)

    # Ensure natural terminal punctuation matching EN or intensity
    if s[-1] not in ".!?…":
        if en_ref.endswith("?"):
            s += "?"
        elif en_ref.endswith("!"):
            s += "!"
        elif (
            primary_cat in {
                "grenade_in", "grenade_out", "hit", "man_down", "buddy_dead", "crew_burning",
                "heli_mayday", "taking_fire", "heavy_fire", "incoming", "ally_hit", "contact_close",
                "sniper", "rpg", "battle_cry", "assault", "cover_me", "drag", "fall_back",
                "captor", "need_air", "need_backup", "melee_grapple", "friendly_fire", "nuke_flash",
            }
            or (heat is not None and heat >= 0.72)
        ):
            s += "!"
        else:
            s += "."
    return s


def pick_primary_category(moments: list[str], line_groups: list[str]) -> str:
    candidates: list[str] = [base_moment(m) for m in moments]
    for g in line_groups:
        if g in BS_GROUP_TO_CATEGORY:
            candidates.append(BS_GROUP_TO_CATEGORY[g])
    if not candidates:
        return "general"
    candidates.sort(key=lambda c: _CAT_RANK.get(c, 999))
    return candidates[0]


def classify_speaker_roles(voices: list[str]) -> list[str]:
    roles: set[str] = set()
    for v in voices:
        if v in {"boris", "daniel", "hunter", "thomas"}:
            roles.add("west_soldier")
        elif v == "east_hq":
            roles.add("east_hq")
        elif v.startswith("east_s"):
            roles.add("east_soldier")
        elif v.startswith("jimmy"):
            roles.add("jimmy")
        else:
            roles.add(v)
    return sorted(roles)


def analyze_intonation_and_tags(
    en: str,
    pt_br: str,
    primary_cat: str,
    moments: list[str],
    speaker_roles: list[str],
    heat_mean: float | None,
) -> tuple[str, list[str], str, bool]:
    """
    Determine (intonation_profile, eleven_v4_tags, eleven_v4_text, is_nonverbal)
    using combat category, original acoustic heat, punctuation/cues, and speaker role.
    """
    # 1. Pure non-verbal cues
    if en in NONVERBAL_CUES:
        _, tags, v4_txt = NONVERBAL_CUES[en]
        return "exhausted_breathy", tags, v4_txt, True

    # Special inline cue: "(sighs) Going."
    if en.startswith("(sighs) "):
        return "angry_frustrated", ["[sighs]", "[reluctant]"], f"[sighs] [reluctant] {pt_br}", False

    h = heat_mean if heat_mean is not None else 0.45
    is_hq = "east_hq" in speaker_roles or primary_cat.startswith("hq_")
    is_q = en.strip().endswith("?") or pt_br.strip().endswith("?")
    has_ellipsis = "..." in en or "..." in pt_br
    en_low = en.lower()

    # 2. Extreme mortal danger -> shouting_danger
    if primary_cat in {
        "heli_mayday", "crew_burning", "nuke_flash", "grenade_in", "melee_grapple",
    }:
        if primary_cat in {"heli_mayday", "crew_burning", "grenade_in"}:
            tags = ["[shouting]", "[panicked]"]
        else:
            tags = ["[shouting]", "[urgent]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat in {"battle_cry"}:
        tags = ["[shouting]", "[fierce]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat in {"friendly_fire", "ally_hit", "heli_evade"}:
        tags = ["[shouting]", "[urgent]"] if h >= 0.55 else ["[urgent]", "[tense]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat in {"heavy_fire", "incoming", "taking_fire", "contact_close", "hazard_mines"} and h >= 0.68:
        tags = ["[shouting]", "[urgent]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "crew_hit" and h >= 0.60:
        tags = ["[shouting]", "[urgent]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "last_stand" and h >= 0.62:
        tags = ["[shouting]", "[fierce]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat in {"need_air", "need_backup", "need_support"} and h >= 0.78:
        tags = ["[shouting]", "[urgent]"]
        return "shouting_danger", tags, f"{' '.join(tags)} {pt_br}", False

    # 3. Panicked / wounded / medic / buddy dead / surrender -> panicked_medic
    if primary_cat in {"hit", "wounded_plea", "concussed"}:
        if "aaah" in en_low or "pain" in en_low or "hurts" in en_low or h >= 0.75:
            tags = ["[in pain]", "[panicked]"]
        elif "mom" in en_low or "leave me" in en_low or "can't move" in en_low or "please" in en_low:
            tags = ["[desperate]", "[panicked]"]
        elif primary_cat == "concussed":
            tags = ["[dazed]", "[in pain]"]
        else:
            tags = ["[in pain]", "[urgent]"]
        return "panicked_medic", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "man_down":
        tags = ["[shouting]", "[panicked]"] if h >= 0.72 else ["[urgent]", "[panicked]"]
        return "panicked_medic", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "buddy_dead":
        if "no" in en_low or h >= 0.65:
            tags = ["[shocked]", "[panicked]"]
        else:
            tags = ["[grim]", "[distressed]"]
        return "panicked_medic", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "surrender":
        if "please" in en_low or "kids" in en_low or "children" in en_low or "wife" in en_low:
            tags = ["[panicked]", "[pleading]"]
        else:
            tags = ["[panicked]", "[desperate]"]
        return "panicked_medic", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "drag":
        if "please" in en_low or "help" in en_low or "get me out" in en_low or "pull me out" in en_low:
            tags = ["[desperate]", "[panicked]"]
        elif "heave" in en_low or "pull" in en_low:
            tags = ["[strained]", "[urgent]"]
        else:
            tags = ["[urgent]", "[tense]"]
        return "panicked_medic", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat in {"medic_treat", "medic_coming"}:
        if "stay with me" in en_low or "stay awake" in en_low or "don't sleep" in en_low or "don't go to sleep" in en_low or "press" in en_low:
            tags = ["[urgent]", "[reassuring]"]
        elif is_q:
            tags = ["[urgent]", "[concerned]"]
        else:
            tags = ["[urgent]", "[firm]"]
        return "panicked_medic", tags, f"{' '.join(tags)} {pt_br}", False

    # 4. Stealth / quiet suspicion -> stealth_low
    if primary_cat in {"q_heard", "a_heard"}:
        tags = ["[whispering]", "[tense]"] if h <= 0.35 else ["[tense]", "[cautious]"]
        return "stealth_low", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "who" and h <= 0.38:
        tags = ["[whispering]", "[tense]"]
        return "stealth_low", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "idle" and any(k in en_low for k in ("silent", "quiet", "heard", "saw something", "sense danger", "bad feeling", "check it out", "look over here", "on your guard")):
        tags = ["[whispering]", "[cautious]"] if h <= 0.35 else ["[tense]"]
        return "stealth_low", tags, f"{' '.join(tags)} {pt_br}", False

    # 5. Active firefight callouts -> urgent_combat
    if primary_cat in {
        "contact", "contact_left", "contact_right", "contact_close", "warn_ahead",
        "taking_fire", "heavy_fire", "incoming", "sniper", "rpg", "armour", "air",
        "grenade_out", "grenade_return", "rocket_out", "smoke_out",
        "cover_me", "covering", "suppress", "assault", "flank", "pow_rescue",
        "spread_out", "need_air", "need_backup", "need_support", "crew_hit",
        "hazard_mines", "last_stand", "who",
    }:
        if h >= 0.72:
            tags = ["[shouting]", "[urgent]"]
        elif h >= 0.45:
            tags = ["[urgent]"]
        else:
            tags = ["[urgent]", "[tense]"]
        return "urgent_combat", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "fall_back":
        tags = ["[shouting]", "[urgent]"] if h >= 0.72 else ["[urgent]"]
        return "urgent_combat", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "moving" and h >= 0.55:
        tags = ["[urgent]"]
        return "urgent_combat", tags, f"{' '.join(tags)} {pt_br}", False

    # 6. Authoritative tactical orders & HQ directives -> firm_order
    if is_hq:
        if primary_cat == "hq_well_done":
            tags = ["[firm]", "[relieved]"]
            return "relieved_kill", tags, f"{' '.join(tags)} {pt_br}", False
        if h >= 0.72 or primary_cat in {"hq_cease", "hq_attack", "hq_flank"} and h >= 0.65:
            tags = ["[commanding]", "[urgent]"]
        else:
            tags = ["[commanding]", "[firm]"]
        return "firm_order", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat in {
        "captor", "cease_fire", "shift_fire", "dismount", "crew_fire",
        "lead_new", "regroup", "hold", "ack_hold", "ack_secure", "ack_mount",
        "cqb_breach",
    }:
        if primary_cat == "captor":
            tags = ["[commanding]", "[stern]"]
        elif primary_cat == "cqb_breach" and h >= 0.65:
            tags = ["[firm]", "[urgent]"]
        elif h >= 0.68:
            tags = ["[firm]", "[urgent]"]
        else:
            tags = ["[firm]"]
        return "firm_order", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "ack_attack":
        tags = ["[firm]", "[urgent]"] if h >= 0.55 else ["[firm]"]
        return "firm_order", tags, f"{' '.join(tags)} {pt_br}", False

    # 7. Relieved / kill / victory / promotion / close call -> relieved_kill
    if primary_cat in {
        "kill", "kill_reply", "armour_kill", "marksman", "victory",
        "objective_taken", "evac_safe", "promo", "promo_sergeant",
        "promo_thanks", "too_easy", "close_call", "back_up", "thanks",
    }:
        if primary_cat in {"victory", "objective_taken"}:
            tags = ["[triumphant]", "[relieved]"] if h >= 0.55 else ["[relieved]", "[confident]"]
        elif primary_cat in {"too_easy"}:
            tags = ["[confident]", "[chuckles]"]
        elif primary_cat == "close_call":
            tags = ["[relieved]", "[exhales]"] if has_ellipsis or h <= 0.45 else ["[relieved]", "[shocked]"]
        elif primary_cat in {"back_up"}:
            tags = ["[relieved]", "[breathy]"]
        elif primary_cat in {"kill_reply", "promo", "promo_sergeant"}:
            tags = ["[confident]", "[approving]"]
        elif primary_cat == "thanks":
            tags = ["[relieved]", "[warm]"]
        else:
            tags = ["[confident]"] if h >= 0.45 else ["[relieved]"]
        return "relieved_kill", tags, f"{' '.join(tags)} {pt_br}", False

    # 8. Angry / frustrated / annoyed / blocked / losses / jam -> angry_frustrated
    if primary_cat in {
        "select_spam", "move_spam", "annoyed", "cant", "ride_hit",
        "objective_lost", "status_bad", "weapon_jam", "idle_cold", "idle_hot",
    }:
        if primary_cat in {"select_spam", "move_spam", "annoyed"}:
            tags = ["[annoyed]", "[sighs]"] if h <= 0.35 else ["[frustrated]"]
        elif primary_cat == "weapon_jam":
            tags = ["[frustrated]", "[tense]"]
        elif primary_cat in {"objective_lost", "status_bad"}:
            tags = ["[grim]", "[frustrated]"] if h < 0.65 else ["[grim]", "[urgent]"]
        elif primary_cat in {"idle_cold", "idle_hot"}:
            tags = ["[sighs]", "[tired]"]
        else:
            tags = ["[frustrated]"]
        return "angry_frustrated", tags, f"{' '.join(tags)} {pt_br}", False

    if primary_cat == "idle" and any(k in en_low for k in ("feed us", "go home", "rest")):
        tags = ["[tired]", "[sighs]"]
        return "angry_frustrated", tags, f"{' '.join(tags)} {pt_br}", False

    # 9. Tactical field reports -> tactical_report
    if primary_cat in {
        "clear", "reload", "ammo_low", "ammo_out", "engineer", "crew_repair",
        "crew_ready", "low_fuel", "need_repair", "heli_land", "lost",
        "status_ask", "almost_there", "ammo_supply",
    }:
        if primary_cat in {"ammo_out", "ammo_low", "reload"} and h >= 0.55:
            tags = ["[urgent]", "[tense]"]
        elif primary_cat in {"ammo_out", "ammo_low", "low_fuel", "need_repair", "lost"}:
            tags = ["[tense]", "[focused]"]
        else:
            tags = ["[focused]"]
        return "tactical_report", tags, f"{' '.join(tags)} {pt_br}", False

    # 10. Casual banter -> casual_banter
    if primary_cat in {
        "q_how", "a_how", "q_plan", "a_plan", "q_lucky", "a_lucky",
        "q_hey", "a_hey", "laugh_ask", "laugh_answer", "ride_ask",
        "ride_in", "ride_tell", "almost_reply", "welcome_reply", "idle",
    }:
        if "sleep" in en_low or "rest" in en_low:
            tags = ["[tired]", "[casual]"]
        elif primary_cat in {"laugh_ask", "laugh_answer"}:
            tags = ["[casual]", "[chuckles]"]
        else:
            tags = ["[casual]"]
        return "casual_banter", tags, f"{' '.join(tags)} {pt_br}", False

    # 11. Default: calm_ack (select, ack_move, over, ranks, greetings, set, moving low heat, etc.)
    if primary_cat in {"ack_move", "moving", "coming", "set"} and h >= 0.55:
        tags = ["[firm]"]
        return "firm_order", tags, f"{' '.join(tags)} {pt_br}", False

    tags = ["[calm]"]
    return "calm_ack", tags, f"{' '.join(tags)} {pt_br}", False


def load_po_lookups(po_path: Path) -> tuple[dict[str, str], dict[str, str]]:
    po = polib.pofile(str(po_path))
    po_radio: dict[str, str] = {}
    po_any: dict[str, str] = {}
    for e in po:
        if e.obsolete or not e.msgstr:
            continue
        key = e.msgid.strip().upper()
        po_any[key] = e.msgstr
        if any("radio" in occ[0].lower() for occ in e.occurrences):
            po_radio[key] = e.msgstr
    return po_radio, po_any


def run_godot_probe(game_dir: Path, dump_dir: Path) -> None:
    """Run headless Defilade.exe probe to dump the 3 radio JSON manifests."""
    dump_dir.mkdir(parents=True, exist_ok=True)
    probe_gd = dump_dir / "_tmp_radio_probe.gd"
    probe_gd.write_text(
        """extends RefCounted

func run(_boot: Node) -> void:
\tvar out_dir: String = OS.get_environment("DEFILADE_RADIO_DUMP_DIR")
\tif out_dir == "":
\t\treturn
\tDirAccess.make_dir_recursive_absolute(out_dir)
\tfor name: String in ["lines.json", "east.json", "jimmy.json"]:
\t\tvar res: String = "res://Assets/Audio/radio/lines/" + name
\t\tif FileAccess.file_exists(res):
\t\t\tvar txt: String = FileAccess.get_file_as_string(res)
\t\t\tvar fw: FileAccess = FileAccess.open(out_dir.path_join("lines__" + name), FileAccess.WRITE)
\t\t\tif fw != null:
\t\t\t\tfw.store_string(txt)
\t\t\t\tfw.close()
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["DEFILADE_PTBR_LANG"] = "en"
    env["DEFILADE_PTBR_MODE"] = "probe"
    env["DEFILADE_PTBR_PROBE"] = probe_gd.as_posix()
    env["DEFILADE_RADIO_DUMP_DIR"] = dump_dir.as_posix()

    exe = game_dir / "Defilade.exe"
    if not exe.exists():
        raise FileNotFoundError(f"Defilade.exe not found at {exe}")
    subprocess.run([str(exe), "--headless"], cwd=str(game_dir), env=env, timeout=60, check=False)


def build_radio_json(dump_dir: Path, out_path: Path) -> dict[str, Any]:
    po_radio, po_any = load_po_lookups(PO_PATH)
    hq_east: dict[str, str] = json.loads(HQ_EAST_PATH.read_text(encoding="utf-8"))

    manifest_files = [
        ("lines", dump_dir / "lines__lines.json"),
        ("east", dump_dir / "lines__east.json"),
        ("jimmy", dump_dir / "lines__jimmy.json"),
    ]
    manifests: dict[str, dict[str, Any]] = {}
    for mname, fpath in manifest_files:
        if not fpath.exists():
            raise FileNotFoundError(f"Missing radio manifest dump: {fpath}")
        manifests[mname] = json.loads(fpath.read_text(encoding="utf-8"))

    entries: dict[str, dict[str, Any]] = {}
    manifest_stats: dict[str, dict[str, Any]] = {}

    for mname, d in manifests.items():
        cid_moments: dict[str, set[str]] = defaultdict(set)
        for mom, cids in d.get("moments", {}).items():
            for c in cids:
                cid_moments[c].add(mom)

        cid_groups: dict[str, set[str]] = defaultdict(set)
        for grp, cids in d.get("lines", {}).items():
            for c in cids:
                cid_groups[c].add(grp)

        cid_voices: dict[str, set[str]] = defaultdict(set)
        cid_takes: dict[str, int] = defaultdict(int)
        cid_heats: dict[str, list[float]] = defaultdict(list)
        total_takes = 0
        for v, clips in d["voices"].items():
            for c, takes in clips.items():
                cid_voices[c].add(v)
                cid_takes[c] += len(takes)
                total_takes += len(takes)
                for t in takes:
                    if len(t) >= 3:
                        cid_heats[c].append(float(t[2]))

        manifest_stats[mname] = {
            "clip_ids": len(d["text"]),
            "unique_lines": len(set(d["text"].values())),
            "takes": total_takes,
            "voices": sorted(d["voices"].keys()),
            "moments": len(d.get("moments", {})),
        }

        for cid, txt in d["text"].items():
            rec = entries.setdefault(
                txt,
                {
                    "en": txt,
                    "manifests": set(),
                    "clip_ids": [],
                    "voices": set(),
                    "moments": set(),
                    "line_groups": set(),
                    "takes": 0,
                    "takes_no_jimmy_dupes": 0,
                    "heats": [],
                },
            )
            rec["manifests"].add(mname)
            rec["clip_ids"].append(f"{mname}:{cid}")
            rec["voices"].update(cid_voices[cid])
            rec["moments"].update(cid_moments[cid])
            rec["line_groups"].update(cid_groups[cid])
            rec["takes"] += cid_takes[cid]
            # Optimized count: jimmy_b1 and jimmy_b2 duplicate jimmy takes 1:1
            if mname == "jimmy":
                rec["takes_no_jimmy_dupes"] += len(d["voices"].get("jimmy", {}).get(cid, []))
            else:
                rec["takes_no_jimmy_dupes"] += cid_takes[cid]
            rec["heats"].extend(cid_heats[cid])

    lines_out: list[dict[str, Any]] = []
    source_counts: Counter[str] = Counter()
    intonation_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()

    for en_txt in sorted(entries.keys()):
        rec = entries[en_txt]
        moments_sorted = sorted(rec["moments"])
        groups_sorted = sorted(rec["line_groups"])
        voices_sorted = sorted(rec["voices"])
        speaker_roles = classify_speaker_roles(voices_sorted)
        primary_cat = pick_primary_category(moments_sorted, groups_sorted)
        heats = rec["heats"]
        heat_mean = round(statistics.mean(heats), 3) if heats else None
        heat_min = round(min(heats), 3) if heats else None
        heat_max = round(max(heats), 3) if heats else None

        # Resolve PT-BR translation
        u = en_txt.strip().upper()
        u_strip = u.rstrip(".!?")
        if en_txt in NONVERBAL_CUES:
            pt_br = NONVERBAL_CUES[en_txt][0]
            trans_src = "nonverbal_cue"
        elif en_txt in PO_POLISH_OVERRIDES:
            pt_br = PO_POLISH_OVERRIDES[en_txt]
            trans_src = "pt_BR_po_polished"
        elif en_txt in NEW_TRANSLATIONS:
            pt_br = NEW_TRANSLATIONS[en_txt]
            trans_src = "new_translated"
        else:
            raw_pt: str | None = None
            trans_src = "pt_BR_po_reused"
            if u in po_radio:
                raw_pt = po_radio[u]
            elif u in po_any:
                raw_pt = po_any[u]
            else:
                for mc in rec["clip_ids"]:
                    if mc.startswith("east:EH_"):
                        hkey = mc.split(":", 1)[1][3:]
                        if hkey in hq_east:
                            raw_pt = hq_east[hkey]
                            trans_src = "hq_east_reused"
                            break
                if raw_pt is None and u_strip in po_radio:
                    raw_pt = po_radio[u_strip]
                elif raw_pt is None and u_strip in po_any:
                    raw_pt = po_any[u_strip]
            if raw_pt is None:
                raise KeyError(f"Missing PT-BR translation for: {en_txt!r}")
            pt_br = to_sentence_case_pt(raw_pt, en_txt, primary_cat, heat_mean)

        intonation, v4_tags, v4_text, is_nonverbal = analyze_intonation_and_tags(
            en=en_txt,
            pt_br=pt_br,
            primary_cat=primary_cat,
            moments=moments_sorted,
            speaker_roles=speaker_roles,
            heat_mean=heat_mean,
        )

        source_counts[trans_src] += 1
        intonation_counts[intonation] += 1
        category_counts[primary_cat] += 1

        lines_out.append(
            {
                "en": en_txt,
                "pt_br": pt_br,
                "translation_source": trans_src,
                "is_nonverbal": is_nonverbal,
                "manifests": sorted(rec["manifests"]),
                "clip_ids": sorted(rec["clip_ids"]),
                "voices": voices_sorted,
                "speaker_roles": speaker_roles,
                "moments": moments_sorted,
                "line_groups": groups_sorted,
                "primary_category": primary_cat,
                "takes": rec["takes"],
                "takes_optimized": rec["takes_no_jimmy_dupes"],
                "heat_mean": heat_mean,
                "heat_min": heat_min,
                "heat_max": heat_max,
                "intonation": intonation,
                "eleven_v4_tags": v4_tags,
                "eleven_v4_text": v4_text,
            }
        )

    spoken_lines = [x for x in lines_out if not x["is_nonverbal"]]
    nonverbal_lines = [x for x in lines_out if x["is_nonverbal"]]

    result: dict[str, Any] = {
        "schema_version": 1,
        "model_id": "eleven_v4",
        "language": "pt_BR",
        "summary": {
            "total_unique_lines": len(lines_out),
            "spoken_unique_lines": len(spoken_lines),
            "nonverbal_unique_lines": len(nonverbal_lines),
            "total_takes_all_voices": sum(x["takes"] for x in lines_out),
            "total_takes_optimized_no_jimmy_dupes": sum(x["takes_optimized"] for x in lines_out),
            "manifests": manifest_stats,
            "translation_sources": dict(sorted(source_counts.items())),
            "chars": {
                "unique_en": sum(len(x["en"]) for x in lines_out),
                "unique_pt_br": sum(len(x["pt_br"]) for x in lines_out),
                "unique_eleven_v4_text": sum(len(x["eleven_v4_text"]) for x in lines_out),
                "unique_spoken_pt_br": sum(len(x["pt_br"]) for x in spoken_lines),
                "unique_spoken_eleven_v4_text": sum(len(x["eleven_v4_text"]) for x in spoken_lines),
                "full_takes_en": sum(len(x["en"]) * x["takes"] for x in lines_out),
                "full_takes_pt_br": sum(len(x["pt_br"]) * x["takes"] for x in lines_out),
                "full_takes_eleven_v4_text": sum(len(x["eleven_v4_text"]) * x["takes"] for x in lines_out),
                "optimized_spoken_takes_pt_br": sum(len(x["pt_br"]) * x["takes_optimized"] for x in spoken_lines),
                "optimized_spoken_takes_eleven_v4_text": sum(len(x["eleven_v4_text"]) * x["takes_optimized"] for x in spoken_lines),
            },
            "by_intonation": dict(sorted(intonation_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
            "by_category": dict(sorted(category_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        },
        "intonation_profiles": INTONATION_PROFILES,
        "lines": lines_out,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


# Genuine international loanwords/acronyms identical in EN & PT-BR radio comms
ALLOWED_IDENTICAL = {
    "general", "major", "mayday", "mayday mayday", "rpg", "sniper", "hmmm",
    "fpv", "cqc", "salvo", "drone", "t-90", "bmp", "btr", "tos", "mt-lb",
    "grad", "hind", "kub",
}

FORBIDDEN_V4_SUBSTRINGS = [
    "(respirando)", "(tossindo)", "(rindo)", "(suspirando)",
    "respiração exausta", "respiração correndo", "respirando fundo",
    "tosse de atenção", "tossindo longo", "tossindo curto",
    "grito de guerra", "solte o ar", "dor aguda",
    "(battle cry)", "(breathing)", "(coughs)",
    "(cries out)", "(dying)", "(effort)", "(gasps)", "(groans)",
    "(laughs", "(screams)", "(sighs)", "(struggling)", "(sings about",
]

FORBIDDEN_V4_EXACT_BODIES = {
    "engasgando", "saltando", "levantando", "pensando", "surpreso",
    "irritado", "risada", "suspiro", "esforço", "morte", "grito", "dor",
}


def validate_radio_data(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    lines = data.get("lines", [])
    if not lines:
        return ["No lines found in radio_pt_BR.json"]

    seen_en: set[str] = set()
    for idx, item in enumerate(lines):
        en = item.get("en", "")
        pt = item.get("pt_br", "")
        v4 = item.get("eleven_v4_text", "")
        inton = item.get("intonation", "")
        tags = item.get("eleven_v4_tags", [])

        if en in seen_en:
            errors.append(f"[{idx}] Duplicate EN entry: {en!r}")
        seen_en.add(en)

        if not pt.strip():
            errors.append(f"[{idx}] Empty pt_br for {en!r}")
        if not v4.strip():
            errors.append(f"[{idx}] Empty eleven_v4_text for {en!r}")
        if inton not in INTONATION_PROFILES:
            errors.append(f"[{idx}] Unknown intonation {inton!r} for {en!r}")
        if not tags or not all(t.startswith("[") and t.endswith("]") for t in tags):
            errors.append(f"[{idx}] Invalid eleven_v4_tags {tags!r} for {en!r}")
        if v4.count("[") != v4.count("]") or v4.count("[") == 0:
            errors.append(f"[{idx}] Unbalanced or missing brackets in eleven_v4_text: {v4!r}")
        if "(" in v4 or ")" in v4:
            errors.append(f"[{idx}] Parenthetical cue leaked into eleven_v4_text: {v4!r}")

        v4_low = v4.lower()
        for bad in FORBIDDEN_V4_SUBSTRINGS:
            if bad in v4_low:
                errors.append(f"[{idx}] Forbidden literal stage direction {bad!r} in eleven_v4_text: {v4!r}")

        v4_body = re.sub(r"\[[^\]]+\]", "", v4_low).strip(" .!?…")
        if v4_body in FORBIDDEN_V4_EXACT_BODIES:
            errors.append(f"[{idx}] Forbidden literal cue body {v4_body!r} in eleven_v4_text: {v4!r}")

        if re.search(r"\b[12]\?", pt) or re.search(r"\b[12]\?", v4):
            errors.append(f"[{idx}] Take number artifact leaked: pt={pt!r} v4={v4!r}")

        # Check untranslated English (preserve Unicode accents so 'não' != 'no')
        en_norm = re.sub(r"[^\w\s-]", "", en.lower()).strip()
        pt_norm = re.sub(r"[^\w\s-]", "", pt.lower()).strip()
        if en_norm == pt_norm and en_norm not in ALLOWED_IDENTICAL:
            errors.append(f"[{idx}] Possibly untranslated English: {en!r} -> {pt!r}")

        # Check stray English-only words in PT-BR
        if not item.get("is_nonverbal"):
            if re.search(r"\b(the|their|they|your|with|you|are|enemy|friendly|hostile|target|grenade|medic|mortar|flank|retreat|cover)\b", pt.lower()):
                errors.append(f"[{idx}] Possible English leak in pt_br: {en!r} -> {pt!r}")

    # Verify summary matches actual lines
    if data.get("summary", {}).get("total_unique_lines") != len(lines):
        errors.append("Summary total_unique_lines mismatch")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare and validate Defilade PT-BR tactical radio script.")
    parser.add_argument("--dump-dir", type=Path, help="Directory containing lines__lines.json, lines__east.json, lines__jimmy.json")
    parser.add_argument("--probe", action="store_true", help="Run headless Defilade.exe probe to extract manifests into a temp dir")
    parser.add_argument("--game-dir", type=Path, default=DEFAULT_GAME_DIR, help="Path to Defilade installation directory")
    parser.add_argument("--out", type=Path, default=OUT_PATH, help="Output JSON path (default: data/radio_pt_BR.json)")
    parser.add_argument("--validate", action="store_true", help="Validate existing output JSON without rebuilding")
    args = parser.parse_args()

    if args.validate and not args.dump_dir and not args.probe:
        data = json.loads(args.out.read_text(encoding="utf-8"))
        errs = validate_radio_data(data)
        if errs:
            print(f"[FAIL] {len(errs)} validation errors:")
            for e in errs[:40]:
                print("  -", e)
            return 1
        s = data["summary"]
        print(f"[OK] Validated {args.out}: {s['total_unique_lines']} unique lines ({s['spoken_unique_lines']} spoken, {s['nonverbal_unique_lines']} nonverbal), 0 errors.")
        return 0

    if args.probe:
        with tempfile.TemporaryDirectory(prefix="defilade_radio_") as tmp:
            tmp_path = Path(tmp)
            run_godot_probe(args.game_dir, tmp_path)
            data = build_radio_json(tmp_path, args.out)
    elif args.dump_dir:
        data = build_radio_json(args.dump_dir, args.out)
    else:
        if args.out.exists():
            data = json.loads(args.out.read_text(encoding="utf-8"))
        else:
            parser.error("Provide --dump-dir <dir>, --probe, or --validate on an existing file.")
            return 2

    errs = validate_radio_data(data)
    if errs:
        print(f"[FAIL] {len(errs)} validation errors:")
        for e in errs[:40]:
            print("  -", e)
        return 1

    s = data["summary"]
    print(f"[OK] Wrote & validated {args.out}")
    print(f"     Unique lines: {s['total_unique_lines']} (spoken={s['spoken_unique_lines']}, nonverbal={s['nonverbal_unique_lines']})")
    print(f"     Manifests: { {k: v['unique_lines'] for k, v in s['manifests'].items()} }")
    print(f"     Sources: {s['translation_sources']}")
    print(f"     Chars: unique_pt={s['chars']['unique_pt_br']:,} | unique_v4={s['chars']['unique_eleven_v4_text']:,} | full_takes_pt={s['chars']['full_takes_pt_br']:,} | full_takes_v4={s['chars']['full_takes_eleven_v4_text']:,}")
    print(f"     Intonations: {s['by_intonation']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
