"""As telas: menu, trilhas, stats, fichas, curiosidades, rever, e os laços de jogo.

Tudo recebe `ctx` (o conteúdo carregado pelo cli): cfg, licoes, puzzles, fichas (do livre),
trilhas {id: {'itens', 'todos', 'fichas'}}, curios, curios_todas.
"""
import os
import random
import subprocess
import sys
from datetime import date

from .arena import jogar
from .cultura import atual
from .dados import curiosidades_vistas, fichas_lidas, marcar_lida, marcar_vista, read_hist
from .rating import (categoria, comando_de, e_dia, escolher_puzzle, etapa_atual, fichas_ate,
                     licoes_da_etapa, limpos_recentes, ofensiva, pool_do_dia, proxima_licao,
                     proximo_da_trilha, puzzle_do_dia, rating_atual, registrar, trilha_cfg)
from .texto import C, ROTULO, continuar, paginar, render, render_ficha
from .trava import landlock_abi

DOJO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEM_TRAVA = '--sem-trava' in sys.argv  # kernel sem landlock: a trilha travada roda sem a trava


def faixa(hist: list[dict], cat: str = 'livre') -> str:
    rs = [int(h['rating_depois']) for h in hist if h['rating_depois'] and categoria(h['modo']) == cat][-20:]
    if len(rs) < 2:
        return ''
    lo, hi = min(rs), max(rs)
    barras = '▁▂▃▄▅▆▇█'
    return ''.join(barras[int((r - lo) / (hi - lo or 1) * 7)] for r in rs)

def linha_trilha(hist: list[dict], itens: list[dict], cfg: dict, t: str | None = None) -> str:
    n = etapa_atual(hist, itens, cfg, t)
    etapas, d = trilha_cfg(cfg, t)
    e = etapas[n - 1]
    prog = (f"{limpos_recentes(hist, itens, cfg, n, t)}/{d['limpos']} limpos pra etapa {n + 1}"
            if n < len(etapas) else 'fim da trilha')
    camada = f" ({e['camada']})" if 'camada' in e else ''
    return f"etapa {n}/{len(etapas)} · {e['nome']}{camada} · {prog}"

def visivel(td: dict, itens: list[dict]) -> bool:
    """Trilha que some quando a máquina não tem o que ela pede (o latex sem TeX)."""
    return bool(itens) or not td.get('some_vazia')

def tela_stats(ctx: dict) -> None:
    k, cfg = atual(), ctx['cfg']
    hist = read_hist()
    primeira = True
    for td in k.trilhas:
        t, itens = td['id'], ctx['trilhas'][td['id']]['itens']
        if not visivel(td, itens):
            continue
        rt = rating_atual(hist, cfg, t)
        print(f"{chr(10) if primeira else ''}{C['b']}{t} {rt}{C['0']}  {C['cy']}{faixa(hist, t)}{C['0']}  "
              f"{linha_trilha(hist, itens, cfg, t)}")
        primeira = False
        if extra := k.ganchos.linha_stats(t, etapa_atual(hist, itens, cfg, t), cfg):
            print(extra)
    if k.livre:
        puzzles, licoes = ctx['puzzles'], ctx['licoes']
        jog = [h for h in hist if categoria(h['modo']) == 'livre' and h['modo'] not in k.licoes]
        r = rating_atual(hist, cfg)
        pico = max([int(h['rating_depois']) for h in jog if h['rating_depois']] or [r])  # jogo antigo sem rating não conta
        limpos = sum(h['resultado'] == 'ok' for h in jog)
        print(f"\n{C['b']}livre {r}{C['0']}  pico {pico}  {C['cy']}{faixa(hist)}{C['0']}")
        print(f"puzzles jogados {len(jog)} · limpos {limpos}"
              f" ({100 * limpos // max(len(jog), 1)}%) · resolvidos {len({h['id'] for h in jog if h['resultado'] in ('ok', 'ajuda')})}/{len(puzzles)}")
        print(f"tutor {len({h['id'] for h in hist if h['modo'] == 'tutor'})}/{len(licoes)} · ofensiva {ofensiva(hist)} dia(s)")
        tags = {p['id']: p['tags'] for p in puzzles}
    else:
        print(f"\nofensiva {ofensiva(hist)} dia(s)")
        jog = [h for h in hist if h['modo'] not in k.licoes]
        tags = {i['id']: i['tags'] for tr in ctx['trilhas'].values() for i in tr['todos']}
    por_tag: dict[str, list[int]] = {}
    for h in jog:
        for t in tags.get(h['id'], []):
            por_tag.setdefault(t, []).append(h['resultado'] == 'ok')
    if por_tag:
        print(f"\n{C['d']}acerto limpo por tema (pior primeiro):{C['0']}")
        for t, v in sorted(por_tag.items(), key=lambda kv: sum(kv[1]) / len(kv[1])):
            pct = 100 * sum(v) // len(v)
            cor = C['g'] if pct >= 70 else C['y'] if pct >= 40 else C['r']
            print(f"  {t:<12} {cor}{'█' * (pct // 10):<10}{C['0']} {pct:3d}%  ({len(v)})")
    print()

