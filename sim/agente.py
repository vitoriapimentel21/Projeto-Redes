import itertools
import math
from dataclasses import dataclass


@dataclass
class Regra:
    versao: int
    limiar: float
    ts: float              # instante de emissão, no relógio do operador
    t_recebida: float
    t_aplicada: float = None
    status: str = 'pendente'   # ativa, substituida ou descartada
    motivo: str = ''


class Agente:
    """Agente de borda baseado em regras.

    politica='chegada': toda correção recebida vira a regra ativa.
    politica='timestamp': só aplica se a correção for mais nova que a regra ativa.
    """

    def __init__(self, esc, politica, limiar_inicial, margem, intervalo_perguntas_s, perguntar,
                 modo_seguro=False):
        assert politica in ('chegada', 'timestamp')
        self.esc, self.politica, self.margem = esc, politica, margem
        self.intervalo_perguntas = intervalo_perguntas_s
        self.modo_seguro = modo_seguro
        self.perguntar = perguntar
        self.ativa = Regra(0, limiar_inicial, 0.0, 0.0, 0.0, 'ativa', 'inicial')
        self.regras = [self.ativa]
        self._vistas = set()
        self._maior_versao = 0
        self._ultima_pergunta = -math.inf
        self.perguntas = 0
        self.fora_de_ordem = 0
        self.regressoes = 0
        self.regressoes_limiar = 0   # regressões que mudam o valor do limiar
        self.duplicadas = 0

    def decidir(self, leitura):
        agora = self.esc.agora()
        lim = self.ativa.limiar
        incerto = abs(leitura - lim) < self.margem
        if incerto and agora - self._ultima_pergunta >= self.intervalo_perguntas:
            self._ultima_pergunta = agora
            self.perguntas += 1
            self.perguntar({'tipo': 'pergunta', 'ts': agora, 'leitura': round(leitura, 3),
                            'limiar': lim, 'versao': self.ativa.versao})
        if self.modo_seguro and incerto:
            return True
        return leitura >= lim

    def receber_correcao(self, msg):
        agora, v = self.esc.agora(), msg['versao']
        if v in self._vistas:
            self.duplicadas += 1
        else:
            self._vistas.add(v)
            if v < self._maior_versao:
                self.fora_de_ordem += 1
            self._maior_versao = max(self._maior_versao, v)
        r = Regra(v, msg['limiar'], msg['ts'], agora, motivo=msg['motivo'])
        self.regras.append(r)
        aplicar = self.politica == 'chegada' or msg['ts'] > self.ativa.ts
        if aplicar:
            if v < self.ativa.versao:
                self.regressoes += 1
                if r.limiar != self.ativa.limiar:
                    self.regressoes_limiar += 1
            self.ativa.status = 'substituida'
            r.status, r.t_aplicada = 'ativa', agora
            self.ativa = r
        else:
            r.status = 'descartada'


class Operador:
    """Operador simulado. Responde às perguntas e avisa quando o regime muda."""

    def __init__(self, esc, rng, regimes, enviar, raciocinio_medio_s, reacao_media_s):
        self.esc, self.rng, self.regimes, self.enviar = esc, rng, regimes, enviar
        self.raciocinio_medio = raciocinio_medio_s
        self._versoes = itertools.count(1)
        self.ultima_versao = 0
        self.emitidas = []   # (versao, instante, limiar, motivo)
        self.perguntas = 0
        for t in regimes.tempos[1:]:
            esc.agendar(t + rng.expovariate(1.0 / reacao_media_s), self._emitir, 'mudanca_regime')

    def _tempo_raciocinio(self):
        sigma = 0.5
        return self.rng.lognormvariate(math.log(self.raciocinio_medio) - sigma ** 2 / 2, sigma)

    def receber_pergunta(self, msg):
        self.perguntas += 1
        self.esc.agendar(self._tempo_raciocinio(), self._emitir, 'resposta')

    def _emitir(self, motivo):
        agora, v = self.esc.agora(), next(self._versoes)
        lim = self.regimes.em(agora)
        self.emitidas.append((v, agora, lim, motivo))
        self.ultima_versao = v
        self.enviar({'tipo': 'correcao', 'versao': v, 'limiar': lim, 'ts': agora, 'motivo': motivo})
