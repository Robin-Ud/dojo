"""Arena ipython, o lado de dentro: roda no Python de quem joga (o IPython) e nos
processos do setup e do validar. Precisa de numpy/pandas só se o item usa.

  python3 -m dojo.py_arena setup CTL      roda o ```setup``` na arena, guarda o `deixa()`
  python3 -m dojo.py_arena validar CTL    crua tem que falhar, solução tem que passar (JSON)
  ipython -i CTL/inicio.py                o jogo: instala pronto(), dica()… e mostra a missão

Os arquivos ficam no ctl/ como na arena bash (meta.txt, dica1.txt, solucao.txt, check.py,
hist, tentativas, dicas, ok, desistiu, resposta), então o motor registra igual.
"""
import contextlib
import io
import json
import os
import pickle
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError:  # cultura de Python sem dados: os helpers de tabela só não existem
    np = pd = None

META = ('pronto', 'dica', 'meta', 'reset', 'desisto', 'responder', 'ficha', 'livro', 'exit', 'quit')
COR = {'r': '\033[31m', 'g': '\033[32m', 'y': '\033[33m', 'm': '\033[35m', 'd': '\033[2m', 'b': '\033[1m',
       '0': '\033[0m'}


class Falha(Exception):
    pass


def base_ns() -> dict:
    """O que quem joga já encontra pronto: np e pd, como no livro."""
    return {'np': np, 'pd': pd} if np is not None else {}


# ------------------------------------------------------------------ setup

def rodar_setup(ctl: Path, arena: Path) -> None:
    deixados: dict = {}

    def arq(caminho, texto):
        p = arena / caminho
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding='utf-8')

    def deixa(**kw):
        deixados.update(kw)

    ns = dict(base_ns(), arq=arq, deixa=deixa, Path=Path)
    if np is not None:
        ns['semente'] = np.random.default_rng
    with contextlib.chdir(arena):
        exec(compile((ctl / 'setup.py').read_text(encoding='utf-8'), '<setup>', 'exec'), ns)
    with open(ctl / 'deixa.pkl', 'wb') as f:
        pickle.dump(deixados, f)


def carregar_deixados(ctl: Path) -> dict:
    try:
        with open(ctl / 'deixa.pkl', 'rb') as f:
            return pickle.load(f)
    except FileNotFoundError:
        return {}


# ------------------------------------------------------------------ check