def rodar(it: dict, modo: str, cfg: dict, fichas: list[dict] = (), path: dict | None = None) -> bool:
    """Joga o item. False = ficou nas fichas dele (q no leitor): nada abriu, nada registrado."""
    if not ler_antes(it, modo, fichas):
        return False
    res = jogar(it, modo, fichas, path)
    registrar(it, modo, res, cfg)
    return True

def ler_antes(it: dict, modo: str, fichas: list[dict]) -> bool:
    """A ficha trava só o desafio que usa ela: as do `> fichas:` do item que ainda não
    foram lidas abrem antes da arena. Ficha que nenhum item aponta nunca é cobrada."""
    lidas = fichas_lidas()
    fs = [f for n in it['fichas'] if n not in lidas for f in fichas if f['nome'] == n]
    if not fs:
        return True
    # sem terminal (teste com stdin em pipe), o input() engoliria os comandos do bash
    if not sys.stdin.isatty():
        for fi in fs:
            print(render_ficha(fi))
        return True
    topo = (f"{C['b']}{C['y']}🔒 {it['id']} · {it['titulo']}{C['0']}  "
            f"{C['d']}abre depois dessas fichas{C['0']}\n")
    if falta := ler_fichas(fs, topo):
        print(f"\n{C['y']}faltam {falta} ficha(s) de {it['id']}{C['0']} {C['d']}— volte com{C['0']} "
              f"{C['cy']}{comando_de(modo, it['id'])}{C['0']}")
        return False
    return True

def anunciar(n: int, cfg: dict, fichas: list[dict], t: str | None = None) -> None:
    """Abertura da etapa: do que ela trata (ou o que a cultura quiser dizer) e o nome das fichas novas."""
    k = atual()
    t = t or k.ids[0]
    e = trilha_cfg(cfg, t)[0][n - 1]
    topo = k.ganchos.anuncio(t, n, e, cfg) or \
        f"{C['b']}{C['y']}🔓 {t} · etapa {n} · {e['nome']}{C['0']}  {C['d']}{e['sobre']}{C['0']}\n"
    print('\n' + topo)
    # a abertura só dá os nomes: cada ficha trava a lição que usa ela (`ler_antes`), não a etapa
    if fs := [f['nome'] for f in fichas if f['etapa'] == n]:
        print(f"{C['d']}fichas novas:{C['0']} {C['m']}{' · '.join(fs)}{C['0']}  "
              f"{C['d']}(cada uma abre antes da lição que usa ela · ficha NOME a qualquer hora){C['0']}\n")

def ler_fichas(fs: list[dict], topo: str = '') -> int:
    """Uma ficha por tela, a partir da primeira não lida: Enter passa (e marca lida),
    v volta uma, q deixa o resto pra depois. Devolve quantas ficaram sem ler."""
    lidas = fichas_lidas()
    i = next((k for k, f in enumerate(fs) if f['nome'] not in lidas), 0)
    while i < len(fs):
        fi = fs[i]
        if sys.stdout.isatty():
            print('\033[2J\033[H', end='')
        falta = sum(f['nome'] not in lidas for f in fs)
        print(f"{topo}{C['d']}ficha {i + 1}/{len(fs)} · etapa {fi['etapa']} · {falta} pra ler{C['0']}\n")
        print(render_ficha(fi))
        try:
            op = input(f"{C['d']}[Enter] próxima · v volta · q depois {C['0']}").strip().lower()
        except EOFError:
            op = 'q'
        if op in ('q', 'n', '0'):
            break
        if op == 'v':
            i = max(i - 1, 0)
            continue
        marcar_lida(fi['nome'])
        lidas.add(fi['nome'])
        i += 1
    return sum(f['nome'] not in lidas for f in fs)

