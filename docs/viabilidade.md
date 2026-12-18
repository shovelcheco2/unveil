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

Neste computador ninguém é dono do nome (o Sushi não está instalado), então hoje o Espaço não faz nada.

### Caminho proposto

O Unveil implementa essa interface e se registra com um arquivo de serviço D-Bus do usuário, `~/.local/share/dbus-1/services/org.gnome.NautilusPreviewer.service`.

- Não captura teclas, não altera arquivos do sistema e não precisa de `sudo`.
- Reverter é apagar um arquivo.
- O diretório de serviços do usuário vem antes de `/usr/share/dbus-1/services` na ordem de busca do D-Bus de sessão, então o Unveil teria prioridade mesmo com o Sushi instalado. Isso precisa ser confirmado na prática antes de virar padrão.

O `windowHandle` chega como `wayland:<handle>` (xdg-foreign). Com ele a janela de prévia pode ficar presa à janela do Nautilus.

### Prova a fazer (fase 3, depende de aprovação)

1. Serviço mínimo em Python que só registra o nome e mostra o arquivo recebido.
2. Medir: tempo do Espaço até a janela, comportamento das setas (`SelectionEvent`), fechar com Espaço de novo, foco no Wayland usando o `activationToken`.
3. Repetir com o Sushi instalado e conferir quem vence.
4. Ativação opcional, desligada por padrão, com remoção limpa pelo `instalar.sh --remover`.

## Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| Interface `NautilusPreviewer2` é interna e pode mudar | Espaço para de funcionar após atualização do Nautilus | Testar a cada versão do GNOME; o menu de contexto continua funcionando |
| Conflito com o Sushi | Dois previewers disputando o nome | Integração com o Espaço opcional e documentada; remoção apaga só o arquivo do usuário |
| Glycin fora das versões testadas | Imagens sem prévia | Instalador confere as dependências; erro cai na tela de metadados |
| Imagens enormes | Consumo de memória | Limite de 250 milhões de pixels; acima disso só metadados |
| Decodificação de arquivo malicioso | Execução de código | Glycin decodifica em sandbox (bubblewrap + seccomp) fora do processo do Unveil |
| Descrições de tipo sem tradução | Ex.: "Plain text document" | Vem do `shared-mime-info` do sistema; não é do Unveil |

## Validação manual (Wayland)

1. `./instalar.sh` e conferir `~/.local/bin/unveil` e o script em `~/.local/share/nautilus/scripts/`.
2. No Nautilus, selecionar várias imagens, botão direito → Scripts → Unveil. A janela abre na primeira.
3. Setas trocam de arquivo; o contador e o título acompanham.
4. Trocar rápido entre imagens grandes: a tela nunca mostra a imagem de um arquivo que já foi deixado.
5. Enter (ou o botão Abrir) abre no app padrão e fecha a prévia.
6. Esc e Espaço fecham.
7. Arquivo de texto, corrompido, sem permissão e apagado depois da seleção: cada um mostra mensagem própria, sem travar.
8. Nomes com espaço, acento, `$()`, quebra de linha e começando com `-`.
9. `unveil --close` fecha a janela aberta de outro terminal.
10. Tema claro e escuro.
11. `./instalar.sh --remover` apaga tudo, inclusive o script do Nautilus.
