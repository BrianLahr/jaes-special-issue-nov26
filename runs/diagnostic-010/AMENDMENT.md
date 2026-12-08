# diagnostic-010: revisão crítica e emenda antes do disparo (08/12/2026)

Escrita antes de qualquer treino ou escore do 010. Este texto revisa o desenho do [PREREGISTRATION.md](PREREGISTRATION.md) contra a literatura e contra uma medição nova do KEMAR, e emenda o plano. O pré-registro original fica como está, e a fila original foi guardada em `train-010-original.cmd`.

## 1. A ideia tem base na literatura?

Sim. u = h_R0 ∗ x_L − h_L0 ∗ x_R é a **blocking matrix** de um beamformer GSC para dois microfones com função de transferência conhecida:

- **GSC:** Griffiths & Jim, *IEEE Trans. Antennas Propag.* 30(1), 1982.
- **GSC com funções de transferência relativas:** Gannot, Burshtein & Weinstein, *IEEE Trans. Signal Process.* 49(8), 2001.
- **Forma usada aqui:** a multiplicação cruzada h_R0 ∗ x_L − h_L0 ∗ x_R evita dividir por h_L0.

Dar a uma rede uma "referência de ruído" ou uma pista dependente da direção-alvo também é uma linha estabelecida:

- **Beamformers neurais:** a rede estima máscaras e um filtro espacial clássico faz o resto (Heymann, Drude & Haeb-Umbach, ICASSP 2016; Erdogan et al., Interspeech 2016).
- **Beamforming adaptativo aprendido de ponta a ponta:** FaSNet (Luo, Han, Mesgarani, Ceolini & Liu, ASRU 2019).
- **Pistas condicionadas à direção do alvo:**
  - o *angle feature* (Chen et al., IEEE SLT 2018);
  - os *directional features* (Gu et al., "Neural spatial filter", Interspeech 2019): a distância entre a IPD observada e a IPD teórica da direção-alvo;
  - o filtro não linear espacialmente seletivo (Tesch & Gerkmann, ICASSP 2023).
- **Panorama de filtros multicanais e binaurais (MWF/GSC) para dispositivos auditivos:** Doclo, Kellermann, Makino & Nordholm, *IEEE Signal Process. Mag.* 32(2), 2015.
- **Nossa rede de base:** a TasNet MIMO causal com saída binaural é o desenho de Han, Luo & Mesgarani (ICASSP 2020, "Real-time binaural speech separation with preserved spatial cues").
- **"Physics-informed" no sentido amplo** (estrutura física como viés indutivo): Karniadakis et al., *Nat. Rev. Phys.* 3, 2021.

Ao contrário das pistas IPD/ILD do 008, que a rede pode aprender sozinha a partir de L e R, u traz algo **caro de aprender**: um FIR de **307 taps** (a HRIR do KEMAR) num codificador que só vê 64 amostras por quadro. Esse é o argumento a favor.

## 2. Medição nova: quanta física u carrega, e quão frágil ela é

Cálculo na RTX com as HRIRs medidas do KEMAR (`KEMAR_s.sofa`). Energia de cada fonte na referência, relativa à energia dela no ouvido esquerdo, na faixa de 0,2 a 8 kHz:

| Fonte em | u (HRIR, desenho atual) | x_L − x_R (sem física) |
|---|---|---|
| 0° (alvo) | **−328 dB** (anulado) | −11,3 dB |
| 2° | −6,5 dB | −9,5 dB |
| 4° | −0,8 dB | −2,3 dB |
| 10° | +5,1 dB | +3,9 dB |
| ±20° (interferente mais próximo) | +3,8 / +4,1 dB | +3,5 / +4,5 dB |
| ±60° | 0,0 / +15,8 dB | 0,1 / +17,3 dB |

Duas consequências:

1. **A física não é trivial.**
   - O KEMAR não é simétrico a 0°: ‖h_L − h_R‖/‖h_L‖ = 0,55 e a ILD chega a +5,7 dB (percentil 97,5).
   - Uma simples diferença L − R só tira 11 dB do alvo, enquanto u o anula por completo.
   - O controle "L − R" que eu temia ser equivalente não é necessário.
2. **O nulo é estreitíssimo.**
   - Com 2° de erro, a supressão do alvo cai de "infinita" para 6,5 dB; com 4°, para 0,8 dB.
   - Com 4° de erro o alvo entra em u quase com o mesmo peso que um interferente a 20°.
   - É o problema clássico de **vazamento do alvo na blocking matrix** sob erro de apontamento (Hoshuyama, Sugiyama & Hirano, *IEEE Trans. Signal Process.* 47(10), 1999), que no GSC causa cancelamento do próprio alvo.

