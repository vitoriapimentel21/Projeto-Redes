import bisect
import heapq
import itertools
from dataclasses import dataclass

import numpy as np


class Escalonador:
    """Relógio de eventos discretos."""

    def __init__(self):
        self.t = 0.0
        self._fila = []
        self._cont = itertools.count()

    def agora(self):
        return self.t

    def agendar(self, atraso, fn, *args):
        heapq.heappush(self._fila, (self.t + max(0.0, atraso), next(self._cont), fn, args))

    def rodar(self, ate):
        while self._fila and self._fila[0][0] <= ate:
            t, _, fn, args = heapq.heappop(self._fila)
            self.t = t
            fn(*args)
        self.t = ate


@dataclass
class ConfigRede:
    atraso_ms: float = 50.0
    jitter_ms: float = 10.0
    perda: float = 0.0
    modelo_perda: str = 'bernoulli'   # 'bernoulli' ou 'gilbert'
    rajada_media: float = 3.0         # usado só no modelo gilbert
    prob_pico: float = 0.0
    pico_ms: float = 0.0
    qos: int = 0
    timeout_ms: float = 1000.0
    max_tentativas: int = 5
    prob_duplicacao: float = 0.0
    quedas_por_h: float = 0.0
    queda_s: float = 0.0


class Canal:
    """Canal em um sentido com atraso, perda, picos, duplicação, quedas e QoS do MQTT.

    No QoS 1 e 2 a confirmação também passa pelo canal; se ela se perde, a mensagem
    é reenviada (no QoS 1 o receptor pode receber cópias, no QoS 2 elas são descartadas).
    """

    def __init__(self, esc, cfg, rng, nome, quedas=()):
        self.esc, self.cfg, self.rng, self.nome = esc, cfg, rng, nome
        self._ini_queda = [a for a, _ in quedas]
        self._fim_queda = [b for _, b in quedas]
        self._ids = itertools.count()
        # estado inicial da cadeia sorteado da distribuição estacionária
        self._ruim = cfg.modelo_perda == 'gilbert' and cfg.perda > 0 and rng.random() < cfg.perda
        self._p_volta = 1.0 / max(cfg.rajada_media, 1.0)
        self._p_entra = cfg.perda * self._p_volta / (1 - cfg.perda) if cfg.perda < 1 else 1.0
        self.enviadas = {}
        self.chegadas = {}
        self._confirmadas = set()
        self.transmissoes = 0
        self.duplicatas = 0
        self.desistencias = 0

    def _em_queda(self, t):
        i = bisect.bisect_right(self._ini_queda, t) - 1
        return i >= 0 and t < self._fim_queda[i]

    def _perdeu(self):
        c = self.cfg
        if c.perda <= 0:
            return False
        if c.modelo_perda == 'gilbert':
            if self._ruim:
                if self.rng.random() < self._p_volta:
                    self._ruim = False
            elif self.rng.random() < self._p_entra:
                self._ruim = True
            return self._ruim
        return self.rng.random() < c.perda

    def _atraso(self):
        c = self.cfg
        d = self.rng.gauss(c.atraso_ms, c.jitter_ms) if c.jitter_ms > 0 else c.atraso_ms
        if c.prob_pico > 0 and self.rng.random() < c.prob_pico:
            d += self.rng.uniform(0.5, 1.5) * c.pico_ms
        return max(0.0, d) / 1000.0

    def enviar(self, msg, entregar):
        mid = next(self._ids)
        self.enviadas[mid] = self.esc.agora()
        self._tentar(mid, msg, entregar, 0)
        return mid

    def _tentar(self, mid, msg, entregar, k):
        c = self.cfg
        if c.qos > 0 and mid in self._confirmadas:
            return
        self.transmissoes += 1
        perdida = self._perdeu() or self._em_queda(self.esc.agora())
        d = self._atraso()
        if not perdida:
            self.esc.agendar(d, self._chegou, mid, msg, entregar)
            if c.prob_duplicacao > 0 and self.rng.random() < c.prob_duplicacao:
                self.esc.agendar(self._atraso(), self._chegou, mid, msg, entregar)
        if c.qos == 0:
            return
        if not perdida:
            self.transmissoes += 1
            if not (self._perdeu() or self._em_queda(self.esc.agora() + d)):
                self.esc.agendar(d + self._atraso(), self._confirmou, mid)
        if k < c.max_tentativas:
            self.esc.agendar(c.timeout_ms / 1000, self._tentar, mid, msg, entregar, k + 1)
        else:
            self.esc.agendar(c.timeout_ms / 1000, self._desistiu, mid)

    def _confirmou(self, mid):
        if mid not in self._confirmadas:
            self._confirmadas.add(mid)
            if self.cfg.qos == 2:
                self.transmissoes += 2  # PUBREL e PUBCOMP

    def _desistiu(self, mid):
        if mid not in self._confirmadas:
            self.desistencias += 1

    def _chegou(self, mid, msg, entregar):
        if mid in self.chegadas:
            self.duplicatas += 1
            if self.cfg.qos == 2:
                return
        else:
            self.chegadas[mid] = self.esc.agora()
        entregar(dict(msg))

    def resumo(self):
        n = len(self.enviadas)
        lat = np.array([self.chegadas[m] - self.enviadas[m] for m in self.chegadas]) * 1000
        p = self.nome
        return {
            f'{p}_enviadas': n,
            f'{p}_perda': 1 - len(self.chegadas) / n if n else np.nan,
            f'{p}_lat_media_ms': lat.mean() if len(lat) else np.nan,
            f'{p}_lat_p95_ms': np.percentile(lat, 95) if len(lat) else np.nan,
            f'{p}_duplicatas': self.duplicatas,
            f'{p}_tx_por_msg': self.transmissoes / n if n else np.nan,
        }
