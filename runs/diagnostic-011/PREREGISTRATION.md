# diagnostic-011: robustez estatística dos resultados de separadores e oráculos (mais díades, IC por bootstrap): pré-registro

Escrito antes de qualquer escore novo (08/12/2026), a pedido do Brian: refazer os resultados anteriores às redes com barras de erro. O código, a pool de cenas e os testes ficam no commit que precede a fila.

## Problema

Os diagnósticos 001–007 e 009 usaram as mesmas **3 díades** (6 locutores, 18 cenas). As 6 geometrias de cada díade compartilham a mesma fala, então a unidade independente é a díade, e n = 3 não sustenta intervalos de confiança.

## Amostra nova (`aar_pilot/scene_pool.py`, pool congelada com SHA-256)

- **Lote 1 (validação):** as 3 díades disjuntas restantes do split de validação v2 (p096–p097, p098–p099, p100–p101), copiadas do manifesto v2. Nenhum separador rodou nelas, e as redes do 008/010 nunca as viram: servem também para avaliar as redes depois.
- **Lotes 2 a 15 (extra):** 42 díades novas de locutores do split de **treino** do EARS (p003–p089; p001–p002 foram o piloto exploratório).
  - Pareamento disjunto sorteado (semente 20261208), alvo A = ID menor.
  - Um arquivo de leitura regular por locutor (escolha sorteada), os 6 s centrais, RMS 0,02: o mesmo protocolo do v2.
  - **Justificativa:** MASK, AuxIVA e oráculos não aprendem nada, então esses locutores são trocáveis com os de validação. **As redes treinaram nesses locutores e nunca serão avaliadas no lote extra.**
- **O split de teste (p102–p107) continua intocado**, para a confirmação final.
- Cada lote tem 3 díades × 3 separações (20°, 60°, 120°) × 2 lados = 18 cenas, a mesma grade de antes. Por isso todos os scripts posteriores leem cada lote sem mudança.

## O que roda por lote (mesmo código e mesmos parâmetros dos pilotos)

1. `run.py` (MASK + AuxIVA + oráculos) em 512/256, 128/64 e 64/32 (D = 768, 192 e 96 amostras).
2. `diagnose_lambda_real.py` nos três runs: λ ∈ {0,5; 1; 1,5; 2; 3; 4; ∞} com ORACLE0 (003/004).
3. `diagnose_surface.py --block surface` (006) e `--block leakage` (007) no run 64/32.
4. `measure_leakage.py` nos três runs (L_eq dos separadores, 007).

O diagnóstico 005 (salvaguardas da AuxIVA) e o 009 (template errado) ficam fora desta rodada.

## Ordem e tamanho

- Custo medido nos pilotos: ~70 min por lote.
- **Primeira leva: lotes 1 a 8** (24 díades novas, ~9–10 h). Somadas às 3 originais, são **27 díades e 162 cenas**.
- A fila é FIFO. O `train-010.cmd`, disparado à noite, entra depois desta leva.
- Os lotes 9 a 15 ficam prontos para uma segunda leva, se os IC ainda estiverem largos.

## Análise (pré-especificada)

- **Unidade:** díade. As 3 díades originais entram como lote 0.
- **Estimativas:** média de B (e de Q) por condição × latência × λ. Para o design chart: B por (D, G) e por (D, L). Para os separadores: L_eq mediano.
- **IC 95%:** bootstrap percentil por conglomerado (reamostra díades com reposição, levando as 6 cenas juntas), 10 000 reamostras, semente fixa.
- **Contrastes pareados** (MASK − ORACLE_D, AUXIVA − ORACLE_D, MASK − AUXIVA, B(λ) − B(1)) com IC bootstrap pareado e número de díades com sinal positivo.
- Separação (20°/60°/120°) como estrato, com IC próprio.
- **Critério:** uma conclusão dos pilotos é "confirmada" se o IC 95% da quantidade tem o mesmo sinal da estimativa piloto, e "não confirmada" se cruza o zero.
- **Figuras:** as mesmas do 004/006/007, com barras de IC 95%.

## Limites

Anecoico, KEMAR, alvo a 0°, só MBSTOI. Os locutores extra vêm de outra parte do EARS, mas o mesmo corpus e o mesmo protocolo de gravação.