## 3. Falhas no desenho original

1. **Atalho garantido no treino.**
   - Todo alvo de treino está exatamente a 0°, com a mesma HRIR usada em u. A rede vê u perfeitamente livre de alvo em 100% dos exemplos e pode aprender a confiar nele cegamente.
   - Em XR real (rastreamento de cabeça com erro de alguns graus, HRTF não individual, cabeça que se move), u nunca será limpo. O teste com δ = 4° do pré-registro **mede** esse problema, mas o desenho não dá à rede nenhuma chance de evitá-lo.
   - A prática na literatura de pistas direcionais é treinar com a direção variando.
2. **Uma semente por braço.** Diferenças pequenas de SNR de validação entre duas redes podem ser ruído de inicialização. O desenho fatorial abaixo dá duas comparações independentes do efeito de u, mas ainda não é replicação de semente.
3. **Direção fixa.**
   - u está amarrado a 0°, mas o AAR precisa reforçar quem o usuário olha, em qualquer direção.
   - A grande vantagem de injetar física (vs. aprender implicitamente) seria a rede ficar **dirigível**: trocar a HRIR do look direction sem retreinar, como nos *directional features* de Gu et al. (2019) e no filtro seletivo de Tesch & Gerkmann (2023).
   - Isso exige treinar com alvos em direções variadas e u calculado para a direção comandada. **Fica fora desta noite**, mas é o desdobramento natural se u ajudar.

## 4. Emenda (o que muda antes do disparo)

1. **Desenho fatorial 2 × 2**, mesma semente, dados e otimizador do pré-registro: {NET-SMALL-RAW, NET-SMALL-REF} × {alvo a 0° no treino, alvo com erro de direção}.
   - **Erro de direção** (`--target-jitter-deg 4`): em cada cena de treino, o alvo é renderizado num azimute medido sorteado de {−4°, −2°, 0°, 2°, 4°}, enquanto u (e a rede) continuam assumindo 0°.
   - O sorteio usa um gerador próprio: locutores, trechos, SIR e interferente de cada cena são **idênticos** entre os braços (testado).
   - A validação interna continua a 0° em todas as variantes, para as curvas serem comparáveis.
2. **Teto de 2,5 h por rede** (antes 3 h), para os quatro treinos caberem numa noite. Total estimado: ~11 h.
3. **Escores com `--mbstoi fast`**: MBSTOI vetorizado, 1e-15 do pyclarity.
   - Validado na RTX com o job λ/D96 completo do lote 1: 594 escores, |ΔQ| ≤ 7,8e-16, os 72 controles C1 a 1e-12 passaram, 116 s contra 203 s.
   - A opção fica registrada no manifesto de cada escore.
4. **Renders e avaliações sem mudança:** δ ∈ {0°, 4°, 10°}, NET-RAW do 008, run congelado `validation-lowlat-64`.
   - δ = 4° fica dentro da faixa de erro do treino com jitter; δ = 10° fica fora dela.

## 5. Hipóteses novas (somam-se a H21–H24, que continuam valendo para o par sem jitter)

- **H25 (robustez aprendida).** A queda de B de δ = 0 para δ = 4° (λ = 1) é menor na NET-SMALL-REF-JIT4 do que na NET-SMALL-REF.
- **H26 (custo do jitter).** Em δ = 0, a NET-SMALL-REF-JIT4 perde no máximo 0,01 de B contra a NET-SMALL-REF.
- **H27 (a física sobrevive ao erro).** Em δ = 4°, B da NET-SMALL-REF-JIT4 é maior que o da NET-SMALL-RAW-JIT4 (média, e ≥ 12/18 cenas pareadas). Se falhar, u só ajuda no cenário casado e não serve para XR com rastreamento real.
- **Leitura combinada:**
  - Se H22 passa e H27 falha, a vantagem de u é um atalho de laboratório.
  - Se H22 e H27 passam, vale o passo seguinte: a rede dirigível (item 3.3).

## Limites que continuam

Uma cabeça (KEMAR), anecoico, só MBSTOI e uma semente. O erro de direção em passos de 2°, que é a grade medida do SOFA, não cobre erros contínuos.

---

# Emenda 2 (08/12/2026, ainda antes do disparo): parada por platô e referência com cinco nulos

Pedido do Brian: deixar cada rede treinar até 15 h enquanto ainda melhorar de forma substancial, e maximizar a chance de a física ganhar em algum aspecto.

## Parada (congelada)

- Cada rede para quando **10 épocas seguidas** (10 000 passos) não melhoram a SNR de validação interna em **pelo menos 0,1 dB** em relação ao último melhor "substancial", ou ao atingir **15 h**.
  - Opções: `--patience 10 --min-delta-db 0.1 --max-hours 15`.
