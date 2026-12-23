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

---
## Esito (23/12/2026, parte sopra invariata, commit b5a05e8). `python -m lab.rebalance_test`, dettaglio in `lab/rebalance_risultati.json`
Scenario decisivo (costi doppi, tasse italiane, liquidazione finale), luglio 2002 / dicembre 2004 → dicembre 2026:

| Regola | P1 60/40 CAGR | scostamento | n | P2 50/30/20 CAGR | scostamento | n |
|---|---|---|---|---|---|---|
| R0 mai | 7,96% | 11,1 pt | 0 | 7,75% | 11,7 pt | 0 |
| R1 mensile | 6,73% | 0,9 pt | 293 | 6,88% | 1,1 pt | 265 |
| R2 trimestrale | 6,95% | 1,4 pt | 98 | 7,12% | 1,6 pt | 89 |
| **R3 annuale** | **7,09%** | 2,1 pt | 25 | **7,33%** | 2,7 pt | 23 |
| R4 bande ±5 pt | 7,01% | 2,3 pt | 13 | 7,25% | 2,6 pt | 15 |
| R5 bande ±20% rel. | 7,17% | **3,3 pt** | 8 | 7,46% | 3,3 pt | 17 |

**Nessuna regola a bande passa**: R4 rende meno dell'annuale; R5 rende +0,08/+0,13 punti ma lascia derivare
il 60/40 oltre la soglia (3,25 contro 3,12 punti). **Raccomandazione: ribilanciamento annuale.**
Il mensile costa circa 0,4 punti l'anno (tasse anticipate più che commissioni). R0 rende di più solo perché il peso
azionario deriva verso l'alto (volatilità 10,1% contro 8,8%): più rischio, non più bravura.
