# Unveil

[![Versão](https://img.shields.io/github/v/release/shovelcheco2/unveil?label=vers%C3%A3o)](https://github.com/shovelcheco2/unveil/releases/latest)
[![Plataforma](https://img.shields.io/badge/plataforma-GNOME-informational)](#requisitos)
[![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

Prévia rápida de arquivos para o GNOME, como o Quick Look do macOS. Selecione um
arquivo no Nautilus, aperte Espaço e o conteúdo aparece numa janela leve, sem
abrir o aplicativo dele. Espaço de novo fecha.

<!-- captura principal: docs/janela.png -->

- Imagens nos formatos que o GNOME entende: PNG, JPEG, WebP, AVIF, HEIF, SVG, TIFF, GIF e outros
- Vários arquivos de uma vez, navegando com as setas
- Nome, tipo, tamanho e data quando não há prévia para o formato
- Abre no aplicativo padrão com Enter

## Instalação

```bash
curl -fsSL https://raw.githubusercontent.com/shovelcheco2/unveil/main/instalar.sh | bash
```

Instala em `~/.local`, sem `sudo`, registra o Unveil como a prévia da tecla
Espaço do Nautilus e o deixa iniciando junto com a sessão, para abrir sem
espera. Se faltar alguma dependência, o script mostra o comando para Ubuntu,
Debian, Fedora ou Arch. Rode de novo para atualizar.

Pelo repositório:

```bash
git clone https://github.com/shovelcheco2/unveil.git
cd unveil
./instalar.sh
```

Desinstalar: `./instalar.sh --remover`, ou
`curl -fsSL https://raw.githubusercontent.com/shovelcheco2/unveil/main/instalar.sh | bash -s -- --remover`.

### Requisitos

GNOME com Python 3.10+, PyGObject, GTK 4.14+, libadwaita 1.6+ e Glycin 2.
Testado no Ubuntu 26.04 com GNOME 50 em Wayland.

| Distro          | Dependências |
| --------------- | ------------ |
| Ubuntu / Debian | `sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gly-2` |
| Fedora          | `sudo dnf install python3-gobject gtk4 libadwaita glycin-libs` |
| Arch            | `sudo pacman -S python-gobject gtk4 libadwaita glycin` |

## Limitações

- Por enquanto só imagens têm prévia; os outros arquivos mostram os metadados
- Só arquivos locais
- Ocupa o lugar do Sushi (`gnome-sushi`); com o Unveil instalado, o Espaço abre o Unveil
- A integração usa uma interface interna do Nautilus, testada no GNOME 50; se uma versão futura mudar, o menu Scripts → Unveil continua funcionando

## Uso

No Nautilus, selecione um arquivo e aperte **Espaço**. Com a prévia aberta, as
setas mudam a seleção no Nautilus e a prévia acompanha.

Para ver vários arquivos de uma vez, selecione-os, clique com o botão direito e
escolha **Scripts → Unveil**.

No terminal:

```bash
unveil foto.jpg outra.png
unveil --close
```

| Tecla               | Ação |
| ------------------- | ---- |
| Espaço              | Abrir e fechar a prévia |
| Setas               | Arquivo anterior / próximo |
| Enter               | Abrir no aplicativo padrão |
| F                   | Tela cheia |
| Esc                 | Fechar |

## Privacidade

O Unveil só lê os arquivos que você manda abrir, não guarda histórico e não
acessa a rede. As imagens são decodificadas pelo Glycin num processo isolado.

## Desenvolvimento

```bash
python3 -m unveil arquivo.png   # roda sem instalar, de dentro do repositório
python3 -m pytest               # testes
```

`UNVEIL_DEBUG=1` mostra o log.

## Créditos

Desenvolvido com auxílio de ferramentas de IA.

## Licença

[MIT](LICENSE)
