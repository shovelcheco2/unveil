# Viabilidade e riscos

Levantamento feito em 18/12/2026 para decidir como o Unveil se integra ao Nautilus.

## Ambiente de referência

| Componente | Versão |
|---|---|
| Ubuntu | 26.04.1 LTS, sessão Wayland |
| GNOME Shell | 50.1 |
| Nautilus | 50.2.2 |
| GTK / libadwaita | 4.22 / 1.9 |
| Glycin (`gir1.2-gly-2`) | 2.1.5 |
| Python | 3.14 |
| Sushi (`gnome-sushi`) | não instalado (50.0 disponível no apt) |
| nautilus-python | não instalado (4.1.0 disponível no apt) |

## Menu de contexto

Escolha: **script do Nautilus** em `~/.local/share/nautilus/scripts/Unveil`, que aparece em botão direito → Scripts → Unveil.

- Não exige pacote extra nem `sudo`. O nautilus-python daria um item direto no menu, mas exige `python3-nautilus` e roda dentro do processo do Nautilus, onde um erro derruba o gerenciador de arquivos.
- O script repassa `NAUTILUS_SCRIPT_SELECTED_URIS`. As URIs vêm com escape percentual, então nomes com espaço, quebra de linha, `$()`, `*` ou começando com `-` chegam intactos, sem passar por shell. O `--` impede que um nome seja lido como opção.
- Arquivos remotos (`sftp://`, `smb://`) são recusados com mensagem; ficam para depois.

Se um item direto no menu fizer falta, a extensão nautilus-python pode ser opcional numa versão futura.

## Tecla Espaço

### Como o Nautilus faz

No Nautilus 50, o Espaço chama `nautilus_previewer_call_show_file` (`src/nautilus-previewer.c`), que fala por D-Bus de sessão com:

- nome `org.gnome.NautilusPreviewer`, caminho `/org/gnome/NautilusPreviewer`
- interface `org.gnome.NautilusPreviewer2`:
  - `ShowFile(s uri, s windowHandle, b closeIfAlreadyShown, s activationToken)`
  - `Close()`
  - propriedades `Visible (b)` e `ParentHandle (s)`
  - sinal `SelectionEvent(q direction)`: a prévia pede ao Nautilus que mova a seleção (setas), e o Nautilus responde com outro `ShowFile`

Os nomes estão fixos no código do Nautilus; não há configuração para escolher outro previewer. Quem for dono do nome responde ao Espaço.

Sem o Sushi instalado, ninguém é dono do nome e o Espaço não faz nada.

### Como o Unveil faz

O Unveil implementa essa interface (`unveil/previewer.py`) e se registra com um arquivo de serviço D-Bus do usuário, `~/.local/share/dbus-1/services/org.gnome.NautilusPreviewer.service`.

- Não captura teclas, não altera arquivos do sistema e não precisa de `sudo`.
- Reverter é apagar um arquivo.
- O diretório de serviços do usuário vem antes de `/usr/share/dbus-1/services` na ordem de busca do D-Bus de sessão, então o Unveil deve ter prioridade mesmo com o Sushi instalado. Ainda não confirmado com o Sushi instalado.
- O `windowHandle` chega como `wayland:<handle>` (xdg-foreign) e prende a prévia à janela do Nautilus; o `activationToken` dá o foco no Wayland.
- O `SelectionEvent` é declarado como `q` no XML do Sushi, mas o Nautilus lê `(u)` e o Sushi emite `(u)`; o Unveil segue o que o Nautilus lê.
- Iniciar o processo frio leva cerca de 1,2 s. Por isso o serviço sobe com a sessão e fica residente (cerca de 66 MB parado, 136 MB depois de mostrar uma prévia). Com o processo quente, a prévia responde em menos de 40 ms.

Testado de ponta a ponta num gnome-shell headless (ativação pelo arquivo de serviço, `ShowFile`, troca de arquivo, fechar com Espaço, `Close` e `PropertiesChanged` de `Visible`) e no Nautilus real: foco, posição da janela e setas.

## Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| Interface `NautilusPreviewer2` é interna e pode mudar | Espaço para de funcionar após atualização do Nautilus | Testar a cada versão do GNOME; o menu de contexto continua funcionando |
| Conflito com o Sushi | Dois previewers disputando o nome | O serviço do usuário tem prioridade; `--remover` apaga só os arquivos do usuário e o Sushi volta a responder |
| Processo residente | Memória ocupada mesmo sem uso | Cerca de 66 MB parado; troca justificada pela abertura instantânea |
| Glycin fora das versões testadas | Imagens sem prévia | Instalador confere as dependências; erro cai na tela de metadados |
| Imagens enormes | Consumo de memória | Limite de 250 milhões de pixels; acima disso só metadados |
| PDF ou texto grandes | Consumo de memória | PDF desenha só as páginas visíveis; texto lê até 512 KB |
| Decodificação de arquivo malicioso | Execução de código | Glycin decodifica em sandbox (bubblewrap + seccomp) fora do processo do Unveil |
| Descrições de tipo sem tradução | Ex.: "Plain text document" | Vem do `shared-mime-info` do sistema; não é do Unveil |

## Validação manual (Wayland)

1. `./instalar.sh` e conferir `~/.local/bin/unveil` e o script em `~/.local/share/nautilus/scripts/`.
2. No Nautilus, selecionar uma imagem e apertar Espaço: a prévia abre na hora, por cima da janela do Nautilus, com foco.
3. Setas com a prévia aberta: a seleção muda no Nautilus (lista e grade) e a prévia acompanha. Espaço de novo fecha.
4. Selecionar várias imagens, botão direito → Scripts → Unveil: abre na primeira, as setas trocam de arquivo e o contador acompanha.
5. Trocar rápido entre imagens grandes: a tela nunca mostra a imagem de um arquivo que já foi deixado.
6. Enter (ou o ícone do aplicativo na barra) abre no app padrão e fecha a prévia.
7. Esc e Espaço fecham.
8. Cada formato: imagem, SVG, PDF, texto, código, pasta, ZIP, TAR, fonte, vídeo e áudio. Vídeo para ao trocar de arquivo.
9. Arquivo corrompido, sem permissão e apagado depois da seleção: cada um mostra mensagem própria, sem travar.
10. Nomes com espaço, acento, `$()`, quebra de linha e começando com `-`.
11. `unveil --close` fecha a janela aberta de outro terminal.
12. Tema claro e escuro.
13. `./instalar.sh --remover` apaga tudo, inclusive o script do Nautilus.
