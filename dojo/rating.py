"""Rating, escolha do próximo item, do dia, ofensiva, etapas e desbloqueio, registro."""
import hashlib
import random
import shutil
import csv
import sys
from datetime import date, datetime, timedelta

from .cultura import atual
from .dados import CAMPOS, append_hist, append_tentativa, read_hist
from .texto import C, ROTULO

def categoria(modo: str) -> str:
    return next((t for t in atual().ids if modo.startswith(t)), 'livre')

def comando_de(modo: str, iid: str) -> str:
    """O comando que reabre o item — pra voltar depois."""
    k = atual()
    sub = {'tutor': 'tutor', **{t['id']: t['sub'] for t in k.trilhas}}.get(
        modo.removesuffix('-licao').removesuffix('-dia'), 'puzzle')
    return f'{k.comando} {sub} {iid}'

def rating_atual(hist: list[dict], cfg: dict, cat: str = 'livre') -> int:
    for row in reversed(hist):
        if row['rating_depois'] and categoria(row['modo']) == cat:
            return int(row['rating_depois'])
    td = atual().trilha(cat) if cat in atual().ids else {}
    return cfg.get(f'rating_inicial_{cat}', td.get('rating_inicial', cfg['rating_inicial']))

def novo_rating(r: int, rp: int, score: int, n_jogos: int, cfg: dict, repetido: bool = False) -> int:
    """Elo: acima do seu nível, acertar rende mais do que errar custa; abaixo, o contrário.
    Repetido: ganhar vale pouco (você lembra) e perder custa mais (devia saber)."""
    k = cfg['k_provisorio'] if n_jogos < cfg['jogos_provisorios'] else cfg['k']
    esperado = 1 / (1 + 10 ** ((rp - r) / 400))
    if repetido:
        k *= cfg['peso_repeticao'] if score > esperado else cfg['peso_repeticao_perda']
    return round(r + k * (score - esperado))

def nota(resultado: str, tentativas: int, dicas: int, cfg: dict) -> float:
    """Score do Elo: resolver sempre vale algo; cada dica e cada erro descontam."""
    if resultado == 'ok':
        return 1.0
    if resultado == 'ajuda':
        n = 1 - cfg['peso_dica'] * dicas - cfg['peso_erro'] * max(tentativas - 1, 0)
        return max(cfg['nota_minima'], round(n, 2))
    return 0.0  # desistiu / abandonou

def ja_desfecho(hist: list[dict], pid: str, opts: tuple) -> bool:
    """Valida com base em uma tupla de opções se já houve registro
    de algum desses desfechos ou não."""
    return any(h['modo'] not in atual().licoes
               and h['id'] == pid
               and h['resultado'] in opts
               for h in hist)

def resultado_de(res: dict) -> str:
    if res['ok']:
        return 'ok' if res['tentativas'] == 1 and res['dicas'] == 0 else 'ajuda'
    if res['desistiu']:
        return 'desistiu'
    if res['tentativas'] or res['dicas']:
        return 'abandonou'
    return ''  # saiu sem tentar nada: não conta

def escolher_puzzle(puzzles: list[dict], hist: list[dict], r: int, cfg: dict) -> dict:
    limpos = {h['id'] for h in hist if h['modo'] not in atual().licoes and h['resultado'] == 'ok'}
    tentados = {h['id'] for h in hist if h['modo'] not in atual().licoes}
    pool = ([p for p in puzzles if p['id'] not in tentados]
            or [p for p in puzzles if p['id'] not in limpos] or puzzles)
    pool.sort(key=lambda p: abs(p['rating'] - r))
    return random.choice(pool[:cfg['janela_escolha']])

def e_dia(modo: str) -> bool:
    """`dia` (livre) ou `nativo-dia`, `sistema-dia`, `latex-dia` (o do dia que caiu de trilha)."""
    return modo == 'dia' or modo.endswith('-dia')