def fichas_da(cfg: dict, fichas: list[dict], n: int, t: str) -> tuple[dict | None, list[dict]]:
    """O PATH próprio da etapa (se a cultura tiver) e as fichas que valem nela."""
    path = atual().ganchos.path(cfg, fichas, n, t)
    return path, path['fichas'] if path else fichas_ate(fichas, n)

def loop_trilha(itens: list[dict], fichas: list[dict], cfg: dict, pid: str | None = None, t: str | None = None) -> None:
    k = atual()
    t = t or k.ids[0]
    td = k.trilha(t)
    if td.get('trava') and not landlock_abi() and not SEM_TRAVA:
        print(f"{C['r']}seu kernel não tem landlock{C['0']} — é ele que deixa a trilha {t} ver a máquina\n"
              f"inteira sem poder estragar nada. Kernel 5.13+ resolve; `{k.comando} {td['sub']} --sem-trava` roda sem a trava.")
        return
    if not itens and k.ganchos.vazia(t):
        return
    etapas = trilha_cfg(cfg, t)[0]
    while True:
        hist = read_hist()
        n = etapa_atual(hist, itens, cfg, t)
        if pid:
            it = next((x for x in itens if x['id'] == pid), None)
            if not it:
                print(f'{pid} não existe na trilha (ou essa máquina não tem o que ele pede) — veja `{k.comando} lista`')
                return
            if it['etapa'] > n:
                print(f"{pid} é da etapa {it['etapa']}; você está na {n}. Desbloqueie antes.")
                return
        else:
            it = proximo_da_trilha(itens, hist, cfg, t)
        if not it:
            print(f"\n{C['y']}etapa {n} ainda em construção — peça pro Claude escrever a próxima leva.{C['0']}")
            return
        licao = not it['rating']
        if licao and it is licoes_da_etapa(itens, it['etapa'])[0] and not any(h['id'] == it['id'] for h in hist):
            anunciar(it['etapa'], cfg, fichas, t)
        path, fs = fichas_da(cfg, fichas, max(n, it['etapa']), t)
        if not rodar(it, f'{t}-licao' if licao else t, cfg, fs, path):
            return
        if (novo := etapa_atual(read_hist(), itens, cfg, t)) > n:
            print(f"\n{C['b']}{C['g']}🔓 desbloqueou a etapa {novo} · {etapas[novo - 1]['nome']}!{C['0']}"
                  f"  {C['d']}cada lição abre com as fichas que usa{C['0']}")
        if pid or not continuar():
            return

def trilhas_do_dia(ctx: dict) -> dict[str, list[dict]]:
    """As trilhas que entram no sorteio do dia nesta máquina (a travada só com a trava)."""
    k = atual()
    return {td['id']: ctx['trilhas'][td['id']]['itens']
            if not td.get('trava') or landlock_abi() or SEM_TRAVA else [] for td in k.trilhas}

def rodar_dia(it: dict, t: str, n: int, cfg: dict, fichas_de: dict[str, list[dict]]) -> None:
    """O do dia com o ambiente da trilha de onde ele veio (PATH da etapa, trava, env).
    O rating vai pro Elo dela (`categoria`)."""
    if t == 'livre':
        rodar(it, 'dia', cfg, fichas_de['livre'])
    else:
        path, fs = fichas_da(cfg, fichas_de[t], n, t)
        rodar(it, f'{t}-dia', cfg, fs, path)

def loop_tutor(licoes: list[dict], fichas: list[dict], cfg: dict, n: str | None = None) -> None:
    while True:
        if n:
            l = next((x for x in licoes if x['id'] == n.zfill(2)), None)
            n = None
        else:
            l = proxima_licao(licoes, read_hist())
        if not l:
            print(f"\n{C['g']}tutor concluído! agora é com os puzzles: {atual().comando} puzzle{C['0']}")
            return
        if not rodar(l, 'tutor', cfg, fichas) or not continuar('próxima lição? [Enter / q] '):
            return

def loop_puzzle(puzzles: list[dict], fichas: list[dict], cfg: dict, pid: str | None = None) -> None:
    while True:
        hist = read_hist()
        p = (next((x for x in puzzles if x['id'] == pid), None) if pid
             else escolher_puzzle(puzzles, hist, rating_atual(hist, cfg), cfg))
        if not p:
            print(f'puzzle {pid} não existe — veja `{atual().comando} lista`')
            return
        if not rodar(p, 'puzzle', cfg, fichas) or pid or not continuar():
            return

