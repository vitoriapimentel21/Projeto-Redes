import random
import time
from dataclasses import asdict, dataclass, field, fields, replace

import numpy as np
import pandas as pd

from .agente import Agente, Operador
from .processo import Regimes, Tanque
from .rede import Canal, ConfigRede, Escalonador

TOPICO_PERGUNTA = 'cps/tanque/pergunta'
TOPICO_CORRECAO = 'cps/tanque/correcao'


@dataclass
class ConfigExperimento:
    politica: str = 'timestamp'
    rede: ConfigRede = field(default_factory=ConfigRede)
    duracao_s: float = 3600.0
    dt: float = 1.0
    margem: float = 0.3
    intervalo_perguntas_s: float = 5.0
    regime_medio_s: float = 120.0
    limiares: tuple = (5.5, 6.0, 6.5, 7.0, 7.5)
    raciocinio_medio_s: float = 2.0
    reacao_media_s: float = 3.0
    drenagem_s: float = 60.0
    modo_seguro: bool = False
    semente: int = 0


def sortear_quedas(cfg, rng):
    quedas, t = [], 0.0
    r = cfg.rede
    if r.quedas_por_h <= 0 or r.queda_s <= 0:
        return quedas
    while True:
        t += rng.expovariate(r.quedas_por_h / 3600.0)
        if t >= cfg.duracao_s + cfg.drenagem_s:
            return quedas
        quedas.append((t, t + r.queda_s))
        t += r.queda_s


def executar(cfg):
    """Roda uma execução e devolve um dicionário com as métricas."""
    esc = Escalonador()
    base = cfg.semente * 1000
    rng_proc, rng_perg, rng_corr, rng_op = (random.Random(base + i) for i in range(1, 5))

    # a mesma semente gera o mesmo processo e os mesmos regimes nas duas políticas
    regimes = Regimes(rng_proc, cfg.duracao_s, cfg.regime_medio_s, cfg.limiares)
    tanque = Tanque(rng_proc)
    quedas = sortear_quedas(cfg, random.Random(base + 5)) if cfg.rede.quedas_por_h > 0 else []
    canal_perg = Canal(esc, cfg.rede, rng_perg, 'perg', quedas)
    canal_corr = Canal(esc, cfg.rede, rng_corr, 'corr', quedas)

    # o "broker": cada tópico tem um canal e um assinante
    topicos = {}

    def publicar(topico, msg):
        canal, assinante = topicos[topico]
        canal.enviar(msg, assinante)

    agente = Agente(esc, cfg.politica, regimes.em(0), cfg.margem, cfg.intervalo_perguntas_s,
                    lambda m: publicar(TOPICO_PERGUNTA, m), modo_seguro=cfg.modo_seguro)
    operador = Operador(esc, rng_op, regimes, lambda m: publicar(TOPICO_CORRECAO, m),
                        cfg.raciocinio_medio_s, cfg.reacao_media_s)
    topicos[TOPICO_PERGUNTA] = (canal_perg, operador.receber_pergunta)
    topicos[TOPICO_CORRECAO] = (canal_corr, agente.receber_correcao)

    c = dict(n=0, desatualizada=0, limiar_errado=0, vp=0, fn=0, fp=0, vn=0)

    def passo():
        t = esc.agora()
        if t > cfg.duracao_s:
            return
        tanque.passo(t, cfg.dt)
        leitura = tanque.ler()
        correto = regimes.em(t)
        alarme = agente.decidir(leitura)
        real = leitura >= correto
        c['n'] += 1
        c['desatualizada'] += agente.ativa.versao != operador.ultima_versao
        c['limiar_errado'] += agente.ativa.limiar != correto
        c['vp'] += real and alarme
        c['fn'] += real and not alarme
        c['fp'] += alarme and not real
        c['vn'] += not real and not alarme
        esc.agendar(cfg.dt, passo)

    esc.agendar(0, passo)
    esc.rodar(cfg.duracao_s + cfg.drenagem_s)

    # tempo entre a emissão de uma versão e a primeira vez que ela foi aplicada
    aplicada_em = {}
    for r in agente.regras:
        if r.t_aplicada is not None and r.versao > 0 and r.versao not in aplicada_em:
            aplicada_em[r.versao] = r.t_aplicada
    tempos = np.array([aplicada_em[v] - te for v, te, _, _ in operador.emitidas if v in aplicada_em])
    n_emit = len(operador.emitidas)
    alarmes_reais = c['vp'] + c['fn']
    negativos = c['fp'] + c['vn']

    m = {'politica': cfg.politica, 'semente': cfg.semente, 'modo_seguro': cfg.modo_seguro,
         'regime_medio_s': cfg.regime_medio_s, 'mudancas_regime': len(regimes.tempos) - 1}
    m.update({f'rede_{k}': v for k, v in asdict(cfg.rede).items()})
    m.update(canal_perg.resumo())
    m.update(canal_corr.resumo())
    m['tempo_em_queda_frac'] = sum(min(b, cfg.duracao_s) - a for a, b in quedas if a < cfg.duracao_s) / cfg.duracao_s
    m.update({
        'decisoes': c['n'],
        'frac_regra_desatualizada': c['desatualizada'] / c['n'],
        'frac_limiar_incorreto': c['limiar_errado'] / c['n'],
        'alarmes_reais': alarmes_reais,
        'taxa_alarme_nao_detectado': c['fn'] / alarmes_reais if alarmes_reais else np.nan,
        'taxa_falso_alarme': c['fp'] / negativos if negativos else np.nan,
        'perguntas': agente.perguntas,
        'correcoes_emitidas': n_emit,
        'correcoes_fora_de_ordem': agente.fora_de_ordem,
        'correcoes_descartadas': sum(r.status == 'descartada' for r in agente.regras),
        'regressoes': agente.regressoes,
        'regressoes_que_trocam_limiar': agente.regressoes_limiar,
        'frac_correcoes_nunca_aplicadas': 1 - len(aplicada_em) / n_emit if n_emit else np.nan,
        'tempo_ate_aplicar_medio_s': tempos.mean() if len(tempos) else np.nan,
        'tempo_ate_aplicar_p95_s': np.percentile(tempos, 95) if len(tempos) else np.nan,
    })
    return m


_CAMPOS_REDE = {f.name for f in fields(ConfigRede)}
_CAMPOS_EXP = {f.name for f in fields(ConfigExperimento)}


def rodar_grade(nome, cenarios, sementes, politicas=('chegada', 'timestamp'), base=None):
    """Roda cada cenário com todas as políticas e sementes.

    Num cenário, chaves de ConfigRede vão para a rede, chaves de ConfigExperimento para
    o experimento e o resto vira coluna de rótulo no resultado.
    """
    base = base or ConfigExperimento()
    linhas, t0 = [], time.time()
    for cen in cenarios:
        rede = replace(base.rede, **{k: v for k, v in cen.items() if k in _CAMPOS_REDE})
        cfg = replace(base, rede=rede, **{k: v for k, v in cen.items() if k in _CAMPOS_EXP})
        rotulos = {k: v for k, v in cen.items() if k not in _CAMPOS_REDE | _CAMPOS_EXP}
        for pol in politicas:
            for s in sementes:
                m = executar(replace(cfg, politica=pol, semente=s))
                m['experimento'] = nome
                m.update(rotulos)
                linhas.append(m)
    print(f'{nome}: {len(linhas)} execuções em {time.time() - t0:.1f} s')
    return pd.DataFrame(linhas)
