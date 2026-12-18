# Estudo de Viabilidade — Dublagem de Vozes em PT-BR (Defilade)

**Build analisada:** Defilade `v0.1.249` (Steam buildid `27483321`, Godot Engine `4.7.1-stable defilade_mt7z`)  
**Escopo:** Inventário real de áudio de voz em `res://Assets/Audio/`, viabilidade técnica sem alterar `Defilade.pck`, validação da API ElevenLabs (modelos e cota atual) e plano recomendado em fases.

---

## Resumo Executivo (Veredito)

**Sim — a dublagem em PT-BR é tecnicamente viável e não exige modificar `Defilade.pck` nem `Defilade.exe`.**  
No entanto, dublar **todo** o jogo de uma só vez tem complexidade e custo muito desiguais entre os sistemas de áudio:

| Escopo | Viabilidade | Créditos ElevenLabs (est. c/ margem 20%) | Cabe na cota atual (43.288)? | Peso do pack | Recomendação |
| --- | --- | --- | --- | --- | --- |
| **Fase 1: Tutorial + QG (`tutorial/` + `hq/`)** | **Alta** (clipes `.ogg` individuais) | **~17.500** (~14.700 base) | **Sim (~40% da cota)** | ~15–20 MB | **Executar primeiro (piloto)** |
| **Fase 1B: Instrutor (`tutorial_mission/`)** | **Alta** (suporte já pronto no código; ainda sem voz em EN) | **~9.600** (~8.000 base) | **Sim (acum. ~62%)** | ~6–8 MB | **Opcional na Fase 1** |
| **Fase 2: Rádio de Esquadrão (`radio/`)** | **Média** (13 atlas `.ogg` + rebake de timestamps JSON) | **~65.000–108.000** | Não (2–3 ciclos Starter ou 1 mês Creator) | ~25–30 MB | **Avaliar após piloto** |
| **Fase 3: Gritos 3D (`shouts/`)** | **Baixa/Complexa** (24 atlas `.ogg` c/ reverb/EQ espacial + 185 MB) | **~16.000–35.000** | Parcial, mas esforço DSP muito alto | ~150–185 MB | **Manter original ou deixar por último** |

**Conclusão prática:** Vale muito a pena avançar com um **pacote opcional de dublagem PT-BR (Fase 1: Tutorial + QG)** separado do mod de texto (~1 MB), usando a cota já disponível na conta ElevenLabs (`eleven_v4`), sem custo adicional e sem quebrar atualizações do jogo.

---

## 1. Inventário Exato de Áudio de Voz no Jogo

Na build exportada, o Godot não embute `.ogg`/`.wav` soltos em `res://Assets/Audio/`; ele armazena arquivos `.import` apontando para recursos compilados em `res://.godot/imported/` (`AudioStreamOggVorbis` e `AudioStreamWAV`).

### Tabela consolidada das 5 pastas de voz

| Pasta (`res://Assets/Audio/...`) | Arquivos `.import` | Clipes `.ogg` de voz | SFX `.wav` (não-fala) | Vozes / locutores | Falas / takes nos manifestos | Caracteres EN (→ est. PT-BR +12%) | Duração total (áudio) | Tamanho importado |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| **`tutorial/`** | 10 | **10** | 0 | **1** | 10 clipes (`tutorial.json`, 484 palavras) | 2.597 (→ ~2.910) | 189,0 s (3m09s) | 1,88 MB |
| **`tutorial_mission/`** | 0 | **0** *(não existe no `.pck`)* | 0 | **1** *(previsto)* | 74 falas em `first_battle_lines.gd` (1.431 palavras) | 7.109 (→ ~7.960) | — *(modo texto)* | 0 MB |
| **`hq/`** | 911 | **792** *(396 limpos + 396 `_post`)* | 119 *(109 `fx/` + 10 `type/`)* | **2** *(West + East)* | 99 IDs × 2 takes × 2 lados = 396 takes limpos (`words.json`) | 10.444 (→ ~11.700) | ~13,6 min limpos *(~27,2 min c/ `_post`)* | 18,09 MB |
| **`radio/`** | 79 | **13 atlas** (`lines/*.ogg`) | 66 (`fx/*.wav`) | **13** *(4 West, 6 East, 3 Jimmy)* | **5.804 fatias/takes** em 3 JSONs (`lines`, `east`, `jimmy`) | 80.076 (→ ~89.700) | 8.010,3 s (2h13m) | 29,19 MB |
| **`shouts/`** | 24 | **24 atlas** *(4 vozes × 6 variantes)* | 0 | **4** *(3 East, 1 West)* | 180 linhas únicas (`bank.json`); 1.307 entradas de `takes` | 2.881 únicos / 9.343 no manifesto *(varia c/ nº de takes)* | ~1h29m base *(8h53m nas 6 variantes)* | 185,43 MB |
| **TOTAL (existentes)** | **1.024** | **839 `.ogg`** | **185 `.wav`** | **20 vozes** *(+1 coach)* | — | — | — | **234,59 MB** |

