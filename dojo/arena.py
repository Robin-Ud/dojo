"""Arena bash: a pasta descartável em /tmp, o bash de verdade lá dentro, o check.

Os helpers do motor (setup, check, RC) usam DOJO_*; a cultura pode trocar o prefixo
e acrescenta os dela no setup.sh, check.sh e rc.sh.
"""
import difflib
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
import time

from .cultura import atual
from .dados import carregar_cfg
from .rating import categoria
from .texto import C, render, render_ficha, resumo_fichas
from .trava import landlock_abi, trava_da

BASH = shutil.which('bash') or '/bin/bash'  # absoluto: o PATH da trilha não tem bash
SHELL_HIST_MAX = 2000
META_CMDS = {'pronto', 'dica', 'meta', 'reset', 'desisto', 'responder', 'ficha', 'exit', 'compilar', 'ver', 'code',
             'livro', 'quit'}
DOJO_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # a pasta que tem o pacote dojo/

# Helpers disponíveis no ```setup``` (roda com cwd = arena, set -e)
SETUP_PRELUDE = r'''set -e
arq() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
bytes() { mkdir -p "$(dirname "$1")"; head -c "$2" /dev/zero > "$1"; }
quando() { touch -d "$1" "$2"; }
# awk com sorteio portátil: o rand() muda de awk pra awk (gawk, mawk, busybox) e a
# resposta fixa deixaria de bater. rnd() é Park–Miller, exato em double, igual em todos.
# Programa por último: awkr -v s=3 'BEGIN{semente(s); print rnd()}'
awkr() {
  local p="${!#}"
  awk "${@:1:$#-1}" 'function rnd() { _s = (_s * 16807) % 2147483647; return _s / 2147483647 }
function semente(x) { _s = 20260 + x; for (_i = 0; _i < 50 + (x * 37) % 997; _i++) rnd() }
'"$p"
}
'''

