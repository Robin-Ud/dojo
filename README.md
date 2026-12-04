# dojo 🥋

O motor de estudo, nascido do xeque (hoje a cultura shell), feito pra servir a
qualquer assunto. Cada desafio monta uma **arena descartável** em `/tmp`, abre lá dentro um
shell ou um IPython de verdade e **confere o resultado** sozinho. Por cima disso vêm as dicas em escada,
o Elo, as fichas (a história e o "quando não usar" de cada coisa) e as trilhas, com etapas
que se desbloqueiam.

O conteúdo mora nas **culturas**, cada uma no seu repo:

| cultura | o quê | comando |
|---|---|---|
| [dojo-shell](https://github.com/Robin-Ud/dojo-shell) 🐚 | o shell e a máquina por dentro | `dojo shell` |
| dojo-latex 📄 | LaTeX: do esqueleto ao TCC em ABNT (lshort) | `dojo latex` |
| dojo-python 🐍 | Python do zero (Curso Intensivo) e análise de dados (numpy/pandas) | `dojo python` |
| dojo-rust 🦀 | o Rust Book | `dojo rust` |
| dojo-c 🔧 | C23 | `dojo c` |

Puro Python, só a biblioteca padrão (a arena IPython pede o `ipython`). Linux.

## Instalar

Linux (Mint, Ubuntu, Debian, Fedora, Arch). Por ora só o dojo e o dojo-shell são públicos; as outras
culturas são locais.

```bash
curl -fsSL https://raw.githubusercontent.com/Robin-Ud/dojo/main/SetDojo.sh | bash
```

O `SetDojo.sh` instala o que falta (git, python3 ≥ 3.10, busybox), baixa o dojo em `~/.local/share/dojo`
e a cultura [shell](https://github.com/Robin-Ud/dojo-shell) em `~/.local/share/dojo-shell`, liga
`~/.local/bin/dojo` e roda o teste da cultura (`DOJO_SEM_TESTE=1` pula). Roda de novo sem estragar nada
(atualiza). Quem tinha o xeque em `~/xeque` é migrado: a pasta vira o dojo-shell, com o `pessoal/`
junto. Com `--chave tskey-...` (o Matheus manda) ele também libera acesso por ssh via Tailscale, só
com chave, depois de perguntar; `~/.local/share/dojo/SetDojo.sh --remover-acesso` desfaz. Variáveis:
`DOJO_REPO`, `SHELL_REPO`, `DOJO_DIR`, `SHELL_DIR`.

## Usar

```bash
dojo                # menu central: o do dia geral e cada cultura com o Elo das trilhas
                    # (sem terminal, ou `dojo lista`: só lista as culturas, pra scripts)
dojo python         # entra numa (menu, trilhas, stats, fichas…)
dojo dia            # roda o do dia geral; `dojo dia --mostrar` só diz qual é
dojo atualizar      # git pull do motor e de todas as culturas
```

O motor fica em `~/.local/share/dojo` (ou em `$DOJO_DIR`). As culturas são achadas ao lado do dojo e em `~/.local/share` (ou em
`$DOJO_CULTURAS`, pastas separadas por `:`). O que é de quem joga (histórico, tema, configs)
fica no `pessoal/` de cada cultura, fora do git.

No menu central, o 🔥 conta os dias seguidos com qualquer jogo em qualquer cultura, e escolher
uma cultura abre o menu dela (ao sair, volta pro central). O **do dia** é geral e sempre revisão: sorteia, pela data, um item que você já jogou até ontem em
qualquer cultura (livres e etapas já abertas de cada trilha). `<cultura> dia` roda o do dia
mesmo que ele seja de outra cultura; `<cultura> dia ID` roda aquele item como do dia. O menu e o topo
da arena dizem de que trilha e etapa ele veio (e, na trilha que corta o PATH, até que etapa vão os
comandos): é o nível do que se espera na resposta. A chave
`"dia"` do `configs.json` deixou de existir.

## Fazer uma cultura

Veja o [CULTURA.md](CULTURA.md): o `configs.json` com o bloco `cultura`, o formato dos itens
e das fichas, e os helpers de cada arena. O [teste.sh](teste.sh) monta uma cultura mínima e
serve de exemplo.
