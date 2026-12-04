"""Gera tabelas, testes estatísticos e figuras a partir de resultados/resultados_brutos.csv.

Uso: python analise.py [--pasta resultados]
"""
import argparse
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

POLITICAS = ('chegada', 'timestamp')

METRICAS = ['corr_lat_media_ms', 'corr_perda', 'tempo_ate_aplicar_medio_s', 'frac_regra_desatualizada',
            'taxa_alarme_nao_detectado', 'taxa_falso_alarme', 'regressoes', 'regressoes_que_trocam_limiar',
            'correcoes_fora_de_ordem', 'correcoes_descartadas']

# experimento -> colunas que identificam a condição
CONDICOES = {
    'Z_ideal': [],
    'A_atraso': ['rede_atraso_ms'],
    'B_perda_qos': ['rede_qos', 'rede_perda'],
    'C_fora_de_ordem': ['rede_prob_pico'],
    'D_rajada': ['rede_qos', 'rede_rajada_media'],
    'E_regimes': ['regime_medio_s'],
    'F_qos_reordenacao': ['rede_qos', 'rede_prob_pico'],
    'G_modo_seguro': ['modo_seguro'],
    'H_tamanho_pico': ['rede_pico_ms'],
    'I_quedas': ['rede_qos', 'rede_queda_s'],
    'J_duplicacao': ['rede_qos', 'rede_prob_duplicacao'],
    'K_combinado': ['intensidade', 'rede_qos'],
    'L_reenvio': ['perturbacao', 'rede_timeout_ms', 'rede_max_tentativas'],
}



def resumo(df, por):
    g = df.groupby(por)[METRICAS]
    n = g.count()
    media = g.mean()
    ic = g.std() / np.sqrt(n) * stats.t.ppf(0.975, n - 1)
    return media, ic


def tabela_formatada(media, ic):
    fmt = lambda x: f'{x:.4f}' if abs(x) < 10 else f'{x:.1f}'
    return media.combine(ic, lambda a, b: a.map(fmt) + ' ± ' + b.map(fmt))



def holm(p):
    p = np.asarray(p, dtype=float)
    ajust = np.full_like(p, np.nan)
    ok = ~np.isnan(p)
    m = ok.sum()
    ordem = np.argsort(p[ok])
    a = np.minimum(np.maximum.accumulate((m - np.arange(m)) * p[ok][ordem]), 1.0)
    tmp = np.empty(m)
    tmp[ordem] = a
    ajust[ok] = tmp
    return ajust


def r_bisserial(d):
    d = d[d != 0]
    if len(d) == 0:
        return np.nan
    postos = stats.rankdata(np.abs(d))
    return (postos[d > 0].sum() - postos[d < 0].sum()) / postos.sum()


def ic_bootstrap(d, B=10000, rng=np.random.default_rng(0)):
    idx = rng.integers(0, len(d), (B, len(d)))
    return np.percentile(d[idx].mean(axis=1), [2.5, 97.5])


def comparar_politicas(df, por, metrica):
    linhas = []
    for chave, g in df.groupby(por):
        tab = g.pivot_table(index='semente', columns='politica', values=metrica).dropna()
        d = (tab['chegada'] - tab['timestamp']).to_numpy()
        p = stats.wilcoxon(d, zero_method='pratt').pvalue if (d != 0).any() else np.nan
        lo, hi = ic_bootstrap(d)
        chave = chave if isinstance(chave, tuple) else (chave,)
        linhas.append({
            'experimento': g['experimento'].iloc[0],
            'condicao': ', '.join(f'{k.replace("rede_", "")}={v}' for k, v in zip(por, chave)),
            'metrica': metrica, 'n': len(d), 'sementes_com_diferenca': int((d != 0).sum()),
            'delta_medio': d.mean(), 'ic95_inf': lo, 'ic95_sup': hi,
            'r_bisserial': r_bisserial(d), 'p_wilcoxon': p,
        })
    return linhas



