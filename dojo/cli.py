"""Linha de comando de uma cultura: carrega o conteúdo e despacha o subcomando."""
import os
import re
import subprocess
import sys
from datetime import date

from .cultura import atual
from .dados import (carregar_cfg, carregar_itens, falta_requer, migrar_pessoal, parse_curiosidades,
                    parse_fichas, read_hist)
from .rating import pool_do_dia, puzzles_da_etapa, recalcular, trilha_cfg
from .telas import (SEM_TRAVA, abertas, atualizar, fichas_de, loop_puzzle, loop_trilha, loop_tutor, menu,
                    primeiras_fichas, rodar_dia, tela_curiosidade, tela_fichas, tela_rever, tela_stats,
                    trilhas_do_dia)
from .texto import C, PAPEL
from .trava import landlock_abi
from .validar import validar


def carregar(migrar: bool = True) -> dict:
    """Tudo que a cultura tem: o livre (lições, puzzles e as fichas dele), as trilhas (itens
    que essa máquina roda, todos, fichas) e as curiosidades."""
    k = atual()
    if migrar:  # só olhar (o do dia geral lê várias culturas) não move nem cria nada
        migrar_pessoal()
    cfg = carregar_cfg()
    ficha = lambda chave: parse_fichas(cfg.get(chave, chave))
    livre = k.livre or {}
    ctx = {'cfg': cfg,
           'licoes': carregar_itens(cfg, livre['licoes']) if 'licoes' in livre else [],
           'puzzles': carregar_itens(cfg, livre['puzzles']) if 'puzzles' in livre else [],
           'fichas': ficha(livre['fichas']) if 'fichas' in livre else [],
           'trilhas': {}}
    for td in k.trilhas:
        todos = carregar_itens(cfg, td['itens'])
        ctx['trilhas'][td['id']] = {'todos': todos,
                                    'itens': [i for i in todos if not falta_requer(i)],  # só o que essa máquina tem
                                    'fichas': ficha(td['fichas'])}
    arq = cfg.get('curiosidades', 'curiosidades.md')
    ctx['curios_todas'] = parse_curiosidades(arq) if os.path.exists(os.path.join(k.dir, arq)) else []
    ctx['curios'] = [c for c in ctx['curios_todas'] if not falta_requer(c)]  # some o que essa máquina não tem
    # todas as fichas, pra abrir pelo nome: as das trilhas e as do livre (sem repetir arquivo)
    arqs = list(dict.fromkeys([cfg.get(td['fichas'], td['fichas']) for td in k.trilhas]
                              + ([cfg.get(livre['fichas'], livre['fichas'])] if 'fichas' in livre else [])))
    ctx['todas_fichas'] = [f for a in arqs for f in parse_fichas(a)]
    return ctx


def lista(ctx: dict) -> None:
    k, cfg = atual(), ctx['cfg']
    for td in k.trilhas:
        t, todos = td['id'], ctx['trilhas'][td['id']]['todos']
        w = td.get('largura_id', 18)
        for n, e in enumerate(trilha_cfg(cfg, t)[0], 1):
            itens = [i for i in todos if i['etapa'] == n]
            if itens:
                sobre = e.get('sobre') or ' '.join(e.get('cmds', []))
                print(f"  {C['b']}{td['sub']} {n} · {e['nome']}{C['0']}  {C['d']}{sobre}{C['0']}")
            for i in itens:
                falta = f"  {C['d']}(essa máquina não tem {falta_requer(i)}){C['0']}" if falta_requer(i) else ''
                print(f"    {i['id']:<{w}} {i['rating'] or '':>4}  {i['titulo']}{falta}")
    if k.livre:
        print(f"  {C['b']}livre{C['0']}")
        for l in ctx['licoes']:
            print(f"  tutor {l['id']:<6}      {l['titulo']}")
        for p in sorted(ctx['puzzles'], key=lambda p: p['rating']):
            print(f"  {p['id']:<12} {p['rating']:>4}  {p['titulo']}  {C['d']}{', '.join(p['tags'])}{C['0']}")


def cmd_validar(ctx: dict, so: str | None = None) -> int:
    """Tudo, ou só a trilha `so` (`validar base`)."""
    k, cfg = atual(), ctx['cfg']
    trilhas = [td for td in k.trilhas if not so or so in (td['id'], td['sub'])]
    e = 0
    for td in trilhas:
        t, itens = td['id'], ctx['trilhas'][td['id']]['todos']
        etapas, regra = trilha_cfg(cfg, t)
        for n in range(1, len(etapas) + 1):
            ps = puzzles_da_etapa(itens, n)
            if ps and len(ps) < regra['limpos']:
                e += 1
                print(f"  {C['r']}FALHOU{C['0']}  {t} etapa {n} tem {len(ps)} puzzles; desbloquear pede {regra['limpos']} diferentes")
        for i in itens:
            if not i['etapa'] or i['etapa'] > len(etapas):
                e += 1
                print(f"  {C['r']}FALHOU{C['0']}  {i['id']} sem `> etapa:` válida")
    for fi in ctx['todas_fichas']:
        if not fi['resumo'] or not re.search(r'^\s+cuidado\b', fi['texto'], flags=re.M):
            e += 1
            print(f"  {C['r']}FALHOU{C['0']}  ficha {fi['nome']} sem `> resumo:` ou sem linha `cuidado`")
    for td in trilhas:
        if not td.get('fichas_papel'):
            continue
        for fi in ctx['trilhas'][td['id']]['fichas']:
            if fi['papel'] not in PAPEL or not re.search(r'^\s+exemplo\b', fi['texto'], flags=re.M):
                e += 1
                print(f"  {C['r']}FALHOU{C['0']}  ficha {td['id']} {fi['nome']} sem `> papel: base|uso` ou sem linha `exemplo`")
    ids = [c['id'] for c in ctx['curios_todas']]
    for c in ctx['curios_todas']:
        if not c['tente'] or not c['onde'] or ids.count(c['id']) > 1:
            e += 1
            print(f"  {C['r']}FALHOU{C['0']}  curiosidade {c['id']} sem `> tente:`, sem onde no título ou id repetido")
    for td in trilhas:
        t, tr = td['id'], ctx['trilhas'][td['id']]
        nota = f"  {C['y']}(sem landlock: roda destravado){C['0']}" if td.get('trava') and not landlock_abi() else ''
        print(f"{C['b']}{td['sub']}{C['0']}" + nota)
        e += validar([i for i in tr['todos'] if i['etapa']], cfg, tr['fichas'], t)
    if k.livre and not so:
        print(f"{C['b']}lições{C['0']}")
        e += validar(ctx['licoes'], fichas=ctx['fichas'])
        print(f"{C['b']}puzzles{C['0']}")
        e += validar(ctx['puzzles'], fichas=ctx['fichas'])
    print(f"\n{e} falha(s)")
    return e