# Helpers disponíveis no ```check``` (roda com cwd = arena; exit 0 = resolvido)
CHECK_PRELUDE = r'''PATH="${DOJO_PATH_REAL:-$PATH}"  # o check usa o sistema inteiro, nunca o PATH da trilha
ARENA="$DOJO_ARENA"; CTL="$DOJO_CTL"; ORIG="$DOJO_CTL/orig"
norm() { printf '%s' "$1" | tr -s ' \t\n' ' ' | sed 's/^ //; s/ $//'; }
RESPOSTA="$(norm "$(cat "$CTL/resposta" 2>/dev/null)")"
CWD="$(cat "$CTL/cwd" 2>/dev/null)"
SHELL_PID="$(cat "$CTL/pid" 2>/dev/null)"  # o PID do shell de quem joga (o check roda num filho dele)
# falha num subshell (`algo | saida_igual`, `( … )`) só sairia do subshell: a marca em
# $CTL/falhou faz o check reprovar no fim mesmo assim
rm -f "$CTL/falhou"; trap '[ -e "$CTL/falhou" ] && exit 1' EXIT
falha() { printf '  \033[31m✗\033[0m %s\n' "$*"; : > "$CTL/falhou"; exit 1; }
# certo no conteúdo, errado no formato (talhão 6 × talhao_6): avisa e sai com 3, que o pronto não conta
solto() { norm "$1" | tr 'A-Z' 'a-z' | sed -E 's/(á|à|â|ã|ä|Á|À|Â|Ã|Ä)/a/g; s/(é|è|ê|ë|É|È|Ê|Ë)/e/g; s/(í|ì|î|ï|Í|Ì|Î|Ï)/i/g
  s/(ó|ò|ô|õ|ö|Ó|Ò|Ô|Õ|Ö)/o/g; s/(ú|ù|û|ü|Ú|Ù|Û|Ü)/u/g; s/(ç|Ç)/c/g; s/[ _-]+/_/g; s#^\./##; s#[/:]+$##'; }
quase() { [ "$(solto "$RESPOSTA")" = "$(solto "$1")" ] || return 0
  printf '  \033[33m≈\033[0m quase: o conteúdo bate, mas escreva o nome exato (acento, espaço, _ e maiúscula contam) — não contou\n'; exit 3; }
resp() { [ -n "$RESPOSTA" ] || falha "essa é uma pergunta — use: responder SUA_RESPOSTA";
         [ "$RESPOSTA" = "$(norm "$1")" ] || { quase "$1"; falha "${2:-resposta \"$RESPOSTA\" não confere}"; }; }
resp_arquivo() { [ -n "$RESPOSTA" ] || falha "essa é uma pergunta — use: responder NOME";
         [ "$(basename -- "$RESPOSTA")" = "$1" ] || { quase "$1"; falha "não é \"$RESPOSTA\""; }; }
num_bate() { awk -v a="${1/,/.}" -v b="$2" -v t="$3" 'BEGIN{d=a-b; if(d<0)d=-d; exit !(a ~ /^-?[0-9.]+$/ && d<=t)}'; }
resp_num() { [ -n "$RESPOSTA" ] || falha "essa é uma pergunta — use: responder NUMERO"
         num_bate "$RESPOSTA" "$1" "${2:-0.05}" && return 0
         # 7.3mm, 12 %: o número bate e só sobrou a unidade → quase, não gasta tentativa
         local n; n=$(printf '%s' "$RESPOSTA" | sed -E 's/^(-?[0-9.,]+) *[[:alpha:]%°/²³]+$/\1/')
         [ "$n" != "$RESPOSTA" ] && num_bate "$n" "$1" "${2:-0.05}" && {
           printf '  \033[33m≈\033[0m quase: o número bate, mas responda só ele (sem unidade) — não contou\n'; exit 3; }
         falha "$RESPOSTA não confere"; }
em() { [ "$CWD" = "$ARENA${1:+/$1}" ] || falha "você está em ${CWD/#$ARENA/~}, não em ~/$1"; }
existe() { [ -e "$1" ] || falha "$1 não existe"; }
sumiu() { [ ! -e "$1" ] || falha "$1 ainda existe"; }
nenhum() { compgen -G "$1" >/dev/null && falha "ainda tem arquivo casando com $1"; return 0; }
usou() { grep -qF -- "$1" "$CTL/hist" 2>/dev/null || falha "a missão pede usar $1"; }
nao_usou() { grep -qw -- "$1" "$CTL/hist" 2>/dev/null && falha "a missão pede resolver sem $1"; return 0; }
resp_um_de() {  # mais de uma resposta certa (ex.: o nome muda de distro pra distro)
  local o; [ -n "$RESPOSTA" ] || falha "essa é uma pergunta — use: responder SUA_RESPOSTA"
  for o; do [ "$RESPOSTA" = "$(norm "$o")" ] && return 0; done
  for o; do quase "$o"; done; falha "resposta \"$RESPOSTA\" não confere"; }
# família da distro, pro check que muda entre Fedora e Mint: fedora | debian | outro
DISTRO=$( (. /etc/os-release 2>/dev/null; case " $ID $ID_LIKE " in
  *" fedora "*|*" rhel "*) echo fedora;; *" debian "*|*" ubuntu "*) echo debian;; *) echo outro;; esac) )
intacto() { for p; do diff -rq "$ORIG/$p" "$ARENA/$p" >/dev/null 2>&1 || falha "$p foi alterado — devia ficar intacto"; done; }
intacto_exceto() {  # todo arquivo original cujo caminho NÃO casa com a regex segue idêntico
  local f
  while IFS= read -r f; do
    cmp -s "$ORIG/$f" "$ARENA/$f" || falha "${f#./} foi alterado ou apagado — não devia"
  done < <(cd "$ORIG" && find . -type f | grep -Ev -- "$1")
}
'''