- O `best.pt` continua seguindo qualquer melhora. O LR segue o ReduceLROnPlateau do 008 (fator 0,5, paciência 3).
- Com paradas diferentes, cada comparação é feita de duas formas:
  1. no `best.pt` de cada rede, cada uma treinada até o seu platô;
  2. pela curva do `log.csv` no mesmo tempo decorrido e na mesma época (H21).
- **Duração:** pelo 008, o platô das redes pequenas deve vir antes do teto. As 5 redes somam algo entre ~20 e ~40 h na fila, com pior caso de 75 h. A fila é FIFO, e qualquer treino ainda não iniciado pode ser cancelado (`gpuqueue.py cancel ID`).

## Quinto braço: NET-SMALL-REFMULTI-JIT4

- **Referência com cinco nulos:** u_θ = h_R,θ ∗ x_L − h_L,θ ∗ x_R para θ ∈ {−4°, −2°, 0°, 2°, 4°}, num codificador de 5 canais. São 581 221 parâmetros (+6 % sobre a SMALL-RAW).
- **Treino:** com o mesmo jitter de ±4°.
- **Motivação:** a medição da seção 2 mostra que um nulo único some com 2–4° de erro. Com vários nulos, um deles sempre fica perto do alvo.
- **Base na literatura:** é a ideia de restrições múltiplas ou de derivada para alargar o lóbulo principal num beamformer LCMV/GSC robusto (Er & Cantoni, *IEEE Trans. ASSP* 31(6), 1983; Hoshuyama et al. 1999).
- **Cuidado:** os nulos caem exatamente na grade medida (passo de 2°), então dentro de ±4° eles são otimistas.
  - O teste honesto para este braço é **δ = 10°**, fora de todos os nulos.
  - O ideal seria uma HRTF de outra cabeça, ainda indisponível na RTX.

## Hipóteses adicionais

- **H28.** Em δ = 4°, B da NET-SMALL-REFMULTI-JIT4 é maior que o da NET-SMALL-RAW-JIT4 (média, e ≥ 12/18 cenas pareadas).
- **H29.** Em δ = 10°, a NET-SMALL-REFMULTI-JIT4 não fica abaixo da NET-SMALL-RAW-JIT4 por mais de 0,01 de B.

---

# Emenda 3 (08/12/2026, 23:45 UTC, depois do disparo): orçamento total de 15 h

Correção do Brian: as 15 h eram o teto **total** dos cinco treinos, não de cada rede. O orçamento passa a ser **3 h por rede** (15 h no total). O critério de platô (10 épocas com < 0,1 dB) continua valendo dentro das 3 h.

Nenhum escore do 010 existia quando a emenda foi feita. Só o #166 (small-raw) estava treinando, com 2,1 h e 41 épocas.

## Como foi aplicada (scripts em `rtx-ops/`)

- **#167–#170 (ainda na fila):** o argumento `--max-hours 15` foi trocado por `3` direto na fila (`recap_010.py`, só para jobs em estado `queued`).
  - Cancelar e resubmeter mandaria os treinos para o fim da fila, depois das avaliações que dependem deles. Editar no lugar preserva a ordem FIFO.
  - Os outros argumentos não mudaram.
- **#166 (rodando, lançado com 15 h):** um vigia na própria RTX (`stop166.py`, lançado por `launch.ps1`, independente desta sessão) faz o seguinte:
  - acompanha o `log.csv`;
  - quando fecha a última época que cabe no orçamento que as outras redes têm (3 h − 600 s de margem = 10 200 s), espera 45 s para o `best.pt` e o `last.pt` serem gravados;
  - encerra o processo do job;
  - grava `small-raw/stopped_at_3h.json` com a última época e o horário.
- **Consequências para o #166:**
  - Até o corte, o treino é idêntico ao que teria com `--max-hours 3`, porque o teto não muda nada antes de ser atingido.
  - O #166 aparece como `failed` na fila e não grava `train_summary.json`. As avaliações usam o `best.pt` e não mudam.
- **Diferença residual:** com `--max-hours 3`, a rede faria uma época parcial até 10 200 s e a validaria. O #166 para na última época completa antes disso, isto é, no máximo uma época (~2,7 min) a menos.

## O que muda na análise

- A comparação pelo `best.pt` vira "cada rede até o platô ou até 3 h".
- A comparação em tempo e época iguais (H21) não muda.
- Se uma rede bater as 3 h ainda melhorando, isso é reportado. O `last.pt` permite continuar o treino depois (ver README da RTX).