### Detalhes estruturais críticos de cada pasta

1. **`tutorial/` (10 arquivos individuais, 1 voz)**  
   - Clipes `tut_01.ogg` a `tut_10.ogg` (~14–24 s cada).
   - `tutorial.json` armazena timestamps palavra-a-palavra (`{"w", "t", "d"}`) para exibir as legendas sincronizadas. O nosso mod já traduz essas legendas para PT-BR (`messages_pt_BR.json`).
   - **Nota:** Ao dublar em PT-BR, o `tutorial.json` deve receber os novos timestamps de cada palavra — a própria API da ElevenLabs (`/with-timestamps`) retorna esse alinhamento automaticamente.

2. **`tutorial_mission/` (0 arquivos na build `v0.1.249`)**  
   - A pasta ainda não existe no `Defilade.pck`; `coach_voice.gdc` roda no modo fallback (`"text only until a voice is recorded"`).
   - O código do jogo (`coach_voice.gdc` + `coach_screen.gdc`) já está pronto para ler `res://Assets/Audio/tutorial_mission/` (`lines.json` com campo `file` + `wave.json`). Como nosso mod já traduziu as 74 falas via `coach_pt_BR.zip`, é tecnicamente possível adicionar voz PT-BR ao instrutor mesmo antes da dublagem oficial em inglês.

3. **`hq/` (792 `.ogg` de voz, mas apenas 396 precisam de síntese)**  
   - Dividido em `west/` (396 `.ogg`) e `east/` (396 `.ogg`). Cada lado tem **198 clipes limpos** (`HC001_1.ogg`..`HC099_2.ogg`, 99 eventos × 2 takes) e **198 cópias `_post`** (`HC001_1_post.ogg`) com efeito de rádio aplicado.
   - Os 396 arquivos `_post` **não precisam gastar créditos na ElevenLabs**: basta aplicar localmente uma cadeia DSP/FFmpeg (filtro passa-banda 300–3400 Hz + leve saturação/compressão) sobre os 396 `.ogg` limpos.
   - Os 119 `.wav` em `fx/` e `type/` são ruídos de rádio e teletipo — permanecem intocados.

4. **`radio/` (13 atlas contínuos, não clipes avulsos)**  
   - Cada voz em `radio/lines/` é **um único `.ogg` longo** (de 5 s em `east_s5.ogg` até 16 min em `east_s3.ogg`) contendo centenas de falas emendadas, indexadas por `[inicio, duracao, ...]` em 3 manifestos:
     - `lines.json` (West): 4 vozes (`boris`, `daniel`, `hunter`, `thomas`) — 571 textos únicos, 2.973 takes, 34.100 chars EN.
     - `east.json` (East): 6 vozes (`east_hq`, `east_s1`..`east_s5`) — 1.487 takes, 22.813 chars EN.
     - `jimmy.json`: 3 vozes (`jimmy`, `jimmy_b1`, `jimmy_b2`) — 448 textos × 3 = 1.344 takes, 23.163 chars EN. *(Otimização: `jimmy_b1` e `jimmy_b2` repetem exatamente os mesmos 448 textos de `jimmy`; reaproveitá-los ou reduzi-los economiza ~15.400 chars).*
   - Exige um script de *rebake* (similar ao `tools/bake_radio.py` citado no código) para concatenar os novos `.ogg` e regerar os offsets `[inicio, duracao]` nos 3 JSONs.

5. **`shouts/` (24 atlas gigantes com acústica espacial pré-assada)**  
   - 4 vozes (`east_man1`, `east_man2`, `east_man3`, `west_man1`) × **6 variantes acústicas** (`dry_grass`, `dry_snow`, `wet_farm_grass`, `wet_farm_snow`, `wet_forest_grass`, `wet_forest_snow`), cada atlas com ~20–24 minutos de duração, somando **185,43 MB**.
   - `bank.json` indexa 180 linhas curtas (`BS001`..`BS180`, ex.: *"Contact!"*, *"Taking fire!"*) com múltiplos takes por voz.
   - Reconstruir `shouts/` exige não só gerar os gritos e refazer os offsets do `bank.json`, mas também reproduzir os perfis de EQ e reverberação por ambiente (`farm`/`forest` × `grass`/`snow`) e distribuir quase 200 MB de áudio.

