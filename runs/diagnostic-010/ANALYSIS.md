# diagnostic-010: resultados (referência física u, jitter de direção, alvo deslocado)

Jobs #157–#210 da GpuQueue, RTX 3060, 08–09/12/2026. Código das emendas 2 e 3 (`2218fd0`, `de03b6c`). Pesos só na RTX (`diagnostic-010/<rede>/best.pt`). Aqui ficam `train/<rede>/` (config, log, resumo), `scores/` (MBSTOI por cena) e `tables/` (saída de `python analyze_010.py scores [base]`, bootstrap de 4000 reamostragens das 18 cenas).

## Treino (3 h por rede, emenda 3)

| Rede | Parâmetros | Épocas | Melhor SNR val. | Passo mediano |
|---|---|---|---|---|
| SMALL-RAW | 531 813 | 58 | 20,70 dB | 0,16 s |
| SMALL-REF | 548 453 | 40 | 19,78 dB | 0,17 s |
| SMALL-RAW-JIT4 | 531 813 | 26 | 17,68 dB | 0,37 s |
| SMALL-REF-JIT4 | 548 453 | 26 | 17,65 dB | 0,37 s |
| SMALL-REFMULTI-JIT4 | 581 221 | 27 | 18,07 dB | 0,36 s |

Nenhuma convergiu. O passo dobrou a partir de ~01h45 UTC de 09/12 (provável uso concorrente da GPU, não verificado), por isso as redes com jitter fizeram menos da metade das épocas. As comparações abaixo valem entre redes com número de épocas parecido: SMALL-RAW contra SMALL-REF na mesma época pelo log, e as três JIT4 entre si (26–27 épocas). Comparar JIT4 com não-JIT4 mistura jitter com treino mais curto, o que joga contra o jitter.

## B em MBSTOI, λ = 1 (G = 10 dB), média de 18 cenas

| Rede | δ = 0° | δ = 4° | δ = 10° |
|---|---|---|---|
| NET-RAW grande (008, 2,9 M) | +0,078 | +0,025 | −0,073 (0/18 > 0) |
| SMALL-RAW | +0,075 | +0,016 | −0,063 (0/18) |
| SMALL-REF | +0,073 | +0,016 | −0,059 (0/18) |
| SMALL-RAW-JIT4 | +0,071 | **+0,073** | **−0,023** (2/18) |
| SMALL-REF-JIT4 | +0,067 | +0,068 | −0,027 (3/18) |
| SMALL-REFMULTI-JIT4 | +0,068 | +0,070 | −0,036 (1/18) |
| ORACLE_D_A (teto em D = 2,18 ms) | +0,080 | +0,084 | +0,091 |

Em λ = 2 (G = 14,5 dB) a ordem é a mesma; a SMALL-RAW-JIT4 a 10° fica em +0,008 (11/18), as outras JIT4 em −0,001 e −0,013. A corrida congelada e o re-render d00 coincidem (|ΔQ| ≈ 3e−16).

Contrastes pareados (λ = 1, IC 95%):

- u sem jitter, SMALL-REF − SMALL-RAW: 0° −0,002 [−0,003, −0,001]; 4° −0,000 [−0,003, +0,002]; 10° +0,004 [+0,003, +0,006].
- Jitter, SMALL-RAW-JIT4 − SMALL-RAW: 0° −0,005 [−0,007, −0,003]; 4° **+0,057** [+0,046, +0,068], 18/18; 10° **+0,040** [+0,031, +0,050], 18/18.
- u com jitter, SMALL-REF-JIT4 − SMALL-RAW-JIT4: 0° −0,004; 4° −0,005 [−0,008, −0,002], 6/18; 10° −0,004 [−0,007, −0,002], 4/18.
- Cinco nulos, SMALL-REFMULTI-JIT4 − SMALL-RAW-JIT4: 0° −0,003; 4° −0,003 [−0,005, −0,002], 4/18; 10° −0,013 [−0,016, −0,011], 0/18.

## Hipóteses