def fichas_de(ctx: dict) -> dict[str, list[dict]]:
    return {'livre': ctx['fichas'], **{t: tr['fichas'] for t, tr in ctx['trilhas'].items()}}

def do_dia(ctx: dict, hist: list[dict]):
    """(item, trilha, etapa) do dia, ou None se ainda não há puzzle nenhum."""
    pool = pool_do_dia(ctx['puzzles'], trilhas_do_dia(ctx), hist, ctx['cfg'], date.today())
    return puzzle_do_dia(pool, date.today()) if pool else None

def menu(ctx: dict) -> None:
    k, cfg = atual(), ctx['cfg']
    licoes, puzzles, fichas = ctx['licoes'], ctx['puzzles'], ctx['fichas']
    while True:
        hist = read_hist()
        r = rating_atual(hist, cfg)
        prox = proxima_licao(licoes, hist)
        dia = do_dia(ctx, hist)
        feito = any(e_dia(h['modo']) and h['data_hora'][:10] == date.today().isoformat()
                    for h in hist)
        feitas = len({h['id'] for h in hist if h['modo'] == 'tutor' and h['resultado'] in ('ok', 'ajuda')})
        pra_ler = len(pendentes(abertas(ctx, hist)))
        print(f"\n{C['b']}{k.icone} {k.nome}{C['0']} — {k.titulo} · 🔥 {ofensiva(hist)} dia(s)")
        for td in k.trilhas:
            t, itens = td['id'], ctx['trilhas'][td['id']]['itens']
            if visivel(td, itens):
                print(f"  {t:<8}{C['b']}{rating_atual(hist, cfg, t)}{C['0']} {C['cy']}{faixa(hist, t)}{C['0']}  "
                      f"{C['d']}{linha_trilha(hist, itens, cfg, t)}{C['0']}")
        if k.livre:
            print(f"  livre   {C['b']}{r}{C['0']} {C['cy']}{faixa(hist)}{C['0']}  {C['d']}tutor {feitas}/{len(licoes)}{C['0']}\n")
        else:
            print()
        ult = next((c for h in reversed(hist) if (c := categoria(h['modo'])) in k.ids), None)
        sobre_t = ' · '.join(k.ids) + (f' · última: {ult}' if ult else '')
        if pra_ler:
            sobre_t += f' · {pra_ler} fichas pra ler'
        if feito:
            sobre_dia = 'feito ✓'
        elif dia:
            sobre_dia = dia[0]['titulo'] + ' · ' + dia[1] + ' ' + str(dia[0]['rating'])
        else:
            sobre_dia = 'ainda não há puzzle'
        opcoes = [(f"trilhas {C['d']}{sobre_t}{C['0']}", lambda: menu_trilhas(hist, cfg, pra_ler, ctx))]
        if k.livre:
            opcoes += [(f"tutor   {C['d']}livre · {prox['id'] + ' · ' + prox['titulo'] if prox else 'concluído ✓'}{C['0']}",
                        lambda: loop_tutor(licoes, fichas, cfg)),
                       (f"puzzle  {C['d']}livre · perto de {r}{C['0']}", lambda: loop_puzzle(puzzles, fichas, cfg))]
        opcoes += [(f"do dia  {C['d']}{sobre_dia}{C['0']}",
                    lambda: dia and rodar_dia(dia[0], dia[1], dia[2], cfg, fichas_de(ctx))),
                   ("stats", lambda: tela_stats(ctx)),
                   (f"fichas  {C['d']}{f'{pra_ler} pra ler' if pra_ler else 'todas lidas ✓ · relê do começo'}{C['0']}",
                    lambda: tela_fichas(primeiras_fichas(ctx), None, abertas(ctx, hist))),
                   (f"rever   {C['d']}últimos jogados: reabre lição ou puzzle{C['0']}", lambda: tela_rever(ctx))]
        if ctx['curios_todas']:
            cur = curiosidade_do_dia(ctx['curios'], curiosidades_vistas(), date.today()) if ctx['curios'] else None
            opcoes.append((f"curiosidade {C['d']}{'💡 ' + cur['titulo'] if cur else f'viu todas ✓ · `{k.comando} curiosidade lista`'}{C['0']}",
                           lambda: tela_curiosidade(ctx['curios'])))
        for i, (texto, _) in enumerate(opcoes, 1):
            print(f"  {i}  {texto}")
        print(f"  0  sair")
        try:
            op = input('\n> ').strip()
        except EOFError:
            return
        if op in ('0', 'q'):
            return
        if op.isdigit() and 1 <= int(op) <= len(opcoes):
            opcoes[int(op) - 1][1]()

