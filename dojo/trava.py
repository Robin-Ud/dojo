"""Trava de escrita com landlock: a arena vê a máquina inteira, mas só escreve nela."""
import ctypes
import os
import struct

from .cultura import atual

# --- trava de escrita (landlock) ---
# Na trilha sistema o shell lê a máquina inteira, mas só escreve na arena. Landlock
# é do próprio kernel (5.13+): sem root e sem user namespace. O bwrap mostraria
# root como nobody e o SELinux desligado — e no Mint o AppArmor nem deixa ele rodar.
_LL_CRIAR, _LL_REGRA, _LL_TRAVAR = 444, 445, 446  # mesmos números em todas as arquiteturas
_LL_ESCREVER, _LL_TRUNCAR = 1 << 1, 1 << 14

def landlock_abi() -> int:
    """Versão do landlock que o kernel tem (0 = nenhuma)."""
    try:
        libc = ctypes.CDLL(None, use_errno=True)
    except OSError:
        return 0
    return max(libc.syscall(_LL_CRIAR, None, 0, 1), 0)  # flag 1 = só pergunta a versão

def travar(liberadas: list[str]) -> None:
    """Roda no filho antes do exec: dali em diante, criar/apagar/escrever só dentro
    de `liberadas`. Ler e executar continuam livres. Sem volta, e herda pros filhos."""
    libc = ctypes.CDLL(None, use_errno=True)
    abi = landlock_abi()
    # WRITE_FILE + REMOVE_*/MAKE_* (bits 4–12); REFER (mv entre pastas) e TRUNCATE vieram depois
    w = _LL_ESCREVER | sum(1 << i for i in range(4, 13))
    w |= (1 << 13 if abi >= 2 else 0) | (_LL_TRUNCAR if abi >= 3 else 0)
    attr = struct.pack('Q', w)
    fd = libc.syscall(_LL_CRIAR, attr, len(attr), 0)
    if fd < 0:
        raise OSError(ctypes.get_errno(), 'landlock indisponível')
    for p in liberadas:
        alvo = os.open(p, os.O_PATH | os.O_CLOEXEC)
        acesso = w if os.path.isdir(p) else w & (_LL_ESCREVER | _LL_TRUNCAR)  # arquivo: só os direitos de arquivo
        if libc.syscall(_LL_REGRA, fd, 1, struct.pack('=QI', acesso, alvo), 0) != 0:
            raise OSError(ctypes.get_errno(), f'landlock: regra pra {p}')
        os.close(alvo)
    libc.prctl(38, 1, 0, 0, 0)  # PR_SET_NO_NEW_PRIVS: exigência do landlock (e o sudo não escala)
    if libc.syscall(_LL_TRAVAR, fd, 0) != 0:
        raise OSError(ctypes.get_errno(), 'landlock: travar')
    os.close(fd)

def trava_da(raiz: str):
    """O preexec_fn da trilha sistema: escreve na raiz da arena, em /dev (o 2>/dev/null
    e o terminal) e na lista de fichas lidas."""
    lidas = atual().fichas_lidas
    open(lidas, 'a').close()
    return lambda: travar([raiz, '/dev', lidas])
