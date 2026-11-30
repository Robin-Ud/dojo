#!/bin/bash
# SetDojo — instala o dojo (o motor de estudo) e a cultura shell, e, se você quiser,
# libera acesso por ssh pro Matheus te ajudar de longe (via Tailscale).
# Pode rodar de novo quando quiser: ele só faz o que falta.
# Quem tinha o xeque (~/xeque) é migrado: a pasta vira a cultura shell, com o seu histórico.
#
# Variáveis: DOJO_REPO, SHELL_REPO, DOJO_DIR, SHELL_DIR, XEQUE_DIR (o xeque antigo, a migrar),
#            DOJO_SEM_TESTE=1 (pula o teste da cultura, que leva uns 2 minutos).
set -euo pipefail

DOJO_REPO=${DOJO_REPO:-https://github.com/Robin-Ud/dojo.git}
SHELL_REPO=${SHELL_REPO:-https://github.com/Robin-Ud/dojo-shell.git}
DOJO_DIR=${DOJO_DIR:-$HOME/.local/share/dojo}
SHELL_DIR=${SHELL_DIR:-$HOME/.local/share/dojo-shell}
XEQUE_DIR=${XEQUE_DIR:-$HOME/xeque}
DROPIN=/etc/ssh/sshd_config.d/10-dojo.conf
DROPIN_ANTIGO=/etc/ssh/sshd_config.d/10-xeque.conf

uso() {
  cat <<'EOF'
uso:
  curl -fsSL https://raw.githubusercontent.com/Robin-Ud/dojo/main/SetDojo.sh | bash
  curl -fsSL https://raw.githubusercontent.com/Robin-Ud/dojo/main/SetDojo.sh | bash -s -- --chave tskey-auth-...   # + acesso remoto
  ~/.local/share/dojo/SetDojo.sh --remover-acesso                                                                  # desfaz o acesso
EOF
}

ok()    { printf '\e[32m✓\e[0m %s\n' "$*"; }
aviso() { printf '\e[33m!\e[0m %s\n' "$*"; }
erro()  { printf '\e[31m✗\e[0m %s\n' "$*" >&2; exit 1; }
# rodando via `curl | bash`, a entrada é o próprio script: pergunta lê do terminal.
# Sem terminal, a resposta é "não".
pergunta() { local r; { read -r -p "$1 [s/N] " r < /dev/tty; } 2>/dev/null || return 1; [[ $r =~ ^[sS] ]]; }

gerente() {
  for g in apt-get dnf pacman; do command -v $g >/dev/null && { echo $g; return; }; done
  erro "não reconheci o gerenciador de pacotes (apt, dnf ou pacman)"
}

instalar() {  # nomes do Debian/Ubuntu/Mint; o pacman chama dois deles diferente
  local g; g=$(gerente)
  case $g in
    apt-get) sudo apt-get update -qq && sudo apt-get install -y -qq "$@" ;;
    dnf)     sudo dnf install -y -q "$@" ;;
    pacman)  sudo pacman -S --needed --noconfirm $(printf '%s\n' "$@" | sed 's/^python3$/python/; s/^openssh-server$/openssh/') ;;
  esac
}

recarregar_ssh() { sudo systemctl reload ssh 2>/dev/null || sudo systemctl reload sshd; }

# clona o repo em $2, ou atualiza se já está lá
clonar_ou_atualizar() {  # nome repo pasta
  local nome=$1 repo=$2 dir=$3
  if [ -d "$dir/.git" ]; then
    git -C "$dir" pull --ff-only -q && ok "$nome atualizado em $dir"
  elif [ -e "$dir" ]; then
    erro "$dir já existe e não é o $nome. Rode com a variável apontando outra pasta"
  else
    mkdir -p "$(dirname "$dir")"
    git clone -q "$repo" "$dir" && ok "$nome baixado em $dir"
  fi
}

# o xeque antigo (~/xeque) virou a cultura shell: a pasta inteira muda de lugar, levando o
# pessoal/ (histórico, configs, tema) junto
migrar_xeque() {
  if [ -e "$XEQUE_DIR" ] && [ ! -e "$SHELL_DIR" ]; then
    local origem=''
    [ -d "$XEQUE_DIR/.git" ] && origem=$(git -C "$XEQUE_DIR" remote get-url origin 2>/dev/null || true)
    if [[ $origem == *xeque* || $origem == *dojo-shell* ]]; then
      mkdir -p "$(dirname "$SHELL_DIR")"
      mv "$XEQUE_DIR" "$SHELL_DIR"
      git -C "$SHELL_DIR" remote set-url origin "$SHELL_REPO"
      ok "o xeque de $XEQUE_DIR agora mora em $SHELL_DIR (seu histórico foi junto)"
      git -C "$SHELL_DIR" pull --ff-only -q && ok "cultura shell atualizada" \
        || aviso "não consegui atualizar $SHELL_DIR (tem mudança sua?). Veja: git -C $SHELL_DIR status"
    else
      aviso "$XEQUE_DIR existe e não é o xeque (clone git); não mexi nele"
    fi
  elif [ -e "$XEQUE_DIR" ]; then
    aviso "$XEQUE_DIR e $SHELL_DIR existem; deixei o antigo onde está (pode apagar depois, se não tem nada seu)"
  fi
  if [ -e "$HOME/.local/bin/xeque" ] || [ -L "$HOME/.local/bin/xeque" ]; then
    rm -f "$HOME/.local/bin/xeque"
    aviso "o xeque virou \`dojo shell\` — abra com \`dojo\`"
  fi
}