def helpers(jogador: dict, arena: Path, orig: Path, hist: list[str], resposta) -> dict:
    """Os helpers do ```check```: o check reprova com falha('...') e passa se terminar."""
    def falha(msg):
        raise Falha(msg)

    def var(nome):
        if nome not in jogador:
            falha(f'crie a variável `{nome}`')
        return jogador[nome]

    def confere(nome, esperado, dtype=True, ordem=True):
        """Compara a variável com o esperado e diz ONDE diverge (o pd.testing é ilegível)."""
        v = var(nome)
        try:
            if pd is not None and isinstance(esperado, pd.DataFrame):
                if not isinstance(v, pd.DataFrame):
                    falha(f'`{nome}` devia ser um DataFrame, é {type(v).__name__}')
                ca, cb = list(v.columns), list(esperado.columns)
                if (ca != cb) if ordem else (sorted(map(str, ca)) != sorted(map(str, cb))):
                    falha(f'`{nome}` tem as colunas {ca}, esperado {cb}')
                if len(v) != len(esperado):
                    falha(f'`{nome}` tem {len(v)} linhas, esperado {len(esperado)}')
                if ordem and list(v.index) != list(esperado.index):
                    falha(f'`{nome}` tem outro índice de linhas: {list(v.index)[:6]}..., '
                          f'esperado {list(esperado.index)[:6]}...')
                if ordem:
                    for c in cb:
                        a, b = v[c], esperado[c]
                        if not a.equals(b) and not (a.dtype.kind in 'fiu' and b.dtype.kind in 'fiu'
                                                     and np.allclose(a, b, equal_nan=True)):
                            dif = ~((a == b) | (a.isna() & b.isna()))
                            if dif.any():
                                i = dif.idxmax()
                                falha(f'`{nome}` não confere na coluna {c!r}, linha {i}: '
                                      f'{a[i]} (esperado {b[i]})')
                pd.testing.assert_frame_equal(v, esperado, check_dtype=dtype, check_like=not ordem)
            elif pd is not None and isinstance(esperado, pd.Series):
                if not isinstance(v, pd.Series):
                    falha(f'`{nome}` devia ser uma Series, é {type(v).__name__}')
                if len(v) != len(esperado):
                    falha(f'`{nome}` tem {len(v)} valores, esperado {len(esperado)}')
                if not ordem:
                    v, esperado = v.sort_index(), esperado.sort_index()
                if list(v.index) == list(esperado.index):
                    dif = ~((v == esperado) | (v.isna() & esperado.isna()))
                    if v.dtype.kind in 'fiu' and esperado.dtype.kind in 'fiu':
                        dif = pd.Series(~np.isclose(v.to_numpy(float), esperado.to_numpy(float), equal_nan=True),
                                        index=v.index)
                    if dif.any():
                        i = dif.idxmax()
                        falha(f'`{nome}` não confere em {i}: {v[i]} (esperado {esperado[i]})')
                pd.testing.assert_series_equal(v, esperado, check_dtype=dtype, check_names=False)
            elif np is not None and isinstance(esperado, np.ndarray):
                if not isinstance(v, np.ndarray):
                    falha(f'`{nome}` devia ser um ndarray, é {type(v).__name__}')
                if dtype and v.dtype != esperado.dtype:
                    falha(f'`{nome}` tem dtype {v.dtype}, esperado {esperado.dtype}')
                if v.shape != esperado.shape:
                    falha(f'`{nome}` tem shape {v.shape}, esperado {esperado.shape}')
                a, b = (np.sort(v, axis=None), np.sort(esperado, axis=None)) if not ordem else (v, esperado)
                if a.dtype.kind in 'fciub' and b.dtype.kind in 'fciub':
                    dif = ~np.isclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True)
                else:
                    dif = a != b
                if dif.any():
                    pos = tuple(int(x) for x in np.argwhere(dif)[0])
                    falha(f'`{nome}` não confere: {int(dif.sum())} de {dif.size} valores diferentes; '
                          f'o 1º em [{", ".join(map(str, pos))}]: {a[pos]} (esperado {b[pos]})')
            elif isinstance(esperado, float) or (np is not None and isinstance(v, np.floating)):
                if not abs(float(v) - float(esperado)) <= 1e-9 * max(1.0, abs(float(esperado))):
                    falha(f'`{nome}` = {v}, não confere')
            elif v != esperado:
                falha(f'`{nome}` = {v!r}, não confere')
        except AssertionError as e:
            primeira = [l.strip() for l in str(e).strip().split('\n') if l.strip()][1:4]
            falha(f'`{nome}` não confere: ' + ' / '.join(primeira))

    def resp(valor, msg=None):
        if resposta is None:
            falha('essa é uma pergunta — use: responder(SUA_RESPOSTA)')
        if str(resposta).strip() != str(valor).strip():
            falha(msg or f'resposta "{resposta}" não confere')

    def resp_num(x, tol=0.05, rtol=0.0):
        if resposta is None:
            falha('essa é uma pergunta — use: responder(NUMERO)')
        try:
            r = float(str(resposta).replace(',', '.'))
        except ValueError:
            falha(f'"{resposta}" não é um número')
        if abs(r - float(x)) > max(tol, rtol * abs(float(x))):
            falha(f'{resposta} não confere')

    def existe(caminho):
        if not (arena / caminho).exists():
            falha(f'{caminho} não existe')

    def usou(trecho):
        if not any(trecho in l for l in hist):
            falha(f'a missão pede usar {trecho.strip()}')

    def nao_usou(trecho):
        if any(trecho in l for l in hist):
            falha(f'a missão pede resolver sem {trecho.strip()}')

    return dict(base_ns(), ARENA=arena, ORIG=orig, Path=Path,
                RESPOSTA=None if resposta is None else str(resposta),
                var=var, confere=confere, resp=resp, resp_num=resp_num, existe=existe,
                usou=usou, nao_usou=nao_usou, falha=falha)