def cmd_dia(ctx: dict, iid: str | None) -> None:
    """`dia ID`: aquele item como do dia (tem que estar no pool de revisão desta cultura).
    `dia`: o do dia geral; se for de outra cultura, ela roda em outro processo."""
    k, cfg = atual(), ctx['cfg']
    if iid:
        pool = pool_do_dia(ctx['puzzles'], trilhas_do_dia(ctx), read_hist(), cfg, date.today())
        achado = next(((p, t, n) for p, t, n in pool if p['id'] == iid), None)
        if not achado:
            print(f'{iid} não está no que dá pra rever hoje em {k.nome} (só o já jogado, de etapa aberta).')
            return
        rodar_dia(*achado, cfg, fichas_de(ctx))
        return
    from . import geral
    cs = geral.culturas()
    cs.setdefault(k.nome, k.dir)  # a que está rodando conta, mesmo fora da lista
    dia = geral.do_dia_geral(cs, date.today())
    if not dia:
        print('ainda não há nada jogado pra revisar.')
        return
    nome, it, _t, _n = dia
    if nome == k.nome:
        cmd_dia(ctx, it['id'])
        return
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [geral.DOJO_DIR] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])))
    cmd = [sys.executable, '-m', 'dojo', nome, 'dia', it['id']] + (['--sem-trava'] if SEM_TRAVA else [])
    sys.exit(subprocess.run(cmd, env=env).returncode)


def uso() -> str:
    k = atual()
    partes = ([f"{td['sub']} [ID]" for td in k.trilhas] + k.ganchos.uso_extra()
              + (['tutor [N]', 'puzzle [ID]'] if k.livre else [])
              + ['dia', 'stats', 'ficha [NOME|lista]', 'curiosidade [ID|lista]', 'rever', 'lista',
                 'atualizar', 'recalcular', 'validar [TRILHA]'])
    return f"uso: {k.comando} [{' | '.join(partes)}]"


def main(argv: list[str] | None = None) -> None:
    k = atual()
    ctx = carregar()
    cfg = ctx['cfg']
    a = [x for x in (sys.argv[1:] if argv is None else argv) if x != '--sem-trava']
    cmd = a[0] if a else ''
    arg = a[1] if len(a) > 1 else None
    td = next((x for x in k.trilhas if x['sub'] == cmd), None)
    if td:
        tr = ctx['trilhas'][td['id']]
        loop_trilha(tr['itens'], tr['fichas'], cfg, arg, td['id'])
    elif k.ganchos.comando(cmd, arg, ctx):
        pass
    elif cmd in ('curiosidade', 'curiosidades', 'cur'):
        tela_curiosidade(ctx['curios'], arg)
    elif cmd == 'tutor' and k.livre:
        loop_tutor(ctx['licoes'], ctx['fichas'], cfg, arg)
    elif cmd == 'puzzle' and k.livre:
        loop_puzzle(ctx['puzzles'], ctx['fichas'], cfg, arg)
    elif cmd == 'dia':
        cmd_dia(ctx, arg)
    elif cmd == 'stats':
        tela_stats(ctx)
    elif cmd == 'ficha':  # o leitor e a lista são da primeira trilha; pelo nome, vale qualquer ficha
        tela_fichas(primeiras_fichas(ctx) if arg in (None, 'lista') else ctx['todas_fichas'], arg,
                    abertas(ctx, read_hist()))
    elif cmd == 'rever':
        tela_rever(ctx)
    elif cmd == 'lista':
        lista(ctx)
    elif cmd == 'recalcular':
        recalcular(cfg)
    elif cmd == 'atualizar':
        atualizar()
    elif cmd == 'validar':
        sys.exit(1 if cmd_validar(ctx, arg) else 0)
    elif cmd in ('', 'menu'):
        menu(ctx)
    else:
        print(uso())


def rodar(cultura) -> None:
    """O ponto de entrada de uma cultura: ativa e roda, com Ctrl+C saindo limpo."""
    from .cultura import ativar
    ativar(cultura)
    try:
        main()
    except KeyboardInterrupt:
        print()
