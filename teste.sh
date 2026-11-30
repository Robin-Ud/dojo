#!/bin/bash
# Teste do motor com uma cultura mínima montada em /tmp: prova que o dojo roda sem nenhuma cultura de verdade.
DOJO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$(mktemp -d /tmp/dojo_teste.XXXXXX)"
export DOJO_ESTADO="$T/estado"
falhas=0
ok()  { echo "  ✓ $1"; }
nok() { echo "  ✗ $1"; falhas=$((falhas+1)); }

mkdir -p "$T/cultura"
cd "$T/cultura" || exit 1
cat > configs.json <<'J'
{
  "cultura": {"nome": "exemplo", "icone": "🥋", "titulo": "cultura de teste", "dojo_api": 1,
              "livros": {"kr": {"titulo": "K&R"}},
              "trilhas": [{"id": "base", "rating_inicial": 400, "sobre": "a trilha bash"},
                          {"id": "py", "arena": "ipython", "rating_inicial": 400, "sobre": "a trilha ipython"}]},
  "trilha_py": [{"nome": "listas", "sobre": "sorted"}],
  "desbloqueio_py": {"limpos": 1, "janela": 3},
  "trilha_base": [{"nome": "contar", "sobre": "wc e companhia"}, {"nome": "depois", "sobre": "ainda nada"}],
  "desbloqueio_base": {"limpos": 1, "janela": 3}
}
J
cat > base.md <<'M'
## b1-a · Contar linhas

MISSÃO: diga quantas linhas tem `notas.txt`.

> etapa: 1
> fichas: wc
> dica: tem um comando que conta
> solucao: responder "$(wc -l < notas.txt)"

```setup
printf 'a\nb\nc\n' | arq notas.txt
```

```check
resp "$(wc -l < "$ORIG/notas.txt")"
```

## b1-p1 · 400 · Apagar o lixo

MISSÃO: apague `lixo.tmp` e deixe `bom.txt`.

> etapa: 1
> dica: qual comando remove arquivo?
> solucao: rm lixo.tmp

```setup
echo x | arq lixo.tmp
echo y | arq bom.txt
```

```check
sumiu lixo.tmp
intacto bom.txt
```
M
cat > py.md <<'M'
## p1-p1 · 400 · Do menor pro maior

MISSÃO: crie `ordem`, os números de `notas` do menor pro maior, sem mexer em `notas`.

> etapa: 1
> dica: tem uma função embutida que devolve uma lista nova, ordenada
> solucao: ordem = sorted(notas)

```setup
notas = [7, 3, 9, 1]
arq('notas.txt', ' '.join(map(str, notas)))
deixa(notas=notas)
```

```check
orig = [int(x) for x in (ORIG / 'notas.txt').read_text().split()]
confere('ordem', sorted(orig))
if var('notas') != orig:
    falha('`notas` mudou: a missão pede uma lista nova')
```
M
: > fichas_py.md
cat > fichas_base.md <<'F'
## wc · 1971
> etapa: 1
> resumo: conta linhas, palavras e bytes

Veio no Unix V1.

  cuidado    `wc -l` conta quebras de linha: a última linha sem \n não entra
F
cat > exemplo.py <<'P'
import os, sys
sys.path.insert(0, os.environ['DOJO_DIR'])
import dojo
from dojo import cli
if __name__ == '__main__':
    cli.rodar(dojo.Cultura(os.path.dirname(os.path.abspath(__file__))))
P
export DOJO_DIR
X="python3 exemplo.py"