def rodar_check(ctl: Path, arena: Path, jogador: dict, hist: list[str], resposta) -> tuple[str, str]:
    """('passou' | 'falhou' | 'erro', mensagem)."""
    ns = helpers(jogador, arena, ctl / 'orig', hist, resposta)
    try:
        with contextlib.chdir(arena):
            exec(compile((ctl / 'check.py').read_text(encoding='utf-8'), '<check>', 'exec'), ns)
    except Falha as e:
        return 'falhou', str(e)
    except Exception:
        return 'erro', traceback.format_exc(limit=-2).strip().split('\n')[-1]
    return 'passou', ''


# ------------------------------------------------------------------ validar

def validar(ctl: Path, arena: Path) -> dict:
    """A crua tem que falhar com falha('...') (não com exceção solta); a solução, passar.
    A solução roda linha a linha, como células, no namespace de quem joga."""
    import warnings
    warnings.simplefilter('ignore')  # no IPython é aviso; quem reprova é o check
    jogador = dict(base_ns(), **carregar_deixados(ctl))
    st, msg = rodar_check(ctl, arena, dict(jogador), [], None)
    out = {'crua': st, 'crua_msg': msg}
    estado = {'resp': None}
    jogador['responder'] = lambda x: estado.__setitem__('resp', x)
    linhas = [l for l in (ctl / 'solucao.txt').read_text(encoding='utf-8').split('\n') if l.strip()]
    with contextlib.chdir(arena), contextlib.redirect_stdout(io.StringIO()):
        for n, linha in enumerate(linhas, 1):
            try:
                exec(compile(linha, f'<solucao:{n}>', 'exec'), jogador)
            except Exception as e:
                out.update(sol='erro', sol_msg=f'solução, linha {n} ({linha!r}): {type(e).__name__}: {e}')
                return out
    st, msg = rodar_check(ctl, arena, jogador, linhas, estado['resp'])
    out.update(sol=st, sol_msg=msg, resposta=None if estado['resp'] is None else str(estado['resp']))
    return out


# ------------------------------------------------------------------ o jogo (dentro do IPython)

def instalar(ip, ctl: Path, arena: Path) -> None:
    """Põe no namespace de quem joga as funções do jogo e grava cada célula no ctl/hist."""
    lidas = Path(os.environ.get('DOJO_LIDAS', ctl / 'lidas.txt'))

    def ler(nome, padrao=''):
        try:
            return (ctl / nome).read_text(encoding='utf-8')
        except FileNotFoundError:
            return padrao

    def conta(nome):
        n = int(ler(nome, '0') or 0) + 1
        (ctl / nome).write_text(str(n))
        return n

    def meta():
        print(ler('meta.txt'))

    def dica():
        n = int(ler('dicas', '0') or 0) + 1
        if (ctl / f'dica{n}.txt').exists():
            total = len(list(ctl.glob('dica[0-9]*.txt')))
            (ctl / 'dicas').write_text(str(n))
            print(f"{COR['m']}dica {n}/{total}:{COR['0']} {ler(f'dica{n}.txt')}", end='')
        else:
            print("sem mais dicas — desisto() mostra a solução")

    def historico() -> list[str]:
        return [l for l in ler('hist').split('\n') if l.strip()]

    def pronto():
        st, msg = rodar_check(ctl, arena, ip.user_ns, historico(), ler('resposta', None) or None)
        conta('tentativas')
        if st == 'passou':
            (ctl / 'ok').touch()
            print(f"\n{COR['b']}{COR['g']}✓ resolvido!{COR['0']}")
            ip.ask_exit()
            return
        if st == 'erro':
            msg = f'o check quebrou ({msg}) — confira os tipos das suas variáveis'
        print(f"  {COR['r']}✗{COR['0']} {msg}")
        print(f"{COR['y']}ainda não.{COR['0']}  {COR['d']}meta() · dica() · reset() · desisto(){COR['0']}")

    def responder(x):
        (ctl / 'resposta').write_text(str(x), encoding='utf-8')
        pronto()

    def desisto():
        (ctl / 'desistiu').touch()
        print(f"\n{COR['m']}solução:{COR['0']}\n{ler('solucao.txt')}")
        ip.ask_exit()

    def reset():
        """A arena volta ao que era e as variáveis somem (as do setup voltam)."""
        os.chdir('/')
        shutil.rmtree(arena, ignore_errors=True)
        shutil.copytree(ctl / 'orig', arena, symlinks=True)
        os.chdir(arena)
        ip.reset(new_session=False)
        preparar()
        print('arena recriada do zero.')

    def ficha(nome=None):
        pasta = ctl / 'fichas'
        if nome is None:
            ja = set(lidas.read_text(encoding='utf-8').split()) if lidas.exists() else set()
            nomes = sorted(p.stem for p in pasta.glob('*.txt'))
            print('fichas: ' + ' '.join(n if n in ja else f"{COR['b']}•{n}{COR['0']}" for n in nomes))
            print(f"{COR['d']}ficha('nome') mostra uma · • = ainda não lida{COR['0']}")
            return
        arq = pasta / f'{nome}.txt'
        if not arq.exists():
            print(f"sem ficha de '{nome}' (ainda)")
            return
        print(arq.read_text(encoding='utf-8'))
        ja = lidas.read_text(encoding='utf-8').split() if lidas.exists() else []
        if nome not in ja:
            with open(lidas, 'a', encoding='utf-8') as f:
                f.write(nome + '\n')

    def livro(n=1):
        """Abre o livro do item na página (ou a página web, se o livro for online); livro(2) = o segundo."""
        abrir_livro(ctl, n)

    jogo = dict(pronto=pronto, responder=responder, dica=dica, meta=meta, reset=reset,
                desisto=desisto, ficha=ficha, livro=livro)

    def preparar():
        ip.push(dict(base_ns(), **carregar_deixados(ctl)))
        ip.push(jogo)

    def gravar(resultado):
        cel = resultado.info.raw_cell.strip()
        if cel:
            with open(ctl / 'hist', 'a', encoding='utf-8') as f:
                f.write(cel + '\n')

    ip.events.register('post_run_cell', gravar)
    preparar()
    meta()


