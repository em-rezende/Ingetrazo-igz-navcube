# Plugin NavCube Overlay para IngeTrazo (`igz_navcube`)

Um cubo de navegação 3D interativo no estilo CAD para o **IngeTrazo**, inspirado nas ferramentas padrão de navegação de *viewports* encontradas em aplicações CAD e BIM modernas, como o Autodesk AutoCAD e Revit.

---

- **Autor:** Ezequiel M. Rezende
- **Data:** 2026-12-26
- **Versão:** 1.1.1
- **Licença:** [GPL-3.0-or-later](https://www.gnu.org/licenses/gpl-3.0.html)
  (mesma do IngeTrazo — ver [LICENSE](LICENSE))

---

![NavCube Overlay em ação](screenshots/igz_navcube.png)

## Recursos Principais

* **Cubo de Viewport 3D Interativo**: Clique em qualquer face, aresta ou vértice do cubo 3D para reorientar instantaneamente a câmera. As vistas canônicas (`Topo`, `Base`, `Frente`, `Trás`, `Direita`, `Esquerda`) acionam diretamente os comandos nativos **Standard Views** do IngeTrazo, garantindo ortogonalidade exata ao plano XY e orientação com o Norte (`+Y`) para cima na vista `TOPO`, enquanto arestas e vértices utilizam interpolação suave por quatérnios (SLERP).
* **Anel de Bússola Dinâmico e Pontos Cardeais**: Anel de bússola inferior integrado com suporte a rotação suave no eixo $Z$ (*yaw*) por meio de arraste, acompanhado por letras de direções cardeais clicáveis (`N`, `S`, `E`, `W`) que escalam dinamicamente com o tamanho do cubo.
* **Setas de Órbita e Botão de Vista Inicial (Home)**: Setas direcionais de acesso rápido para órbitas incrementais de $90^\circ$ e botão de vista inicial configurável para redefinir instantaneamente a câmera para a vista isométrica padrão.
* **Botão de Alternância de Projeção (Perspectiva / Paralela)**: Botão integrado no canto superior direito da sobreposição (`P` / `I`) para alternar entre projeção **Perspectiva** e **Paralela (Ortográfica)** diretamente na *viewport*.
* **Menu Suspenso de Estilos Visuais**: Seta no canto inferior direito sincronizada com o menu **Camera > Style** do IngeTrazo, permitindo alternar rapidamente entre modos de exibição exclusivos (*Default*, *Architectural*, *Shaded*, *Hidden line*, *Monochrome*, *Wireframe*, *X-ray*) e opções de visualização de arestas (*Toggle X-ray*, *Edges*, *Profiles*, *Back edges*).
* **Diálogo de Configuração em Tempo Real**: Ajuste opacidade, tamanho, posição nos cantos da tela, comportamento de opacidade ao passar o mouse, transições animadas, o centro de órbita (alvo da câmera ou seleção atual) e a visibilidade individual dos controles (vista inicial, setas de órbita, bússola, botão de perspectiva e seta de estilos visuais) com pré-visualização ao vivo e restauração imediata ao cancelar.
* **Órbita em Torno da Seleção**: Opção persistente que faz as rotações do cubo orbitarem o centro da seleção atual; sem seleção, usa o alvo da câmera como antes.
* **Integração Perfeita com Menus**: Adiciona um botão na barra de ferramentas e insere automaticamente um submenu dedicado no menu **Extensions** (Extensões) da janela principal, com estados de alternância (*toggle*) sincronizados.
* **Suporte Multilíngue (i18n)**: Detecção automática e alternância dinâmica de idioma para inglês (`en-US`), português do Brasil (`pt-BR`), alemão (`de`), espanhol (`es`), francês (`fr`), italiano (`it`) e chinês simplificado (`zh`). Os comandos de Estilos Visuais e Projeção seguem as traduções do próprio IngeTrazo em todos os idiomas que ele oferece; quando o plugin não tem arquivo para um idioma, os rótulos caem para inglês, mas os comandos continuam funcionando.
* **Ícones com o Tema do IngeTrazo**: Cada ação usa um único SVG cujas linhas seguem **Icon line colour** / tema Claro-Escuro do IngeTrazo (`views.theme.icon_ink()`) e cujas áreas preenchidas seguem **Accent colour** (`views.theme.accent_color()`) — sem duplicatas `_light`. Os ícones são desenhados no tamanho oficial da barra de ferramentas (`views.icons.toolbar_icon_px()`: **Small 20 px** (padrão), **Normal 24 px**, **Large 32 px**, **Extra large 40 px**), renderizados nítidos na razão de pixels da tela e repintados quando o tema ou a preferência muda.

## Estrutura de Diretórios

```text
igz_navcube/
├─── __init__.py
│
├─── core
│  ├─── core.py
│  ├─── dialogs.py
│  ├─── igz_navcube.py
│  ├─── navcube_math.py
│  └─── overlay.py
│
├─── i18n
│  ├─── de.json
│  ├─── en-US.json
│  ├─── es.json
│  ├─── fr.json
│  ├─── it.json
│  ├─── pt-BR.json
│  └─── zh.json
│
└─── icons
   ├─── navcube.svg
   └─── navcube_settings.svg

```

## Visão Geral dos Módulos

| Arquivo / Pasta | Descrição |
| --- | --- |
| `__init__.py` | Ponto de entrada do plugin para o IngeTrazo. Carrega os módulos internos de forma segura, prevenindo colisões de namespace no carregador dinâmico. |
| `core/core.py` | Adaptador do aplicativo hospedeiro (`IngeTrazoHost`), ponte nativa com **Standard Views**, sincronização de projeção e estilos visuais, persistência de configurações via `QSettings`, sistema de carregamento de traduções e o carregador de ícones com tema (`load_icon()` + `_SvgThemeEngine`), com os helpers de tamanho oficial `toolbar_icon_size()` / `apply_icon_size()`. |
| `core/igz_navcube.py` | Gerenciamento do ciclo de vida do plugin (`setup`, `teardown`), criação da barra de ferramentas e integração com o menu **Extensions**. |
| `core/overlay.py` | Widget PySide6 translúcido e sem bordas (`NavCubeOverlay`) responsável pela renderização 3D customizada, desenho da bússola, controles de vista inicial, perspectiva e estilos visuais, interações de mouse, arraste e interpolação da câmera. |
| `core/dialogs.py` | Diálogo `SettingsDialog` com controles deslizantes, seletores e caixas de seleção interativas para pré-visualização em tempo real. |
| `core/navcube_math.py` | Biblioteca matemática em Python puro (vetores, quatérnios, projeções e matrizes de transformação) sem dependências do Qt. |
| `i18n/*.json` | Arquivos de dicionários de internacionalização contendo o mapeamento de chaves de tradução para toda a interface. |
| `icons/*.svg` | Um SVG com tema por ação, usando `currentColor` nas linhas e `__ACCENT__` nas áreas preenchidas (cada ícone mantém o seu próprio `fill-opacity`); as duas cores são substituídas em tempo de pintura a partir de `views.theme`. |

## Instalação e Configuração

1. Instale o ZIP publicado em **Extensions > Manage extensions…**, ou copie/clone a pasta `igz_navcube` para o diretório de plugins do IngeTrazo:

```text
Windows: %APPDATA%\ingetrazo\plugins\igz_navcube
Linux:   ~/.local/share/ingetrazo/plugins/igz_navcube
```

2. Inicie o **IngeTrazo**. O plugin localiza a *viewport* 3D ativa e fixa a sobreposição do NavCube no canto configurado.
3. Clique no botão **NavCube** da barra de ferramentas (ou em **Extensions > NavCube**) para exibi-lo; a escolha é lembrada. Abra **Configurações do NavCube** ali para ajustar opacidade, tamanho, posição e os controles visíveis.



## Opções de Configuração

| Configuração | Intervalo / Opções | Padrão | Descrição |
| --- | --- | --- | --- |
| **Opacidade** | $10\% - 100\%$ | $60\%$ | Nível de transparência do cubo quando ocioso. |
| **Tamanho** | $80\text{ px} - 300\text{ px}$ | $120\text{ px}$ | Dimensão da área delimitadora do cubo de navegação. |
| **Posição** | Superior direita, Superior esquerda, Inferior direita, Inferior esquerda | Superior direita | Canto da *viewport* onde a sobreposição é ancorada. |
| **Opacidade total ao passar o mouse** | Habilitado / Desabilitado | Habilitado | Aumenta temporariamente a opacidade para $100\%$ ao passar o cursor sobre o plugin. |
| **Animar transições de vista** | Habilitado / Desabilitado | Habilitado | Interpola suavemente a rotação da câmera utilizando quatérnios (SLERP). |
| **Orbitar em torno da seleção** | Habilitado / Desabilitado | Desabilitado | Usa o centro da caixa delimitadora da seleção como centro de órbita; sem seleção, usa o alvo da câmera. |
| **Mostrar vista inicial** | Habilitado / Desabilitado | Habilitado | Alterna a exibição do botão superior esquerdo de vista isométrica inicial. |
| **Mostrar setas de órbita** | Habilitado / Desabilitado | Habilitado | Alterna a exibição das 4 setas de órbita incremental ao redor do cubo. |
| **Mostrar bússola (N/S/E/W)** | Habilitado / Desabilitado | Habilitado | Alterna a exibição do anel de bússola inferior e dos pontos cardeais. |
| **Mostrar botão de perspectiva** | Habilitado / Desabilitado | Habilitado | Alterna a exibição do botão superior direito de projeção Perspectiva / Paralela. |
| **Mostrar seta de estilos visuais** | Habilitado / Desabilitado | Habilitado | Alterna a exibição da seta inferior direita para estilos visuais e opções de arestas. |

## Histórico de Alterações

### v1.1.1 (2026-12-26)

* **Ícones com o Tema do IngeTrazo**: cada ação passa a usar um único SVG cujas linhas seguem **Icon line colour** / tema Claro-Escuro (`views.theme.icon_ink()`) e cujas áreas preenchidas seguem **Accent colour** (`views.theme.accent_color()`), trocadas em tempo de pintura — sem duplicatas `_light`.
* **HiDPI e cache**: `load_icon()` é servido por `_SvgThemeEngine`, que pinta vetorialmente, devolve pixmaps já na razão de pixels da tela (device pixel ratio) e guarda o `QSvgRenderer` em cache por (arquivo, ink, accent).
* **Tamanho oficial dos ícones**: a barra de ferramentas passa a ser somente ícones e segue `views.icons.toolbar_icon_px()` — **Small 20 px** (padrão), **Normal 24 px**, **Large 32 px**, **Extra large 40 px** — via `toolbar_icon_size()` / `apply_icon_size()`, acompanhando **Preferences ▸ General ▸ Toolbar icons** e repintando quando o tema muda.
* **Manutenção**: `# SPDX-License-Identifier: GPL-3.0-or-later` em todos os arquivos Python; constante `_ICON_DIR`, que ficou sem uso, removida.

### v1.1.0 (2026-12-05)

* **Alinhamento com Standard Views**: Os cliques nas faces canônicas e nos pontos cardeais da bússola agora acionam os comandos nativos `Standard Views` do IngeTrazo, garantindo ortogonalidade rigorosa ao plano XY e orientação com o Norte (`+Y`) para cima na vista `TOPO`. O cubo também segue o vetor *up* efetivo da câmera, mantendo `BASE` e vistas com rolagem alinhadas.


* **Alternância Perspectiva / Paralela**: Adicionado botão rápido na sobreposição (`P` / `I`) para alternar entre projeção perspectiva e paralela.


* **Menu de Estilos Visuais**: Adicionado menu suspenso inferior sincronizado com **Camera > Style** para modos de renderização e exibição de arestas (*Toggle X-ray*, *Edges*, *Profiles*, *Back edges*).


* **Personalização Expandida e i18n**: Adicionadas opções individuais de visibilidade para os controles de vista inicial, perspectiva e estilos visuais em `SettingsDialog`, com traduções completas — incluindo os rótulos do menu de estilos visuais — para todos os 7 idiomas suportados. Os comandos de Estilos Visuais e Projeção funcionam em todos os idiomas que o IngeTrazo oferece, mesmo quando os rótulos do plugin caem para inglês.



### v1.0.1 (2026-11-27)

* Lançamento público com cubo de navegação 3D, anel de bússola, setas de órbita, diálogo de configurações em tempo real e suporte a 7 idiomas.



## Licença

Copyright © 2026 Ezequiel M. Rezende.

Este plugin é software livre: você pode redistribuí-lo e/ou modificá-lo sob os
termos da **GNU General Public License, versão 3 ou posterior** — a mesma
licença do [IngeTrazo](https://github.com/ingelibre/ingetrazo). Consulte o
arquivo [LICENSE](LICENSE) para o texto completo.