def menu_trilhas(hist: list[dict], cfg: dict, pra_ler: int, ctx: dict) -> None:
    """O segundo menu: cada trilha com o próximo item dela. Ao sair da trilha, volta pro principal."""
    k = atual()
    print(f"\n{C['b']}trilhas{C['0']}")
    for i, td in enumerate(k.trilhas, 1):
        t, itens = td['id'], ctx['trilhas'][td['id']]['itens']
        it = proximo_da_trilha(itens, hist, cfg, t) if itens else None
        if td.get('vazia_curta') and not itens:
            prox = td['vazia_curta']
        elif not it:
            prox = 'próxima etapa em construção'
        elif not it['rating']:
            prox = f"lição {it['id']} · {it['titulo']}"
        else:
            prox = f"puzzle (perto de {rating_atual(hist, cfg, t)})"
        if i == 1 and pra_ler:
            prox += f' · {pra_ler} fichas pra ler'
        print(f"  {i}  {t:<9}{prox}\n     {C['d']}{td.get('sobre', '')}{C['0']}")
    print(f"  0  voltar")
    try:
        op = input('\n> ').strip()
    except EOFError:
        return
    if op.isdigit() and 1 <= int(op) <= len(k.trilhas):
        t = k.ids[int(op) - 1]
        loop_trilha(ctx['trilhas'][t]['itens'], ctx['trilhas'][t]['fichas'], cfg, t=t)

def primeiras_fichas(ctx: dict) -> list[dict]:
    """O leitor e a lista de fichas são da primeira trilha (no xeque, a nativa)."""
    return ctx['trilhas'][atual().ids[0]]['fichas']

def abertas(ctx: dict, hist: list[dict]) -> list[dict]:
    """As fichas que a primeira trilha já te mostrou (etapas 1..atual): é o que o leitor percorre."""
    t = atual().ids[0]
    tr = ctx['trilhas'][t]
    return fichas_da(ctx['cfg'], tr['fichas'], etapa_atual(hist, tr['todos'], ctx['cfg'], t), t)[1]

def pendentes(fs: list[dict]) -> list[dict]:
    lidas = fichas_lidas()
    return [f for f in fs if f['nome'] not in lidas]

def tela_fichas(fichas: list[dict], nome: str | None, abertas: list[dict]) -> None:
    """Sem nome: o leitor retoma da primeira não lida. `lista`: todas por etapa. NOME: uma."""
    cmd = atual().comando
    if nome == 'lista':
        lidas = fichas_lidas()
        for n in sorted({f['etapa'] for f in fichas}):
            nomes = [f['nome'] if f['nome'] in lidas else f"{C['b']}•{f['nome']}{C['0']}"
                     for f in fichas if f['etapa'] == n]
            print(f"  etapa {n}: {' '.join(nomes)}")
        print(f"  {C['d']}• = ainda não lida · {cmd} ficha retoma a leitura · {cmd} ficha NOME abre uma{C['0']}")
    elif nome:
        fi = next((f for f in fichas if f['nome'] == nome), None)
        if not fi:
            print(f'sem ficha de {nome} — veja `{cmd} ficha lista`')
            return
        paginar(render_ficha(fi))
        marcar_lida(nome)
    elif falta := ler_fichas(abertas):
        print(f"\n{C['y']}faltam {falta} ficha(s){C['0']} {C['d']}— retome com{C['0']} {C['cy']}{cmd} ficha{C['0']}")

def curiosidade_do_dia(cs: list[dict], vistas: set[str], dia: date) -> dict | None:
    """Uma das que você ainda não viu, sorteada pelo dia: o menu e o `curiosidade`
    mostram a mesma até você ver. None = viu todas."""
    falta = [c for c in cs if c['id'] not in vistas]
    return random.Random(dia.toordinal()).choice(falta) if falta else None

def render_curiosidade(c: dict) -> str:
    onde = f" {C['d']}· {c['onde']}{C['0']}" if c['onde'] else ''
    return (f"{C['b']}💡 {c['titulo']}{C['0']}{onde}\n\n{render(c['texto'])}\n\n"
            f"{C['b']}{C['y']}TENTE:{C['0']} {render(c['tente'])}\n")