instalar_dojo() {
  local falta=()
  for c in git python3 bash busybox; do command -v $c >/dev/null || falta+=("$c"); done
  if [ ${#falta[@]} -gt 0 ]; then
    echo "instalando: ${falta[*]} (o sudo vai pedir sua senha)"
    instalar "${falta[@]}"
  fi
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || erro "o dojo precisa do Python 3.10 ou mais novo (você tem $(python3 -V)). Atualize o sistema e rode de novo."
  ok "dependências: git, python3, bash, busybox"

  migrar_xeque
  clonar_ou_atualizar dojo "$DOJO_REPO" "$DOJO_DIR"
  clonar_ou_atualizar "dojo shell" "$SHELL_REPO" "$SHELL_DIR"

  mkdir -p "$HOME/.local/bin"
  ln -sf "$DOJO_DIR/dojo.sh" "$HOME/.local/bin/dojo"
  if command -v fish >/dev/null; then
    fish -c 'fish_add_path -U ~/.local/bin' && ok "~/.local/bin no PATH do fish"
  fi
  case ":$PATH:" in
    *":$HOME/.local/bin:"*) ok "comando dojo no PATH" ;;
    *) aviso "abra um terminal novo pro comando dojo aparecer (o ~/.profile põe ~/.local/bin no PATH)" ;;
  esac

  if [ -n "${DOJO_SEM_TESTE:-}" ]; then
    aviso "teste da cultura pulado (DOJO_SEM_TESTE)"
  else
    echo "testando nesta máquina (uns 2 minutos)..."
    if bash "$SHELL_DIR/teste.sh" > /tmp/dojo_setup_teste.log 2>&1; then
      ok "teste passou"
    else
      aviso "o teste falhou — manda o /tmp/dojo_setup_teste.log pro Matheus"
    fi
  fi
}

liberar_acesso() {
  local chave=$1 pub="$DOJO_DIR/chaves/matheus.pub"
  cat <<EOF

Acesso remoto: isso vai
  • instalar o servidor ssh e o Tailscale (uma rede privada entre você e o Matheus)
  • deixar a chave do Matheus ($pub) entrar como $USER
  • desligar o login por senha no ssh (só entra quem tem chave)
Dá pra desfazer quando quiser:  $DOJO_DIR/SetDojo.sh --remover-acesso
EOF
  pergunta "Liberar o acesso?" || { aviso "acesso não liberado"; return; }

  command -v sshd >/dev/null || [ -x /usr/sbin/sshd ] || instalar openssh-server
  sudo systemctl enable --now ssh 2>/dev/null || sudo systemctl enable --now sshd
  mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
  touch "$HOME/.ssh/authorized_keys" && chmod 600 "$HOME/.ssh/authorized_keys"
  # a chave é o 2º campo; o comentário do fim pode ter mudado entre versões
  grep -qF "$(awk '{print $2}' "$pub")" "$HOME/.ssh/authorized_keys" || cat "$pub" >> "$HOME/.ssh/authorized_keys"
  ok "chave do Matheus autorizada"

  grep -q 'sshd_config.d' /etc/ssh/sshd_config \
    || aviso "seu sshd_config não lê $DROPIN; o login por senha continua ligado"
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' \
    | sudo tee "$DROPIN" >/dev/null
  [ -f "$DROPIN_ANTIGO" ] && sudo rm -f "$DROPIN_ANTIGO"
  sudo sshd -t && recarregar_ssh && ok "ssh só com chave"

  command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
  sudo systemctl enable --now tailscaled
  sudo tailscale up --authkey "$chave" --hostname "dojo-$USER"
  ok "na rede do Tailscale. Manda isso pro Matheus:  $USER@dojo-$USER  ($(tailscale ip -4 | head -1))"
}

remover_acesso() {
  local pub="$DOJO_DIR/chaves/matheus.pub" ak="$HOME/.ssh/authorized_keys"
  if [ -f "$ak" ] && [ -f "$pub" ]; then
    awk -v k="$(awk '{print $2}' "$pub")" '$2 != k' "$ak" > "$ak.tmp" || true
    mv "$ak.tmp" "$ak" && chmod 600 "$ak" && ok "chave do Matheus removida"
  fi
  local d
  for d in "$DROPIN" "$DROPIN_ANTIGO"; do
    if [ -f "$d" ]; then
      sudo rm -f "$d" && recarregar_ssh && ok "ssh voltou à configuração de antes"
    fi
  done
  if command -v tailscale >/dev/null; then
    sudo tailscale logout && ok "fora da rede do Tailscale (sudo apt remove tailscale tira o programa)"
  fi
}

chave='' remover=''
while [ $# -gt 0 ]; do
  case $1 in
    --chave) chave=${2:-}; [ -n "$chave" ] || erro "--chave precisa da chave do Tailscale"; shift 2 ;;
    --remover-acesso) remover=1; shift ;;
    -h|--help) uso; exit 0 ;;
    *) uso; erro "opção desconhecida: $1" ;;
  esac
done

if [ -n "$remover" ]; then
  remover_acesso
  exit 0
fi
instalar_dojo
[ -n "$chave" ] && liberar_acesso "$chave"
echo
ok "tudo pronto. Abra um terminal e digite:  dojo"
