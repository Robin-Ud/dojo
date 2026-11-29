"""Texto na tela: cores ANSI, o markdown mínimo das missões e das fichas, o pager."""
import re
import shutil
import subprocess
import sys

from .cultura import atual

C = {'b': '\033[1m', 'd': '\033[2m', 'cy': '\033[36m', 'g': '\033[32m',
     'y': '\033[33m', 'r': '\033[31m', 'm': '\033[35m', '0': '\033[0m'}
ROTULO = {'ok': f"{C['g']}✓ limpo", 'ajuda': f"{C['y']}✓ com ajuda",
          'desistiu': f"{C['r']}✗ desistiu", 'abandonou': f"{C['r']}✗ abandonou"}



def render(texto: str) -> str:
    """Markdown mínimo → ANSI: `código`, **negrito**, linhas '$ ' de exemplo."""
    out = []
    for ln in texto.split('\n'):
        if ln.lstrip().startswith('$ '):
            out.append(C['g'] + ln + C['0'])
            continue
        ln = re.sub(r'`([^`]+)`', C['cy'] + r'\1' + C['0'], ln)
        ln = re.sub(r'\*\*([^*]+)\*\*', C['b'] + r'\1' + C['0'], ln)
        ln = re.sub(r'^(MISSÃO:)', C['b'] + C['y'] + r'\1' + C['0'], ln)
        out.append(ln)
    return '\n'.join(out)

# base = o mecanismo, pra entender (no trabalho de verdade costuma vir por outro caminho);
# uso = o que vai no seu arquivo. A linha `exemplo` mostra como aparece num relatório, TCC ou artigo.
PAPEL = {'base': 'base: pra entender o que está por baixo', 'uso': 'uso: vai no seu arquivo'}

def tag_papel(fi: dict, longa: bool = False) -> str:
    if fi.get('papel') not in PAPEL:
        return ''
    cor = C['g'] if fi['papel'] == 'uso' else C['y']
    return f"{cor}[{PAPEL[fi['papel']] if longa else fi['papel']}]{C['0']}"

# as linhas de rótulo da ficha (com espaço antes) que ganham cor; a cultura acrescenta as dela
ROTULOS = ['POSIX', 'GNU', 'Mac/BSD', 'busybox', 'FHS', 'Fedora', 'Mint', 'olhe', 'núcleo', 'pacote',
           'classe', 'exemplo', 'cuidado', 'camadas', 'livro×hoje']

def render_ficha(fi: dict) -> str:
    cores = {'cuidado': C['r'], 'exemplo': C['g']}
    cor = lambda m: m.group(1) + cores.get(m.group(2), C['m']) + m.group(2) + C['0']
    rotulos = '|'.join(ROTULOS + [re.escape(r) for r in atual().rotulos_ficha])
    corpo = re.sub(rf'^(\s+)({rotulos})(?![\w×])', cor, fi['texto'], flags=re.M)
    tag = tag_papel(fi, longa=True)
    return f"{C['b']}{atual().icone} ficha · {fi['cab']}{C['0']}{'  ' + tag if tag else ''}\n\n{render(corpo)}\n"

def resumo_fichas(it: dict, fichas: list[dict]) -> str:
    """O topo da lição: uma linha por ficha (ano + por quê). A inteira: `ficha NOME`."""
    fs = [f for n in it['fichas'] for f in fichas if f['nome'] == n]
    if not fs:
        return ''
    w = max(len(f['cab']) for f in fs)
    linhas = [f"  {C['m']}{f['cab']:<{w}}{C['0']}  {tag_papel(f) + ' ' if f.get('papel') else ''}{C['d']}{f['resumo']}{C['0']}" for f in fs]
    nomes = ' · '.join(f"ficha {f['nome']}" for f in fs)
    return '\n'.join(linhas) + f"\n  {C['d']}{nomes}: história, camadas, exemplo e quando não usar{C['0']}\n\n"

def paginar(texto: str) -> None:
    """less -RFX: rola se for longo, sai sozinho se couber, não apaga a tela no fim."""
    less = shutil.which('less')
    if sys.stdout.isatty() and less:
        subprocess.run([less, '-RFX'], input=texto, text=True)
    else:
        print(texto)

def continuar(prompt: str = 'próximo? [Enter / q] ') -> bool:
    try:
        return input(f"\n{C['d']}{prompt}{C['0']}").strip().lower() not in ('q', 'n', '0')
    except EOFError:
        return False