def pool_do_dia(puzzles: list[dict], trilhas: dict[str, list[dict]], hist: list[dict],
                cfg: dict, dia: date) -> list[tuple[dict, str, int]]:
    """O que pode cair no do dia: (item, trilha, etapa) dos livres e dos puzzles das etapas
    já abertas de cada trilha — senão a trilha que você não está jogando nunca é revista.
    A etapa é a de ontem: desbloquear hoje não troca o puzzle de hoje.
    Com `"dia": "revisao"` no configs: só o que você já jogou (até ontem), de todas as
    trilhas e do livre — revisão pura, nada novo."""
    ate_ontem = [h for h in hist if h['data_hora'][:10] < dia.isoformat()]
    revisao = cfg.get('dia') == 'revisao'
    feitos = {h['id'] for h in ate_ontem if h['modo'] not in atual().licoes}
    pool = [(p, 'livre', 0) for p in puzzles if not revisao or p['id'] in feitos]
    for t, itens in trilhas.items():
        n = etapa_atual(ate_ontem, itens, cfg, t)
        pool += [(p, t, n) for p in itens if p['rating'] and p['etapa'] <= n
                 and (not revisao or p['id'] in feitos)]
    return pool

def puzzle_do_dia(pool: list, dia: date):
    h = int(hashlib.sha1(dia.isoformat().encode()).hexdigest(), 16)
    return pool[h % len(pool)]

def ofensiva(hist: list[dict]) -> int:
    dias = {h['data_hora'][:10] for h in hist}
    d = date.today()
    if d.isoformat() not in dias:
        d -= timedelta(days=1)
    n = 0
    while d.isoformat() in dias:
        n += 1
        d -= timedelta(days=1)
    return n

def proxima_licao(licoes: list[dict], hist: list[dict]) -> dict | None:
    feitas = {h['id'] for h in hist if h['modo'] in atual().licoes and h['resultado'] in ('ok', 'ajuda')}
    return next((l for l in licoes if l['id'] not in feitas), None)

# --- trilhas: etapas em ordem, cada uma abre com N puzzles limpos ---

def trilha_cfg(cfg: dict, t: str | None = None) -> tuple[list[dict], dict]:
    """As etapas e a regra de desbloqueio de cada trilha (as chaves vêm do bloco `cultura`)."""
    td = atual().trilha(t or atual().ids[0])
    etapas, regra = td['etapas'], td['desbloqueio']
    return cfg[etapas], cfg[regra]

def puzzles_da_etapa(itens: list[dict], n: int) -> list[dict]:
    return [p for p in itens if p['etapa'] == n and p['rating']]

def licoes_da_etapa(itens: list[dict], n: int) -> list[dict]:
    return [l for l in itens if l['etapa'] == n and not l['rating']]

def limpos_recentes(hist: list[dict], itens: list[dict], cfg: dict, n: int, t: str | None = None) -> int:
    """Puzzles DIFERENTES da etapa resolvidos limpos entre os últimos `janela` jogos dela
    (o do dia que caiu da trilha conta: mesmo PATH, mesmo Elo)."""
    t = t or atual().ids[0]
    ids = {p['id'] for p in puzzles_da_etapa(itens, n)}
    jogos = [h for h in hist if h['modo'] in (t, f'{t}-dia') and h['id'] in ids][-trilha_cfg(cfg, t)[1]['janela']:]
    return len({h['id'] for h in jogos if h['resultado'] == 'ok'})

def etapa_atual(hist: list[dict], itens: list[dict], cfg: dict, t: str | None = None) -> int:
    etapas, regra = trilha_cfg(cfg, t)
    n = 1
    while n < len(etapas) and limpos_recentes(hist, itens, cfg, n, t) >= regra['limpos']:
        n += 1
    return n

def fichas_ate(fichas: list[dict], n: int) -> list[dict]:
    return [f for f in fichas if f['etapa'] <= n]

def proximo_da_trilha(itens: list[dict], hist: list[dict], cfg: dict, t: str | None = None) -> dict | None:
    """Lições da etapa atual primeiro (na ordem do arquivo), depois puzzles dela."""
    n = etapa_atual(hist, itens, cfg, t)
    if l := proxima_licao(licoes_da_etapa(itens, n), hist):
        return l
    ps = puzzles_da_etapa(itens, n)
    return escolher_puzzle(ps, hist, rating_atual(hist, cfg, t or atual().ids[0]), cfg) if ps else None

