# Defilade — Tradução e Dublagem 100% PT-BR (v0.5.7)

Mod de tradução **100% em português brasileiro (PT-BR)** para **Defilade** (Steam, Windows x64 — compatível com `v0.1.277` / buildid `27690032`), com **pacote opcional de dublagem 100% PT-BR**, sem alterar nenhum arquivo original do jogo (`Defilade.exe` e `Defilade.pck` permanecem intactos).

> **Novo por aqui?** Leia o **[Tutorial Completo de Instalação (Passo a Passo)](docs/TUTORIAL_INSTALACAO.md)** — com instruções para iniciantes, diagramas de pastas, pacote de vozes, Steam Deck/Linux e solução de problemas.
> *(Versão pronta para copiar e colar nos Guias/Discussões da Steam em [`docs/STEAM_GUIDE.bbcode`](docs/STEAM_GUIDE.bbcode).)*

## Destaques da v0.5.7

- **Tradução 100% PT-BR**: 13.110 strings de interface/scripts + 3.229 padrões dinâmicos em tempo de execução + legendas do tutorial e do instrutor.
- **Textos do jogo `v0.1.277`**: modo Ruptura (*Breakthrough*), mapas novos, estilos de iluminação, demolição de construções, tutorial interativo, páginas novas da wiki e tela de jogos salvos. As notas de atualização do jogo e alguns textos raros ainda podem aparecer em inglês.
- **Pacote Opcional de Dublagem 100% PT-BR (`Defilade_ptBR_Vozes-v0.5.0.zip`, ~38,1 MB — 2.835 arquivos)**: cobre **todas as falas do jogo** em português brasileiro com elenco brasileiro dedicado (**Nassif**, **Daniel**, **Eliel**, **Dantas**, **Talis**, **Davi**, **Felipe** e **Cambero**):
  - **Tutorial completo** (`10` clipes em microfone de briefing + legendas/cues sincronizados)
  - **Alto Comando / QG Oeste e Leste** (`792` clipes com processamento DSP autêntico de rádio militar VHF)
  - **Rádio Tático de Soldados — Oeste, Leste e Jimmy** (`1.403` clipes / `2.297` mapeamentos de frases passando pelo rádio militar em tempo real do jogo)
  - **Gritos 3D de Combate no Mapa — Oeste e Leste** (`628` arquivos `dry` 48 kHz + `wet` 32 kHz com reverberação de campo aberto)
  - Totalmente opcional: se não instalado, o jogo usa automaticamente o áudio original em inglês sem erros.
- **Opção `Dublagem PT-BR: LIGADO / DESLIGADO` em Opções → SOM**: ativa ou desativa toda a dublagem ao vivo sem reiniciar, mantendo os textos em PT-BR (incluindo os previews de volume *Alto comando* e *Gritos*).
- **Seletor de idioma nativo em Opções → Idioma**: adiciona o botão 🇧🇷 **PORTUGUÊS** com a bandeira do Brasil ao lado de `ENGLISH` e `简体中文`, alternando textos e vozes instantaneamente sem reiniciar o jogo.
- **Auto-layout universal de UI**: proteção contra texto cortado ou estourado, com dimensionamento proporcional de botões da HUD, quebra de linhas em toggles, ajuste automático de fonte e botões da tela de Vitória/Derrota preservados.
- **Zero arquivos originais modificados**: seguro para multiplayer, replays, conquistas e atualizações do Steam.

## Como funciona

- `hid.dll`: proxy leve (importa apenas `KERNEL32.dll`) que encaminha todas as 47 exportações originais de `System32\hid.dll` e registra o autoload `defilade_ptbr/bootstrap.gd` via GDExtension (também desativa o envio de relatórios Sentry enquanto o mod estiver ativo).
- `defilade_ptbr/`: carrega o dicionário `messages_pt_BR.json`, padrões dinâmicos `patterns_pt_BR.json`, o seletor de idioma (`lang_picker.gd`), o auto-layout de UI (`ui_layout.gd`), o carregador opcional de dublagem (`voice_loader.gd` → `defilade_ptbr/audio_pt_BR/`) e aplica o overlay em tempo de execução no cache do usuário (`%APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr`), mantendo lógica interna, multiplayer e replays inalterados.

## Instalação rápida

> Para instruções detalhadas com passo a passo pela Steam, diagramas de pastas e solução de problemas, consulte [`docs/TUTORIAL_INSTALACAO.md`](docs/TUTORIAL_INSTALACAO.md).

