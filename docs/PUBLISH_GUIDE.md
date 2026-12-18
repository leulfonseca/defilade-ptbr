# Guia de Publicação — Defilade PT-BR (v0.3.0)

Este guia reúne o passo a passo para publicar o mod **Defilade PT-BR** no **GitHub Releases**, no **Nexus Mods** e nos **Guias da Comunidade Steam**, além de explicar a situação atual da Oficina Steam (Steam Workshop) e como migrar caso a desenvolvedora habilite o suporte no futuro.

---

## Por que ainda não existe publicação na Oficina Steam (Steam Workshop)?

Até o momento, **Defilade** (Steam App ID `5246700`, desenvolvido pela **RBGames**) **não possui a Oficina Steam (Steam Workshop) habilitada** no Steamworks. Sem que a desenvolvedora ative o módulo UGC/Workshop e defina o ponto de montagem de mods no jogo, não é possível enviar itens diretamente para a Oficina.

Por esse motivo, a comunidade de localização do jogo (como `Defilade_zh` e `Defilade_ru`) adota o fluxo padrão de três canais:

1. **GitHub Releases** — hospedagem principal do código-fonte aberto, do pacote `.zip` compilado e do arquivo `SHA256SUMS.txt`.
2. **Nexus Mods (categoria Defilade)** — vitrine central para jogadores que buscam mods com paginação, imagens e histórico de versões.
3. **Guia da Comunidade Steam** — ponto de descoberta dentro do próprio cliente Steam, direcionando os jogadores brasileiros aos links de download e instruções de instalação.

---

## Pré-checklist antes de publicar

Antes de subir os arquivos, confirme que o pacote da versão está atualizado e verificado:

1. Execute a verificação e o empacotamento (caso ainda não tenha feito):
   ```powershell
   python scripts\verify.py
   python scripts\build.py --version v0.3.0
   ```