echo "🧪 dojo — cultura mínima em $T"
$X validar > validar.out 2>&1 && grep -q '0 falha' validar.out && ok "validar: crua falha, solução passa" || { nok "validar"; cat validar.out; }
$X bobagem | grep -q 'uso: dojo exemplo \[base \[ID\] |' && ok "uso com o comando da cultura" || nok "uso"
printf 'responder 3\n' | $X base b1-a > l.out 2>&1
if type -P ipython >/dev/null; then
  printf 'notas.sort()\nordem = notas\npronto()\ndica()\nreset()\nordem = sorted(notas)\npronto()\n\n\n' \
    | IPYTHONDIR="$T/ipy" timeout 60 $X py p1-p1 > py.out 2>&1
  grep -q ',py,p1-p1,400,ajuda,2,1,' pessoal/historico.csv && ok "ipython: erro, dica, reset e acerto registrados" \
    || { nok "ipython"; tail -15 py.out; }
  grep -q 'mudou' py.out && ok "ipython: o check reprova com a mensagem dele" || nok "ipython: mensagem do check"
else
  echo "  - sem ipython: o jogo ipython não foi testado (o validar foi)"
fi
grep -q ',base-licao,b1-a,,ok,1,0,' pessoal/historico.csv && ok "lição registrada sem rating" || { nok "lição"; tail -5 l.out; }
printf '%s\n' "cp \"\$DOJO_ESTADO/atual.json\" $T/ponteiro" 'rm lixo.tmp' pronto | $X base b1-p1 > p.out 2>&1
grep -q ',base,b1-p1,400,ok,1,0,.*,400,' pessoal/historico.csv && ok "puzzle limpo: Elo da trilha começa em 400" || { nok "puzzle"; tail -5 p.out; }
grep -q '"cultura": "exemplo"' "$T/ponteiro" 2>/dev/null && ok "ponteiro do tutor durante o jogo" || nok "ponteiro"
[ ! -e "$DOJO_ESTADO/atual.json" ] && ok "ponteiro some no fim" || nok "ponteiro ficou"
grep -q '🥋' p.out && ok "ícone da cultura no enunciado" || nok "ícone"
$X stats | grep -q 'etapa 2/2' && ok "1 limpo abre a etapa 2" || nok "desbloqueio"
$X lista | grep -q 'b1-p1' && ok "lista" || nok "lista"
$X ficha wc | grep -q 'Unix V1' && ok "ficha pelo nome" || nok "ficha"
python3 - <<'PY' && ok "do dia é sempre revisão: só o que já foi jogado, até ontem" || nok "do dia revisão"
import os, sys; sys.path.insert(0, os.environ['DOJO_DIR'])
from datetime import date
import dojo
dojo.ativar(dojo.Cultura('.'))
c = dojo.carregar_cfg(); itens = dojo.carregar_itens(c, 'base.md'); p1 = next(i for i in itens if i['id'] == 'b1-p1')
h = [{'modo': 'base', 'id': 'b1-p1', 'resultado': 'ok', 'rating_depois': '410', 'data_hora': '2026-03-09T10:00:00'}]
assert dojo.pool_do_dia([], {'base': itens}, [], c, date(2026, 3, 10)) == []              # nada jogado: nada pra rever
assert dojo.pool_do_dia([], {'base': itens}, h, c, date(2026, 3, 10)) == [(p1, 'base', 2)]
assert dojo.pool_do_dia([], {'base': itens}, h, c, date(2026, 3, 9)) == []                # jogado hoje não entra hoje
PY
python3 - <<'PY' && ok "livro: várias linhas, p. com desloca e pdf sem; chave que não existe reprova" || nok "livros"
import os, sys, io, contextlib, json; sys.path.insert(0, os.environ['DOJO_DIR'])
import dojo
import importlib
arena = importlib.import_module('dojo.arena'); validar = importlib.import_module('dojo.validar')
dojo.ativar(dojo.Cultura('.'))
open('livro_falso.pdf', 'w').close()  # o arquivo só precisa existir
os.makedirs('pessoal', exist_ok=True)
json.dump({'livros': {'kr': {'arquivo': os.path.abspath('livro_falso.pdf'), 'desloca': 12}}}, open('pessoal/configs.json', 'w'))
it = {'id': 'x', 'titulo': 'x', 'livros': ['kr 1.5 · p. 4', 'kr 1.6 · pdf 22', 'naoexiste 1 · p. 9']}
a = arena.livros_alvo(it)
assert [x['pagina'] for x in a] == [16, 22], a  # p. 4 + desloca 12; pdf 22 sem desloca
assert 'naoexiste' in validar.livro_sem_chave(it)
assert validar.livro_sem_chave({'livros': ['kr 1.5 · p. 4']}) == ''
with contextlib.redirect_stdout(io.StringIO()) as o:
    assert validar.validar([dict(it, rating=None, etapa=None, requer=[], sem=[], dicas=[], solucao='', fichas=[], tipo='', arena='')]) == 1