def registrar(it: dict, modo: str, res: dict, cfg: dict) -> None:
    resultado = resultado_de(res)
    if not resultado:
        print(f"{C['d']}saiu sem tentar — não contou. volta com:{C['0']} {C['cy']}{comando_de(modo, it['id'])}{C['0']}")
        return
    hist = read_hist()
    antes = depois = ''
    s = nota(resultado, res['tentativas'], res['dicas'], cfg)
    licao = modo in atual().licoes
    repetido = not licao and ja_desfecho(hist, it['id'], ('ok', 'ajuda', 'desistiu'))
    if not licao:
        cat = categoria(modo)
        jogos = sum(1 for h in hist if h['rating_depois'] and categoria(h['modo']) == cat)
        antes = rating_atual(hist, cfg, cat)
        depois = novo_rating(antes, it['rating'], s, jogos, cfg, repetido)
    append_hist({'data_hora': datetime.now().isoformat(timespec='seconds'), 'modo': modo,
                 'id': it['id'], 'rating_item': it['rating'] or '', 'resultado': resultado,
                 'tentativas': res['tentativas'], 'dicas': res['dicas'],
                 'segundos': res['segundos'], 'comandos': len(res['cmds']),
                 'rating_antes': antes, 'rating_depois': depois})
    tentativa = {'data_hora': datetime.now().isoformat(timespec='seconds'),
                 'modo': modo, 'id': it['id'], 'resultado': resultado,
                 'tentativas': res['tentativas'], 'dicas': res['dicas'],
                 'tutor': res['tutor'], 'resposta': res['resposta'],
                 'cmds': res['cmds']}
    rotulo = ROTULO[resultado]
    if resultado == 'ajuda' and not licao:
        rotulo += f" (nota {s:g})"
    if repetido:
        rotulo += (f" {C['d']}(repetido: ganho ×{cfg['peso_repeticao']:g},"
                   f" perda ×{cfg['peso_repeticao_perda']:g})")
    linha = f"\n{rotulo}{C['0']}  {C['d']}{res['segundos']}s · {len(res['cmds'])} comandos{C['0']}"
    if not licao:
        delta = depois - antes
        cor = C['g'] if delta >= 0 else C['r']
        linha += f"  {cat} {antes} {cor}{delta:+d}{C['0']} → {C['b']}{depois}{C['0']}"
    print(linha)
    if res['cmds']:
        print(f"{C['d']}seus comandos:{C['0']}")
        for c in res['cmds'][-6:]:
            print(f"  {C['cy']}{c}{C['0']}")
    if res['ok'] and res.get('solucao'):  # latex: o que muda no arquivo
        print(f"{C['d']}solução de referência (o que muda):{C['0']}")
        print(res['solucao'], end='')
    elif res['ok']:  # abandonou: não entrega a solução, dá pra voltar depois
        print(f"{C['d']}solução de referência:{C['0']}")
        for c in it['solucao'].strip().splitlines():
            print(f"  {C['g']}{c}{C['0']}")
    if res['ok'] and not licao:  # a cultura pode perguntar algo (o xeque: o que estava por trás)
        atual().ganchos.pos_acerto(it, modo, tentativa)
    append_tentativa(tentativa)

def recalcular(cfg: dict) -> None:
    """Refaz rating_antes/depois do histórico inteiro com a fórmula atual.
    Única exceção ao append-only; o original vai pra historico.csv.bak."""
    hist = read_hist()
    if not hist:
        print('histórico vazio.')
        return
    velho = {c: rating_atual(hist, cfg, c) for c in ('livre',) + atual().ids}
    r = {c: rating_atual([], cfg, c) for c in velho}
    jogos = dict.fromkeys(velho, 0)
    for i, h in enumerate(hist):
        if h['modo'] in atual().licoes or not h['rating_depois']:
            continue
        c = categoria(h['modo'])
        s = nota(h['resultado'], int(h['tentativas']), int(h['dicas']), cfg)
        h['rating_antes'] = r[c]
        r[c] = novo_rating(r[c], int(h['rating_item']), s, jogos[c], cfg, ja_desfecho(hist[:i], h['id'], ('ok', 'ajuda', 'desistiu')))
        h['rating_depois'] = r[c]
        jogos[c] += 1
    shutil.copy2(atual().hist_csv, atual().hist_csv + '.bak')
    with open(atual().hist_csv, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(hist)
    for c in velho:
        if jogos[c]:
            print(f"{c} {velho[c]} → {C['b']}{r[c]}{C['0']}")
    print(f"{C['d']}(original em historico.csv.bak){C['0']}")

