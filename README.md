# Unveil

[![Versão](https://img.shields.io/github/v/release/shovelcheco2/unveil?label=vers%C3%A3o)](https://github.com/shovelcheco2/unveil/releases/latest)
[![Plataforma](https://img.shields.io/badge/plataforma-GNOME-informational)](#requisitos)
[![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

Prévia rápida de arquivos para o GNOME, como o Quick Look do macOS. Selecione um
arquivo no Nautilus, aperte Espaço e o conteúdo aparece numa janela leve, sem
abrir o aplicativo dele. Espaço de novo fecha.

![Foto da Apollo 11 aberta no Unveil, numa janela do tamanho da imagem](docs/janela.png)

- Abre e fecha com a tecla Espaço, e as setas passam para o arquivo ao lado
- Janela no tamanho do conteúdo, sem moldura
- Imagens nos formatos que o GNOME entende: JPEG, PNG, WebP, AVIF, HEIF, GIF, TIFF e outros, com SVG nítido em qualquer tamanho
- PDF com todas as páginas
- Texto e código com destaque de sintaxe
- Documentos, planilhas e apresentações do Office e do LibreOffice (docx, xlsx, pptx, odt, ods, odp e os antigos doc, xls e ppt) com o texto e as tabelas, sem precisar do LibreOffice instalado
- Vídeo e áudio tocando na hora
- Fontes com amostra em vários tamanhos
- Arquivos ZIP, TAR, RAR, 7z e imagens ISO com a lista do conteúdo
- Pastas com o número de itens e o tamanho total

| PDF | Código |
| --- | --- |
| ![PDF com a primeira página de um roteiro de viagem](docs/pdf.png) | ![Código Python com destaque de sintaxe](docs/codigo.png) |

| Fonte | Arquivo compactado |
| --- | --- |
| ![Amostra da fonte DejaVu Serif em vários tamanhos](docs/fonte.png) | ![Lista de arquivos dentro de um ZIP](docs/compactado.png) |

| Documento | Planilha |
| --- | --- |
| ![Documento do Word com título, parágrafos e uma tabela de valores em grade](docs/documento.png) | ![Planilha de orçamento mensal com letras nas colunas e números nas linhas](docs/planilha.png) |

## Instalação

```bash
curl -fsSL https://raw.githubusercontent.com/shovelcheco2/unveil/main/instalar.sh | bash
```

Instala em `~/.local`, sem `sudo`, registra o Unveil como a prévia da tecla
Espaço do Nautilus e o deixa iniciando junto com a sessão, para abrir sem
espera. Se faltar alguma dependência, o script mostra o comando para Ubuntu,
Debian, Fedora ou Arch. Rode de novo para atualizar.

Pelo release: baixe o **Source code (tar.gz)** em
[Releases](https://github.com/shovelcheco2/unveil/releases/latest) e rode:

```bash
tar xzf unveil-*.tar.gz
cd unveil-*/
./instalar.sh
```

Pelo repositório:

```bash
git clone https://github.com/shovelcheco2/unveil.git
cd unveil
./instalar.sh
```

Sem instalar, de dentro da pasta: `/usr/bin/python3 -m unveil arquivo…` (o
Python do sistema; o de um conda ou venv não tem o GTK). Assim a tecla Espaço
não é registrada.

Desinstalar: `./instalar.sh --remover`, ou
`curl -fsSL https://raw.githubusercontent.com/shovelcheco2/unveil/main/instalar.sh | bash -s -- --remover`.

### Requisitos

GNOME com Python 3.10+, PyGObject, GTK 4.14+, libadwaita 1.6+, Pango 1.56+,
Glycin 2, Poppler, GtkSourceView 5 e librsvg. Testado no Ubuntu 26.04 com GNOME 50 em
Wayland.

| Distro          | Dependências |
| --------------- | ------------ |
| Ubuntu / Debian | `sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gly-2 gir1.2-poppler-0.18 gir1.2-gtksource-5 gir1.2-rsvg-2.0` |
| Fedora          | `sudo dnf install python3-gobject gtk4 libadwaita glycin-libs poppler-glib gtksourceview5 librsvg2` |
| Arch            | `sudo pacman -S python-gobject python-cairo gtk4 libadwaita glycin poppler-glib gtksourceview5 librsvg` |

Vídeo e áudio usam o GStreamer do sistema. Formatos como H.264 podem precisar
dos plugins extras da distro (`gstreamer1.0-libav` no Ubuntu).

## Limitações

- Documentos do Office aparecem só com o texto e as tabelas, sem o layout, imagens e gráficos. Planilhas mostram as primeiras 200 linhas e 40 colunas, com o valor calculado na última vez que o arquivo foi salvo
- Arquivos do Office 95 e anteriores, e documentos do Word 6/95 salvos com salvamento rápido, mostram só nome, tipo, tamanho e data
- Documentos do Office protegidos por senha não abrem
- RAR e 7z com os nomes dos arquivos protegidos por senha não abrem
- Só arquivos locais
- Na área de trabalho do Ubuntu, as setas não mudam o arquivo com a prévia aberta
- O Unveil ocupa o lugar do Sushi (`gnome-sushi`), a prévia padrão do GNOME. Foi testado sem o Sushi instalado
- A tecla Espaço usa uma interface interna do Nautilus, testada no GNOME 50. Se uma versão futura mudar, o menu Scripts → Unveil continua funcionando
- Fica rodando em segundo plano para a prévia abrir na hora, com 70 a 140 MB de memória

## Uso

### No Nautilus

Selecione um arquivo e aperte **Espaço**. Com a prévia aberta, as setas mudam a
seleção no Nautilus e a prévia acompanha.

Para ver vários arquivos de uma vez, selecione-os, clique com o botão direito e
escolha **Scripts → Unveil**.

### Na área de trabalho

No Ubuntu, o **Espaço** também funciona com os ícones da área de trabalho
(extensão Desktop Icons NG).

### No terminal

```bash
unveil foto.jpg relatorio.pdf
unveil --close
```

### Atalhos

| Tecla  | Ação |
| ------ | ---- |
| Espaço | Abrir e fechar a prévia |
| Setas  | Arquivo anterior / próximo |
| Enter  | Abrir no aplicativo padrão |
| F      | Tela cheia |
| Esc    | Fechar |

## Privacidade

O Unveil só lê os arquivos que você manda abrir, não guarda histórico e não
acessa a rede. As imagens são decodificadas pelo Glycin num processo isolado.

## Desenvolvimento

```bash
/usr/bin/python3 -m unveil arquivo.png   # roda sem instalar, de dentro do repositório
/usr/bin/python3 -m pytest               # testes
```

`UNVEIL_DEBUG=1` mostra o log.

## Créditos

Desenvolvido com auxílio de ferramentas de IA.

Usa GTK, libadwaita, Glycin, Poppler, GtkSourceView, librsvg e GStreamer.

Capturas de tela com a foto de Buzz Aldrin na Apollo 11, de Neil Armstrong
(NASA, [domínio público](https://commons.wikimedia.org/wiki/File:Aldrin_Apollo_11_original.jpg)),
a fonte [DejaVu Serif](https://dejavu-fonts.github.io/) (licença livre da
Bitstream Vera) e documentos de teste do [Apache POI](https://github.com/apache/poi/tree/trunk/test-data)
(licença Apache 2.0).

## Licença

[MIT](LICENSE)
