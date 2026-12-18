# Defilade — Tradução PT-BR (v0.2.0)

Mod de tradução **100% em português brasileiro (PT-BR)** para **Defilade** (Steam, Windows x64 — compatível com o buildid `27483321`), sem alterar nenhum arquivo original do jogo (`Defilade.exe` e `Defilade.pck` permanecem intactos).

## Destaques da v0.2.0

- **Tradução 100% PT-BR**: 12.583 strings de interface/scripts + 3.117 padrões dinâmicos em tempo de execução + legendas do tutorial e do instrutor.
- **Seletor de idioma nativo em Opções -> Idioma**: adiciona o botão **PORTUGUÊS** com a bandeira do Brasil ao lado de `ENGLISH` e `简体中文`, alternando o idioma instantaneamente sem reiniciar o jogo.
- **Auto-layout universal de UI**: proteção contra texto cortado ou estourado, com dimensionamento proporcional de botões da HUD, quebra de linhas em toggles e ajuste automático de fonte em controles.
- **Zero arquivos originais modificados**: seguro para multiplayer, replays, conquistas e atualizações do Steam.

## Como funciona

- `hid.dll`: proxy leve (importa apenas `KERNEL32.dll`) que encaminha todas as 47 exportações originais de `System32\hid.dll` e registra o autoload `defilade_ptbr/bootstrap.gd` via GDExtension (também desativa o envio de relatórios Sentry enquanto o mod estiver ativo).
- `defilade_ptbr/`: carrega o dicionário `messages_pt_BR.json`, padrões dinâmicos `patterns_pt_BR.json`, o seletor de idioma (`lang_picker.gd`), o auto-layout de UI (`ui_layout.gd`) e aplica o overlay em tempo de execução no cache do usuário (`%APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr`), mantendo lógica interna, multiplayer, replays e vozes inalterados.

## Instalação

### Pelo pacote de release (`v0.2.0`)

1. Baixe `Defilade_ptBR-win64-v0.2.0.zip` (~935 KB; SHA-256 em `dist/SHA256SUMS.txt`).
2. Extraia `hid.dll` e a pasta `defilade_ptbr\` diretamente na pasta do jogo (onde está `Defilade.exe`, ex.: `...\steamapps\common\Defilade\`).
3. Abra o jogo normalmente pelo Steam.

> **Linux / Steam Deck (Proton):** adicione `WINEDLLOVERRIDES="hid=n,b" %COMMAND%` nas Opções de Inicialização do jogo no Steam.

### Pelo repositório local (PowerShell)

```powershell
.\install.ps1
```

Ou indicando manualmente a pasta do jogo:

```powershell
.\install.ps1 -GameDir "D:\Games\Steam\steamapps\common\Defilade"
```

## Trocar idioma, desativar ou desinstalar

- **Dentro do jogo:** acesse **Opções -> Idioma** e selecione `PORTUGUÊS`, `ENGLISH` ou `简体中文` (troca em tempo real, sem reiniciar).
- **Via arquivo de configuração:** edite `defilade_ptbr\config.cfg` na pasta do jogo e defina `lang = "pt_BR"`, `"en"` ou `"zh_CN"`.
- **Desinstalação completa:** remova `hid.dll` e `defilade_ptbr\` da pasta do jogo (e opcionalmente `%APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr`), ou execute:

```powershell
.\uninstall.ps1
```

## Compilação e publicação

Requisitos: Visual Studio 2022 Build Tools (`cl`/`ml64`) e Python 3 com `polib`.

```powershell
loader\win\build_win.bat
python scripts\verify.py
python scripts\build.py --version v0.2.0
```

Para instruções de publicação no GitHub Releases, Nexus Mods e Guias da Comunidade Steam, consulte [`docs/PUBLISH_GUIDE.md`](docs/PUBLISH_GUIDE.md) (com textos prontos em [`docs/STEAM_GUIDE.bbcode`](docs/STEAM_GUIDE.bbcode) e [`docs/NEXUS_DESCRIPTION.bbcode`](docs/NEXUS_DESCRIPTION.bbcode)).

## Créditos e Licença

Código do loader e arquitetura de tradução em tempo de execução adaptados de [Minidoracat/Defilade_zh](https://github.com/Minidoracat/Defilade_zh) sob licença **MIT** (veja `LICENSE`).
