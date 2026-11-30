"""Os dados da cultura: configs, itens, fichas, curiosidades; e o pessoal/ de quem joga
(histórico, tentativas, fichas lidas, curiosidades vistas)."""
import csv
import json
import os
import re
import shutil
import subprocess

from .cultura import PADRAO, Cultura, atual

CAMPOS = ['data_hora', 'modo', 'id', 'rating_item', 'resultado', 'tentativas',
          'dicas', 'segundos', 'comandos', 'rating_antes', 'rating_depois']

def load_json(name: str) -> dict:
    with open(os.path.join(atual().dir, name), encoding='utf-8') as f:
        return json.load(f)

def carregar_cfg() -> dict:
    """configs.json (vem do git) com pessoal/configs.json por cima (fica só nesta
    máquina: tema, ajustes pessoais). Um `git pull` nunca briga com o pessoal."""
    cfg = dict(PADRAO)
    cfg.update(load_json('configs.json'))
    if os.path.exists(os.path.join(atual().pessoal, 'configs.json')):
        cfg.update(load_json(os.path.join(atual().pessoal, 'configs.json')))
    return cfg

# antes de pessoal/ o estado ficava solto na raiz (e o config se chamava configs.local.json)
LEGADO = {n: n for n in ('historico.csv', 'historico.csv.bak', 'tentativas.jsonl', 'atual.json',
                         'shell_hist', 'shell_hist_nativo', 'fichas_lidas.txt', 'tema')}
LEGADO['configs.local.json'] = 'configs.json'

def migrar_pessoal() -> None:
    """Leva o estado da raiz pra pessoal/. Só move o que ainda não existe lá:
    rodar de novo (ou com pessoal/ já preenchido) não sobrescreve nada."""
    k = atual()
    os.makedirs(k.pessoal, exist_ok=True)
    for velho, novo in LEGADO.items():
        de, para = os.path.join(k.dir, velho), os.path.join(k.pessoal, novo)
        if os.path.lexists(de) and not os.path.lexists(para):
            shutil.move(de, para)

def read_hist_de(pasta: str) -> list[dict]:
    """O histórico de uma cultura qualquer (só lê; [] se ela ainda não tem)."""
    try:
        with open(Cultura(pasta).hist_csv, encoding='utf-8') as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []

def read_hist() -> list[dict]:
    return read_hist_de(atual().dir)

