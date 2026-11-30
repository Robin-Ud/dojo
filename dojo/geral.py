"""O dojo por cima das culturas: o do dia geral (revisão de qualquer uma) e a ofensiva geral."""
import json
import os
import sys
from datetime import date

from . import cultura as _cultura
from .cultura import Cultura, ativar
from .dados import read_hist_de
from .rating import e_dia, ofensiva, pool_do_dia, puzzle_do_dia

DOJO_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def culturas() -> dict[str, str]:
    """nome → pasta, sem repetir (a primeira que aparece ganha)."""
    if os.environ.get('DOJO_CULTURAS'):
        pastas = [p for p in os.environ['DOJO_CULTURAS'].split(':') if p]
    else:
        pastas = []
        for base in (os.path.dirname(DOJO_DIR), os.path.expanduser('~/.local/share')):
            if os.path.isdir(base):
                pastas += [os.path.join(base, n) for n in sorted(os.listdir(base))]
    achadas: dict[str, str] = {}
    for p in pastas:
        try:
            with open(os.path.join(p, 'configs.json'), encoding='utf-8') as f:
                d = json.load(f).get('cultura')
        except (OSError, ValueError):
            continue
        if d:
            achadas.setdefault(d.get('nome', os.path.basename(p)), os.path.realpath(p))
    return achadas


def historicos(cs: dict[str, str]) -> dict[str, list[dict]]:
    """nome → histórico de cada cultura (a que não abre é pulada)."""
    r = {}
    for nome, pasta in cs.items():
        try:
            r[nome] = read_hist_de(pasta)
        except (Exception, SystemExit):
            pass
    return r


def ofensiva_geral(cs: dict[str, str]) -> int:
    """Dias seguidos com qualquer jogo em qualquer cultura."""
    return ofensiva([h for hist in historicos(cs).values() for h in hist])


def feito_hoje(cs: dict[str, str]) -> bool:
    hoje = date.today().isoformat()
    return any(e_dia(h['modo']) and h['data_hora'][:10] == hoje
               for hist in historicos(cs).values() for h in hist)


def pool_geral(cs: dict[str, str], dia: date) -> list[tuple[str, dict, str, int]]:
    """(cultura, item, trilha, etapa) de tudo que dá pra rever no dia, em ordem estável."""
    from .cli import carregar
    from .telas import trilhas_do_dia
    antes = _cultura._atual
    pool = []
    try:
        for nome in sorted(cs):
            try:
                ativar(Cultura(cs[nome]))
                ctx = carregar(migrar=False)
                hist = read_hist_de(cs[nome])
                achados = pool_do_dia(ctx['puzzles'], trilhas_do_dia(ctx), hist, ctx['cfg'], dia)
            except (Exception, SystemExit) as e:
                print(f'dojo: pulei a cultura {nome} ({e})', file=sys.stderr)
                continue
            pool += sorted(((nome, it, t, n) for it, t, n in achados),
                           key=lambda x: (x[0], x[2], x[1]['id']))
    finally:
        _cultura._atual = antes
    return pool


def do_dia_geral(cs: dict[str, str], dia: date):
    """(cultura, item, trilha, etapa) do dia, ou None se nada foi jogado ainda."""
    pool = pool_geral(cs, dia)
    return puzzle_do_dia(pool, dia) if pool else None


def resumos(cs: dict[str, str]) -> list[dict]:
    """O que o menu central mostra de cada cultura: {nome, icone, titulo, elos: [(trilha, Elo)]};
    a linha `livre` só entra se a cultura tem livre."""
    from .cli import carregar
    from .rating import rating_atual
    from .telas import visivel
    antes = _cultura._atual
    r = []
    try:
        for nome in sorted(cs):
            try:
                k = ativar(Cultura(cs[nome]))
                ctx = carregar(migrar=False)
                hist = read_hist_de(cs[nome])
                elos = [(td['id'], rating_atual(hist, ctx['cfg'], td['id'])) for td in k.trilhas
                        if visivel(td, ctx['trilhas'][td['id']]['itens'])]
                if k.livre:
                    elos.append(('livre', rating_atual(hist, ctx['cfg'])))
            except (Exception, SystemExit) as e:
                print(f'dojo: pulei a cultura {nome} ({e})', file=sys.stderr)
                continue
            r.append({'nome': nome, 'icone': k.icone, 'titulo': k.titulo, 'elos': elos})
    finally:
        _cultura._atual = antes
    return r