---

## 2. Viabilidade Técnica no Defilade (Sem Modificar `Defilade.pck`)

### Como o jogo carrega áudio hoje

A inspeção dos scripts compilados (`.gdc`) confirmou que todos os sistemas de voz carregam os `.ogg` via `load()` / `ResourceLoader`:
- `res://scripts/ui/tutorial.gdc` → `res://Assets/Audio/tutorial/` + `tutorial.json`
- `res://scripts/fx/coach_voice.gdc` → `res://Assets/Audio/tutorial_mission/` + `lines.json`
- `res://scripts/fx/hq_voice.gdc` → `res://Assets/Audio/hq/{west|east}/%s_%d%s.ogg`
- `res://scripts/fx/radio_book.gdc` → `res://Assets/Audio/radio/lines/{voz}.ogg` + JSONs
- `res://scripts/fx/battle_shouts.gdc` → `res://Assets/Audio/shouts/{atlas}.ogg` + `bank.json`

### APIs confirmadas no runtime do Defilade (`Godot 4.7.1-stable`)

A sonda headless validou diretamente via `ClassDB` que o executável do jogo expõe:
- `AudioStreamOggVorbis.load_from_file(path)` — **Disponível**
- `AudioStreamOggVorbis.load_from_buffer(bytes)` — **Disponível**
- `AudioStreamWAV.load_from_file` / `load_from_buffer` — **Disponível**
- `ProjectSettings.load_resource_pack(zip_path, replace_files)` — **Disponível** (já utilizado pelo `patcher.gd`!)

### Arquitetura recomendada de injeção em runtime

Existem duas estratégias possíveis sem tocar no `Defilade.pck`:

1. **Hook leve em `.gdc` + `AudioStreamOggVorbis.load_from_file()` (Recomendada)**  
   - O nosso `patcher.gd` já aplica callbacks leves em `.gdc` em memória/cache. Basta interceptar a chamada de carga de áudio nos scripts de voz (`tutorial.gdc`, `hq_voice.gdc`, `radio_book.gdc`, `battle_shouts.gdc`, `coach_voice.gdc`) para chamar `bootstrap.gd.load_voice(res_path)`.
   - Se o idioma ativo for `pt_BR` (e o pack de voz estiver instalado) e existir o arquivo correspondente em `defilade_ptbr/audio_pt_BR/.../*.ogg`, o mod retorna `AudioStreamOggVorbis.load_from_file(disk_path)`; caso contrário, retorna o `load(res_path)` original em inglês.
   - **Vantagens decisivas:**
     - **Independe de hashes `.godot/imported/*.oggvorbisstr`**: não quebra se a RBGames reimportar áudios em um patch futuro.
     - **Compatível com troca dinâmica de idioma nas Opções**: trocar entre `ENGLISH`, `简体中文` e `PORTUGUÊS` alterna também a voz (e permite um toggle independente `Vozes: PT-BR / Original`).
     - **Distribuição modular**: o mod de texto continua pesando ~1 MB; a dublagem é instalada como pacote opcional (`defilade_ptbr/audio_pt_BR/`).

2. **Overlay de JSON via `ProjectSettings.load_resource_pack()` (Complementar)**  
   - Para manifestos de tempo (`tutorial.json`, `radio/lines/*.json`, `shouts/bank.json`), mantemos exatamente o mecanismo de `.zip` overlay que o `patcher.gd` já usa hoje para as legendas do tutorial e do instrutor.

---

## 3. Análise da API ElevenLabs (Modelos Reais e Cota da Conta)

Consulta somente-leitura realizada diretamente em `GET /v1/models` e `GET /v1/user/subscription` utilizando a variável de ambiente `ELEVENLABS_API_KEY` configurada na máquina (nenhum crédito consumido, nenhuma credencial ou dado pessoal exposto).

### Modelos disponíveis na conta (verificados ao vivo)

