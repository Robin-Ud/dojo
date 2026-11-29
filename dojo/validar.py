"""O `validar`: arena crua tem que FALHAR no check, a solução tem que PASSAR, e nenhuma
dica pode entregar a solução ou a resposta."""
import difflib
import os
import re
import shutil
import subprocess

import json

from .arena import BASH, env_arena, montar_arena, py_arena, tipo_arena
from .cultura import atual
from .dados import falta_requer
from .rating import fichas_ate
from .texto import C
from .trava import landlock_abi, trava_da

def dica_entrega(it: dict) -> str:
    """Motivo se alguma dica entrega a solução ou a resposta; '' se tá ok."""
    def norm(t): return ' '.join(t.split())
    linhas = [norm(l) for l in it['solucao'].split('\n') if l.strip()]
    # bash: `responder X`; ipython: `responder(X)` (sem as aspas, se a resposta for texto)
    resps = [(m.group(1) or m.group(2)).strip().strip('\'"') for l in linhas
             for m in [re.fullmatch(r'responder(?: (.+)|\((.+)\))', l)] if m]
    cmds = [l for l in linhas if not l.startswith(('cd ', 'responder ', 'responder('))]
    for n, d in enumerate(it['dicas'], 1):
        for trecho in re.findall(r'`([^`]+)`', d):
            for c in cmds:
                if difflib.SequenceMatcher(None, norm(trecho), c).ratio() >= 0.8:
                    return f'dica {n} entrega a solução: `{trecho}`'
        for r in resps:
            if re.search(r'(?<![\w.])' + re.escape(r) + r'(?![\w.])', d, re.I):
                return f'dica {n} entrega a resposta: {r}'
    return ''


def livro_sem_chave(it: dict) -> str:
    """Todo `> livro:` aponta pra uma chave que a cultura declara em `livros`."""
    falta = [r.split()[0] for r in it.get('livros', []) if r.split()[0] not in atual().livros]
    return f"`> livro:` com chave que o configs.json não tem: {' '.join(falta)}" if falta else ''


def fichas_faltando(it: dict, tem: list[dict]) -> str:
    """Lição tem que apontar as fichas dos comandos que ensina, e elas têm que existir
    (na trilha: já desbloqueadas na etapa da lição)."""
    if not it['rating'] and not it['fichas']:
        return 'lição sem `> fichas:`'
    nomes = {f['nome'] for f in tem}
    falta = [n for n in it['fichas'] if n not in nomes]
    return f"`> fichas:` aponta pra ficha que não existe nessa etapa: {' '.join(falta)}" if falta else ''

def validar_py(it: dict, ctl: str, env: dict) -> int:
    """Arena ipython: o py_arena roda crua e solução num python3 à parte e diz como foi.
    A crua tem que reprovar com falha('...'): exceção solta no check é bug do check."""
    r = py_arena(ctl, 'validar', env)
    try:
        v = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        v = {'crua': 'erro', 'crua_msg': '', 'sol': 'erro', 'sol_msg': (r.stderr or r.stdout).strip()}
    ok = v['crua'] == 'falhou' and v['sol'] == 'passou'
    marca = f"{C['g']}ok{C['0']}" if ok else f"{C['r']}FALHOU{C['0']}"
    print(f"  {marca}  {it['id']:<16} {it['titulo']}")
    if v['crua'] == 'passou':
        print('       arena crua já passa no check')
    elif v['crua'] == 'erro':
        print(f"       a crua quebra o check com exceção (devia ser falha): {v['crua_msg']}")
    if v['sol'] != 'passou':
        print('       ' + v['sol_msg'].replace('\n', '\n       '))
    return 0 if ok else 1


# set -e na solução (`solucao_estrita` da trilha; o padrão da arena script): um passo que falha
# (um sed que não casa) reprova na hora, em vez de passar calado e deixar o check decidir com a
# arena pela metade. No bash não dá: lá `diff` e `rmdir pasta_cheia` falham de propósito.
estrita = "set -eE; trap 'echo \"a solução parou em: $BASH_COMMAND (saída $?)\"' ERR\n"


