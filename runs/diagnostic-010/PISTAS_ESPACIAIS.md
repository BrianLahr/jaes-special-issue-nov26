# Pistas espaciais no diagnostic-010: o que é, por que, e por que não é trapaça

Resumo para o João, 08/12/2026. O detalhe técnico, com medições e hipóteses, está em [AMENDMENT.md](AMENDMENT.md).

## 1. De onde viemos

- No diagnostic-008, a NET-SPATIAL recebia pistas genéricas, IPD e ILD de uma STFT causal, como canais extras: 1539 canais contra os 2 da forma de onda.
  - Ela ficou **pior** que a NET-RAW: 18,9 contra 23,6 dB de SNR de validação, e −0,008 a −0,014 de B, em 18/18 cenas.
  - Leitura: a rede já extrai ITD e ILD da forma de onda. As pistas genéricas só acrescentaram canais redundantes e ruidosos.
- Pergunta nova: existe uma forma de dar **física** à rede que troque capacidade ou tempo de treino? Isso importa para XR, que roda em dispositivo com pouca energia.

## 2. Onde entram as pistas agora

Num canal extra u, a **assinatura espacial da direção do olhar**:

    u = h_R,0 * x_L − h_L,0 * x_R

- h_L,0 e h_R,0 são as HRIRs do KEMAR para 0°, a direção para onde o usuário olha. Cada uma tem 307 coeficientes.
- Filtrar cada ouvido com a HRIR do outro e subtrair cancela exatamente tudo o que vem de 0°.
  - No KEMAR, o alvo a 0° some de u: −328 dB.
  - Uma simples diferença x_L − x_R tira só 11 dB, porque a cabeça não é simétrica.
- Sobra em u "tudo o que não vem da frente", isto é, uma referência do interferente.
- É a **blocking matrix** de um beamformer GSC clássico, aqui usada como entrada da rede e não como cancelador adaptativo.

## 3. Por que não é trapaça

- u é uma função **causal e determinística** dos mesmos dois microfones que a NET-RAW recebe, mais uma HRIR fixa.
  - Não entra sinal limpo.
  - Não entra a posição do interferente.
  - Não acrescenta latência.
- Pela desigualdade do processamento de dados, a rede com u **não tem mais informação** que a rede sem u. Ela tem um viés indutivo: a conta já pronta.
- A NET-RAW também "sabe" que o alvo está a 0°, porque só viu alvos a 0° no treino, com a mesma cabeça. A diferença é que ela precisa aprender essa conta dos dados.
- Um dispositivo de AAR conhece a direção do olhar pelo rastreamento de cabeça e pode guardar as HRIRs dessa direção.

## 4. Por que poderia ajudar

- O codificador da TasNet vê janelas de 64 amostras (1,45 ms). Cancelar 0° exige um filtro cruzado de 307 amostras, que uma rede pequena precisaria aproximar com muita capacidade.
- u é um único canal, compacto e específico do alvo, e não 1539 canais genéricos.
- Hipótese: com u, uma rede ~5,5× menor (0,53 M parâmetros) chega perto da grande, ou treina mais rápido.

## 5. É o que a literatura faz?

A linha é estabelecida; a combinação exata parece nova.

- **GSC e blocking matrix:** Griffiths & Jim (1982); Gannot, Burshtein & Weinstein (2001); revisão para dispositivos auditivos em Doclo et al. (2015).
- **Redes com pistas calculadas da direção alvo conhecida:**
  - *angle feature* (Chen et al., SLT 2018);
  - *directional features* (Gu et al., Interspeech 2019).
  - Eles trabalham no domínio tempo-frequência; nós, no domínio do tempo, que combina com uma TasNet de baixa latência.
- **Rede + beamformer:** Heymann et al. (ICASSP 2016); FaSNet (Luo et al., ASRU 2019).
- **Rede de base:** TasNet MIMO binaural causal de Han, Luo & Mesgarani (ICASSP 2020).
- Não achamos trabalho que alimente uma TasNet binaural causal com a saída de uma blocking matrix. Isso é contribuição, mas não há garantia prévia de que funcione.

## 6. O que um revisor criticaria, e como o 010 responde

**Otimismo do caso casado.** No render, o alvo usa exatamente a HRIR de u, então o cancelamento é perfeito.

- A NET-RAW tem o mesmo otimismo, porque usa a mesma cabeça e o mesmo 0°. A comparação entre elas é justa, mas as duas são otimistas.
- O nulo de u é estreito. Erro de direção faz o alvo vazar para u:

  | Erro de direção | Vazamento do alvo em u |
  |---|---|
  | 2° | −6,5 dB |
  | 4° | −0,8 dB |
  | 10° | +5,1 dB |

  É o problema clássico de vazamento do alvo na blocking matrix (Hoshuyama et al., 1999).

**Resposta do desenho (tudo já está na fila da RTX, jobs #157–#210):**

1. **Fatorial 2 × 2:** {sem u, com u} × {alvo fixo a 0°, alvo sorteado em ±4° no treino}.
   - Com o sorteio, a rede aprende que u nem sempre é limpo.
2. **Quinta rede:** cinco nulos (−4°, −2°, 0°, 2°, 4°), com o alvo sorteado no treino.
   - É a ideia de restrições múltiplas para alargar o lóbulo de um beamformer robusto.
3. **Teste com o alvo deslocado δ = 0°, 4° e 10°.**
   - O teste honesto é 10°, fora do treino e de todos os nulos.
   - A NET-RAW grande do 008 também é avaliada nos três deslocamentos.
4. **Treino até o platô:** para após 10 épocas seguidas melhorando menos de 0,1 dB, com teto de 3 h por rede (15 h no total, emenda 3).
   - As curvas também são comparadas no mesmo tempo e na mesma época.

**Limites que continuam:** uma cabeça (KEMAR), cena anecoica, uma semente por rede e só MBSTOI.

## 7. Como enquadrar no artigo

Não como "a física torna a rede melhor", e sim:

> Uma referência física da direção do olhar reduz o tamanho ou o tempo de treino necessários em condição casada, com este custo em robustez a erro de direção.

Se funcionar, o desdobramento natural é uma rede **dirigível**: treinada com direções variadas e u calculado para a direção comandada, sem retreinar.