def abrir_livro(ctl: Path, n: int = 1) -> None:
    """O `livro` das arenas: ctl/livro.json (o motor monta) lista os livros do item, cada um
    com o PDF e a página, ou a url. Abre o `n`-ésimo; com mais de um, mostra os outros."""
    try:
        alvos = json.loads((ctl / 'livro.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        print('esse item não aponta pra um livro')
        return
    if not 1 <= n <= len(alvos):
        print(f'esse item tem {len(alvos)} livro(s)')
        return
    for i, a in enumerate(alvos, 1):
        if len(alvos) > 1 or i == n:
            marca = '→' if i == n else f'{i}'
            print(f"{COR['d']}{marca} {a.get('rotulo', '')}{COR['0']}")
    alvo = alvos[n - 1]
    casa = os.environ.get('DOJO_CASA') or next((v for k, v in os.environ.items() if k.endswith('_CASA')), '')
    env = dict(os.environ, HOME=casa or os.environ.get('HOME', ''))
    if alvo.get('arquivo'):
        for v, arg in (('papers', '-i'), ('evince', '-i'), ('okular', '-p')):
            if shutil.which(v):
                subprocess.Popen([v, arg, str(alvo.get('pagina', 1)), alvo['arquivo']], env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return
    subprocess.Popen(['xdg-open', alvo.get('arquivo') or alvo['url']], env=env,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def inicio(ctl: str) -> str:
    """O arquivo que o `ipython -i` roda: acha o dojo e instala o jogo."""
    dojo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return (f"import sys; sys.path.insert(0, {dojo!r})\n"
            "from pathlib import Path as _P\n"
            "from dojo.py_arena import instalar as _instalar\n"
            f"_instalar(get_ipython(), _P({ctl!r}), _P({os.path.join(os.path.dirname(ctl), 'arena')!r}))\n"
            "del _P, _instalar, sys\n")


if __name__ == '__main__':
    cmd, ctl = sys.argv[1], Path(sys.argv[2])
    arena = ctl.parent / 'arena'
    if cmd == 'setup':
        rodar_setup(ctl, arena)
    elif cmd == 'livro':
        abrir_livro(ctl, int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 1)
    elif cmd == 'validar':
        print(json.dumps(validar(ctl, arena), ensure_ascii=False))
