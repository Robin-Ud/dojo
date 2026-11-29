"""dojo — o motor de estudo do xeque, pra qualquer cultura (shell, latex, python, rust…).

Uma cultura é um repo de conteúdo (itens e fichas em markdown + configs.json com o bloco
"cultura") que chama `dojo.cli.rodar(Cultura(pasta, ganchos))`. O motor monta a arena, abre
o shell de verdade, confere, dá dica em escada, guarda o histórico e calcula o Elo.
"""
from .cultura import API, Cultura, Ganchos, ativar, atual  # noqa: F401
from .dados import *  # noqa: F401,F403
from .texto import *  # noqa: F401,F403
from .trava import *  # noqa: F401,F403
from .rating import *  # noqa: F401,F403
from .arena import *  # noqa: F401,F403
from .validar import *  # noqa: F401,F403
from .telas import *  # noqa: F401,F403
