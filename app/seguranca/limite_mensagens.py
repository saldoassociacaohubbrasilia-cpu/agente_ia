"""
Limite de mensagens do widget (rate limit), por sessão, por IP e global.

Fica na memória do processo: simples e sem dependências. Limitações
conhecidas e aceitas por enquanto:
- os contadores zeram quando a API reinicia (por exemplo, num deploy);
- vale por processo: rode a API com 1 worker do uvicorn, senão cada worker
  tem seu próprio contador e o limite efetivo se multiplica.
Se um dia precisar de vários processos, mover os contadores para o
PostgreSQL ou para um Redis.

O teto de gasto da OpenAI continua sendo a última barreira, não a primeira.
"""
import threading
import time
from dataclasses import dataclass
from typing import Callable

MINUTO = 60
DIA = 86_400
JANELA_INFRACOES = 10 * MINUTO


@dataclass(frozen=True)
class ConfigLimites:
    sessao_por_minuto: int = 6
    sessao_por_dia: int = 60
    ip_por_minuto: int = 60
    ip_por_dia: int = 1_500
    global_por_dia: int = 5_000
    infracoes_para_bloquear: int = 3
    bloqueio_segundos: int = 15 * MINUTO


class LimiteExcedido(Exception):
    def __init__(self, escopo: str, tentar_em_segundos: int):
        super().__init__(escopo)
        self.escopo = escopo  # "sessao", "ip" ou "global"
        self.tentar_em_segundos = max(1, tentar_em_segundos)


class LimitadorDeMensagens:
    def __init__(self, config: ConfigLimites, relogio: Callable[[], float] = time.time):
        self._config = config
        self._relogio = relogio
        self._trava = threading.Lock()
        self._contagens: dict[tuple[str, int], tuple[float, int]] = {}  # (chave, janela) -> (início, contagem)
        self._infracoes: dict[str, list[float]] = {}
        self._bloqueados: dict[str, float] = {}  # chave -> bloqueada até
        self._chamadas = 0

    def registrar(self, sessao: str, ip: str) -> None:
        """Conta uma mensagem. Levanta LimiteExcedido se passou de algum limite."""
        c = self._config
        chave_sessao, chave_ip = f"sessao:{sessao}", f"ip:{ip}"
        regras = [
            (chave_sessao, "sessao", MINUTO, c.sessao_por_minuto),
            (chave_sessao, "sessao", DIA, c.sessao_por_dia),
            (chave_ip, "ip", MINUTO, c.ip_por_minuto),
            (chave_ip, "ip", DIA, c.ip_por_dia),
            ("global", "global", DIA, c.global_por_dia),
        ]
        agora = self._relogio()
        with self._trava:
            self._chamadas += 1
            if self._chamadas % 1_000 == 0:
                self._limpar(agora)

            for chave, escopo in ((chave_sessao, "sessao"), (chave_ip, "ip")):
                ate = self._bloqueados.get(chave, 0)
                if ate > agora:
                    raise LimiteExcedido(escopo, int(ate - agora))

            # confere tudo antes de contar: mensagem recusada não gasta cota
            for chave, escopo, janela, limite in regras:
                inicio = agora - agora % janela
                inicio_salvo, contagem = self._contagens.get((chave, janela), (inicio, 0))
                if inicio_salvo != inicio:
                    contagem = 0
                if contagem >= limite:
                    if janela == MINUTO:
                        self._registrar_infracao(chave, agora)
                    raise LimiteExcedido(escopo, int(inicio + janela - agora))

            for chave, _escopo, janela, _limite in regras:
                inicio = agora - agora % janela
                inicio_salvo, contagem = self._contagens.get((chave, janela), (inicio, 0))
                if inicio_salvo != inicio:
                    contagem = 0
                self._contagens[(chave, janela)] = (inicio, contagem + 1)

    def _registrar_infracao(self, chave: str, agora: float) -> None:
        recentes = [t for t in self._infracoes.get(chave, []) if agora - t < JANELA_INFRACOES]
        recentes.append(agora)
        if len(recentes) >= self._config.infracoes_para_bloquear:
            self._bloqueados[chave] = agora + self._config.bloqueio_segundos
            recentes = []
        self._infracoes[chave] = recentes

    def _limpar(self, agora: float) -> None:
        """Apaga contadores de janelas que já acabaram, para a memória não crescer."""
        self._contagens = {k: v for k, v in self._contagens.items() if v[0] + k[1] > agora}
        self._bloqueados = {k: v for k, v in self._bloqueados.items() if v > agora}
        self._infracoes = {
            k: [t for t in v if agora - t < JANELA_INFRACOES] for k, v in self._infracoes.items()
        }
        self._infracoes = {k: v for k, v in self._infracoes.items() if v}