RC = r'''# como o .bashrc de qualquer distro; na trilha, só pra quem já foi desbloqueado
type -P ls >/dev/null && alias ls='ls --color=auto'
type -P grep >/dev/null && alias grep='grep --color=auto'
history -r "$DOJO_SHELLHIST" 2>/dev/null
HISTFILE="$DOJO_CTL/hist"; HISTSIZE=2000; PROMPT_COMMAND='history -a'
PS1='\[\e[1;33m\]♞\[\e[0m\] \[\e[36m\]\w\[\e[0m\] \$ '
# Modo vi na linha (`set -o vi`): Alt+E liga e desliga, e o prompt mostra o
# modo — (ins) digitando, (cmd) no normal; no modo padrão não aparece nada.
bind 'set show-mode-in-prompt on'
bind 'set emacs-mode-string ""'
bind 'set vi-ins-mode-string "\1\e[2m\2(ins)\1\e[0m\2 "'
bind 'set vi-cmd-mode-string "\1\e[1;35m\2(cmd)\1\e[0m\2 "'
bind -m emacs-standard '"\ee": vi-editing-mode'
bind -m vi-insert '"\ee": emacs-editing-mode'
bind -m vi-command '"\ee": emacs-editing-mode'
# Os comandos do dojo rodam com o PATH completo: na trilha, o seu PATH
# só tem o que você desbloqueou, e o `pronto` não pode depender disso.
_xq() { PATH="$DOJO_PATH_REAL" "$@"; }
_xq_conta() { echo $(( $(_xq cat "$DOJO_CTL/$1" 2>/dev/null || echo 0) + 1 )) > "$DOJO_CTL/$1"; }
meta() { _xq cat "$DOJO_CTL/meta.txt"; }
dica() {
  local n=$(( $(_xq cat "$DOJO_CTL/dicas" 2>/dev/null || echo 0) + 1 ))
  if [ -f "$DOJO_CTL/dica$n.txt" ]; then
    local t=$(_xq ls "$DOJO_CTL"/dica[0-9]*.txt | _xq wc -l)
    echo $n > "$DOJO_CTL/dicas"; printf '\e[35mdica %s/%s:\e[0m ' $n $t; _xq cat "$DOJO_CTL/dica$n.txt"
  else echo "sem mais dicas — 'desisto' mostra a solução"; fi
}
pronto() {
  history -a; printf '%s' "$PWD" > "$DOJO_CTL/cwd"
  local rc; (cd "$DOJO_ARENA" && "$BASH" "$DOJO_CTL/check.sh"); rc=$?
  [ $rc = 3 ] && return  # quase: só o formato da resposta, não gasta tentativa
  _xq_conta tentativas
  if [ $rc = 0 ]; then
    : > "$DOJO_CTL/ok"; printf '\n\e[1;32m✓ resolvido!\e[0m\n'; exit 0
  else printf '\e[33mainda não.\e[0m  \e[2mmeta · dica · reset · desisto\e[0m\n'; fi
}
responder() { printf '%s' "$*" > "$DOJO_CTL/resposta"; pronto; }
desisto() { : > "$DOJO_CTL/desistiu"; printf '\n\e[35msolução:\e[0m\n'; _xq cat "$DOJO_CTL/solucao.txt"; exit 0; }
reset() {
  cd / && _xq rm -rf -- "$DOJO_ARENA" && _xq cp -a "$DOJO_CTL/orig" "$DOJO_ARENA" \
    && cd "$DOJO_ARENA/$DOJO_INICIO" && echo "arena recriada do zero."
}
ficha() {  # a história, as camadas (POSIX/GNU/Mac) e o cuidado de cada comando
  local f
  if [ -n "$1" ]; then
    local arq="$DOJO_CTL/fichas/${1//\//%}.txt"  # ficha de pasta: /usr/share → %usr%share
    [ -f "$arq" ] || { echo "sem ficha de '$1' (ainda)"; return; }
    _xq less -RFX "$arq"  # longa: rola com j/k, q sai; curta: só imprime
    _xq grep -qx -- "$1" "$DOJO_LIDAS" 2>/dev/null || echo "$1" >> "$DOJO_LIDAS"
  else
    printf 'fichas: '
    for f in "$DOJO_CTL"/fichas/*.txt; do f=${f##*/}; f=${f%.txt}; f=${f//%//}
      if _xq grep -qx -- "$f" "$DOJO_LIDAS" 2>/dev/null; then printf '%s ' "$f"; else printf '\e[1m•%s\e[0m ' "$f"; fi
    done
    printf '\n\e[2mficha NOME mostra uma · • = ainda não lida'
    [ "$PATH" != "$DOJO_PATH_REAL" ] && printf ' · ls $PATH mostra o que você já desbloqueou'
    printf '\e[0m\n'
  fi
}
livro() {  # abre o livro do item na página (o PDF de quem joga) ou na url; livro 2 = o segundo
  [ -f "$DOJO_CTL/livro.json" ] || { echo "esse item não aponta pra um livro"; return; }
  PATH="$DOJO_PATH_REAL" PYTHONPATH="$DOJO_MOTOR" python3 -P -m dojo.py_arena livro "$DOJO_CTL" "${1:-1}"
}
'''

# o fim do RC, depois do rc.sh da cultura
RC_FIM = r'''printf '%s' $$ > "$DOJO_CTL/pid"
cd "$DOJO_ARENA/$DOJO_INICIO"
meta
'''