def tela_curiosidade(cs: list[dict], arg: str | None = None) -> None:
    """Sem arg: a do dia, e Enter traz outra que você não viu. `lista`: todas por
    ferramenta. ID: aquela. Ver = marcar vista (não tem rating nem acerto)."""
    cmd = atual().comando
    if arg == 'lista':
        vistas = curiosidades_vistas()
        for onde in dict.fromkeys(c['onde'] for c in cs):
            print(f"\n  {C['b']}{onde}{C['0']}")
            for c in (c for c in cs if c['onde'] == onde):
                marca = ' ' if c['id'] in vistas else f"{C['b']}•{C['0']}"
                print(f"  {marca} {c['id']:<14} {C['d']}{c['titulo']}{C['0']}")
        print(f"\n  {C['d']}• = ainda não vista · {cmd} curiosidade ID abre uma{C['0']}")
        return
    if arg:
        c = next((c for c in cs if c['id'] == arg), None)
        if not c:
            print(f'sem curiosidade {arg} — veja `{cmd} curiosidade lista`')
            return
        print(render_curiosidade(c))
        marcar_vista(c['id'])
        return
    c = curiosidade_do_dia(cs, curiosidades_vistas(), date.today())
    while c:
        print('\n' + render_curiosidade(c))
        marcar_vista(c['id'])
        vistas = curiosidades_vistas()
        falta = [x for x in cs if x['id'] not in vistas]
        if not falta or not continuar(f'outra? [Enter / q] · faltam {len(falta)}'):
            return
        c = random.choice(falta)
    print(f"{C['g']}viu todas as {len(cs)} ✓{C['0']} {C['d']}— {cmd} curiosidade lista · ou ID pra rever uma{C['0']}")

def tela_rever(ctx: dict) -> None:
    """Os últimos itens jogados, do mais recente; o número reabre."""
    k, cfg = atual(), ctx['cfg']
    todos = ctx['licoes'] + ctx['puzzles'] + [i for tr in ctx['trilhas'].values() for i in tr['itens']]
    titulos = {i['id']: i['titulo'] for i in todos}
    recentes: dict[str, dict] = {}
    for h in reversed(read_hist()):
        recentes.setdefault(comando_de(h['modo'], h['id']), h)
        if len(recentes) == 10:
            break
    if not recentes:
        print('nada jogado ainda.')
        return
    print()
    for i, (cmd, h) in enumerate(recentes.items(), 1):
        print(f"  {i:>2}  {C['cy']}{cmd:<24}{C['0']} {titulos.get(h['id'], '?')[:38]:<38} "
              f"{C['d']}{h['data_hora'][:10]}{C['0']}  {ROTULO.get(h['resultado'], '')}{C['0']}")
    try:
        op = input(f"\n{C['d']}número reabre (Enter volta) {C['0']}").strip()
    except EOFError:
        return
    if not op.isdigit() or not 1 <= int(op) <= len(recentes):
        return
    cmd, h = list(recentes.items())[int(op) - 1]
    sub = cmd[len(k.comando):].split()[0]
    td = next((x for x in k.trilhas if x['sub'] == sub), None)
    if td:
        tr = ctx['trilhas'][td['id']]
        loop_trilha(tr['itens'], tr['fichas'], cfg, h['id'], td['id'])
    elif sub == 'tutor':
        loop_tutor(ctx['licoes'], ctx['fichas'], cfg, h['id'])
    else:
        loop_puzzle(ctx['puzzles'], ctx['fichas'], cfg, h['id'])

def atualizar() -> None:
    """git pull da cultura e do motor. Seus dados (histórico, tema, configs) ficam em
    pessoal/, fora do git, e não são tocados."""
    k = atual()
    for nome, d in ((k.nome, k.dir), ('dojo', DOJO_DIR)):
        if not os.path.isdir(os.path.join(d, '.git')):
            continue
        antes = subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        if subprocess.run(['git', '-C', d, 'pull', '--ff-only', '-q']).returncode != 0:
            print(f"{C['r']}não deu pra atualizar o {nome}{C['0']} — mexeu em algum arquivo do git? `git -C {d} status`")
            continue
        subprocess.run(['git', '-C', d, '--no-pager', 'log', '--oneline', f'{antes}..HEAD'])
        print(f"{C['g']}{nome} atualizado.{C['0']}")