assert 'naoexiste' in o.getvalue()
os.remove('pessoal/configs.json')
PY
python3 - <<'PY' && ok "check: falha num pipe/subshell reprova o check" || nok "falha em subshell"
import os, sys, subprocess, tempfile, importlib; sys.path.insert(0, os.environ['DOJO_DIR'])
import dojo
arena = importlib.import_module('dojo.arena')
dojo.ativar(dojo.Cultura('.'))
def roda(corpo):
    d = tempfile.mkdtemp()
    env = dict(os.environ, DOJO_CTL=d, DOJO_ARENA=d)
    return subprocess.run(['bash', '-c', arena.check_prelude() + corpo], env=env, capture_output=True, text=True, cwd=d)
assert roda('echo x | { falha "msg"; }\ntrue\n').returncode != 0
assert roda('( falha "msg" )\ntrue\n').returncode != 0
assert roda('echo ok\n').returncode == 0
PY
# trilha script: a solução roda com set -e, e passo que falha no meio reprova (com onde parou)
mkdir "$T/sc" && cp exemplo.py "$T/sc/" && cd "$T/sc" || exit 1
cat > configs.json <<'J'
{
  "cultura": {"nome": "sc", "icone": "🥋", "titulo": "script", "dojo_api": 1,
              "trilhas": [{"id": "sc", "arena": "script", "rating_inicial": 400, "sobre": "a trilha script"}]},
  "trilha_sc": [{"nome": "um", "sobre": "um"}],
  "desbloqueio_sc": {"limpos": 1, "janela": 3}
}
J
cat > sc.md <<'M'
## s1-p1 · 400 · Dois arquivos

MISSÃO: crie `a.txt` e `b.txt`.

> etapa: 1
> dica: um echo pra cada
> solucao: echo a > a.txt
> solucao: false
> solucao: echo b > b.txt

```check
existe a.txt
existe b.txt
```
M
: > fichas_sc.md
$X validar > validar.out 2>&1
grep -q '1 falha' validar.out && grep -q 'a solução parou em: false' validar.out && ok "script: passo que falha na solução reprova e mostra onde parou" || { nok "solucao_estrita"; cat validar.out; }
cd "$T/cultura" || exit 1
python3 - <<'PY' && ok "requer lib:: lib:c existe, lib:naoexiste não" || nok "requer lib:"
import os, sys, importlib; sys.path.insert(0, os.environ['DOJO_DIR'])
import dojo
dados = importlib.import_module('dojo.dados')
dojo.ativar(dojo.Cultura('.'))
assert dados.falta_requer({'requer': ['lib:c']}) == ''
assert dados.falta_requer({'requer': ['lib:naoexiste']}) == 'lib:naoexiste'
assert dados.falta_requer({'requer': ['lib:naoexiste|lib:c']}) == ''
PY
# duas culturas mínimas: o do dia geral e a ofensiva geral juntam as duas
for g in ga gb; do
  mkdir -p "$T/$g/pessoal" && cd "$T/$g" || exit 1
  cat > configs.json <<J
{
  "cultura": {"nome": "$g", "icone": "🥋", "titulo": "cultura $g", "dojo_api": 1,
              "trilhas": [{"id": "t$g", "rating_inicial": 400, "sobre": "trilha $g"}]},
  "trilha_t$g": [{"nome": "um", "sobre": "um"}],
  "desbloqueio_t$g": {"limpos": 1, "janela": 3}
}
J
  { printf '## %s-1 · 400 · Primeiro de %s\n\n> etapa: 1\n> dica: x\n> solucao: true\n\n```check\ntrue\n```\n\n' "$g" "$g"
    printf '## %s-2 · 410 · Segundo de %s (nunca jogado)\n\n> etapa: 1\n> dica: x\n> solucao: true\n\n```check\ntrue\n```\n' "$g" "$g"; } > "t$g.md"
  : > "fichas_t$g.md"
