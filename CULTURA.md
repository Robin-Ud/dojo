# Como fazer uma cultura (o contrato entre o motor e o conteúdo)

Cada **cultura** é um repo com conteúdo em markdown + `configs.json`. O dojo-shell é a cultura mais
completa e serve de exemplo de tom, de tamanho de missão e de escada de dicas (o `CLAUDE.md`
dele tem as regras de conteúdo, que valem pra todas). O `./teste.sh` do dojo monta uma cultura
mínima do zero.

> **Estado das arenas:** `bash` (a do shell), `ipython` (a trilha dados do dojo-python) e
> `script` (o Rust e a trilha base do dojo-python) estão prontas. `projeto` e `notebook` vêm depois.

## Estrutura de uma cultura

```
~/deving/estudos/dojo-<nome>/
  configs.json        bloco "cultura" + etapas + desbloqueio (abaixo)
  <trilha>.md         itens (lições e puzzles) da trilha, com `> etapa: N`
  fichas_<trilha>.md  fichas
  setup.sh            (opcional) helpers bash extras pro ```setup```   — arena bash/script
  check.sh            (opcional) helpers bash extras pro ```check```   — arena bash/script
  rc.sh               (opcional) funções extras no shell de quem joga  — arena bash/script
  CLAUDE.md           regras da cultura (no estilo do CLAUDE.md do dojo-shell)
  README.md           curto: o que é, como jogar (`dojo <nome>`), de onde vem o conteúdo
  LICENSE / NOTICE    se citar texto de terceiros (Rust Book: MIT/Apache-2.0, atribuição)
```

Comando: `dojo <nome> [<trilha> [ITEM]] | lista | stats | ficha ...`.
Se a cultura precisa de ganchos em Python (o shell: PATH por etapa, `dojo shell mapa`), ela tem um
`<nome>.py` que chama `dojo.cli.rodar(Cultura(pasta, Ganchos()))`; senão o `dojo` roda no padrão.

## configs.json

```json
{
  "cultura": {
    "nome": "python", "icone": "🐍", "titulo": "Python fazendo",
    "dojo_api": 1,
    "trilhas": [
      {"id": "dados", "arquivo": "dados.md", "fichas": "fichas_dados.md",
       "etapas": "trilha_dados", "desbloqueio": "desbloqueio_dados",
       "rating_inicial": 400, "arena": "ipython",
       "sobre": "numpy e pandas na ordem do Python for Data Analysis"}
    ],
    "livros": {"pda": {"titulo": "Python for Data Analysis, 3ª ed. (Wes McKinney, 2022)",
                       "url": "https://wesmckinney.com/book/"}}
  },
  "trilha_dados": [{"nome": "numpy", "sobre": "ndarray, dtype, fatia, máscara, ufunc"}],
  "desbloqueio_dados": {"limpos": 4, "janela": 6}
}
```
O caminho do PDF do jogador NÃO vai aqui (é pessoal): vai no `pessoal/configs.json` dele como
`"livros": {"pda": {"arquivo": "~/etc/livros/python/Python-for-Data-Analysis-3ed.pdf", "desloca": 18}}`
(`desloca` = página do PDF − página impressa).

O comando `livro` (na arena bash/script; `livro()` no IPython) abre o livro do item:
- `> livro: pda 4.1 · p. 85` → o PDF do jogador na página 85 + `desloca` (papers, evince ou
  okular; senão xdg-open). Sem PDF configurado, cai na `url` do livro.
- `> livro: kr 1.5 · pdf 22` → a página 22 **do PDF**, sem `desloca` (pro livro cuja numeração
  do PDF é a própria).
- `> livro:` pode repetir no item (a lição do Modern C e o exercício do K&R): `livro` abre o
  primeiro e lista os outros; `livro 2` (`livro(2)` no IPython) abre o segundo. A chave de cada
  linha tem que existir em `livros` do configs.json: o `validar` reprova a que não existe.
- `> livro: book ch04-02-references-and-borrowing#mutable-references · 4.2 …` (livro online,
  sem página) → `url` + `ch04-02-references-and-borrowing.html#mutable-references`.

Chaves de uma trilha (só `id` é obrigatória):