def setup_prelude() -> str:
    k = atual()
    return k.px(SETUP_PRELUDE) + k.extra('setup.sh')

def check_prelude() -> str:
    k = atual()
    return k.px(CHECK_PRELUDE) + k.extra('check.sh')

def rc_texto() -> str:
    k = atual()
    return k.px(RC).replace('♞', k.icone) + k.extra('rc.sh') + k.px(RC_FIM)

def livro_alvo(ref: str) -> dict:
    """Pra onde uma linha `> livro:` leva: `pda 4.1 · p. 85` → o PDF do jogador na página
    impressa 85 (pessoal/configs.json: livros.pda.arquivo e desloca); `kr 1.5 · pdf 22` → a
    página 22 do PDF, sem desloca (pro PDF com numeração própria); senão a url do livro no
    configs da cultura (`book ch04-02-references#ancora · 4.2 …` → url + ch04-02-references.html#ancora)."""
    k = atual()
    partes = ref.split()
    chave = partes[0]
    pub = k.livros.get(chave, {})
    meu = (carregar_cfg().get('livros') or {}).get(chave, {})
    alvo = {'rotulo': f"{pub.get('titulo', chave)} — {' '.join(partes[1:])}"}
    m = re.search(r'\bp\.\s*(\d+)', ref)
    pdf = re.search(r'\bpdf\s+(\d+)', ref)
    arq = os.path.expanduser(meu.get('arquivo', ''))
    if arq and os.path.exists(arq):
        alvo['arquivo'] = arq
        alvo['pagina'] = (int(pdf.group(1)) if pdf else
                          int(m.group(1)) + int(meu.get('desloca', 0)) if m else 1)
    if pub.get('url'):
        sec = (partes[1] if len(partes) > 1 and not (m or pdf)
               and re.fullmatch(r'[\w./-]+(#[\w-]+)?', partes[1]) else '')
        pg, _, ancora = sec.partition('#')
        alvo['url'] = pub['url'] + (pg + ('' if '.' in pg else '.html') + (f'#{ancora}' if ancora else '') if pg else '')
    return alvo if 'arquivo' in alvo or 'url' in alvo else {}


def livros_alvo(it: dict) -> list[dict]:
    """Os `> livro:` do item que essa máquina abre (PDF que existe ou url), na ordem."""
    return [a for a in map(livro_alvo, it.get('livros', [])) if a]


def py_inicio(ctl: str) -> str:
    from .py_arena import inicio
    return inicio(ctl)