done
d() { date -d "$1" +%F; }
CAB='data_hora,modo,id,rating_item,resultado,tentativas,dicas,segundos,comandos,rating_antes,rating_depois'
{ echo "$CAB"; echo "$(d '1 day ago')T10:00:00,tga,ga-1,400,ok,1,0,10,1,400,410"; } > "$T/ga/pessoal/historico.csv"
{ echo "$CAB"; echo "$(d '2 days ago')T10:00:00,tgb,gb-1,400,ok,1,0,10,1,400,410"
  echo "$(d today)T09:00:00,tgb-dia,gb-1,400,ok,1,0,10,1,410,415"; } > "$T/gb/pessoal/historico.csv"
cd "$T/cultura" || exit 1
export DOJO_CULTURAS="$T/ga:$T/gb"
python3 - <<'PY' && ok "geral: pool junta as culturas (só jogado até ontem), mesma data → mesmo item, feito_hoje, ofensiva 3" || nok "geral"
import os, sys; sys.path.insert(0, os.environ['DOJO_DIR'])
from datetime import date, timedelta
from dojo import geral, cultura
cs = geral.culturas()
assert sorted(cs) == ['ga', 'gb'], cs
pool = geral.pool_geral(cs, date.today())
assert [(c, i['id'], t) for c, i, t, n in pool] == [('ga', 'ga-1', 'tga'), ('gb', 'gb-1', 'tgb')], pool  # ga-2/gb-2 nunca jogados
assert cultura._atual is None                                                                               # não deixa cultura ativa pra trás
assert geral.do_dia_geral(cs, date.today())[1]['id'] == geral.do_dia_geral(cs, date.today())[1]['id']
assert geral.do_dia_geral(cs, date.today() - timedelta(days=3)) is None                                     # antes de tudo: nada pra rever
assert geral.feito_hoje(cs) and not geral.feito_hoje({'ga': cs['ga']})
assert geral.ofensiva_geral(cs) == 3 and geral.ofensiva_geral({'ga': cs['ga']}) == 1
PY
PYTHONPATH="$DOJO_DIR" python3 -m dojo lista < /dev/null > lista.out 2>&1
grep -q 'ga' lista.out && grep -q 'gb' lista.out && ok "dojo lista (sem tty) lista as duas" || { nok "dojo lista"; cat lista.out; }
PYTHONPATH="$DOJO_DIR" python3 -m dojo dia --mostrar < /dev/null > mostrar.out 2>&1
grep -Eq '(ga · tga · ga-1|gb · tgb · gb-1)' mostrar.out && ok "dojo dia --mostrar imprime o item" || { nok "dojo dia --mostrar"; cat mostrar.out; }
cd "$T/cultura" && $X dia naoexiste 2>&1 | grep -q "não está" && ok "dia ID fora do pool: avisa e sai" || nok "dia ID"
unset DOJO_CULTURAS
ls -d /tmp/exemplo.* >/dev/null 2>&1 && nok "sobrou arena em /tmp" || ok "arenas limpas"

cd / && rm -rf "$T"
[ $falhas -eq 0 ] && echo "✅ tudo certo" || { echo "❌ $falhas falha(s)"; exit 1; }
