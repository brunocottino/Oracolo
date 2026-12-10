# Preregistrazione v1: "la volatilità è buona" - semaforo di volatilità

Congelata il 2026-12-10, PRIMA di eseguire qualsiasi backtest. La bozza v0 è stata rivista da tre revisori
(un economista finanziario, un giornalista d'inchiesta, un giornalista dei dati): tutti "approvato con modifiche".
Le modifiche sono incorporate qui. Script: `lab/vol_test.py`. Esito: `NOTE_RISULTATI.md`.

Aspettativa dichiarata prima del test: il premio per il rischio di varianza è soprattutto un compenso razionale per il rischio
di crollo, quindi un timing che lo incassa evitando i crolli non dovrebbe esistere in modo sistematico. Esito più probabile: SPENTO.
Le soglie vengono da persone che conoscono la storia del VIX (2008, 2020): è un rischio di data snooping, dichiarato.

## Dati (Yahoo, gratuiti, classe A), congelati alla data di taglio 2026-12-09 (ultima chiusura usata)
^SP500TR, ^PUT (CBOE S&P 500 PutWrite: put ATM a 1 mese vendute al roll, collaterale in T-bill), ^GSPC (per RV20), ^VIX, ^VIX3M, ^IRX.
- Date allineate sul calendario comune (inner join). Rendimenti mancanti mai riempiti; livelli per il segnale: riporto massimo 1 seduta. Buchi registrati.
- ^IRX (sconto annuo %, d): rendimento equivalente y = 365·d/(360−91·d); rendimento di seduta = y·giorni di calendario/365.
- RV20 = deviazione standard campionaria di 20 rendimenti log di ^GSPC fino a t, ×√252×100.
- Riproducibilità: SHA-256 dei CSV grezzi, data di download, versioni librerie, seed fisso (42), tutto nel JSON dei risultati.

## Calendario
- Roll = terzo venerdì del mese (se festivo, la seduta precedente). Segnale alla chiusura della seduta PRIMA del roll,
  cambio di stato effettivo da quella chiusura (il PUT vende la nuova put a metà mattina del roll: nessun look-ahead).
- Mese di detenzione = da chiusura pre-roll a chiusura pre-roll successiva, uguale per tutte le strategie.
- Sensibilità: segnale una seduta prima (t−1).
- Pesi costanti nel mese (ribilanciati ogni giorno, semplificazione dichiarata).

## Strategie
- S0: 100% SP500TR.  S1: 100% PUT.
- S2 Semaforo (soglie congelate):
  - ROSSO se VIX/VIX3M > 1,00 → 50% SP500TR + 50% T-bill.
  - VERDE se non ROSSO e 16 ≤ VIX ≤ 30 e VIX/VIX3M < 0,92 e (VIX − RV20) > 3 → 100% PUT.
  - GIALLO altrimenti → 100% SP500TR.
- S4 (benchmark PRIMARIO): mix statico SP500TR/PUT/T-bill con i pesi medi di S2, calcolati SOLO dalle frequenze degli stati (non dai rendimenti).
- Informativi: S3 = 65% SP500TR + 35% T-bill; S5 = 50% SP500TR + 50% PUT.

## Scenario decisivo (realistico)
Costi doppi: 0,50% del peso spostato da/verso PUT; 0,10% del peso spostato tra SP500TR e T-bill. Commissione 1% annuo (1/12 al mese).
Tassa 26% sul risultato annuo positivo, minus riportabili 4 anni (regime gestito, aliquota unica semplificata). Valuta USD.
Informativi: scenario base (costi singoli, senza commissione e tasse) e conversione in EUR non coperta.

## Misura primaria
MPPM (Goetzmann-Ingersoll-Spiegel-Welch 2007), ρ = 3, su rendimenti mensili in eccesso sui T-bill, annualizzata. Sensibilità ρ = 2 e 4.
Sharpe e Sortino solo informativi (manipolabili da chi vende opzioni).

## Criteri di successo (TUTTI veri, scenario decisivo, periodo principale = primo roll dopo il 17-07-2006 → 504 sedute prima del taglio)
1. S2 vs S0: max drawdown GIORNALIERO migliore; CVaR 95% mensile (perdita media nel 5% peggiore) più piccolo di almeno il 20%; rendimento annuo non inferiore di oltre 1 punto.
2. S2 vs S1: MPPM superiore, bootstrap p < soglia Holm.
3. S2 vs S4: MPPM superiore, bootstrap p < soglia Holm. Holm su (2, 3): il p minore < 0,025, l'altro < 0,05.
   Bootstrap stazionario appaiato (Politis-Romano), blocco medio 12 mesi, 5.000 repliche, seed 42; p = quota di repliche con differenza ≤ 0.
   Con blocco 6 e 24 e con ρ = 2 e 4 il segno della differenza S2−S4 resta positivo.
4. Coerenza: differenza MPPM S2−S4 positiva in almeno 3 dei 4 sottoperiodi per data di roll: 2006-07→2010, 2011-15, 2016-20, 2021→fine test.
5. Robustezza a griglia: le 5 soglie (16, 30, 0,92, 1,00, 3) moltiplicate congiuntamente per {0,8; 1; 1,2} (243 combinazioni, scartate quelle con
   soglia verde ≥ soglia rossa); per ciascuna S4 ricalcolato; differenza MPPM S2−S4 positiva in almeno 2/3 delle combinazioni valide.
6. Fuori campione 1996-2006 (vincolante sul segno): VIX3M non esiste; proxy dichiarato diverso (misura il livello, non la struttura):
   rapporto = VIX / mediana mobile 252 sedute del VIX, stesse soglie. Differenza MPPM S2−S4 ≥ 0.
7. Holdout (ultime 504 sedute): differenza MPPM S2−S4 ≥ 0.
Se anche uno solo fallisce: SPENTO, il semaforo non entra nel menu.

## Informativi (non decidono)
- Stato del semaforo prima di: ott-2008, ago-2011, ago-2015, feb-2018, feb/mar-2020, 2022.
- Drawdown e CVaR anche su dati giornalieri; peso dei 3 mesi migliori; risultato escludendo 2008-09.
- H2 (finestra dopo il picco: primo giorno con VIX/VIX3M < 0,95 dopo un episodio > 1, episodi distanti ≥ 63 sedute): rendimento PUT a 21 e 63
  sedute vs media incondizionata. Se nessun episodio nell'holdout: "non valutabile".

## Limiti dichiarati
Put ATM (non put spread delta 0,15); solo USA; un retail italiano spesso non accede alle opzioni SPX; prezzo di vendita reale diverso dal VWAP
dell'indice; nessun BXM gratuito; tassazione semplificata.

## Comunicazione (se mai fosse positivo)
Prima frase: "vende un'assicurazione contro i crolli". Peggior mese e peggior giorno in EUR netti. Cosa sarebbe successo a marzo 2020.
Confronto con il semplice 65/35. "Simulazione storica, non replicata dal vivo".
