"""Roda todos os experimentos e salva resultados/resultados_brutos.csv.

Uso: python experimentos.py [--sementes N]
"""
import argparse
import os

import pandas as pd

from sim import rodar_grade

NIVEIS_COMBINADOS = {
    '1-leve': dict(atraso_ms=100, jitter_ms=50, perda=0.05, modelo_perda='gilbert', rajada_media=2,
                   prob_pico=0.05, pico_ms=8000, prob_duplicacao=0.05),
    '2-moderado': dict(atraso_ms=300, jitter_ms=150, perda=0.10, modelo_perda='gilbert', rajada_media=5,
                       prob_pico=0.10, pico_ms=8000, prob_duplicacao=0.10, quedas_por_h=4, queda_s=10),
    '3-severo': dict(atraso_ms=1000, jitter_ms=500, perda=0.20, modelo_perda='gilbert', rajada_media=10,
                     prob_pico=0.20, pico_ms=8000, prob_duplicacao=0.20, quedas_por_h=6, queda_s=20),
    '4-extremo': dict(atraso_ms=2000, jitter_ms=1000, perda=0.40, modelo_perda='gilbert', rajada_media=20,
                      prob_pico=0.30, pico_ms=8000, prob_duplicacao=0.30, quedas_por_h=10, queda_s=30),
}

PERTURBACOES_REENVIO = {
    'rajada': dict(atraso_ms=200, jitter_ms=100, perda=0.2, modelo_perda='gilbert', rajada_media=20),
    'queda': dict(atraso_ms=100, jitter_ms=50, quedas_por_h=6, queda_s=30),
}

# cenário de reordenação usado como base em C, E, G e H
REORDENACAO = dict(atraso_ms=100, jitter_ms=50, perda=0.05, qos=1, pico_ms=8000)


def grades():
    return [
        ('Z_ideal', [dict(atraso_ms=0, jitter_ms=0)]),
        ('A_atraso', [dict(atraso_ms=d, jitter_ms=0.5 * d)
                      for d in (10, 100, 250, 500, 1000, 2000, 4000, 8000)]),
        ('B_perda_qos', [dict(atraso_ms=200, jitter_ms=100, perda=p, qos=q)
                         for q in (0, 1, 2) for p in (0.0, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8)]),
        ('C_fora_de_ordem', [dict(REORDENACAO, prob_pico=p) for p in (0.0, 0.05, 0.1, 0.2, 0.3, 0.5)]),
        ('D_rajada', [dict(atraso_ms=200, jitter_ms=100, perda=0.2, qos=q,
                           modelo_perda='bernoulli' if r == 1 else 'gilbert', rajada_media=r)
                      for q in (0, 1) for r in (1, 2, 5, 10, 20)]),
        ('E_regimes', [dict(REORDENACAO, prob_pico=0.1, regime_medio_s=r) for r in (30, 60, 120, 240)]),
        ('F_qos_reordenacao', [dict(atraso_ms=100, jitter_ms=50, perda=0.1, qos=q, prob_pico=p, pico_ms=8000)
                               for q in (0, 1, 2) for p in (0.0, 0.1)]),
        ('G_modo_seguro', [dict(REORDENACAO, prob_pico=0.2, modo_seguro=m) for m in (False, True)]),
        ('H_tamanho_pico', [dict(REORDENACAO, prob_pico=0.2, pico_ms=ms) for ms in (2000, 8000, 16000, 30000)]),
        ('I_quedas', [dict(atraso_ms=100, jitter_ms=50, qos=q, quedas_por_h=6, queda_s=d)
                      for q in (0, 1) for d in (0, 5, 15, 30, 60)]),
        ('J_duplicacao', [dict(atraso_ms=200, jitter_ms=100, prob_pico=0.05, pico_ms=8000, qos=q,
                               prob_duplicacao=p)
                          for q in (0, 1, 2) for p in (0.0, 0.1, 0.3, 0.5)]),
        ('K_combinado', [dict(intensidade=n, qos=q, **p) for n, p in NIVEIS_COMBINADOS.items() for q in (0, 1, 2)]),
        ('L_reenvio', [dict(perturbacao=p, qos=1, max_tentativas=n, timeout_ms=to, **kw)
                       for p, kw in PERTURBACOES_REENVIO.items()
                       for to in (500, 1000, 5000) for n in (1, 3, 5, 10, 30)]),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sementes', type=int, default=30)
    ap.add_argument('--saida', default='resultados')
    args = ap.parse_args()

    os.makedirs(args.saida, exist_ok=True)
    sementes = range(args.sementes)
    tabelas = [rodar_grade(nome, cen, sementes) for nome, cen in grades()]
    df = pd.concat(tabelas, ignore_index=True)
    df.to_csv(os.path.join(args.saida, 'resultados_brutos.csv'), index=False)
    print(f'total: {len(df)} execuções, {int(df.decisoes.sum())} decisões')


if __name__ == '__main__':
    main()