| chave | padrão | o quê |
|---|---|---|
| `sub` | o id | o subcomando (`dojo shell trilha` é a nativa) |
| `itens` / `arquivo` | `<id>.md` | o arquivo dos itens (ou uma chave do configs que diz qual) |
| `fichas` | `fichas_<id>.md` | o arquivo das fichas (idem) |
| `etapas`, `desbloqueio` | `trilha_<id>`, `desbloqueio_<id>` | as chaves do configs com as etapas e a regra |
| `rating_inicial` | 800 | onde o Elo da trilha começa (`rating_inicial_<id>` no configs vence) |
| `arena` | `bash` | `bash`, `ipython`, `script` |
| `trava` | não | landlock: vê a máquina inteira, só escreve na arena |
| `env` | — | variáveis pro shell da arena (o prefixo `DOJO_` vira o da cultura) |
| `casa` | não | `$DOJO_CASA` = a home real (pra abrir leitor de PDF, VS Code) |
| `referencia` | — | `diff`: a solução de referência é o que muda nos arquivos |
| `solucao_estrita` | não (sim na `script`) | o `validar` roda a `> solucao:` com `set -e`: passo que falha reprova |
| `rodape` | — | comandos extras no rodapé da missão (` · compilar · ver`) |
| `some_vazia` | não | a trilha some do menu quando a máquina não tem o que ela pede |
| `vazia_curta` | — | o que o menu de trilhas diz quando ela está vazia |
| `fichas_papel` | não | o validar cobra `> papel: base\|uso` e a linha `exemplo` |

No bloco `cultura`: `prefixo` (das variáveis da arena; padrão `DOJO`), `comando` (padrão
`dojo <nome>`), `livre` (`{"licoes", "puzzles", "fichas"}`: o tutor e os puzzles fora de
trilha, como no shell) e `rotulos_ficha` (rótulos extras que ganham cor na ficha).

O do dia é um só, do dojo (não da cultura): sempre revisão, sorteado entre o que já foi jogado
até ontem em qualquer cultura, nos puzzles livres e nas etapas já abertas de cada trilha. A
cultura não configura nada disso (a chave `"dia"` do configs deixou de existir) e só precisa
aceitar `<comando> dia ID`, que o motor já trata: roda aquele item como do dia.

## Item (igual ao do dojo-shell, com dois campos novos)

```
## d1-p2 · 520 · Título curto

Texto da missão. Linha começando com MISSÃO: fica em destaque. `código` e **negrito** valem.

> etapa: 1
> arena: ipython            (opcional; o padrão vem da trilha)
> livro: pda 4.1 · p. 92    (chave do livro, seção, página IMPRESSA; ou `pdf N`; pode repetir)
> tipo: fazer | arrumar | investigar   (opcional)
> fichas: ndarray, dtype    (lição: obrigatório; puzzle: opcional)
> tags: fatia, mascara
> requer: cargo, rustc      (opcional: comando que a máquina precisa ter; `a|b` = um dos dois;
>                            `lib:asan` = a libasan.so.N instalada, pelo ldconfig)
> dica: (1) no que pensar, sem código
> dica: (2) qual função/método/flag, sem a linha montada
> dica: (3) só nos difíceis: formato com buraco `___`
> solucao: linha 1
> solucao: linha 2

```setup
...
```

```check
...
```
```
- Lição = cabeçalho sem rating (`## d1-a · Título`), ensina; não mexe no Elo. Puzzle tem rating
  (300 fácil … 1400 difícil). Ordem no arquivo = ordem de lições dentro da etapa.
- Cada etapa precisa de **≥ `limpos` puzzles** (4 se desbloqueio 4/6). Ideal: 2 lições + 5–6 puzzles.
- **Dica é escada, nunca a solução**: o validar reprova dica com trecho entre crases ≥80%
  parecido com uma linha da solução, ou que contenha a resposta.
- **Solução = o caminho de quem não conhece a arena**: olha antes de agir (`df.head()`, `ls`,
  `cat main.py`) quando depende de nome/coluna que o enunciado não dá.
- Pergunta com resposta única: dado aleatório sem empate. **Setup determinístico** (seed fixa).
- Puzzle que exige ferramenta (`usou`) diz a regra no enunciado ("sem laço for").
- Repo público: nada pessoal (nome de gente real, instituição). O base pode ter o estilo que
  quiser (não precisa ser agro).

## Ficha

```
## ndarray · 2006
> etapa: 1
> resumo: uma linha: o que é e por que existe

História curta e verdadeira (na dúvida de data/autor, escreva a época: "anos 2000").
O que é, como pensar nele.

  camadas    numpy × pandas × stdlib (ou: core × std × crate, no Rust)
  livro×hoje o que mudou entre a versão do livro e a instalada (só se mudou)
  exemplo    uma linha de uso real
  cuidado    quando NÃO usar / armadilha clássica
```
O validar cobra `> resumo:` e a linha `cuidado`. Linhas de rótulo começam com espaços.

## Arena `ipython` (trilha dados)