| `model_id` | Nome | Tipo | Suporta PT? | Fator de custo | Limite/req | Observação prática |
| --- | --- | --- | :---: | :---: | ---: | --- |
| **`eleven_v4`** | **Eleven v4** | TTS | **Sim** (129 idiomas) | `1.0x` | 100.000 chars | **Confirmado na conta!** Modelo mais recente, rápido e emotivo. Melhor escolha para dublagem PT-BR baseada no texto já traduzido. |
| **`eleven_v4_turbo`** | **Eleven v4 Turbo** | TTS | **Sim** (129 idiomas) | `1.0x` | 100.000 chars | Variante de baixa latência do v4 (mesmo custo por caractere). |
| `eleven_v3` | Eleven v3 | TTS | Sim (74 idiomas) | `1.0x` | 5.000 chars | Geração anterior, exige mais engenharia de prompt. |
| `eleven_multilingual_v2` | Eleven Multilingual v2 | TTS | Sim (29 idiomas) | `1.0x` | 10.000 chars | Muito estável e previsível, com controle explícito de `style`. |
| **`eleven_voice_changer_v2`** | **Voice Changer v2** | STS (Voice Conversion) | Sim (29 idiomas) | `1.0x` | 10.000 chars | Preserva timing/entonação em 48 kHz, **mas não traduz idioma** (exige gravação humana prévia em PT-BR). |
| `eleven_multilingual_sts_v2` | Voice Changer v1 Multilingual | STS | Sim (29 idiomas) | `1.0x` | 10.000 chars | Versão anterior de conversão voz-para-voz (também não traduz). |

### Como preservar timbre e entonação na prática

O **Eleven v4 (`eleven_v4`) existe**, mas é um modelo **Text-to-Speech (TTS)** (`can_do_voice_conversion: false`). Para atender ao pedido de *"traduzir mantendo a mesma entonação e voz"*, há três caminhos distintos:

1. **TTS com `eleven_v4` + controle expressivo (Recomendado)**  
   - Usa o texto **PT-BR já traduzido e revisado** (mantendo 100% de consistência com a terminologia militar da interface/legendas).
   - A entonação é guiada pela pontuação, direção emocional suportada pelo `eleven_v4` e escolha de timbres equivalentes para cada papel (instrutor calmo, comandante QG firme, soldado sob fogo).
   - **Atenção legal/ética sobre clonagem de voz (IVC):** Embora a conta permita *Instant Voice Cloning* (`can_use_instant_voice_cloning: true`), clonar a voz dos dubladores originais extraída do `.pck` **para redistribuição pública** (GitHub/Nexus) sem autorização expressa da RBGames e dos atores envolve risco de violação de direitos de voz e dos Termos da ElevenLabs. Para distribuição pública, o caminho seguro é usar **vozes licenciadas da ElevenLabs Voice Library (PT-BR)** com perfil vocal próximo ao original; clonagem só deve ser usada para testes privados ou com autorização.

