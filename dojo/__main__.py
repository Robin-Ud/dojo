"""`dojo`: a porta de entrada. Acha as culturas instaladas e roda uma delas.

  dojo                    menu (num terminal): o do dia geral, as culturas com o Elo de cada trilha
  dojo lista              lista as culturas (é o que `dojo` imprime sem terminal, pra scripts)
  dojo NOME [args]        roda a cultura (dojo python, dojo rust …); o xeque também tem o comando `xeque`
  dojo dia                roda o do dia geral: revisão de algo já jogado em qualquer cultura
  dojo dia --mostrar      só diz qual é (cultura, trilha, id, título), sem rodar
  dojo atualizar          git pull do motor e de todas as culturas

Onde procura: $DOJO_CULTURAS (pastas separadas por `:`), senão as pastas ao lado do dojo e
em ~/.local/share que tenham um configs.json com o bloco "cultura".
"""
import json
import os
import runpy
import subprocess
import sys
from datetime import date

DOJO_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, DOJO_DIR)
from dojo.geral import culturas, do_dia_geral, feito_hoje, ofensiva_geral, resumos  # noqa: E402

C = {'b': '\033[1m', 'd': '\033[2m', 'g': '\033[32m', 'r': '\033[31m', '0': '\033[0m'}


def rodar(pasta: str, args: list[str]) -> None:
    """A cultura com ganchos próprios tem um <nome>.py (o xeque.py); as outras rodam no padrão."""
    sys.path.insert(0, DOJO_DIR)
    nome = json.load(open(os.path.join(pasta, 'configs.json'), encoding='utf-8'))['cultura'].get('nome')
    script = os.path.join(pasta, f'{nome}.py')
    sys.argv = [script] + args
    if os.path.isfile(script):
        runpy.run_path(script, run_name='__main__')
        return
    from dojo import Cultura, cli
    cli.rodar(Cultura(pasta))


def atualizar(cs: dict[str, str]) -> None:
    for nome, d in [('dojo', DOJO_DIR)] + sorted(cs.items()):
        if not os.path.isdir(os.path.join(d, '.git')):
            continue
        antes = subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        if subprocess.run(['git', '-C', d, 'pull', '--ff-only', '-q']).returncode != 0:
            print(f"{C['r']}não deu pra atualizar o {nome}{C['0']} — `git -C {d} status`")
            continue
        subprocess.run(['git', '-C', d, '--no-pager', 'log', '--oneline', f'{antes}..HEAD'])
        print(f"{C['g']}{nome} atualizado.{C['0']}")


def sub(nome: str, args: list[str] = ()) -> int:
    """A cultura em outro processo (o menu volta quando ela sai e recalcula tudo)."""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [DOJO_DIR] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])))
    extra = ['--sem-trava'] if '--sem-trava' in sys.argv else []
    return subprocess.run([sys.executable, '-m', 'dojo', nome, *args, *extra], env=env).returncode


def lista(cs: dict[str, str]) -> None:
    print(f"{C['b']}dojo{C['0']} — as culturas instaladas {C['d']}(dojo NOME pra entrar · dojo atualizar){C['0']}")
    for nome, p in sorted(cs.items()):
        d = json.load(open(os.path.join(p, 'configs.json'), encoding='utf-8'))['cultura']
        trilhas = ' · '.join(t['id'] for t in d.get('trilhas', []))
        print(f"  {d.get('icone', '•')} {nome:<8} {d.get('titulo', '')}  {C['d']}{trilhas} · {p}{C['0']}")


def dia(cs: dict[str, str], mostrar: bool) -> None:
    """O do dia geral: roda (na cultura dele) ou, com --mostrar, só diz qual é."""
    d = do_dia_geral(cs, date.today())
    if not d:
        print('ainda não há nada jogado pra revisar.')
        return
    nome, it, t, _n = d
    if mostrar:
        print(f"{nome} · {t} · {it['id']} · {it['titulo']}")
        return
    sys.exit(sub(nome, ['dia', it['id']]))


def menu(cs: dict[str, str]) -> None:
    """O menu central: o do dia geral e uma linha por cultura, com o Elo de cada trilha."""
    while True:
        res = resumos(cs)
        dia_ = do_dia_geral(cs, date.today())
        feito = feito_hoje(cs)
        if feito:
            sobre = 'feito ✓'
        elif dia_:
            nome, it, _t, _n = dia_
            ic = next((r['icone'] for r in res if r['nome'] == nome), '•')
            sobre = f"{ic} {nome} · {it['titulo']} · {it['rating']}"
        else:
            sobre = 'nada jogado ainda pra revisar'
        print(f"\n{C['b']}🥋 dojo{C['0']} · 🔥 {ofensiva_geral(cs)} dia(s)")
        print(f"  1  do dia   {C['d']}{sobre}{C['0']}")
        for i, r in enumerate(res, 2):
            elos = ' · '.join(f"{t} {C['b']}{e}{C['0']}" for t, e in r['elos'])
            print(f"  {i}  {r['icone']} {r['nome']:<8}{elos}")
        print(f"  a  atualizar   0  sair")
        try:
            op = input('\n> ').strip()
        except EOFError:
            print()
            return
        if op in ('0', 'q'):
            return
        if op == 'a':
            atualizar(cs)
        elif op == '1':
            if dia_ and not feito:
                sub(dia_[0], ['dia', dia_[1]['id']])
        elif op.isdigit() and 2 <= int(op) < 2 + len(res):
            sub(res[int(op) - 2]['nome'])


def main() -> None:
    cs = culturas()
    a = sys.argv[1:]
    if a and a[0] in cs:
        rodar(cs[a[0]], a[1:])
    elif a and a[0] == 'atualizar':
        atualizar(cs)
    elif a and a[0] == 'dia':
        dia(cs, '--mostrar' in a)
    elif not [x for x in a if x != '--sem-trava'] and sys.stdin.isatty() and sys.stdout.isatty():
        menu(cs)
    elif a and a[0] not in ('lista', '-h', '--help'):
        print(f"não conheço a cultura {a[0]} — as instaladas: {', '.join(sorted(cs)) or 'nenhuma'}")
        sys.exit(1)
    else:
        lista(cs)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print()