2. Confirme os artefatos de lançamento:
   - `Instalar_Defilade_PTBR.bat` (~55 KB; instalador gráfico 1-clique online/offline).
   - `dist\Defilade_ptBR-win64-v0.3.0.zip` (~953 KB; contém `Instalar_Defilade_PTBR.bat`, `hid.dll` e a pasta `defilade_ptbr\`).
   - `dist\Defilade_ptBR_Vozes-v0.2.0.zip` (~16,2 MB; pacote opcional de dublagem PT-BR com elenco Nassif + Daniel + Eliel e DSP autêntico de rádio militar VHF: 802 `.ogg` + `tutorial_pt_BR.json` em `defilade_ptbr\audio_pt_BR\`).
   - `dist\SHA256SUMS.txt`:
     ```text
     e888942ff81bd803c29cf04c82d4c6b320eb9b712254f408d601cdb2d46a5d11  Instalar_Defilade_PTBR.bat
     2fc160ebac086d501391821df334394091652fcac6a24824f40dfa54ec6c440b  Defilade_ptBR-win64-v0.3.0.zip
     28a2e7d1ce67c1ee477352bfd9385886312187e6e346d6bca1c350ca428dd0f1  Defilade_ptBR_Vozes-v0.2.0.zip
     ```
3. (Recomendado) Capture 4 a 5 capturas de tela em 1920x1080 dentro do jogo para ilustrar as páginas do GitHub, Nexus Mods e Steam:
   - Menu principal traduzido.
   - Tela **Opções -> Idioma** exibindo o botão **PORTUGUÊS** com a bandeira do Brasil.
   - HUD tática em combate (mostrando botões proporcionais e texto sem cortes).
   - Legenda do tutorial/instrutor ou tela de campanha/briefing em PT-BR.
4. (Opcional, recomendado para transparência) Envie `dist\hid.dll` ou `dist\Defilade_ptBR-win64-v0.3.0.zip` ao [VirusTotal](https://www.virustotal.com/) e guarde o link da análise. Como `hid.dll` é uma DLL proxy não assinada (ainda que importe exclusivamente `KERNEL32.dll` e seja 100% open-source), disponibilizar o SHA-256 e o código-fonte evita dúvidas dos jogadores.

---

## Passo 1: Publicar no GitHub e criar a Release (`v0.3.0`)

### 1.1. Preparar o repositório Git (caso ainda não esteja versionado)

Verifique se já há um repositório Git inicializado na pasta do projeto. Caso não haja:

```powershell
git init -b main
```

Garanta que arquivos temporários e intermediários de build (`temp/`, `dist/win64_stage/`, `__pycache__/`, `*.pyc`) estejam no `.gitignore`, mantendo `README.md`, `LICENSE`, `install.ps1`, `uninstall.ps1`, `data/`, `loader/`, `mod/`, `scripts/`, `tests/` e `docs/` versionados.

Faça o commit inicial e conecte ao repositório público criado no GitHub (ex.: `https://github.com/leulfonseca/defilade-ptbr`):

```powershell
git add .
git commit -m "feat: v0.3.0 PT-BR voice loader, ElevenLabs v4 voice pack script, 1-click GUI installer & Steam guide"
git push -u origin main
```

### 1.2. Criar a tag e a GitHub Release

**Opção A — Via GitHub CLI (`gh`):**

```powershell
gh release create v0.3.0 `
  Instalar_Defilade_PTBR.bat `
  dist\Defilade_ptBR-win64-v0.3.0.zip `
  dist\Defilade_ptBR_Vozes-v0.2.0.zip `
  dist\SHA256SUMS.txt `
  --target main `
  --latest `
  --title "Defilade PT-BR v0.3.0 (buildid 27483321)" `
  --notes-file -
```

**Opção B — Via interface web do GitHub:**

1. Acesse o repositório -> aba **Releases** -> **Draft a new release**.
2. Em **Choose a tag**, crie a tag `v0.3.0` apontando para `main`.
3. Em **Release title**, use: `Defilade PT-BR v0.3.0 (buildid 27483321)`.
4. Anexe os quatro arquivos em **Attach binaries**:
   - `Instalar_Defilade_PTBR.bat`
   - `dist\Defilade_ptBR-win64-v0.3.0.zip`
   - `dist\Defilade_ptBR_Vozes-v0.2.0.zip`
   - `dist\SHA256SUMS.txt`
5. Cole a descrição sugerida abaixo e clique em **Publish release**.

#### Modelo de Release Notes (GitHub)

```markdown
## Defilade — Tradução PT-BR v0.3.0

Compatível com **Defilade** (Steam, Windows x64, buildid `27483321`).

### Instalação com 1 Clique (Mais Fácil — Windows)
1. Feche o Defilade.
2. Baixe **`Instalar_Defilade_PTBR.bat`** abaixo e dê **dois cliques**.
3. Escolha se deseja instalar apenas os textos ou também a **Dublagem de Vozes PT-BR** e clique em **Instalar / Atualizar**.

### Novidades e destaques
- **Instalador Gráfico com 1 Clique (`Instalar_Defilade_PTBR.bat`)**: detecta a pasta do Defilade automaticamente, baixa/verifica integridade SHA-256 e permite instalar, atualizar ou desinstalar sem usar terminal.
- **Pacote Opcional de Vozes PT-BR (`Defilade_ptBR_Vozes-v0.2.0.zip`, ~16,2 MB)**: dublagem em português brasileiro com elenco dedicado (**Nassif** no Tutorial, **Daniel** no Alto Comando Ocidental e **Eliel** no Alto Comando Oriental) e **processamento DSP autêntico de rádio militar VHF** para o Tutorial completo (10 clipes com legendas/cues sincronizados) e Alto Comando Ocidental e Oriental (792 clipes com rádio militar VHF e variantes `_post` — total de 802 `.ogg`).
- **100% traduzido para português brasileiro**: 12.583 textos de interface e scripts + 3.117 padrões dinâmicos em tempo de execução + legendas do tutorial e do instrutor.
- **Seletor de idioma nativo em Opções -> Idioma**: alterna textos e vozes instantaneamente entre `ENGLISH`, `简体中文` e `PORTUGUÊS` (com bandeira do Brasil) sem reiniciar o jogo.
- **Auto-layout universal de UI**: dimensionamento proporcional de botões na HUD, quebra de linhas para toggles e ajuste automático de fonte em controles para evitar cortes de texto.
- **Zero arquivos originais modificados**: `Defilade.exe` e `Defilade.pck` permanecem intactos — seguro para multiplayer, replays e atualizações do Steam.

### Verificação de integridade (SHA-256)
e888942ff81bd803c29cf04c82d4c6b320eb9b712254f408d601cdb2d46a5d11  Instalar_Defilade_PTBR.bat
2fc160ebac086d501391821df334394091652fcac6a24824f40dfa54ec6c440b  Defilade_ptBR-win64-v0.3.0.zip
28a2e7d1ce67c1ee477352bfd9385886312187e6e346d6bca1c350ca428dd0f1  Defilade_ptBR_Vozes-v0.2.0.zip

### Licença e créditos
Distribuído sob licença **MIT**. Arquitetura do loader e tradução em tempo de execução adaptadas de [Minidoracat/Defilade_zh](https://github.com/Minidoracat/Defilade_zh) (MIT).
```

---

## Passo 2: Publicar no Nexus Mods (categoria Defilade)

1. Acesse o [Nexus Mods](https://www.nexusmods.com/) e faça login na sua conta.
2. No menu superior, clique em **Upload** -> **Upload a Mod**.
3. Em **Game**, selecione **Defilade** (`nexusmods.com/defilade`).
4. Preencha os campos principais:
   - **Mod Name**: `Defilade - Tradução PT-BR (Português Brasileiro)`
   - **Mod Language**: `Portuguese (Brazilian)` (ou `Portuguese`)
   - **Category**: `Translations` (ou `Localization` / `User Interface`, conforme as categorias disponíveis no jogo)
   - **Version**: `0.3.0`
   - **Short Summary**: `Tradução 100% PT-BR para Defilade (12.583 textos + 3.117 padrões dinâmicos), pacote opcional de vozes PT-BR, instalador 1-clique, seletor nativo com bandeira do Brasil e auto-layout de UI.`
   - **Description**: alterne o editor para modo **BBCode / Source**, abra `docs/NEXUS_DESCRIPTION.bbcode` (já apontando para `leulfonseca/defilade-ptbr`) e cole o conteúdo completo.
5. Em **Permissions and Credits**:
   - **Author**: seu nome/usuário + `defilade-ptbr contributors`.
   - **Credits**: mencione explicitamente `Minidoracat/Defilade_zh` (MIT License) pela arquitetura original do loader e do runtime de tradução, e a `RBGames` pelo jogo Defilade.
   - **Distribution / Modification Permissions**: alinhar com a licença **MIT** (permitir modificação e redistribuição com atribuição).
6. Em **Files**:
   - Envie `dist\Defilade_ptBR-win64-v0.3.0.zip` como **Main File**.
   - **File Name**: `Defilade PT-BR v0.3.0 (buildid 27483321)`
   - **Version**: `0.3.0`
   - **Description**: `Extraia e execute Instalar_Defilade_PTBR.bat (ou extraia direto na pasta do Defilade). SHA-256: 2fc160ebac086d501391821df334394091652fcac6a24824f40dfa54ec6c440b`
   - Envie `dist\Defilade_ptBR_Vozes-v0.2.0.zip` como **Optional File** (`Version: 0.2.0`, `SHA-256: 28a2e7d1ce67c1ee477352bfd9385886312187e6e346d6bca1c350ca428dd0f1`).
   - **Nota sobre gerenciadores (Vortex)**: como o pacote instala `hid.dll` e `defilade_ptbr\` na pasta raiz do jogo (ao lado de `Defilade.exe`), oriente os usuários a usar a **instalação manual** (extrair o `.zip` na pasta do jogo), a menos que a extensão do jogo no Vortex esteja configurada para implantar direto na raiz.
7. Em **Images**: adicione a imagem principal (banner/capa) e as capturas de tela do jogo traduzido.
8. Revise a pré-visualização e clique em **Publish Mod**. Copie o número do mod na URL (`https://www.nexusmods.com/defilade/mods/SEU_ID_NEXUS`).

---

## Passo 3: Publicar o Guia na Comunidade Steam

O Guia da Comunidade Steam é o principal ponto de entrada para jogadores que procuram tradução diretamente no hub do Defilade.

1. Acesse o Hub da Comunidade do Defilade no Steam:
   ```text
   https://steamcommunity.com/app/5246700/guides/
   ```
2. Clique em **Criar um guia** (*Create a Guide*).
3. Preencha os dados iniciais:
   - **Título**: `Tradução PT-BR Completa + Vozes PT-BR (100% Português Brasileiro) — v0.3.0`
   - **Idioma**: `Português (Brasil)`
   - **Categorias**: marque **Modding or Configuration** (Modificações ou Configuração) e, se apropriado, **Game Modes** / **Walkthroughs**.
   - **Imagem de capa**: envie uma imagem limpa (ex.: 512x512 ou 16:9 com o logo/tela do jogo + selo "PT-BR").
   - **Descrição curta**: `Mod de tradução 100% PT-BR para Defilade com seletor de idioma nativo em Opções (bandeira do Brasil), auto-layout de interface e zero alteração nos arquivos originais do jogo.`
4. Abra `docs/STEAM_GUIDE.bbcode` e substitua `SEU_ID_NEXUS` pelo ID real do mod no Nexus Mods (o link do GitHub Releases já aponta para `leulfonseca/defilade-ptbr`).
5. No editor do Guia Steam:
   - Você pode colar todo o conteúdo em uma única seção (usando `[h1]` para organizar os blocos) **ou** dividir cada bloco `[h1]...[/h1]` em seções separadas do guia (o que gera índice clicável automático na lateral direita do Steam).
   - **Dica sobre links externos no Steam**: o Steam exibe uma tela padrão de aviso ao clicar em links externos e costuma liberar GitHub e Nexus Mods normalmente; ainda assim, testar os links na pré-visualização antes de publicar garante que nenhum URL foi bloqueado.
6. Envie as capturas de tela em **Imagens do Guia** e insira-as nas seções relevantes.
7. Altere a visibilidade para **Público** e publique.
8. (Opcional) Abra um tópico curto nas Discussões do Defilade (`https://steamcommunity.com/app/5246700/discussions/`) apresentando a tradução e linkando o Guia Steam.

---

## Passo 4: Manutenção em atualizações do jogo

- **Pequenos patches do Defilade**: como o mod não modifica `Defilade.exe` nem `Defilade.pck`, atualizações do Steam não corrompem o jogo. O patcher em tempo de execução detecta mudanças e reconstrói automaticamente o cache em `%APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr`.
- **Quando novas strings forem adicionadas pela RBGames**:
  1. Atualize `data/pt_BR.po` (e `data/patterns.json`, se necessário).
  2. Rode `python scripts\verify.py` (0 erros / 0 avisos).
  3. Gere o novo pacote com `python scripts\build.py --version v0.X.Y`.
  4. Publique a nova Release no GitHub, atualize o Main File e o Changelog no Nexus Mods e atualize a versão/SHA-256 no Guia Steam.

---

## Futuro: Como migrar para a Oficina Steam (quando a RBGames habilitar)

Quando a RBGames ativar o Steam Workshop para o App ID `5246700`, há dois cenários possíveis para migração:

### Cenário A — Suporte nativo a pacotes de localização / `.pck` via Workshop (ideal)
Se a desenvolvedora adicionar carregamento nativo de arquivos de tradução (`.po`, `.translation`, `.json` ou `.pck` de recursos) a partir da pasta de mods da Oficina:
1. Remova a dependência do loader `hid.dll` no pacote da Oficina — o item do Workshop passará a conter apenas os arquivos de tradução (e, se suportado pelo jogo, o script de auto-layout/bandeira).
2. Mantenha o `data/pt_BR.po` como fonte única de verdade no GitHub e adicione um alvo de build em `scripts/build.py` para exportar no formato exigido pela RBGames (incluindo o manifesto de mod do jogo, ex.: `mod.json` / `workshop.cfg`).
3. Envie o pacote pelo uploader oficial do jogo ou via **SteamCMD** (`workshop_build_item` com arquivo `.vdf` apontando para `appid "5246700"`).
4. Atualize o Guia da Comunidade Steam, o README e o Nexus Mods indicando que a instalação recomendada passou a ser **1 clique ("Inscrever-se") na Oficina Steam**, mantendo GitHub/Nexus como espelho para instalações manuais ou versões legadas.

### Cenário B — Oficina limitada a mapas/cenários (sem suporte nativo a tradução)
Se a RBGames habilitar a Oficina apenas para mapas ou campanhas sem carregar traduções/scripts de UI:
- Continue distribuindo o mod via **GitHub Releases + Nexus Mods + Guia Steam** normalmente, pois o carregamento por `hid.dll` seguirá sendo necessário para injetar o dicionário em tempo de execução sem alterar `Defilade.pck`.