Quem joga ganha um IPython de verdade na pasta da arena (a config dele, `~/.ipython`, vale), com
`np` e `pd` já importados (se instalados: cultura sem dados roda sem eles), as variáveis do
`deixa()` e as funções `pronto()`, `responder(x)`, `dica()`, `meta()`, `reset()` (arena e
variáveis voltam ao começo), `desisto()`, `ficha('nome')`, `livro()`. Cada célula vai pro
`ctl/hist`: é o que o `usou`/`nao_usou` procuram e o que aparece em "seus comandos".

- ```` ```setup ```` é **Python**, roda com cwd = arena, com `np`, `pd` e:
  `semente(n)` → `np.random.default_rng(n)`; `arq(caminho, texto)` escreve texto (cria pastas).
  Gera os arquivos (CSV etc.) que a missão usa. Pode também deixar variáveis prontas no namespace
  do jogador com `deixa(nome=valor, ...)` (ex.: um array já criado).
- ```` ```check ```` é **Python**, roda com `np`, `pd`, `ARENA` e `ORIG` (`pathlib.Path`, ORIG é
  a cópia intocada da arena pós-setup), `RESPOSTA` (str ou None) e:
  - `var('nome')` → o valor da variável do jogador, ou falha "crie a variável `nome`".
  - `confere('nome', esperado, dtype=True, ordem=True)` → compara com `np.testing` /
    `pd.testing` e falha dizendo onde diverge.
  - `resp(valor)`, `resp_num(x, tol=0.05)` → a resposta dada com `responder(...)`.
  - `existe('arq')`, `usou('groupby')`, `nao_usou('for ')` (procuram no histórico In[]).
  - `falha('mensagem')` → reprova com a mensagem.
  Check passa se terminar sem falha. **Calcule o esperado a partir de `ORIG`** (não fixe número).
- `> solucao:` são linhas Python executadas no namespace do jogador (o setup já rodou), podem
  chamar `responder(...)`. Cada linha é uma célula: uma instrução completa por linha.
- O check reprova com `falha(...)` (ou um helper). Exceção solta no check é bug dele: o
  `validar` reprova a crua que quebra com exceção em vez de falhar com mensagem.
- Por dentro: `dojo/py_arena.py`. O setup e o `validar` rodam num `python3 -P` à parte (a pasta
  da arena não entra no `sys.path`); o jogo roda `ipython -i ctl/inicio.py`.

## Arena `script` (trilha base do Curso Intensivo; Rust)

Quem joga ganha um **bash** na arena (igual ao shell: `pronto`, `responder X`, `dica`, `meta`,
`reset`, `desisto`, `ficha`), com arquivos pra editar no `code`/`vi`. A trilha `script` já vem
com `referencia: diff` e `casa: true` (`$DOJO_CASA` = a home real: o rustup e o editor acham a
config). O `PYTHONUSERBASE` aponta pra home real em toda arena, então o que foi instalado com
`pip --user` (pytest, pandas) continua aparecendo com `HOME` = arena.
- ```` ```setup ```` é **bash** (`set -e`) com os helpers do motor: `arq ARQ <<'EOF' … EOF`
  (cria arquivo com o stdin), `bytes`, `quando`, `awkr` (sorteio portátil). A cultura pode
  acrescentar helpers no `setup.sh` dela (ex.: `crate nome` = `cargo new --vcs none -q`).
- ```` ```check ```` é **bash** com os helpers do motor (`resp`, `resp_num`, `existe`, `falha`,
  `usou`, `intacto`, `$ORIG`, `$ARENA`, `$CTL`) e os que a cultura definir no `check.sh` dela.
  `falha` dentro de pipe ou subshell (`x | { falha …; }`) também reprova o check: ela deixa uma
  marca em `$CTL/falhou`, que o motor confere ao sair.
  Helpers previstos (implemente no `check.sh` da cultura e documente no CLAUDE.md dela):
  - Python: `roda "python3 main.py" [ARQ_STDIN]` → `$SAIDA`, `$CODIGO`; `saida_tem "trecho"`;
    `saida_igual <<'EOF'`; `teste_escondido <<'EOF' … EOF` (um pytest gravado fora da arena,
    rodado contra os arquivos da arena: importa `main` etc.).
  - Rust: `compila` (cargo build -q, falha com o 1º erro `error[E...]` + linha), `teste_escondido
    <<'EOF'` (testes de integração gravados numa cópia do crate fora da arena, `cargo test -q`),
    `clippy_limpo`, `roda [args]` → `$SAIDA`, `$CODIGO`.
- `> solucao:` é bash que leva o arquivo do estado inicial ao final (`cat > src/main.rs <<'EOF'`,
  `sed -i`); quem joga vê **o diff** que a solução faz, não o script.