def validar(itens: list[dict], cfg: dict | None = None, fichas: list[dict] | None = None, t: str = '') -> int:
    """Pra cada item: arena crua tem que FALHAR no check; com a solução, PASSAR;
    e nenhuma dica pode entregar a solução ou a resposta. Na trilha nativa, a
    solução roda só com o PATH da etapa do item: prova que dá pra resolver ali.
    Na sistema, roda travada como o jogador (só escreve na arena)."""
    erros = 0
    k = atual()
    td = k.trilha(t) if t in k.ids else {}
    sistema = bool(td.get('trava'))
    trava = sistema and landlock_abi() > 0
    for it in itens:
        if falta := falta_requer(it):
            print(f"  {C['d']}pulado  {it['id']:<16} {it['titulo']} (requer {falta}){C['0']}")
            continue
        if motivo := dica_entrega(it) or livro_sem_chave(it):
            erros += 1
            print(f"  {C['r']}FALHOU{C['0']}  {it['id']:<16} {it['titulo']}\n       {motivo}")
            continue
        path = k.ganchos.path(cfg, fichas or [], it['etapa'], t) if t else None
        tem = path['fichas'] if path else fichas_ate(fichas, it['etapa']) if t else fichas or []
        if motivo := fichas_faltando(it, tem):
            erros += 1
            print(f"  {C['r']}FALHOU{C['0']}  {it['id']:<16} {it['titulo']}\n       {motivo}")
            continue
        tipo = tipo_arena(it, t or None)
        raiz, arena, ctl = montar_arena(it, path, tem, tipo)
        env = env_arena(arena, ctl, it['inicio'], bool(path), sistema, t or None)
        if tipo == 'ipython':
            erros += validar_py(it, ctl, env)
            shutil.rmtree(raiz, ignore_errors=True)
            continue
        pre = trava_da(raiz) if trava else None
        chk = [BASH, os.path.join(ctl, 'check.sh')]
        with open(os.path.join(ctl, 'cwd'), 'w') as f:
            f.write(os.path.join(arena, it['inicio']).rstrip('/'))
        cru = subprocess.run(chk, cwd=arena, env=env, capture_output=True, text=True, preexec_fn=pre)
        sol = k.px(
               'responder() { printf "%s" "$*" > "$DOJO_CTL/resposta"; }\n'
               'printf "%s" "$$" > "$DOJO_CTL/pid"\n'
               f'cd "$DOJO_ARENA/$DOJO_INICIO"\n'
               + (estrita if td.get('solucao_estrita') else '') + f'{it["solucao"]}\n'
               'set +eE; trap - ERR\n'
               'printf "%s" "$PWD" > "$DOJO_CTL/cwd"\n'
               # como o `pronto`: o check é filho do shell ainda vivo (o SHELL_PID tem que existir)
               f'(cd "$DOJO_ARENA" && "{BASH}" "$DOJO_CTL/check.sh")\n')
        with open(os.path.join(ctl, 'hist'), 'w') as f:
            f.write(it['solucao'])
        fim = subprocess.run([BASH, '-c', sol], cwd=arena, env=env, capture_output=True, text=True, preexec_fn=pre)
        ok = cru.returncode != 0 and fim.returncode == 0
        erros += not ok
        marca = f"{C['g']}ok{C['0']}" if ok else f"{C['r']}FALHOU{C['0']}"
        print(f"  {marca}  {it['id']:<16} {it['titulo']}")
        if not ok:
            if cru.returncode == 0:
                print('       arena crua já passa no check')
            print('       ' + (fim.stdout + fim.stderr).strip().replace('\n', '\n       '))
        shutil.rmtree(raiz, ignore_errors=True)
    return erros

