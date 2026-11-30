"""A cultura ativa: o repo de conteúdo que o motor está rodando (shell, python, rust…).

Tudo que era constante na primeira cultura (as trilhas, os modos de lição, o comando que reabre um
item, os caminhos do pessoal/) vem daqui. Um processo roda uma cultura só: `ativar()`
no começo, e o resto do motor pergunta pra `atual()`.
"""
import json
import os

API = 1  # a cultura declara "dojo_api": N no configs.json; o motor recusa se for mais nova

# Valores do Elo e da escolha de puzzle quando a cultura não diz nada.
PADRAO = {'rating_inicial': 800, 'k': 32, 'k_provisorio': 64, 'jogos_provisorios': 10,
          'peso_dica': 0.25, 'peso_erro': 0.15, 'nota_minima': 0.3, 'janela_escolha': 3,
          'peso_repeticao': 0.2, 'peso_repeticao_perda': 1.5}


class Ganchos:
    """O que a cultura pode trocar no motor. Cada método devolve None/'' = comportamento padrão."""

    def path(self, cfg: dict, fichas: list[dict], n: int, t: str) -> dict | None:
        """PATH próprio da etapa (o nativo do shell): {'cmds', 'camada', 'fichas'} ou None."""
        return None

    def montar_bin(self, bindir: str, path: dict) -> None:
        """Monta a pasta bin/ do PATH da etapa (só é chamado quando `path` devolveu algo)."""

    def anuncio(self, t: str, n: int, e: dict, cfg: dict) -> str | None:
        """O topo da abertura de uma etapa; None = o padrão (nome e `sobre`)."""
        return None

    def linha_stats(self, t: str, n: int, cfg: dict) -> str | None:
        """Linha extra embaixo da trilha no `stats` (o shell mostra o PATH)."""
        return None

    def vazia(self, t: str) -> bool:
        """A trilha não tem item nessa máquina: avisa e devolve True pra parar."""
        return False

    def pos_acerto(self, it: dict, modo: str, tentativa: dict) -> None:
        """Depois de um acerto fora de lição (o shell pergunta o que estava por trás)."""

    def comando(self, cmd: str, arg: str | None, ctx: dict) -> bool:
        """Subcomando próprio da cultura (ex.: `dojo shell mapa`). True = tratou."""
        return False

    def uso_extra(self) -> list[str]:
        """Subcomandos próprios, pra linha de uso."""
        return []

    def env(self, env: dict, t: str) -> None:
        """Último retoque no ambiente da arena da trilha t."""


class Cultura:
    def __init__(self, raiz: str, ganchos: Ganchos | None = None):
        self.dir = os.path.abspath(raiz)
        self.ganchos = ganchos or Ganchos()
        with open(os.path.join(self.dir, 'configs.json'), encoding='utf-8') as f:
            d = json.load(f).get('cultura', {})
        if d.get('dojo_api', 1) > API:
            raise SystemExit(f"essa cultura pede o dojo {d['dojo_api']}, e o instalado é o {API}: "
                             f"rode `{d.get('comando', d.get('nome', 'dojo'))} atualizar`")
        self.nome = d.get('nome', os.path.basename(self.dir))
        self.icone = d.get('icone', '♞')
        self.titulo = d.get('titulo', '')
        self.comando = d.get('comando', f'dojo {self.nome}')
        # prefixo das variáveis da arena (a cultura troca DOJO_ por outro se os itens dela dependem disso)
        self.prefixo = d.get('prefixo', 'DOJO')
        self.livre = d.get('livre')  # {'licoes', 'puzzles', 'fichas'} ou None
        self.livros = d.get('livros', {})
        self.rotulos_ficha = d.get('rotulos_ficha', [])
        self.trilhas = []
        for t in d.get('trilhas', []):
            t = dict(t)
            t.setdefault('sub', t['id'])
            t.setdefault('itens', t.get('arquivo', f"{t['id']}.md"))  # chave do configs ou o .md
            t.setdefault('fichas', f"fichas_{t['id']}.md")
            t.setdefault('etapas', f"trilha_{t['id']}")
            t.setdefault('desbloqueio', f"desbloqueio_{t['id']}")
            t.setdefault('arena', 'bash')
            if t['arena'] == 'script':  # bash + arquivo pra editar: a referência é o diff, e a home real
                t.setdefault('referencia', 'diff')  # serve pra abrir o editor e achar o toolchain (rustup, cargo)
                t.setdefault('casa', True)
                t.setdefault('solucao_estrita', True)  # editar arquivo não tem passo que falhe de propósito
            self.trilhas.append(t)
        self.ids = tuple(t['id'] for t in self.trilhas)
        self.licoes = ('tutor',) + tuple(f'{t}-licao' for t in self.ids)
        # pessoal/: tudo de quem joga, fora do git
        self.pessoal = os.path.join(self.dir, 'pessoal')
        p = lambda n: os.path.join(self.pessoal, n)
        self.hist_csv = p('historico.csv')
        self.atual_json = p('atual.json')
        self.tent_jsonl = p('tentativas.jsonl')
        self.fichas_lidas = p('fichas_lidas.txt')
        self.curiosidades_vistas = p('curiosidades_vistas.txt')

    def trilha(self, t: str) -> dict:
        return next(x for x in self.trilhas if x['id'] == t)

    def shell_hist(self, t: str | None) -> str:
        """O ↑ entre puzzles: um por trilha com PATH próprio (pra ↑ não sugerir o que ela não tem)."""
        return os.path.join(self.pessoal, f'shell_hist_{t}' if t else 'shell_hist')

    def px(self, texto: str) -> str:
        """Troca o prefixo DOJO_ dos scripts da arena pelo da cultura."""
        return texto if self.prefixo == 'DOJO' else texto.replace('DOJO_', self.prefixo + '_')

    def extra(self, nome: str) -> str:
        """setup.sh / check.sh / rc.sh da cultura: os helpers dela, depois dos do motor."""
        try:
            with open(os.path.join(self.dir, nome), encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            return ''


_atual: Cultura | None = None


def ativar(c: Cultura) -> Cultura:
    global _atual
    _atual = c
    return c


def atual() -> Cultura:
    if _atual is None:
        raise RuntimeError('nenhuma cultura ativa: chame dojo.cultura.ativar(Cultura(pasta)) antes')
    return _atual
