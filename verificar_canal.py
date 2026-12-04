"""Confere se a perda e a latência medidas no canal batem com o que foi configurado."""
import random

import pandas as pd

from sim import Canal, ConfigRede, Escalonador


def medir(qos, perda, n=5000, intervalo_s=0.5):
    esc = Escalonador()
    canal = Canal(esc, ConfigRede(atraso_ms=100, jitter_ms=30, perda=perda, qos=qos), random.Random(1), 'x')
    for i in range(n):
        esc.agendar(i * intervalo_s, canal.enviar, {'i': i}, lambda m: None)
    esc.rodar(n * intervalo_s + 60)
    r = canal.resumo()
    return {'qos': qos, 'perda_configurada': perda, 'perda_medida': round(r['x_perda'], 4),
            'latencia_media_ms': round(r['x_lat_media_ms'], 1), 'duplicatas': r['x_duplicatas'],
            'transmissoes_por_msg': round(r['x_tx_por_msg'], 2)}


if __name__ == '__main__':
    print(pd.DataFrame([medir(q, p) for q in (0, 1, 2) for p in (0.0, 0.1, 0.3)]).to_string(index=False))