COR = {'chegada': '#f47230', 'timestamp': '#257de0'}
MARCA = {'chegada': 's', 'timestamp': 'o'}
COR_QOS = {0: '#f2a600', 1: '#00b894', 2: '#257de0'}
MARCA_QOS = {0: '^', 1: 's', 2: 'o'}
PCT = plt.FuncFormatter(lambda v, _: f'{100 * v:.1f}%')
PCT0 = plt.FuncFormatter(lambda v, _: f'{100 * v:.0f}%')

plt.rcParams.update({'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True,
                     'grid.alpha': 0.25, 'grid.linewidth': 0.6, 'lines.linewidth': 2, 'font.size': 10,
                     'axes.titlesize': 11, 'axes.titleweight': 'bold', 'legend.frameon': False})


def curvas_politica(ax, media, ic, metrica, titulo, xlabel, pct=True, logx=False, ref=None):
    for pol in POLITICAS:
        mu = media.xs(pol, level='politica')[metrica]
        e = ic.xs(pol, level='politica')[metrica]
        ax.errorbar(mu.index, mu.values, yerr=e.values, marker=MARCA[pol], ms=6, capsize=3,
                    color=COR[pol], label=pol)
    if ref is not None:
        ax.axhline(ref, color='0.45', ls=':', lw=1.2, label='rede ideal')
    if logx:
        ax.set_xscale('log')
    ax.set_xticks(list(mu.index))
    if logx:
        ax.set_xticklabels([f'{v:g}' for v in mu.index])
    if pct:
        ax.yaxis.set_major_formatter(PCT)
    ax.set_title(titulo, loc='left')
    ax.set_xlabel(xlabel)


def curvas_qos(ax, media, ic, metrica, qos, politica='timestamp', desloc=0.0):
    for i, q in enumerate(qos):
        mu = media.xs((q, politica), level=('rede_qos', 'politica'))[metrica]
        e = ic.xs((q, politica), level=('rede_qos', 'politica'))[metrica]
        x = np.asarray(mu.index, float) + (i - (len(qos) - 1) / 2) * desloc
        ax.errorbar(x, mu.values, yerr=e.values, marker=MARCA_QOS[q], ms=6, capsize=3,
                    color=COR_QOS[q], ls='--' if q == 2 else '-', label=f'QoS {q}')
    ax.set_xticks(list(mu.index))


def salvar(fig, pasta, nome):
    fig.tight_layout()
    fig.savefig(os.path.join(pasta, nome), dpi=200)
    plt.close(fig)


