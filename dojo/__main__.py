"""`dojo`: acha as culturas instaladas e roda uma delas.

  dojo                    lista as culturas, com o rating de cada trilha
  dojo NOME [args]        roda a cultura (dojo python, dojo rust …); o xeque também tem o comando `xeque`
  dojo atualizar          git pull do motor e de todas as culturas

Onde procura: $DOJO_CULTURAS (pastas separadas por `:`), senão as pastas ao lado do dojo e
em ~/.local/share que tenham um configs.json com o bloco "cultura".
"""
import json
import os
import runpy
import subprocess
import sys

DOJO_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
C = {'b': '\033[1m', 'd': '\033[2m', 'g': '\033[32m', 'r': '\033[31m', '0': '\033[0m'}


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


def main() -> None:
    cs = culturas()
    a = sys.argv[1:]
    if a and a[0] in cs:
        rodar(cs[a[0]], a[1:])
    elif a and a[0] == 'atualizar':
        atualizar(cs)
    elif a and a[0] not in ('lista', '-h', '--help'):
        print(f"não conheço a cultura {a[0]} — as instaladas: {', '.join(sorted(cs)) or 'nenhuma'}")
        sys.exit(1)
    else:
        print(f"{C['b']}dojo{C['0']} — as culturas instaladas {C['d']}(dojo NOME pra entrar · dojo atualizar){C['0']}")
        for nome, p in sorted(cs.items()):
            d = json.load(open(os.path.join(p, 'configs.json'), encoding='utf-8'))['cultura']
            trilhas = ' · '.join(t['id'] for t in d.get('trilhas', []))
            print(f"  {d.get('icone', '•')} {nome:<8} {d.get('titulo', '')}  {C['d']}{trilhas} · {p}{C['0']}")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print()
