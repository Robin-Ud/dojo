# CLAUDE.md

Motor de estudo extraído do xeque: arena descartável + check + dicas em escada + Elo + fichas
+ trilhas com desbloqueio. O conteúdo mora nas culturas (repos à parte): o xeque
(`~/deving/estudos/xeque`), `dojo-latex`, `dojo-python`, `dojo-rust`, `dojo-c`. Repo público
(github.com/Robin-Ud/dojo). Python puro, só stdlib, sem packaging.

## Rodar
```bash
./teste.sh                      # cultura mínima em /tmp (trilha bash + ipython): o motor sozinho
~/deving/estudos/xeque/xeque_test.sh   # o xeque inteiro em cima do motor (é o teste de verdade)
./dojo.sh                       # as culturas instaladas; `dojo` = symlink ~/.local/bin/dojo → dojo.sh
```
No note do Matheus, `~/.local/share/dojo` é symlink pra cá: é onde o xeque procura o motor.

## Estrutura
```
dojo/
  cultura.py   Cultura (lê o bloco "cultura" do configs.json), Ganchos, ativar()/atual(), API
  dados.py     configs (PADRAO por baixo, pessoal/configs.json por cima), itens, fichas,
               curiosidades, historico.csv, tentativas.jsonl, requer
  texto.py     cores, render, fichas, pager
  rating.py    categoria, Elo, escolha, do dia (sempre revisão), ofensiva, etapas, registrar, recalcular
  geral.py     por cima das culturas: culturas(), pool/do dia geral, ofensiva geral, feito_hoje
  trava.py     landlock (só escreve na arena)
  arena.py     montar_arena, env_arena, jogar (bash e ipython); preludes de setup/check e RC do bash
  py_arena.py  arena ipython por dentro: setup/check em Python, helpers (confere…), o jogo no
               IPython e o validar; roda em processo à parte (`python3 -P -m dojo.py_arena`)
  validar.py   crua falha / solução passa / dica não entrega
  telas.py     menu, trilhas, stats, fichas, curiosidades, rever, laços de jogo, atualizar
  cli.py       carregar() o conteúdo num ctx e despachar o subcomando (`dia [ID]` inclusive)
  __main__.py  o comando `dojo` (menu central, do dia geral, acha culturas, roda, atualiza todas)
SetDojo.sh     instalador idempotente (apt/dnf/pacman): clona dojo + dojo-shell, liga `dojo`, migra o
               ~/xeque antigo; --chave liga ssh+Tailscale, --remover-acesso desfaz
chaves/        matheus.pub: a chave que o acesso remoto autoriza
CULTURA.md     o contrato pra quem escreve cultura (formato, chaves da trilha, helpers)
```

## Regras
- **Um processo, uma cultura**: `ativar(Cultura(pasta, ganchos))` no começo; o resto pergunta
  pra `atual()`. Nada de constante com nome de cultura ou de trilha no motor: o que é do xeque
  vai pro bloco `cultura` do configs.json dele ou pros `Ganchos` no `xeque.py`.
- **Não quebrar cultura instalada**: os amigos atualizam motor e culturas em momentos
  diferentes. Mudou o contrato de jeito incompatível → sobe `API` em `cultura.py` (a cultura
  declara `dojo_api` e o motor recusa com mensagem clara). Campo novo é opcional, com padrão.
- Os scripts da arena usam `DOJO_*`; `Cultura.px` troca pelo prefixo da cultura (o xeque usa
  `XEQUE_`, porque os itens dele já dependem disso).
- Mexeu no motor → `./teste.sh` e o `xeque_test.sh` passando, e `xeque validar` com 0 falhas.
  Mudança que devia ser invisível pro xeque: comparar a saída de `lista`, `menu`, `mapa`,
  `ficha lista`, `validar` e o CSV do `recalcular` antes e depois (num pessoal/ copiado).
- O teste exporta `DOJO_ESTADO` pra o ponteiro do tutor (`~/.local/state/dojo/atual.json`)
  não ir pro estado real.
- Commit com o e-mail noreply do GitHub. Padrão no `~/.claude/CLAUDE.md`. Escopos: `arena`,
  `check`, `rating`, `telas`, `cli`, `cultura`, `trava`, `validar`, `teste`, `instalar`, `readme`.