def _ponteiro() -> str:
    """Onde o tutor acha o item aberto agora, seja qual for a cultura."""
    base = os.environ.get('DOJO_ESTADO') or os.path.join(
        os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'), 'dojo')
    return os.path.join(base, 'atual.json')


def tipo_arena(it: dict, t: str | None = None) -> str:
    """`> arena:` do item, senão a da trilha, senão bash."""
    k = atual()
    return it.get('arena') or (k.trilha(t)['arena'] if t in k.ids else 'bash')


def py_arena(ctl: str, cmd: str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Roda o lado Python da arena ipython (setup ou validar) num python3 à parte.
    -P: a pasta da arena não entra no sys.path (um `pandas.py` lá não vira o pandas)."""
    env = dict(env or os.environ)
    env['PYTHONPATH'] = os.pathsep.join(filter(None, [DOJO_RAIZ, env.get('PYTHONPATH')]))
    return subprocess.run([sys.executable, '-P', '-m', 'dojo.py_arena', cmd, ctl],
                          cwd=os.path.join(os.path.dirname(ctl), 'arena'), env=env,
                          capture_output=True, text=True)


def montar_arena(it: dict, path: dict | None = None, fichas: list[dict] = (),
                 tipo: str = 'bash') -> tuple[str, str, str]:
    """Cria raiz/{arena,ctl}, roda o setup e guarda a cópia intocada em ctl/orig,
    com as `fichas` em ctl/fichas. Na trilha (`path`), monta também raiz/bin.
    `tipo` ipython: setup e check são Python (ctl/setup.py, ctl/check.py)."""
    k = atual()
    raiz = tempfile.mkdtemp(prefix=f'{k.nome}.')
    arena, ctl = os.path.join(raiz, 'arena'), os.path.join(raiz, 'ctl')
    os.makedirs(arena)
    os.makedirs(ctl)
    if tipo == 'ipython':
        with open(os.path.join(ctl, 'setup.py'), 'w', encoding='utf-8') as f:
            f.write(it['setup'])
        r = py_arena(ctl, 'setup')
    else:
        r = subprocess.run([BASH, '-c', setup_prelude() + it['setup']], cwd=arena,
                           capture_output=True, text=True)
    if r.returncode != 0:
        shutil.rmtree(raiz)
        raise RuntimeError(f"setup de {it['id']} falhou:\n{r.stderr}")
    shutil.copytree(arena, os.path.join(ctl, 'orig'), symlinks=True)
    if tipo == 'ipython':
        with open(os.path.join(ctl, 'check.py'), 'w', encoding='utf-8') as f:
            f.write(it['check'])
    else:
        with open(os.path.join(ctl, 'check.sh'), 'w') as f:
            f.write(check_prelude() + it['check'])
    with open(os.path.join(ctl, 'solucao.txt'), 'w') as f:
        f.write(it['solucao'])
    for i, d in enumerate(it['dicas'], 1):
        with open(os.path.join(ctl, f'dica{i}.txt'), 'w') as f:
            f.write(render(d) + '\n')
    if path:
        k.ganchos.montar_bin(os.path.join(raiz, 'bin'), path)
    if it['sem']:  # `> sem: ss`: um impostor na frente do PATH (o check confere com nao_usou)
        os.makedirs(os.path.join(raiz, 'sem'))
        for c in it['sem']:
            with open(os.path.join(raiz, 'sem', c), 'w') as f:
                f.write(f'#!/bin/sh\necho "{c}: nesse puzzle, sem {c} — o desafio é achar outro caminho" >&2\nexit 127\n')
            os.chmod(os.path.join(raiz, 'sem', c), 0o755)
    os.makedirs(os.path.join(ctl, 'fichas'))
    for fi in fichas:
        with open(os.path.join(ctl, 'fichas', fi['nome'].replace('/', '%') + '.txt'), 'w') as f:
            f.write(render_ficha(fi))
    return raiz, arena, ctl

def solucao_diff(it: dict, ctl: str) -> str:
    """Latex: a solução de referência é o que muda nos arquivos, não o script que os
    reescreve (`cat > main.tex <<EOF` ou um sed que ninguém digita editando).
    Roda a solução numa cópia do orig e mostra as linhas trocadas; '' se não deu."""
    ref = os.path.join(os.path.dirname(ctl), 'ref')
    shutil.copytree(os.path.join(ctl, 'orig'), ref, symlinks=True)
    try:
        r = subprocess.run([BASH, '-c', it['solucao']], cwd=ref, capture_output=True, text=True)
        if r.returncode != 0:
            return ''
        out = []
        for dirpath, _, nomes in sorted(os.walk(ref)):
            for nome in sorted(nomes):
                novo = os.path.join(dirpath, nome)
                rel = os.path.relpath(novo, ref)
                try:
                    with open(novo, encoding='utf-8') as f:
                        depois = f.read().splitlines()
                    with open(os.path.join(ctl, 'orig', rel), encoding='utf-8') as f:
                        antes = f.read().splitlines()
                except FileNotFoundError:
                    antes = []
                except UnicodeDecodeError:
                    continue
                for grupo in difflib.SequenceMatcher(None, antes, depois).get_grouped_opcodes(1):
                    out.append(f"{C['b']}{rel}, linha {grupo[0][3] + 1}:{C['0']}")
                    for op, i1, i2, j1, j2 in grupo:
                        if op == 'equal':
                            out += [f"{C['d']}    {l}{C['0']}" for l in antes[i1:i2]]
                            continue
                        out += [f"{C['r']}  - {l}{C['0']}" for l in antes[i1:i2]]
                        out += [f"{C['g']}  + {l}{C['0']}" for l in depois[j1:j2]]
        return '\n'.join(out) + '\n' if out else ''
    finally:
        shutil.rmtree(ref, ignore_errors=True)

def env_arena(arena: str, ctl: str, inicio: str, bin: bool = False, trava: bool = False,
              t: str | None = None) -> dict:
    """O ambiente do bash da arena. `bin`: PATH só com a raiz/bin da etapa; `trava`: a home
    real fica só leitura (landlock); `t`: a trilha, que pode pedir `env` e `casa` no configs."""
    cul = atual()
    P = cul.px
    env = dict(os.environ)
    real = os.path.expanduser('~')
    raiz = os.path.dirname(arena)
    # HOME = arena: `cd`, `~` e `rm -rf ~/...` ficam presos lá dentro.
    # As XDG apontam pra home real pra nvim/bat manterem sua config.
    env.update({'HOME': arena, P('DOJO_ARENA'): arena, P('DOJO_CTL'): ctl,
                P('DOJO_INICIO'): inicio, P('DOJO_PATH_REAL'): env.get('PATH', '/usr/bin:/bin'),
                P('DOJO_SHELLHIST'): cul.shell_hist(t if bin else None), 'LESSHISTFILE': '-',
                P('DOJO_LIDAS'): cul.fichas_lidas,
                P('DOJO_MOTOR'): DOJO_RAIZ,
                'XDG_CONFIG_HOME': env.get('XDG_CONFIG_HOME', f'{real}/.config'),
                'XDG_DATA_HOME': env.get('XDG_DATA_HOME', f'{real}/.local/share'),
                'XDG_STATE_HOME': env.get('XDG_STATE_HOME', f'{real}/.local/state'),
                'XDG_CACHE_HOME': env.get('XDG_CACHE_HOME', f'{real}/.cache'),
                # o pip --user (pandas, ipython, pytest) mora na home real: sem isso o python some com eles
                'PYTHONUSERBASE': env.get('PYTHONUSERBASE', site.getuserbase())})
    if bin:  # o bin mora ao lado da arena, fora do alcance do `ls`
        env.update({'PATH': os.path.join(raiz, 'bin'), 'EDITOR': 'vi', 'VISUAL': 'vi'})
    if trava:  # a home real fica só leitura: o que programa grava (temp, estado, cache) vai pra raiz
        for k, sub in (('TMPDIR', 'tmp'), ('XDG_STATE_HOME', 'xdg/state'), ('XDG_CACHE_HOME', 'xdg/cache')):
            env[k] = os.path.join(raiz, sub)
            os.makedirs(env[k], exist_ok=True)
        env[P('DOJO_CASA')] = real
    td = cul.trilha(t) if t in cul.ids else {}
    # a trilha liga o que o rc.sh dela precisa (ex.: a variável TEX do latex, com o prefixo da cultura) e a home real pra abrir programas
    env.update({P(a): v for a, v in td.get('env', {}).items()})
    if td.get('casa'):
        env[P('DOJO_CASA')] = real
    if os.path.isdir(os.path.join(raiz, 'sem')):
        env['PATH'] = os.path.join(raiz, 'sem') + ':' + env['PATH']
    for v in ('PROMPT_COMMAND', 'BASH_ENV', 'ENV'):
        env.pop(v, None)
    cul.ganchos.env(env, t)
    return env

def ler_ctl(ctl: str, nome: str, padrao: str = '') -> str:
    try:
        with open(os.path.join(ctl, nome), encoding='utf-8', errors='replace') as f:
            return f.read()
    except FileNotFoundError:
        return padrao

def guardar_shell_hist(novos: str, arquivo: str) -> None:
    linhas = ler_ctl(os.path.dirname(arquivo), os.path.basename(arquivo)).splitlines()
    linhas += [l for l in novos.splitlines() if l.strip()]
    with open(arquivo, 'w', encoding='utf-8') as f:
        f.write(''.join(l + '\n' for l in linhas[-SHELL_HIST_MAX:]))

def jogar(it: dict, modo: str, fichas: list[dict] = (), path: dict | None = None,
          origem: str = '') -> dict:
    """Abre o bash na arena e devolve o que aconteceu lá dentro. `origem`: uma linha abaixo
    do título dizendo de onde o item veio (o do dia diz a trilha e a etapa)."""
    k = atual()
    cat = categoria(modo)
    arena_tipo = tipo_arena(it, cat)
    py = arena_tipo == 'ipython'
    raiz, arena, ctl = montar_arena(it, path, fichas, arena_tipo)
    td = k.trilha(cat) if cat in k.ids else {}
    trava = bool(td.get('trava'))
    tipo = it['tipo'] or ('pergunta' if it['pergunta'] else 'tarefa')
    f_ = (lambda c: f'{c}()') if py else (lambda c: c)  # no IPython, os comandos são funções
    rodape = (('responda com: `responder(SUA_RESPOSTA)`' if py else 'responda com: `responder SUA_RESPOSTA`')
              if it['pergunta'] else f"quando terminar: `{f_('pronto')}`")
    cab = it['id'] if modo in k.licoes else f"{it['id']} · {it['rating']}"
    alvos = livros_alvo(it)
    extra = (td.get('rodape', '') + (f" · {f_('ficha')}" if fichas else '')
             + (f" · {f_('livro')}" if alvos else ''))
    meta = (f"\n{C['b']}{k.icone} {cab} — {it['titulo']}{C['0']}  {C['d']}({tipo}){C['0']}\n"
            f"{C['d'] + origem + C['0'] + chr(10) if origem else ''}\n"
            f"{resumo_fichas(it, fichas)}{render(it['meta'])}\n\n{C['d']}{render(rodape)}"
            f"{C['d']} · {' · '.join(map(f_, ('dica', 'meta', 'reset', 'desisto')))}{extra}{C['0']}\n")
    if alvos:
        with open(os.path.join(ctl, 'livro.json'), 'w', encoding='utf-8') as f:
            json.dump(alvos, f, ensure_ascii=False)
    with open(os.path.join(ctl, 'meta.txt'), 'w') as f:
        f.write(meta)
    ref = solucao_diff(it, ctl) if td.get('referencia') == 'diff' else ''
    if ref:  # o `desisto` mostra o mesmo que o fim
        with open(os.path.join(ctl, 'solucao.txt'), 'w') as f:
            f.write(ref)
    rc = os.path.join(ctl, 'rc')
    with open(rc, 'w') as f:
        f.write(rc_texto())
    aberto = {'id': it['id'], 'modo': modo, 'arena': arena, 'ctl': ctl, 'tipo': arena_tipo}
    with open(k.atual_json, 'w') as f:
        json.dump(aberto, f)
    ponteiro = _ponteiro()
    os.makedirs(os.path.dirname(ponteiro), exist_ok=True)
    with open(ponteiro, 'w') as f:
        json.dump(dict(aberto, cultura=k.nome, dir=k.dir, pessoal=k.pessoal), f)
    t0 = time.time()
    env = env_arena(arena, ctl, it['inicio'], bool(path), trava, cat)
    if py:  # o IPython de quem joga: a config dele (vi, cores) vem da home real
        env.setdefault('IPYTHONDIR', os.path.join(os.path.expanduser('~'), '.ipython'))
        # sem prefixo: o py_arena não sabe o da cultura
        env['DOJO_CASA'] = env[k.px('DOJO_CASA')] = os.path.expanduser('~')
        env['DOJO_LIDAS'] = k.fichas_lidas
        with open(os.path.join(ctl, 'inicio.py'), 'w', encoding='utf-8') as f:
            f.write(py_inicio(ctl))
        cmd = [shutil.which('ipython') or 'ipython', '--no-banner', '--no-confirm-exit',
               '-i', os.path.join(ctl, 'inicio.py')]
    else:
        cmd = [BASH, '--rcfile', rc, '-i']
    try:
        subprocess.run(cmd, cwd=arena, env=env,
                       preexec_fn=trava_da(raiz) if trava and landlock_abi() else None)
    finally:
        os.remove(k.atual_json)
        if os.path.exists(ponteiro):
            os.remove(ponteiro)
    seg = int(time.time() - t0)
    cmds = [c for c in ler_ctl(ctl, 'hist').splitlines()
            if c.strip() and c.split()[0].split('(')[0] not in META_CMDS]
    out = {'ok': os.path.exists(os.path.join(ctl, 'ok')),
           'desistiu': os.path.exists(os.path.join(ctl, 'desistiu')),
           'tentativas': int(ler_ctl(ctl, 'tentativas', '0') or 0),
           'dicas': int(ler_ctl(ctl, 'dicas', '0') or 0),
           # o tutor marca ctl/tutor quando ajuda no meio: conta como uma dica
           'tutor': os.path.exists(os.path.join(ctl, 'tutor')),
           'resposta': ler_ctl(ctl, 'resposta'),
           'segundos': seg, 'cmds': cmds, 'solucao': ref}
    out['dicas'] += out['tutor']
    guardar_shell_hist(ler_ctl(ctl, 'hist'), k.shell_hist(cat if path else None))
    shutil.rmtree(raiz, ignore_errors=True)
    return out