### Método 1 (Mais Fácil) — Instalador Gráfico com 1 Clique (Windows)

Não precisa mexer em código, terminal nem procurar pastas manualmente:

1. Feche o Defilade e acesse **[GitHub Releases](https://github.com/leulfonseca/defilade-ptbr/releases)**.
2. Baixe o arquivo **`Instalar_Defilade_PTBR.bat`** (também incluído dentro do `.zip` da tradução) e dê **dois cliques** nele.
   - *(Se o Windows SmartScreen exibir um aviso azul por ser um arquivo baixado da internet, clique em **Mais informações** → **Executar assim mesmo**.)*
3. Na janela gráfica do instalador:
   - Ele **detecta automaticamente** a pasta do Defilade na Steam (ou você pode escolher clicando em **Procurar...**).
   - Escolha se deseja instalar apenas a **Tradução de Textos** ou também a **Dublagem de Vozes PT-BR**.
   - Clique em **Instalar / Atualizar** e aguarde concluir.
4. Abra o jogo normalmente pela Steam! *(O mesmo instalador também possui botão **Desinstalar** com 1 clique.)*

### Método 2 — Instalação manual pelo arquivo `.zip` (`v0.5.7`)

1. Feche o Defilade e acesse **[GitHub Releases](https://github.com/leulfonseca/defilade-ptbr/releases)**.
2. Baixe **`Defilade_ptBR-win64-v0.5.7.zip`** (~1 MB) e extraia `hid.dll` e a pasta `defilade_ptbr\` diretamente na pasta do jogo (onde está `Defilade.exe`, ex.: `...\steamapps\common\Defilade\`). *(O `.zip` também traz `Instalar_Defilade_PTBR.bat`, que instala offline ao receber dois cliques.)*
3. *(Opcional — Dublagem 100% PT-BR)* Baixe **`Defilade_ptBR_Vozes-v0.5.0.zip`** (~38,1 MB) e extraia na mesma pasta do jogo (cria `defilade_ptbr\audio_pt_BR\`).
4. Abra o jogo normalmente pelo Steam.

> **Linux / Steam Deck (Proton):** adicione `WINEDLLOVERRIDES="hid=n,b" %command%` nas Opções de Inicialização do jogo no Steam.

### Método 3 — Pelo repositório local (PowerShell)

```powershell
.\install.ps1
```

Ou indicando manualmente a pasta do jogo:

```powershell
.\install.ps1 -GameDir "D:\Games\Steam\steamapps\common\Defilade"
```

## Trocar idioma, desativar ou desinstalar

- **Dentro do jogo:** acesse **Opções → Idioma** para trocar entre 🇧🇷 `PORTUGUÊS`, `ENGLISH` e `简体中文`, e **Opções → SOM → Dublagem PT-BR** para ligar ou desligar as vozes em português mantendo os textos traduzidos (tudo em tempo real, sem reiniciar).
- **Via arquivo de configuração:** edite `defilade_ptbr\config.cfg` na pasta do jogo e defina `lang = "pt_BR"`, `"en"` ou `"zh_CN"`, `dub = true` ou `false` (ou `enabled = false` para desativar temporariamente).
- **Desinstalação completa:** abra `Instalar_Defilade_PTBR.bat` e clique em **Desinstalar** (1 clique), ou remova manualmente `hid.dll` e `defilade_ptbr\` da pasta do jogo (e opcionalmente `%APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr`), ou execute:

```powershell
.\uninstall.ps1
```

## Compilação e publicação

Requisitos: Visual Studio 2022 Build Tools (`cl`/`ml64`) e Python 3 com `polib`.

```powershell
loader\win\build_win.bat
python scripts\verify.py
python scripts\build.py --version v0.5.7
```

Para instruções de publicação no GitHub Releases, Nexus Mods e Guias da Comunidade Steam, consulte [`docs/PUBLISH_GUIDE.md`](docs/PUBLISH_GUIDE.md) (com textos prontos em [`docs/STEAM_GUIDE.bbcode`](docs/STEAM_GUIDE.bbcode) e [`docs/NEXUS_DESCRIPTION.bbcode`](docs/NEXUS_DESCRIPTION.bbcode)).

## Créditos e Licença

Código do loader e arquitetura de tradução em tempo de execução adaptados de [Minidoracat/Defilade_zh](https://github.com/Minidoracat/Defilade_zh) sob licença **MIT** (veja `LICENSE`).
