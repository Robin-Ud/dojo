"""O `validar`: arena crua tem que FALHAR no check, a solução tem que PASSAR, e nenhuma
dica pode entregar a solução ou a resposta."""
import difflib
import os
import re
import shutil
import subprocess

from .arena import BASH, env_arena, montar_arena
from .cultura import atual
from .dados import falta_requer
from .rating import fichas_ate
from .texto import C
from .trava import landlock_abi, trava_da

def dica_entrega(it: dict) -> str:
    """Motivo se alguma dica entrega a solução ou a resposta; '' se tá ok."""
    def norm(t): return ' '.join(t.split())
    linhas = [norm(l) for l in it['solucao'].split('\n') if l.strip()]
    resps = [l.split(' ', 1)[1] for l in linhas if l.startswith('responder ')]
    cmds = [l for l in linhas if not l.startswith(('cd ', 'responder '))]
    for n, d in enumerate(it['dicas'], 1):
        for trecho in re.findall(r'`([^`]+)`', d):
            for c in cmds:
                if difflib.SequenceMatcher(None, norm(trecho), c).ratio() >= 0.8:
                    return f'dica {n} entrega a solução: `{trecho}`'
        for r in resps:
            if re.search(r'(?<![\w.])' + re.escape(r) + r'(?![\w.])', d, re.I):
                return f'dica {n} entrega a resposta: {r}'
    return ''


def fichas_faltando(it: dict, tem: list[dict]) -> str:
    """Lição tem que apontar as fichas dos comandos que ensina, e elas têm que existir
    (na trilha: já desbloqueadas na etapa da lição)."""
    if not it['rating'] and not it['fichas']:
        return 'lição sem `> fichas:`'
    nomes = {f['nome'] for f in tem}
    falta = [n for n in it['fichas'] if n not in nomes]
    return f"`> fichas:` aponta pra ficha que não existe nessa etapa: {' '.join(falta)}" if falta else ''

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
        if motivo := dica_entrega(it):
            erros += 1
            print(f"  {C['r']}FALHOU{C['0']}  {it['id']:<16} {it['titulo']}\n       {motivo}")
            continue
        path = k.ganchos.path(cfg, fichas or [], it['etapa'], t) if t else None
        tem = path['fichas'] if path else fichas_ate(fichas, it['etapa']) if t else fichas or []
        if motivo := fichas_faltando(it, tem):
            erros += 1
            print(f"  {C['r']}FALHOU{C['0']}  {it['id']:<16} {it['titulo']}\n       {motivo}")
            continue
        raiz, arena, ctl = montar_arena(it, path, tem)
        env = env_arena(arena, ctl, it['inicio'], bool(path), sistema, t or None)
        pre = trava_da(raiz) if trava else None
        chk = [BASH, os.path.join(ctl, 'check.sh')]
        with open(os.path.join(ctl, 'cwd'), 'w') as f:
            f.write(os.path.join(arena, it['inicio']).rstrip('/'))
        cru = subprocess.run(chk, cwd=arena, env=env, capture_output=True, text=True, preexec_fn=pre)
        sol = k.px(
               'responder() { printf "%s" "$*" > "$DOJO_CTL/resposta"; }\n'
               'printf "%s" "$$" > "$DOJO_CTL/pid"\n'
               f'cd "$DOJO_ARENA/$DOJO_INICIO"\n{it["solucao"]}\n'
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

