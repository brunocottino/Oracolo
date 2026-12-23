# Registro delle prove (controllo dei falsi positivi sull'intero progetto)

Perché: ogni test aggiunge una possibilità di trovare un falso positivo. La correzione dentro il singolo test
non basta (CFA II, backtest e data snooping; Harvey-Liu-Zhu 2016: soglia t ≥ 3). Script: `python -m lab.registro`.

## Regola di promozione (vale da oggi, 23/12/2026)
Un segnale entra o resta nell'app come **validato** solo se:
1. |t| ≥ 3 nel verso atteso **oppure** supera Benjamini-Yekutieli globale (q = 0,10, valida con prove dipendenti);
2. ha lo stesso segno fuori campione (holdout o universo mai usato);
3. è stato aggiunto a `lab/registro.py` **prima** del test.
Altrimenti è **candidato**: si mostra come informazione e si verifica solo sui dati futuri.
Le prove non riportate con il loro t contano con p = 0,5 (prudenza: allargano il denominatore).

## Esito al 23/12/2026
Prove totali: **2451** (di cui 1990 della ricerca a 2000 prove). Soglia p globale: BH 7.63e-03, BY 2.47e-04, Bonferroni 4.1e-05.

| Prova | t | BH globale | BY globale | t ≥ 3 | Fuori campione | Esito |
|---|---|---|---|---|---|---|
| IFC → NCSKEW | +6.11 | sì | sì | sì | sì | **promosso** |
| Oracolo COMPRA 21 sedute | +3.64 | sì | no | sì | no | candidato |
| S&P 500 RSI14>70, 5 sedute (VENDI) | -3.11 | sì | no | sì | sì | **promosso** |
| Indici RSI14<30, 21 sedute | +3.08 | sì | no | sì | sì | **promosso** |
| Panico ≥2 voti, 21 sedute | +2.87 | sì | no | no | sì | candidato |
| Grappolo insider 90 gg | +2.49 | no | no | no | no | no |
| Vendere vol dopo il picco (H2) | +2.19 | no | no | no | n.d. | no |
| Oracolo azioni 90 gg | +1.91 | no | no | no | n.d. | no |
| Bassa volatilità 90 gg | -1.81 | no | no | no | n.d. | no |
| Indici dopo calo 90 gg | +1.76 | no | no | no | n.d. | no |
| Tipo B paura di crescita | +1.41 | no | no | no | n.d. | no |

## Lettura
- **RSI14 < 30 sugli indici** (t 3,08) e **RSI14 > 70 sull'S&P 500** (t −3,11): restano validati, ma solo per un soffio.
  Non superano Benjamini-Yekutieli globale: con 2.451 prove servirebbe t ≈ 3,7.
- **Indice di Panico** (t 2,87): fuori campione su indici nuovi è positivo, ma sotto t 3 → **candidato**.
  Contiene il voto RSI < 30, quindi non è una seconda prova indipendente: è lo stesso effetto ("paura alta sugli indici").
  Nell'app resta come informazione, con la verifica sui dati futuri nel registro mensile.
- **IFC**: robusto (t 6,1, superato anche con Bonferroni), ma prevede l'asimmetria, non la direzione dei prezzi.
- **Oracolo v1 COMPRA** (t 3,64): forte nel passato lungo, nullo dal 2013 → non promosso.
- Tutto il resto: nessuna prova vicina alla soglia. Ricerca di timing chiusa: nessun nuovo test di timing.
