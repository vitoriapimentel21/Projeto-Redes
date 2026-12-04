# Projeto-Redes

Projeto da disciplina Redes e Comunicação para Sistemas Ciber-Físicos (PPGEE/UFCG).

O trabalho estuda como a rede afeta as correções que um operador envia a um agente na borda de um sistema ciber-físico simples. O processo é o nível de um tanque. O agente classifica cada leitura como normal ou alarme a partir de um limiar e, quando a leitura fica perto do limiar, pergunta ao operador. O operador (um script) responde com o limiar correto. Perguntas e correções seguem a semântica do MQTT (tópicos `cps/tanque/pergunta` e `cps/tanque/correcao`, QoS 0, 1 e 2) e passam por um canal que emula atraso, jitter, perda, perda em rajada, picos de atraso, duplicação e quedas de enlace.

O agente guarda as regras com versão, timestamp e status, e são comparadas duas políticas de aplicação das correções: pela ordem de chegada e pelo timestamp.

## Por que não usar o tc netem

O `tc netem` só existe no Linux e precisa de root. Como o projeto roda em Windows, a degradação da rede é feita na própria aplicação, pela classe `Canal` em `sim/rede.py`, com os mesmos parâmetros do netem (`delay`, `loss`, `loss gemodel`, `duplicate`, reordenação). O roteamento por tópico também é feito no código, então não é preciso instalar broker. Tudo roda como simulação de eventos discretos.

## Como rodar

Requer Python 3.10 ou mais novo.

```
pip install -r requirements.txt
python verificar_canal.py      # confere perda e latência do canal
python experimentos.py         # ~1-2 min, gera resultados/resultados_brutos.csv
python analise.py              # tabelas, testes estatísticos e figuras
```

Para um teste rápido: `python experimentos.py --sementes 5`.

No Google Colab:

```
!git clone https://github.com/vitoriapimentel21/Projeto-Redes.git
%cd Projeto-Redes
!python experimentos.py
!python analise.py
```

## Estrutura

```
sim/
  rede.py          escalonador de eventos, configuração da rede e canal com QoS
  processo.py      tanque e mudanças de regime
  agente.py        agente de borda (políticas chegada e timestamp) e operador
  experimento.py   uma execução completa e as grades de experimentos
experimentos.py    define os experimentos e salva os dados brutos
analise.py         médias com IC 95%, Wilcoxon pareado com correção de Holm e figuras
verificar_canal.py teste do canal isolado
resultados/        dados brutos, tabelas e figuras da última execução
```

## Experimentos

Cada condição roda com as duas políticas e 30 sementes, com 1 h simulada por execução. A mesma semente gera o mesmo processo e os mesmos regimes nas duas políticas, o que permite comparar por pares.

| Exp. | O que varia |
|---|---|
| Z | rede ideal (referência) |
| A | atraso de 10 ms a 8 s |
| B | perda de 0 a 80% com QoS 0, 1 e 2 |
| C | picos de atraso (reordenação) em 0 a 50% das mensagens |
| D | tamanho da rajada de perda, com perda média de 20% |
| E | frequência das mudanças de regime |
| F | QoS com e sem picos de atraso |
| G | modo seguro do agente (na dúvida, alarme) |
| H | tamanho do pico de atraso, de 2 a 30 s |
| I | quedas de enlace de 0 a 60 s |
| J | duplicação de mensagens pela rede |
| K | todas as perturbações juntas, de leve a extremo |
| L | número de reenvios e timeout do QoS 1 sob rajadas e quedas |

No total são 7.560 execuções e cerca de 27 milhões de decisões.

## Principais resultados

- Com rede ideal, 0,45% dos alarmes não são detectados. Esse valor vem do tempo de reação do operador e serve de referência.
- Sem QoS a perda é o fator mais grave: com 40% de perda, os alarmes não detectados chegam a 5,45%.
- O QoS 1 recupera a perda independente, mas as retransmissões chegam depois de correções mais novas e fazem a política por chegada voltar a regras antigas.
- A política por timestamp não teve nenhuma regressão. Com 20% de picos de atraso, as decisões com regra desatualizada caem de 20,0% para 1,9% e os alarmes não detectados de 0,86% para 0,47% (p de Holm = 0,015).
- Contra quedas de enlace, a janela de retransmissão (timeout × tentativas) precisa ser maior que a queda.
- Com perturbações combinadas no nível severo ou extremo, nenhuma das configurações testadas mantém os alarmes não detectados perto da referência.

## Limitações

A emulação trabalha com mensagens, não com pacotes. Sobre TCP, uma perda vira atraso e a ordem é preservada, então o modelo representa melhor quedas de conexão e reconexões. Não há broker real, e o operador é um modelo simples, não calibrado com pessoas.
