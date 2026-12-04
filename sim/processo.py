import bisect
import math


class Tanque:
    """Nível de um tanque com saída por gravidade: A dh/dt = q_in - k*sqrt(h)."""

    def __init__(self, rng, A=2.0, k=0.5, q_base=1.22, q_amp=0.22, periodo_s=300.0,
                 ruido_vazao=0.02, ruido_sensor=0.03, h0=6.0, h_max=10.0):
        self.rng, self.A, self.k = rng, A, k
        self.q_base, self.q_amp, self.periodo = q_base, q_amp, periodo_s
        self.ruido_vazao, self.ruido_sensor, self.h_max = ruido_vazao, ruido_sensor, h_max
        self.h = h0
        self.fase = rng.uniform(0, 2 * math.pi)
        self._ou = 0.0

    def passo(self, t, dt):
        # ruído de Ornstein-Uhlenbeck na vazão de entrada (tau = 30 s)
        self._ou += -self._ou * dt / 30.0 + self.ruido_vazao * math.sqrt(dt) * self.rng.gauss(0, 1)
        q_in = max(0.0, self.q_base + self.q_amp * math.sin(2 * math.pi * t / self.periodo + self.fase) + self._ou)
        q_out = self.k * math.sqrt(max(self.h, 0.0))
        self.h = min(self.h_max, max(0.0, self.h + dt * (q_in - q_out) / self.A))

    def ler(self):
        return self.h + self.rng.gauss(0, self.ruido_sensor)


class Regimes:
    """Limiar correto de alarme ao longo do tempo. As trocas seguem um processo de Poisson."""

    def __init__(self, rng, duracao_s, intervalo_medio_s, limiares):
        self.tempos, self.valores = [0.0], [rng.choice(limiares)]
        t = 0.0
        while True:
            t += rng.expovariate(1.0 / intervalo_medio_s)
            if t >= duracao_s:
                break
            self.tempos.append(t)
            self.valores.append(rng.choice([x for x in limiares if x != self.valores[-1]]))

    def em(self, t):
        return self.valores[bisect.bisect_right(self.tempos, t) - 1]