2. **ElevenLabs Dubbing API (Automática)**  
   - Traduz e dubla preservando prosódia automaticamente a partir do áudio original, porém custa ~2.000 créditos por minuto (sem marca d'água) — inviável em larga escala no plano Starter — e gera tradução automática sem respeitar o glossário tático PT-BR do mod.

3. **Voice Changer (`eleven_voice_changer_v2`)**  
   - Mantém entonação exata, mas **não traduz inglês → português**: só funciona se um humano gravar as falas em PT-BR primeiro.

### Status atual da conta ElevenLabs vs. Custo Estimado

- **Plano atual:** `starter` (ativo, renovação mensal, extensão automática desabilitada)
- **Créditos/caracteres no ciclo:** `2.233` usados de `45.521` → **`43.288` créditos restantes**
- **Slots de voz personalizados:** `9` de `10` em uso → **apenas `1` slot livre** *(relevante caso se queira adicionar vozes da biblioteca ou clones: seria necessário liberar slots ou reutilizar vozes já salvas / gerenciar temporariamente via API)*
- **Instant Voice Cloning (IVC):** habilitado | **Professional Voice Cloning (PVC):** indisponível no Starter

**Comparativo de custo (TTS `eleven_v4`, fator `1.0` crédito/caractere + 20% de margem para re-gerações):**

| Pacote | Chars EN | Est. Chars PT-BR (+12%) | Créditos c/ margem (+20%) | % da cota restante (43.288) |
| --- | ---: | ---: | ---: | ---: |
| **Tutorial (`tutorial/`, 10 clipes)** | 2.597 | ~2.910 | **~3.500** | 8,1% |
| **HQ completo (`hq/`, 396 takes limpos West+East)** | 10.444 | ~11.700 | **~14.040** | 32,4% |
| **Subtotal Fase 1 (`tutorial` + `hq`)** | **13.041** | **~14.610** | **~17.540** | **40,5% (cabe com folga!)** |
| **+ Instrutor (`tutorial_mission/`, 74 falas — opcional)** | 7.109 | ~7.960 | **~9.550** | +22,1% (acum. **62,6%**) |
| **Rádio (`radio/` otimizado: sem `jimmy_b1`/`b2`, 1–2 takes)** | ~50.000 | ~56.000 | **~67.200** | 155% *(excede Starter)* |
| **Rádio (`radio/` integral: todos os 5.804 takes)** | 80.076 | ~89.700 | **~107.640** | 249% *(excede Starter)* |
| **Gritos 3D (`shouts/` base: 4 vozes × 180 linhas × 1–2 takes)** | ~11.500–23.000 | ~13.000–26.000 | **~15.600–31.200** | 36%–72% *(mas alto custo DSP)* |

---

## 4. Plano Recomendado em Fases

### Fase 1 — Piloto de Alto Impacto (Recomendado iniciar por aqui)
- **Escopo:** `tutorial/` (10 clipes, 1 voz) + `hq/` (396 takes limpos West & East, 2 vozes + geração local dos 396 `_post` via FFmpeg). Opcionalmente, `tutorial_mission/` (74 falas do instrutor).
- **Por que começar aqui:**
  1. **Maior impacto perceptivo:** cobre 100% da experiência inicial do jogador e todos os avisos estratégicos do QG durante qualquer partida.
  2. **Baixa complexidade técnica:** são arquivos `.ogg` individuais (sem rebake de atlas nem convolução acústica 3D).
  3. **Custo zero adicional:** consome ~17.500 créditos (~27.100 com `tutorial_mission`), cabendo com sobra nos **43.288 créditos** já disponíveis na conta Starter.
  4. **Download leve:** ~15–20 MB em um pacote opcional (`Defilade_ptBR_Vozes_v0.1.zip`), mantendo o mod principal de texto enxuto (~1 MB).
- **Entregáveis técnicos da Fase 1:**
  - Hook de áudio no `patcher.gd` + `bootstrap.gd` com `AudioStreamOggVorbis.load_from_file()` e fallback transparente para EN.
  - Tradução revisada das 198 entradas de `hq/east/words.json` (muitas já existem no `pt_BR.po`).
  - Script offline `scripts/build_voice_pack.py` (com cache local por hash de texto para nunca gastar créditos duplicados) usando `eleven_v4` + `/with-timestamps` para regerar `tutorial.json` sincronizado + FFmpeg para gerar os `_post.ogg` do QG.

### Fase 2 — Rádio de Esquadrão (`radio/lines/`) — Expansão Posterior
- **Escopo:** 13 vozes (ou 11 vozes se `jimmy_b1`/`b2` forem derivados via DSP), 5.804 fatias.
- **Pré-requisitos:** Validar aceitação da Fase 1 com a comunidade; construir ferramenta de *rebake* de atlas `.ogg` + JSONs (`lines.json`, `east.json`, `jimmy.json`); alocar ~70k–110k créditos (ex.: 1 mês no plano Creator ou 2–3 ciclos do Starter).

### Fase 3 — Gritos 3D (`shouts/`) — Não Recomendada no Curto Prazo
- **Motivos:** Peso de ~185 MB, necessidade de replicar 6 perfis acústicos (`dry`/`wet` × `farm`/`forest` × `grass`/`snow`) com resposta ao impulso, e baixa naturalidade de TTS em gritos curtos sob estresse extremo de combate. Além disso, manter os gritos de campo originais (especialmente na facção East) preserva a imersão tática sem atrapalhar a compreensão do jogo.

---

## Próxima Decisão Sugerida

1. **Aprovar ou não o piloto da Fase 1 (`tutorial/` + `hq/`, ~17.500 créditos na cota atual).**
2. **Escolher a política de vozes:** usar vozes licenciadas PT-BR da ElevenLabs Voice Library (100% seguro para distribuição pública no GitHub/Nexus) ou testes privados com clonagem.
3. **Decidir se `tutorial_mission/` (74 falas do instrutor, +~9.500 créditos) entra já na Fase 1** — seria um diferencial único do mod PT-BR, já que o jogo base ainda não possui áudio gravado para essa missão.
