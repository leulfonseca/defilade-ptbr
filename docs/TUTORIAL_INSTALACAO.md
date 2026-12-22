# Tutorial Completo de Instalação — Defilade em Português (PT-BR)

Este guia explica passo a passo como instalar a **Tradução PT-BR (`v0.5.1`)** e o **Pacote Opcional de Dublagem 100% PT-BR (`v0.4.0`)** no **Defilade** (Steam), de forma simples e segura — mesmo que você nunca tenha instalado um mod antes.

> **Segurança garantida:** o mod **não modifica nenhum arquivo original do jogo** (`Defilade.exe` e `Defilade.pck` permanecem 100% intactos). Você pode jogar online, assistir replays, conquistar troféus e atualizar o jogo na Steam normalmente.

---

## Índice

1. [Pré-requisitos](#1-pré-requisitos)
2. [Como encontrar a pasta do Defilade na Steam](#2-como-encontrar-a-pasta-do-defilade-na-steam)
3. [Instalação do Mod de Tradução (Textos, UI e Seletor de Idioma)](#3-instalação-do-mod-de-tradução-textos-ui-e-seletor-de-idioma)
4. [Instalação do Pacote Opcional de Vozes PT-BR](#4-instalação-do-pacote-opcional-de-vozes-pt-br)
5. [Como ativar e trocar o idioma dentro do jogo](#5-como-ativar-e-trocar-o-idioma-dentro-do-jogo)
6. [Instalação no Linux e Steam Deck (Proton)](#6-instalação-no-linux-e-steam-deck-proton)
7. [Como atualizar, desativar temporariamente ou desinstalar](#7-como-atualizar-desativar-temporariamente-ou-desinstalar)
8. [Solução rápida de problemas](#8-solução-rápida-de-problemas)

---

## 1. Pré-requisitos

Antes de começar, verifique estes pontos rápidos:

- **Defilade instalado pela Steam** (Windows 64 bits, ou Linux / Steam Deck usando Proton).
- **Feche completamente o Defilade** antes de copiar ou substituir arquivos. Se o jogo estiver aberto, o Windows vai bloquear a cópia do arquivo `hid.dll`.
- **Remova traduções anteriores de terceiros**, caso você já tenha usado outro mod que utilize `hid.dll` (como traduções em chinês ou russo).
- Um programa para abrir arquivos `.zip` (o próprio Explorador de Arquivos do Windows 10/11 já faz isso nativamente, assim como 7-Zip ou WinRAR).

**Onde baixar os arquivos oficiais:**
- Página oficial de lançamentos: **[github.com/leulfonseca/defilade-ptbr/releases](https://github.com/leulfonseca/defilade-ptbr/releases)**
  - **Mais Fácil — Instalador Gráfico (1 Clique):** `Instalar_Defilade_PTBR.bat` *(baixa e instala textos e vozes automaticamente — também vem incluído dentro do `.zip`)*
  - **Obrigatório (instalação manual — Tradução + Interface):** `Defilade_ptBR-win64-v0.5.1.zip` (~1 MB)
  - **Opcional (instalação manual — Dublagem 100% PT-BR):** `Defilade_ptBR_Vozes-v0.4.0.zip` (~39,2 MB)

---

## 2. Como encontrar a pasta do Defilade na Steam

Você precisa saber exatamente onde está o arquivo `Defilade.exe`. O jeito mais rápido de abrir essa pasta é pela própria Steam:

1. Abra a **Steam** e clique em **Biblioteca**.
2. Encontre **Defilade** na lista de jogos à esquerda.
3. Clique com o **botão direito** em cima de **Defilade**.
4. Passe o mouse sobre **Gerenciar** e clique em **Explorar arquivos locais**.

Uma janela do Explorador de Arquivos vai abrir diretamente na pasta do jogo. Normalmente o caminho se parece com um destes exemplos:

```text
C:\Program Files (x86)\Steam\steamapps\common\Defilade
D:\Games\Steam\steamapps\common\Defilade
```

Para ter certeza de que está na pasta certa, procure os arquivos **`Defilade.exe`** e **`Defilade.pck`** lá dentro. Deixe essa janela aberta para o próximo passo.

---

## 3. Instalação do Mod de Tradução (Textos, UI e Seletor de Idioma)

Escolha o método que fizer mais sentido para você:

- **Método 1 (Mais Fácil — Instalador Gráfico com 1 Clique):** recomendado para todos os jogadores no Windows! Não precisa entender de código, usar terminal nem extrair pastas manualmente — ele detecta o Defilade na Steam e instala textos + vozes sozinho.
- **Método 2 (ZIP manual):** ideal se você prefere copiar os arquivos manualmente ou está no Linux/Steam Deck.
- **Método 3 (Script `install.ps1`):** apenas para quem clonou e compilou o código-fonte do repositório no GitHub.

### Método 1 (Mais Fácil) — Instalador Gráfico com 1 Clique (`Instalar_Defilade_PTBR.bat`)

1. Feche o Defilade e acesse **[github.com/leulfonseca/defilade-ptbr/releases](https://github.com/leulfonseca/defilade-ptbr/releases)**.
2. Baixe o arquivo **`Instalar_Defilade_PTBR.bat`** *(ele também já vem dentro do `Defilade_ptBR-win64-v0.5.1.zip`)*.
3. Dê **dois cliques** em **`Instalar_Defilade_PTBR.bat`**.
   - Se o Windows SmartScreen mostrar uma tela azul de proteção (comum em instaladores independentes), clique em **Mais informações** → **Executar assim mesmo**.
4. A janela **Instalador — Defilade Tradução PT-BR** vai abrir automaticamente:
   - Confira o campo **Pasta do jogo**: ele encontra o Defilade na Steam sozinho e mostra **✔ Defilade encontrado!** em verde *(caso necessário, clique em **Procurar...** para apontar a pasta manualmente)*.
   - Deixe marcada a **Tradução de Textos** e marque/desmarque a **Dublagem de Vozes PT-BR (opcional, ~39 MB)** como preferir.
   - Clique no botão dourado **Instalar / Atualizar** e aguarde a barra de progresso chegar a 100%.
5. Pronto! Pode fechar o instalador e abrir o Defilade normalmente pela Steam.

> **Funciona online e offline:** se você baixou apenas o `.bat`, ele baixa automaticamente a versão mais recente do GitHub Releases e verifica a integridade (`SHA256SUMS.txt`). Se você extraiu o `.zip` e deu dois cliques no `.bat` de dentro da pasta, ele instala diretamente os arquivos locais!

### Método 2 — Instalação manual pelo arquivo ZIP

1. Acesse **[github.com/leulfonseca/defilade-ptbr/releases](https://github.com/leulfonseca/defilade-ptbr/releases)** e baixe **`Defilade_ptBR-win64-v0.5.1.zip`**.
2. Abra o arquivo `.zip` baixado. Dentro dele existem na raiz:
   - o instalador gráfico **`Instalar_Defilade_PTBR.bat`** *(se quiser, basta extrair e dar dois cliques nele)*
   - o arquivo **`hid.dll`**
   - a pasta **`defilade_ptbr`**
3. **Para instalar manualmente, arraste ou extraia `hid.dll` e a pasta `defilade_ptbr` diretamente para a pasta do Defilade** (a mesma pasta onde fica `Defilade.exe`).
   - Se o Windows perguntar se deseja substituir arquivos de uma versão anterior do mod, clique em **Substituir os arquivos no destino**.
4. **Atenção ao erro mais comum:** não deixe os arquivos presos dentro de uma pasta extra (por exemplo, `Defilade\Defilade_ptBR-win64-v0.5.1\hid.dll` está **errado**). O arquivo `hid.dll` precisa ficar **lado a lado** com `Defilade.exe`.

### Método 3 — Instalação automática via `install.ps1` (Repositório local)

Se você clonou o repositório do GitHub e já executou o build (`loader\win\build_win.bat` e `python scripts\build.py --version v0.5.1`), abra o PowerShell na pasta do projeto e rode:

```powershell
.\install.ps1
```

O script detecta automaticamente todas as bibliotecas da Steam instaladas no seu PC. Se quiser informar o caminho do jogo manualmente:

```powershell
.\install.ps1 -GameDir "D:\Games\Steam\steamapps\common\Defilade"
```

> **Nota:** o `install.ps1` atualiza o mod base preservando automaticamente `defilade_ptbr\audio_pt_BR\` (vozes) e seu `config.cfg`.

### Como a pasta do Defilade deve ficar após instalar o mod base

Confira se a estrutura da sua pasta está igual a esta:

```text
Defilade\
├── Defilade.exe                  <-- arquivo original do jogo (intacto)
├── Defilade.pck                  <-- arquivo original do jogo (intacto)
├── hid.dll                       <-- loader do mod (obrigatório na raiz)
└── defilade_ptbr\                <-- pasta principal do mod
    ├── bootstrap.gd
    ├── config.cfg
    ├── credit.gd
    ├── lang_picker.gd
    ├── messages_pt_BR.json
    ├── patcher.gd
    ├── patterns_pt_BR.json
    ├── translator.gd
    ├── ui_layout.gd
    └── voice_loader.gd
```

Pronto! Se você só quer a tradução de textos e interface, já pode abrir o Defilade pela Steam. Se também quiser as vozes dubladas em português, siga para o passo 4.

---

## 4. Instalação do Pacote Opcional de Vozes PT-BR

O **Pacote de Vozes 100% PT-BR (`Defilade_ptBR_Vozes-v0.4.0.zip`, ~39,2 MB)** é um complemento opcional que dubla **100% das falas do Defilade** em português brasileiro, contendo **2.835 arquivos**:

- **Tutorial completo (`10` clipes — voz: Nassif):** narração nativa em PT-BR com perfil de microfone de briefing e legendas/marcações visuais (*cues*) sincronizadas (`tutorial_pt_BR.json`).
- **Comandos de QG — Oeste (`Daniel`) e Leste (`Eliel`):** todas as `792` falas de rádio de Alto Comando com **DSP autêntico de rádio militar VHF** e variantes `_post.ogg`.
- **Rádio Tático de Soldados — Oeste, Leste e Jimmy (`Dantas`, `Talis`, `Davi`, `Felipe`, `Cambero`, `Eliel`):** `1.403` clipes únicos (`2.297` mapeamentos em `radio/index.json`) processados pela cadeia de rádio militar em tempo real do jogo.
- **Gritos 3D de Combate no Mapa — Oeste e Leste (`Dantas`, `Talis`, `Felipe`, `Cambero`):** todas as `157` falas faladas nos dois lados (`628` `.ogg` `dry` 48 kHz + `wet` 32 kHz com reverberação de campo aberto). Efeitos não-verbais (dor, tosse, respiração) mantêm o áudio original.

> **100% opcional e controlável ao vivo:** se você **não** instalar este pacote, o mod funciona normalmente com textos em PT-BR e áudio original em inglês. Se instalar, você pode ligar ou desligar a dublagem a qualquer momento em **Opções → SOM → Dublagem PT-BR** (sem reiniciar e mantendo os textos traduzidos).

### Passo a passo para instalar as vozes

> **Dica mais fácil:** se você usou o **Instalador Gráfico (`Instalar_Defilade_PTBR.bat`)** com a caixinha **Dublagem de Vozes PT-BR** marcada, as vozes já foram instaladas automaticamente — você pode pular esta seção!

Para instalar manualmente via `.zip`:

1. Certifique-se de que o **Mod de Tradução (`v0.5.1`)** do passo 3 já está instalado e que o jogo está **fechado**.
2. Baixe **`Defilade_ptBR_Vozes-v0.4.0.zip`** em **[github.com/leulfonseca/defilade-ptbr/releases](https://github.com/leulfonseca/defilade-ptbr/releases)**.
3. Extraia o conteúdo do `.zip` **diretamente na pasta raiz do Defilade** (a mesma pasta do `Defilade.exe`).
   - Dentro do `.zip` já existe a estrutura `defilade_ptbr\audio_pt_BR\`, portanto o Windows vai mesclar automaticamente com a pasta `defilade_ptbr\` que você já criou.
   - Se o Windows perguntar se deseja mesclar a pasta `defilade_ptbr`, clique em **Sim**.

### Como a pasta `defilade_ptbr\` deve ficar com as vozes instaladas

```text
Defilade\
├── Defilade.exe
├── Defilade.pck
├── hid.dll
└── defilade_ptbr\
    ├── bootstrap.gd
    ├── config.cfg
    ├── ... (demais arquivos do mod base)
    └── audio_pt_BR\                  <-- Pacote de Vozes 100% PT-BR (2.835 arquivos)
        ├── tutorial\                 <-- 10 .ogg + tutorial_pt_BR.json sincronizado
        ├── hq\
        │   ├── west\                 <-- 396 .ogg (QG Oeste + rádio VHF)
        │   └── east\                 <-- 396 .ogg (QG Leste + rádio VHF)
        ├── radio\                    <-- 1.403 .ogg + index.json (Oeste + Leste + Jimmy)
        └── shouts\                   <-- 628 .ogg dry/wet (Gritos 3D Oeste + Leste)
```

> **Dica de verificação:** confira que **não** ficou uma pasta duplicada como `defilade_ptbr\defilade_ptbr\audio_pt_BR\`. A pasta `audio_pt_BR` deve ficar diretamente dentro de `Defilade\defilade_ptbr\`.

---

## 5. Como ativar e trocar o idioma dentro do jogo

Por padrão, o mod já abre o Defilade diretamente em **Português (PT-BR)**. Na primeira inicialização, o mod cria automaticamente um pequeno cache na pasta de dados do usuário — isso leva apenas alguns instantes.

Para trocar de idioma a qualquer momento sem sair da partida:

1. No menu principal ou no menu de pausa, clique em **Opções** (*Options*).
2. Localize a linha **Idioma** (*Language*).
3. Clique diretamente no botão desejado:
   - 🇧🇷 **PORTUGUÊS** — ativa textos, interface e (se instalado) vozes em PT-BR
   - **ENGLISH** — volta para o inglês original (textos e vozes)
   - **简体中文** — ativa o chinês simplificado

4. Para ligar ou desligar apenas a dublagem mantendo os textos em português, use **Opções → SOM → `Dublagem PT-BR`** (`LIGADO` / `DESLIGADO`).

A troca é **instantânea**, sem precisar reiniciar o jogo, e sua preferência é salva automaticamente em `defilade_ptbr\config.cfg`.

---

## 6. Instalação no Linux e Steam Deck (Proton)

No Linux e no Steam Deck, o Defilade roda por meio do **Proton**, que por padrão ignora arquivos `.dll` extras colocados na pasta do jogo até você autorizá-lo.

### Passo a passo

1. No Steam Deck, mude para o **Modo Desktop** (ou use sua Steam normal no Linux).
2. Abra a pasta local do jogo pela Steam: **Biblioteca** → clique com o botão direito (ou ícone de engrenagem) em **Defilade** → **Gerenciar** → **Explorar arquivos locais**.
3. Extraia `Defilade_ptBR-win64-v0.5.1.zip` (e, se desejar, `Defilade_ptBR_Vozes-v0.4.0.zip`) diretamente nessa pasta, exatamente como nos diagramas dos passos 3 e 4.
4. Volte à Steam, clique com o botão direito (ou engrenagem) em **Defilade** → **Propriedades** → aba **Geral**.
5. No campo **Opções de inicialização** (*Launch Options*), cole exatamente o comando abaixo (respeitando maiúsculas e minúsculas):

```bash
WINEDLLOVERRIDES="hid=n,b" %command%
```

6. Feche a janela de Propriedades e inicie o jogo normalmente.

> **O que esse comando faz?** Ele informa ao Proton para carregar primeiro a `hid.dll` nativa (`n`) presente na pasta do Defilade e usar a biblioteca interna (`b`) como fallback — exatamente o necessário para o mod iniciar.

---

## 7. Como atualizar, desativar temporariamente ou desinstalar

### Como atualizar após um patch do Defilade ou nova versão do mod

- **Quando o Defilade recebe uma atualização na Steam:** o jogo não perde o mod e nenhum arquivo original fica corrompido. Na maioria das vezes, o mod detecta a mudança e reconstrói o cache sozinho ao abrir o jogo.
- **Quando sair uma nova versão do mod de tradução:** feche o jogo, baixe o novo `Defilade_ptBR-win64-vX.Y.Z.zip` e extraia por cima da pasta do Defilade, substituindo `hid.dll` e os arquivos dentro de `defilade_ptbr\`. A pasta `defilade_ptbr\audio_pt_BR\` (se você instalou as vozes) não será apagada na extração manual.

### Como desativar temporariamente (sem apagar os arquivos)

Abra o arquivo **`defilade_ptbr\config.cfg`** com o Bloco de Notas:

- **Para deixar em inglês mantendo o seletor de idioma no menu**, altere:
  ```ini
  lang = "en"
  ```
- **Para desligar completamente o mod**, altere:
  ```ini
  enabled = false
  ```

Salve o arquivo. Para reativar depois, basta voltar para `enabled = true` e `lang = "pt_BR"`.

### Como desinstalar completamente

Como nenhum arquivo original do jogo foi alterado, a remoção é 100% limpa.

**Remoção com 1 clique (Instalador Gráfico):**
1. Feche o Defilade.
2. Dê dois cliques em **`Instalar_Defilade_PTBR.bat`** e clique no botão **Desinstalar**.
3. Ele verifica por segurança se `hid.dll` pertence ao mod, remove `hid.dll` e `defilade_ptbr\` e oferece a opção de limpar o cache automaticamente.

**Remoção manual:**
1. Feche o Defilade.
2. Abra a pasta do jogo (`Defilade\`) e apague:
   - o arquivo **`hid.dll`**
   - a pasta **`defilade_ptbr\`** *(isso também remove o pacote de vozes, caso tenha sido instalado)*
3. *(Opcional)* Apague a pasta de cache do mod:
   - Pressione **`Win + R`**, cole o caminho abaixo e aperte **Enter**:
     ```text
     %APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr
     ```
   - Volte um nível para `Defilade` e apague a pasta `defilade_ptbr`.

**Remoção automática (para quem usa o repositório local):**
```powershell
.\uninstall.ps1
```
*(Opcional: use `-KeepCache` para preservar o cache ou `-GameDir "caminho"` se quiser especificar a pasta.)*

---

## 8. Solução rápida de problemas

### Erro ao copiar ou substituir `hid.dll` ("arquivo em uso" ou "acesso negado")
O Defilade ainda está aberto (ou ficou rodando em segundo plano).
- Feche o jogo completamente.
- Se o erro persistir, abra o **Gerenciador de Tarefas** (`Ctrl + Shift + Esc`), procure por `Defilade.exe`, clique em **Finalizar tarefa** e tente extrair novamente.

### O jogo continuou totalmente em inglês após instalar
Confira estes quatro pontos em ordem:
1. **`hid.dll` está ao lado de `Defilade.exe`?** Um erro muito comum é extrair tudo dentro de uma pasta extra como `Defilade\Defilade_ptBR-win64-v0.5.1\`. Mova `hid.dll` e `defilade_ptbr\` para a raiz da pasta `Defilade\`.
2. **O antivírus removeu `hid.dll`?** Veja o item abaixo sobre falso positivo.
3. **Verifique `defilade_ptbr\config.cfg`:** abra no Bloco de Notas e confirme que está com `enabled = true` e `lang = "pt_BR"`.
4. **Está no Linux / Steam Deck?** Confirme se adicionou `WINEDLLOVERRIDES="hid=n,b" %command%` (com `%command%` em letras minúsculas) nas Opções de inicialização da Steam.

### O Windows Defender ou antivírus bloqueou/alertou sobre `hid.dll`
Isso é um **falso positivo comum** em DLLs proxy sem assinatura digital paga.
- O `hid.dll` deste projeto é totalmente aberto, auditável no GitHub, importa apenas `KERNEL32.dll` e encaminha as funções originais da `System32\hid.dll` enquanto carrega o script da tradução.
- Você pode conferir a integridade do arquivo baixado comparando o hash no arquivo `SHA256SUMS.txt` disponível na página oficial de releases.
- Se o Windows Defender colocou `hid.dll` em quarentena: abra **Segurança do Windows → Proteção contra vírus e ameaças → Histórico de proteção**, restaure o arquivo e, se necessário, adicione a pasta do Defilade nas exclusões.

### Erro ou conflito com outro `hid.dll` já existente
Outros mods de tradução (como `Defilade_zh` ou `Defilade_ru`) também usam `hid.dll` como ponto de entrada.
- O script `install.ps1` detecta automaticamente quando existe uma `hid.dll` de terceiros e bloqueia a instalação por segurança.
- Para resolver, remova primeiro a `hid.dll` e a pasta do outro mod, e depois instale o `defilade-ptbr`.

### Os textos estão em português, mas as vozes continuam em inglês
1. Confirme que você baixou e extraiu o pacote separado **`Defilade_ptBR_Vozes-v0.4.0.zip`** (ele não vem dentro do `.zip` base de ~1 MB).
2. Verifique se o caminho ficou exatamente `Defilade\defilade_ptbr\audio_pt_BR\` contendo `tutorial\`, `hq\`, `radio\` e `shouts\` (sem pasta `defilade_ptbr` duplicada).
3. Confira se o idioma ativo em **Opções → Idioma** é **PORTUGUÊS** (`lang = "pt_BR"`) e se **Opções → SOM → Dublagem PT-BR** está **LIGADO** (`dub = true`).

### Textos estranhos, desatualizados ou erro após um patch do Defilade
Limpe o cache local do mod para forçar uma reconstrução limpa:
1. Feche o Defilade.
2. Pressione **`Win + R`**, digite o caminho abaixo e aperte **Enter**:
   ```text
   %APPDATA%\Godot\app_userdata\Defilade\defilade_ptbr
   ```
3. Apague todos os arquivos dentro dessa pasta (ou apague a pasta `defilade_ptbr` inteira dentro de `app_userdata\Defilade`).
4. Abra o jogo novamente pela Steam — o cache será recriado automaticamente.

---

### Ainda precisa de ajuda?

Abra uma *Issue* em **[github.com/leulfonseca/defilade-ptbr/issues](https://github.com/leulfonseca/defilade-ptbr/issues)** informando sua versão do mod, se está no Windows ou Linux/Steam Deck e o que aconteceu.