def append_hist(row: dict) -> None:
    novo = not os.path.exists(atual().hist_csv)
    with open(atual().hist_csv, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if novo:
            w.writeheader()
        w.writerow(row)

def append_tentativa(row: dict) -> None:
    with open(atual().tent_jsonl, 'a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')

def fichas_lidas() -> set[str]:
    try:
        with open(atual().fichas_lidas, encoding='utf-8') as f:
            return set(f.read().split())
    except FileNotFoundError:
        return set()

def marcar_lida(nome: str) -> None:
    if nome not in fichas_lidas():
        with open(atual().fichas_lidas, 'a', encoding='utf-8') as f:
            f.write(nome + '\n')

def curiosidades_vistas() -> set[str]:
    try:
        with open(atual().curiosidades_vistas, encoding='utf-8') as f:
            return set(f.read().split())
    except FileNotFoundError:
        return set()

def marcar_vista(cid: str) -> None:
    if cid not in curiosidades_vistas():
        with open(atual().curiosidades_vistas, 'a', encoding='utf-8') as f:
            f.write(cid + '\n')

def parse_itens(name: str) -> list[dict]:
    """Lê licoes.md / puzzles.md. Cada item começa com '## id · [rating ·] título'."""
    with open(os.path.join(atual().dir, name), encoding='utf-8') as f:
        texto = f.read()
    itens = []
    for bloco in re.split(r'^## ', texto, flags=re.M)[1:]:
        cab, _, corpo = bloco.partition('\n')
        partes = [p.strip() for p in cab.split('·')]
        it = {'id': partes[0], 'titulo': partes[-1], 'rating': None,
              'dicas': [], 'solucao': '', 'tags': [], 'inicio': '',
              'setup': '', 'check': '', 'etapa': None, 'fichas': [],
              'tipo': '', 'requer': [], 'sem': [], 'arena': '', 'livros': []}
        if len(partes) == 3:
            it['rating'] = int(partes[1])
        for lang in ('setup', 'check'):
            m = re.search(rf'^```{lang}\n(.*?)^```', corpo, flags=re.S | re.M)
            if m:
                it[lang] = m.group(1)
                corpo = corpo.replace(m.group(0), '')
        meta = []
        for ln in corpo.split('\n'):
            m = re.match(r'^> (\w+): ?(.*)$', ln)
            if not m:
                meta.append(ln)
            elif m.group(1) == 'dica':
                it['dicas'].append(m.group(2))
            elif m.group(1) == 'solucao':
                it['solucao'] += m.group(2) + '\n'
            elif m.group(1) == 'tags':
                it['tags'] = [t.strip() for t in m.group(2).split(',')]
            elif m.group(1) == 'inicio':
                it['inicio'] = m.group(2).strip()
            elif m.group(1) == 'etapa':
                it['etapa'] = int(m.group(2))
            elif m.group(1) in ('fichas', 'requer', 'sem'):
                it[m.group(1)] = [f.strip() for f in m.group(2).split(',')]
            elif m.group(1) == 'tipo':
                it['tipo'] = m.group(2).strip()
            elif m.group(1) == 'arena':  # a arena do item (o padrão vem da trilha)
                it['arena'] = m.group(2).strip()
            elif m.group(1) == 'livro':  # onde no livro; pode repetir (Modern C e o exercício do K&R)
                it['livros'].append(m.group(2).strip())
        it['meta'] = '\n'.join(meta).strip()
        it['pergunta'] = bool(re.search(r'^\s*resp', it['check'], flags=re.M))
        itens.append(it)
    return itens

def carregar_itens(cfg: dict, chave: str) -> list[dict]:
    """O conteúdo base com o tema local por cima: item do tema troca o do base com
    o mesmo id (mesma ordem, histórico continua valendo); id só do tema vai pro fim;
    item novo do base aparece neutro até alguém tematizar."""
    arq = cfg.get(chave, chave)  # chave do configs.json (xeque) ou o próprio nome do .md
    base = parse_itens(arq)
    if not cfg.get('tema'):
        return base
    tema = os.path.join(atual().pessoal, os.path.expanduser(cfg['tema']), arq)
    if not os.path.exists(tema):
        return base
    troca = {it['id']: it for it in parse_itens(tema)}
    ids = {it['id'] for it in base}
    return [troca.get(it['id'], it) for it in base] + [it for i, it in troca.items() if i not in ids]

_TEM_CACHE: dict[str, bool] = {}  # o kpsewhich do `tex:` é processo: pergunta uma vez

def _tem(alvo: str) -> bool:
    if alvo in _TEM_CACHE:
        return _TEM_CACHE[alvo]
    if alvo == 'systemd':  # o PID 1 é o systemd (em container costuma não ser)
        r = os.path.isdir('/run/systemd/system')
    elif alvo.startswith('tex:'):  # pacote do TeX Live: o .sty existe na árvore?
        r = bool(shutil.which('kpsewhich')) and subprocess.run(
            ['kpsewhich', f'{alvo[4:]}.sty'], capture_output=True).returncode == 0
    elif alvo.startswith('lib:'):  # biblioteca do sistema: o ldconfig lista libNOME.so.<n>
        ldc = next((p for p in ('/sbin/ldconfig', '/usr/sbin/ldconfig') if os.path.exists(p)), '')
        saida = subprocess.run([ldc, '-p'], capture_output=True, text=True).stdout if ldc else ''
        r = bool(re.search(rf'^\s*lib{re.escape(alvo[4:])}\.so\.\d', saida, flags=re.M))
    else:
        r = os.path.exists(alvo) if alvo.startswith('/') else bool(shutil.which(alvo))
    _TEM_CACHE[alvo] = r
    return r

def falta_requer(it: dict) -> str:
    """`> requer: systemd, rpm|dpkg`: cada termo precisa de uma das alternativas
    (comando no PATH, caminho que existe, `systemd`, `tex:pacote` = o .sty na
    árvore do TeX Live ou `lib:nome` = a libnome.so.N que o ldconfig lista). Devolve o primeiro que falta."""
    return next((t for t in it['requer'] if not any(_tem(a.strip()) for a in t.split('|'))), '')

def parse_fichas(name: str) -> list[dict]:
    """fichas.md: '## nome · ano', '> etapa: N', '> resumo: ...' (uma linha, aparece
    no topo da lição), '> papel: base|uso' (só latex) e o texto (história + camadas + cuidado)."""
    with open(os.path.join(atual().dir, name), encoding='utf-8') as f:
        texto = f.read()
    fichas = []
    for bloco in re.split(r'^## ', texto, flags=re.M)[1:]:
        cab, _, corpo = bloco.partition('\n')
        campos = dict(re.findall(r'^> (\w+): ?(.*)$', corpo, flags=re.M))
        fichas.append({'nome': cab.split('·')[0].strip(), 'cab': cab.strip(),
                       'etapa': int(campos.get('etapa', 1)), 'resumo': campos.get('resumo', ''),
                       'papel': campos.get('papel', ''),
                       'texto': re.sub(r'^> \w+:.*\n?', '', corpo, flags=re.M).strip()})
    return fichas

def parse_curiosidades(name: str) -> list[dict]:
    """curiosidades.md: '## id · onde · título', '> tente: ...' (obrigatório),
    '> requer: a|b, c' (opcional, igual à trilha sistema) e o texto."""
    with open(os.path.join(atual().dir, name), encoding='utf-8') as f:
        texto = f.read()
    cs = []
    for bloco in re.split(r'^## ', texto, flags=re.M)[1:]:
        cab, _, corpo = bloco.partition('\n')
        partes = [p.strip() for p in cab.split('·')]
        campos = dict(re.findall(r'^> (\w+): ?(.*)$', corpo, flags=re.M))
        cs.append({'id': partes[0], 'onde': partes[1] if len(partes) > 2 else '',
                   'titulo': partes[-1], 'tente': campos.get('tente', ''),
                   'requer': [t.strip() for t in campos.get('requer', '').split(',') if t.strip()],
                   'texto': re.sub(r'^> \w+:.*\n?', '', corpo, flags=re.M).strip()})
    return cs