def figuras(R, piso, pasta):
    mA, cA = R['A_atraso']
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    curvas_politica(ax[0], mA, cA, 'frac_regra_desatualizada', 'Decisões com regra desatualizada',
                    'atraso médio (ms)', logx=True)
    curvas_politica(ax[1], mA, cA, 'taxa_alarme_nao_detectado', 'Alarmes não detectados',
                    'atraso médio (ms)', logx=True, ref=piso)
    ax[1].legend()
    salvar(fig, pasta, 'fig1_atraso.png')

    mB, cB = R['B_perda_qos']
    fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
    for j, met in enumerate(['corr_perda', 'corr_lat_media_ms', 'taxa_alarme_nao_detectado']):
        curvas_qos(ax[j], mB, cB, met, (0, 1, 2), desloc=0.006)
        ax[j].set_xlabel('perda por transmissão')
        ax[j].xaxis.set_major_formatter(PCT0)
    ax[0].yaxis.set_major_formatter(PCT)
    ax[2].yaxis.set_major_formatter(PCT)
    ax[2].axhline(piso, color='0.45', ls=':', lw=1.2, label='rede ideal')
    ax[0].set_title('Correções perdidas', loc='left')
    ax[1].set_title('Latência média das correções (ms)', loc='left')
    ax[2].set_title('Alarmes não detectados', loc='left')
    ax[2].legend(title='QoS 1 e 2 quase coincidem', title_fontsize=8)
    salvar(fig, pasta, 'fig2_perda_qos.png')

    mC, cC = R['C_fora_de_ordem']
    fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
    curvas_politica(ax[0], mC, cC, 'regressoes', 'Regressões de regra por hora', 'prob. de pico de atraso', pct=False)
    curvas_politica(ax[1], mC, cC, 'frac_regra_desatualizada', 'Decisões com regra desatualizada',
                    'prob. de pico de atraso')
    curvas_politica(ax[2], mC, cC, 'taxa_alarme_nao_detectado', 'Alarmes não detectados',
                    'prob. de pico de atraso', ref=piso)
    for a in ax:
        a.xaxis.set_major_formatter(PCT0)
    ax[2].legend()
    salvar(fig, pasta, 'fig3_reordenacao.png')

    mE, cE = R['E_regimes']
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    curvas_politica(ax[0], mE, cE, 'frac_regra_desatualizada', 'Decisões com regra desatualizada',
                    'intervalo médio entre mudanças de regime (s)')
    curvas_politica(ax[1], mE, cE, 'taxa_alarme_nao_detectado', 'Alarmes não detectados',
                    'intervalo médio entre mudanças de regime (s)')
    ax[1].legend()
    salvar(fig, pasta, 'fig4_regimes.png')

    mF, cF = R['F_qos_reordenacao']
    mG, cG = R['G_modo_seguro']
    fig, ax = plt.subplots(1, 2, figsize=(12, 3.8))
    x, w = np.arange(3), 0.36
    for i, pol in enumerate(POLITICAS):
        mu = mF.xs((0.1, pol), level=('rede_prob_pico', 'politica'))['frac_regra_desatualizada']
        e = cF.xs((0.1, pol), level=('rede_prob_pico', 'politica'))['frac_regra_desatualizada']
        ax[0].bar(x + (i - 0.5) * w, mu.values, w * 0.94, yerr=e.values, capsize=3, color=COR[pol],
                  ecolor='#444444', label=pol)
    ax[0].set_xticks(x, ['QoS 0', 'QoS 1', 'QoS 2'])
    ax[0].yaxis.set_major_formatter(PCT)
    ax[0].set_title('Regra desatualizada com 10% de picos (Exp. F)', loc='left')
    ax[0].legend()
    for pol in POLITICAS:
        for seguro in (False, True):
            r, e = mG.loc[(seguro, pol)], cG.loc[(seguro, pol)]
            ax[1].errorbar(r['taxa_falso_alarme'], r['taxa_alarme_nao_detectado'],
                           xerr=e['taxa_falso_alarme'], yerr=e['taxa_alarme_nao_detectado'],
                           marker=MARCA[pol], ms=8, color=COR[pol], mfc=COR[pol] if seguro else 'white',
                           mew=2, capsize=3, label=f'{pol}, {"modo seguro" if seguro else "padrão"}')
    ax[1].xaxis.set_major_formatter(PCT)
    ax[1].yaxis.set_major_formatter(PCT)
    ax[1].set_xlabel('taxa de falso alarme')
    ax[1].set_ylabel('alarmes não detectados')
    ax[1].set_title('Modo seguro (Exp. G)', loc='left')
    ax[1].legend(fontsize=8)
    salvar(fig, pasta, 'fig5_qos_modo_seguro.png')

    mD, cD = R['D_rajada']
    mI, cI = R['I_quedas']
    fig, ax = plt.subplots(2, 2, figsize=(12, 7.2))
    curvas_qos(ax[0, 0], mD, cD, 'corr_perda', (0, 1), desloc=0.15)
    curvas_qos(ax[0, 1], mD, cD, 'taxa_alarme_nao_detectado', (0, 1), desloc=0.15)
    curvas_qos(ax[1, 0], mI, cI, 'corr_perda', (0, 1), desloc=0.6)
    curvas_qos(ax[1, 1], mI, cI, 'taxa_alarme_nao_detectado', (0, 1), desloc=0.6)
    for a in ax[0]:
        a.set_xlabel('rajada média (transmissões; 1 = perda independente), perda média de 20%')
    for a in ax[1]:
        a.set_xlabel('duração de cada queda de enlace (s), 6 quedas por hora')
    ax[0, 0].set_title('Correções perdidas, rajadas (Exp. D)', loc='left')
    ax[0, 1].set_title('Alarmes não detectados, rajadas (Exp. D)', loc='left')
    ax[1, 0].set_title('Correções perdidas, quedas (Exp. I)', loc='left')
    ax[1, 1].set_title('Alarmes não detectados, quedas (Exp. I)', loc='left')
    for a in ax[:, 1]:
        a.axhline(piso, color='0.45', ls=':', lw=1.2, label='rede ideal')
    for a in ax.flat:
        a.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f'{100 * v:.2g}%'))
    ax[0, 1].legend()
    salvar(fig, pasta, 'fig6_rajadas_quedas.png')

    mH, cH = R['H_tamanho_pico']
    mJ, cJ = R['J_duplicacao']
    fig, ax = plt.subplots(1, 3, figsize=(15, 3.9))
    curvas_politica(ax[0], mH, cH, 'frac_regra_desatualizada', 'Regra desatualizada (Exp. H)', 'pico médio (ms)')
    curvas_politica(ax[1], mH, cH, 'taxa_alarme_nao_detectado', 'Alarmes não detectados (Exp. H)',
                    'pico médio (ms)', ref=piso)
    for q in (0, 1, 2):
        for pol in POLITICAS:
            mu = mJ.xs((q, pol), level=('rede_qos', 'politica'))['regressoes']
            ax[2].plot(mu.index, mu.values, marker=MARCA_QOS[q], ms=6, color=COR_QOS[q],
                       ls='-' if pol == 'chegada' else ':', label=f'QoS {q}, {pol}')
    ax[2].set_xticks(list(mu.index))
    ax[2].xaxis.set_major_formatter(PCT0)
    ax[2].set_title('Regressões por hora (Exp. J)', loc='left')
    ax[2].set_xlabel('prob. de duplicação pela rede')
    ax[2].legend(fontsize=7, ncol=2)
    ax[1].legend()
    salvar(fig, pasta, 'fig7_pico_duplicacao.png')

    mK, cK = R['K_combinado']
    niveis = sorted(mK.index.get_level_values('intensidade').unique())
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
    titulos = ['Correções perdidas', 'Decisões com regra desatualizada', 'Alarmes não detectados']
    for a, met, tit in zip(ax, ['corr_perda', 'frac_regra_desatualizada', 'taxa_alarme_nao_detectado'], titulos):
        for q in (0, 1, 2):
            for j, pol in enumerate(POLITICAS):
                mu = mK.xs((q, pol), level=('rede_qos', 'politica')).reindex(niveis)[met]
                e = cK.xs((q, pol), level=('rede_qos', 'politica')).reindex(niveis)[met]
                a.errorbar(np.arange(4) + (q - 1) * 0.08 + (j - 0.5) * 0.03, mu.values, yerr=e.values,
                           marker=MARCA[pol], ms=6, capsize=3, color=COR_QOS[q],
                           ls='--' if pol == 'chegada' else '-',
                           mfc='white' if pol == 'chegada' else COR_QOS[q], label=f'QoS {q}, {pol}')
        a.set_xticks(range(4), [n.split('-')[1] for n in niveis])
        a.yaxis.set_major_formatter(PCT)
        a.set_title(tit, loc='left')
        a.set_xlabel('intensidade das perturbações combinadas')
    ax[2].axhline(piso, color='0.45', ls=':', lw=1.2, label='rede ideal')
    ax[2].legend(fontsize=7)
    salvar(fig, pasta, 'fig8_combinado.png')

    mL, cL = R['L_reenvio']
    cor_to = {500: '#f2a600', 1000: '#00b894', 5000: '#257de0'}
    marca_to = {500: '^', 1000: 's', 5000: 'o'}
    nomes = {'rajada': 'rajadas (20%, rajada 20)', 'queda': 'quedas (6/h × 30 s)'}
    fig, ax = plt.subplots(2, 3, figsize=(15, 7.4))
    for i, pert in enumerate(['rajada', 'queda']):
        for to in (500, 1000, 5000):
            sel = (pert, to, 'timestamp')
            niv = ('perturbacao', 'rede_timeout_ms', 'politica')
            mu, e = mL.xs(sel, level=niv), cL.xs(sel, level=niv)
            for j, met in enumerate(['corr_perda', 'corr_lat_media_ms', 'taxa_alarme_nao_detectado']):
                ax[i, j].errorbar(mu.index, mu[met], yerr=e[met], marker=marca_to[to], ms=6, capsize=3,
                                  color=cor_to[to], label=f'timeout {to / 1000:g} s')
        for j, tit in enumerate(['Correções perdidas', 'Latência média (ms)', 'Alarmes não detectados']):
            a = ax[i, j]
            a.set_xscale('log')
            a.set_xticks([1, 3, 5, 10, 30], ['1', '3', '5', '10', '30'])
            a.set_title(f'{tit}, {nomes[pert]}', loc='left', fontsize=10)
            a.set_xlabel('máximo de reenvios do QoS 1')
            if j != 1:
                a.yaxis.set_major_formatter(PCT)
        ax[i, 2].axhline(piso, color='0.45', ls=':', lw=1.2, label='rede ideal')
    ax[0, 2].legend()
    salvar(fig, pasta, 'fig9_reenvio.png')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pasta', default='resultados')
    args = ap.parse_args()
    pasta_tab = os.path.join(args.pasta, 'tabelas')
    pasta_fig = os.path.join(args.pasta, 'figuras')
    os.makedirs(pasta_tab, exist_ok=True)
    os.makedirs(pasta_fig, exist_ok=True)

    df = pd.read_csv(os.path.join(args.pasta, 'resultados_brutos.csv'))

    R = {}
    for exp, cond in CONDICOES.items():
        media, ic = resumo(df[df.experimento == exp], cond + ['politica'])
        R[exp] = (media, ic)
        media.to_csv(os.path.join(pasta_tab, f'media_{exp}.csv'))
        tabela_formatada(media, ic).to_csv(os.path.join(pasta_tab, f'tabela_{exp}.csv'))

    testes = []
    for metrica in ('taxa_alarme_nao_detectado', 'frac_regra_desatualizada'):
        familia = []
        for exp, cond in CONDICOES.items():
            if cond:
                familia += comparar_politicas(df[df.experimento == exp], cond, metrica)
        for linha, p in zip(familia, holm([l['p_wilcoxon'] for l in familia])):
            linha['p_holm'] = p
        testes += familia
    testes = pd.DataFrame(testes)
    testes.to_csv(os.path.join(pasta_tab, 'testes_pareados.csv'), index=False)

    piso = df[df.experimento == 'Z_ideal'].taxa_alarme_nao_detectado.mean()
    figuras(R, piso, pasta_fig)

    sig = testes[(testes.metrica == 'taxa_alarme_nao_detectado') & (testes.p_holm < 0.05)]
    print(f'piso de alarmes não detectados (rede ideal): {100 * piso:.2f}%')
    print('diferenças significativas em alarmes não detectados (p de Holm < 0,05):')
    print(sig[['experimento', 'condicao', 'delta_medio', 'r_bisserial', 'p_holm']].to_string(index=False))


if __name__ == '__main__':
    main()