- **H21 (velocidade): rejeitada.** A SMALL-REF ficou à frente da SMALL-RAW em 24 de 38 épocas a partir da 3ª, chegou a 18 e 19 dB na mesma época (17 e 27) e não chegou a 20 dB nas suas 40 épocas (a RAW chegou na 44ª). Na época 40: 19,78 contra 19,75 dB.
- **H22 (capacidade): rejeitada.** A SMALL-REF fica a 0,005 da NET-RAW grande (primeira cláusula ok), mas abaixo da SMALL-RAW (4/18 cenas em λ = 1, 0/18 em λ = 2).
- **H23 (robustez da rede grande): rejeitada.** A NET-RAW já perde 0,053 de B a 4° (limite pré-registrado: 0,01) e fica negativa a 10°.
- **H24 (custo da física): rejeitada.** A queda de 0° para 10° é um pouco menor com u (0,132 contra 0,138). O vazamento do alvo deslocado para u não piorou a rede.
- **H25 (robustez aprendida): confirmada.** A SMALL-REF-JIT4 perde 0,000 de 0° para 4°, contra 0,057 da SMALL-REF.
- **H26 (custo do jitter): confirmada.** A 0°, SMALL-REF-JIT4 − SMALL-REF = −0,007 (limite 0,01), com metade das épocas.
- **H27 (u sobrevive ao erro): rejeitada.** A 4°, a SMALL-REF-JIT4 fica 0,005 abaixo da SMALL-RAW-JIT4 (6/18).
- **H28: rejeitada.** A 4°, a REFMULTI fica 0,003 abaixo da RAW-JIT4 (4/18).
- **H29: rejeitada.** A 10°, a REFMULTI fica 0,013 abaixo da RAW-JIT4 (0/18), além da margem de 0,01.

Pela árvore da emenda 2, com H22 e H27 rejeitadas, a rede dirigível (item 3.3) não se justifica.

## Leitura

1. **A referência física u não ajudou em nenhuma condição.** Sem jitter o efeito é nulo a 0° e 4° e mínimo a 10°. Com jitter ela atrapalha um pouco, e os cinco nulos atrapalham mais a 10°. A hipótese de que a rede pequena tirasse proveito de um cancelamento do alvo já pronto não se sustenta com este orçamento. A explicação mais simples é que a rede já extrai das duas orelhas o que u entrega (a diferença interaural do alvo a 0° é quase nula no KEMAR), e u só acrescenta canais de entrada.
2. **O que dá robustez é treinar com erro de direção.** Sortear o alvo em {−4, −2, 0, 2, 4}° recupera a 4° quase todo o B do oráculo (+0,073 contra +0,084) e custa só 0,005 a 0°, mesmo com metade das épocas.
3. **O problema que sobra é 10°.** Todas as redes ficam abaixo do não processado a 10° em λ = 1, enquanto o oráculo atrasado ganha +0,091. No treino, interferentes nunca ficam a menos de 10° do alvo (`EXCLUDE_DEG = 10`), e o alvo é deslocado na direção do interferente. A 10° o alvo está exatamente onde a rede aprendeu que começam os interferentes, então ela o suprime. O jitter de ±4° reduz a perda pela metade, mas não a elimina.
4. **Tamanho:** a rede pequena (5,5× menos parâmetros) fica a 0,002–0,004 de B da grande a 0°, e com jitter supera a grande a 4° por 0,049. O teto de latência (ORACLE_D_A) continua sendo o limite em condição casada.

## Ressalvas

- Treino curto e sem convergência; as JIT4 com 26–27 épocas por causa da GPU lenta. Uma rede com u mais treinada pode se comportar diferente, mas nada aqui sugere ganho.
- 18 cenas já vistas em 001–011, anecoico, KEMAR, só MBSTOI. O deslocamento é sempre na direção do interferente (`render_mismatch.py`), o caso mais difícil.
- A validação interna fica a 0° em todas as redes (o jitter é só no treino), então o SNR é comparável: na época 26, 18,84 dB (RAW) contra 17,68 dB (RAW-JIT4), ou seja, o jitter custa ~1,2 dB de SNR a 0° na mesma época, mas quase nada em B.

## Próximo passo proposto (não submetido)

Treinar com o alvo espalhado por toda a largura de atenção que o produto precisa tolerar (por exemplo, ±8° a ±10°), sem u, alargando junto a zona de exclusão dos interferentes (hoje 10°, e o código exige jitter < exclusão), e testar a 0°, 4°, 10° e 15°. O custo é perder interferentes muito próximos do alvo, o que precisa ser declarado como limite de resolução angular do sistema. Exige novos jobs na RTX e precisa do OK do Brian.
