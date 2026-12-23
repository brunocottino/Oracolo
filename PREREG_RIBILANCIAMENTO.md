# Pre-registrazione: ribilanciamento a calendario contro bande di tolleranza

Scritto e committato **prima** del test (23/12/2026). Non è un test di timing: confronta regole di manutenzione
di un'allocazione fissa (CFA III, ribilanciamento). Script: `lab/rebalance_test.py`.

## Portafogli (pesi obiettivo, ETF USA usati solo come misura dei rendimenti totali)
- P1 60/40: SPY 60%, IEF 40% (dal primo mese in comune, luglio 2002).
- P2 tre attivi: SPY 50%, IEF 30%, GLD 20% (da dicembre 2004).

## Regole (controllo a fine mese, prezzi di chiusura rettificati)
- R0 mai ribilanciare (compra e tieni);
- R1 mensile; R2 trimestrale; R3 annuale (fine dicembre);
- R4 bande assolute ±5 punti: si riporta tutto ai pesi obiettivo quando un peso esce dalla banda;
- R5 bande relative ±20% del peso obiettivo (es. 60% → 48-72%), stesso meccanismo.

## Costi e tasse (regime amministrato italiano, scenario decisivo)
- Costi per lato sul controvalore scambiato: commissione 0,10% + metà spread 0,05% (config.COSTS), raddoppiati nello scenario decisivo.
- Tassa sulle plusvalenze realizzate a ogni vendita: 26% su azioni e oro, 12,5% sui titoli di Stato (IEF).
  Prezzo di carico medio per attivo. Le minusvalenze NON compensano le plusvalenze (regola prudente: sugli ETF
  i guadagni sono redditi di capitale). A fine periodo si liquida tutto e si paga la tassa sulle plusvalenze latenti.

## Misure
Patrimonio finale netto (CAGR), volatilità annua, massimo drawdown, scostamento medio assoluto dai pesi obiettivo,
numero di ribilanciamenti, costi e tasse pagati.

## Criterio (deciso ora)
Una regola a bande (R4 o R5) è **migliore** se in **entrambi** i portafogli, nello scenario decisivo:
1. CAGR netto ≥ quello di R3 (annuale, il riferimento a calendario più economico);
2. scostamento medio dai pesi obiettivo ≤ quello di R3 + 1 punto;
3. stesso verso del punto 1 nelle ultime 504 sedute (holdout, solo come interruttore).
Se nessuna regola a bande passa, la raccomandazione resta **annuale**. R0 serve solo come confronto
(un rendimento più alto di R0 con drift del rischio non conta come vittoria).
