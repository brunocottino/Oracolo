# Preregistrazione: momentum al contrario dopo le discese, per tipo di discesa (2026-12-12)

Congelata PRIMA di eseguire il test. Script: `lab/oil_shock_test.py`. Esito: `NOTE_RISULTATI.md`.

## Domanda
Dopo una discesa dell'azionario, comprare (momentum al contrario) rende più della media? E conta il TIPO di discesa?
- Tipo A "Hormuz": azioni giù e petrolio su (shock di offerta, geopolitico).
- Tipo B "paura di crescita": azioni giù e petrolio giù (il tipo in corso a dicembre 2026).
- Tipo C: tutte le discese.

## Dati (Yahoo, gratuiti, classe A)
^GSPC (S&P 500, mercato principale), FTSEMIB.MI (secondo mercato), CL=F (WTI, dal 2000; prezzi ≤ 0 di aprile 2020 → rendimenti esclusi).
Periodo: 2000-08 → taglio 2026-12-11. Holdout: ultime 504 sedute, solo interruttore.

## Definizioni (soglie congelate)
- Discesa: rendimento S&P a 5 sedute ≤ −3% alla chiusura t.
- Tipo A: e WTI a 5 sedute ≥ +5%. Tipo B: e WTI a 5 sedute ≤ −5%. Tipo C: qualunque WTI.
- Eventi indipendenti: primo giorno del gruppo, almeno 21 sedute dal precedente evento dello stesso tipo.
- Ingresso alla chiusura t+1 (nessun look-ahead). Rendimento futuro a h = 21 e 63 sedute.
- Eccesso = rendimento dopo l'evento − media incondizionata dei rendimenti a h sedute nello stesso campione (pre-holdout).
- t = media degli eccessi / (dev. std / √n), sugli eventi indipendenti.

## Criterio di successo (per tipo)
1. Almeno 12 eventi indipendenti pre-holdout.
2. S&P, h = 21: t ≥ 2 e significativo con Benjamini-Hochberg (q = 0,10) sui 6 test primari (3 tipi × 2 orizzonti, S&P).
3. FTSE MIB, h = 21 (stesse date evento): eccesso dello stesso segno.
4. Holdout: segno non invertito; se nessun evento, "non valutabile" (non "superato").
5. Sensibilità (soglie −2%/±3% e −4%/±8%): segno non invertito.
Altrimenti: SPENTO per quel tipo.

## Informativi
- Inversione del petrolio dopo il tipo A (WTI a 21 e 63 sedute vs media).
- Peggior rendimento a 21 sedute dopo l'evento (rischio di comprare troppo presto).
- Stato attuale al 2026-12-11.

## Limiti
Pochi eventi del tipo A; il tipo C si sovrappone all'Indice di Panico già validato (non è una scoperta nuova).
