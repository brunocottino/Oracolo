"""Registro delle prove: controllo dei falsi positivi sull'INSIEME del progetto.

Ogni test di Oracolo è una prova in più: una correzione fatta solo dentro il singolo
test (BH per test) sottostima il rischio di data snooping (CFA II, metodi quantitativi:
backtest; Harvey-Liu-Zhu 2016, soglia t ≥ 3).

Regola di promozione (da ora per ogni segnale nuovo):
  1. |t| ≥ 3 nel verso atteso, oppure supera Benjamini-Yekutieli globale (q = 0,10);
  2. stesso segno fuori campione (holdout o indici mai usati);
  3. annotato qui PRIMA di entrare nell'app.

Lancio: python -m lab.registro  → stampa la tabella e scrive REGISTRO_PROVE.md (sezione automatica).
"""
from __future__ import annotations

import math
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV2000 = os.path.join(ROOT, "NOTE_2000_prove.csv")

# Famiglie di prove: (nome, file, numero di prove, risultati principali con t e fuori campione)
# I conteggi sono quelli dichiarati nelle pre-registrazioni o ricostruiti dai risultati.
FAMIGLIE = [
    ("Banco panel azioni e indici", "NOTE_RISULTATI.md", 24, []),
    ("IFC fragilità (asimmetria futura)", "PREREG_IFC.md", 3, [("IFC → NCSKEW", 6.11, True)]),
    ("Oracolo v1 / IPB titoli", "PREREG_ORACOLO.md", 4, [("Oracolo COMPRA 21 sedute", 3.64, False)]),
    ("ETF e classi di attivo", "PREREG_ETF.md", 8, []),
    ("Orizzonti 45/90 gg", "PREREG_ORIZZONTI.md", 30, [("Oracolo azioni 90 gg", 1.91, None)]),
    ("Anomalie calo/rialzo", "PREREG_ANOMALIE.md", 16, [("Indici dopo calo 90 gg", 1.76, None)]),
    ("Insider Form 4", "PREREG_INSIDER.md", 4, [("Grappolo insider 90 gg", 2.49, False)]),
    ("Macro stile NDR", "PREREG_MACRO.md", 10, []),
    ("Scenari quantili", "PREREG_SCENARI.md", 8, []),
    ("Multi-fattore S&P 500", "PREREG_MULTIFATTORE.md", 10, [("Bassa volatilità 90 gg", -1.81, None)]),
    ("RSI", "PREREG_RSI.md", 80, [("Indici RSI14<30, 21 sedute", 3.08, True),
                                  ("S&P 500 RSI14>70, 5 sedute (VENDI)", -3.11, True)]),
    ("Indice di Panico (indici nuovi)", "PREREG_PANICO.md", 3, [("Panico ≥2 voti, 21 sedute", 2.87, True)]),
    ("Panico su azioni", "PREREG_PANICO_AZIONI.md", 3, []),
    ("Scala del punteggio", "PREREG_SCORE.md", 2, []),
    ("Semaforo di volatilità (griglia)", "PREREG_VOLATILITA.md", 250, [("Vendere vol dopo il picco (H2)", 2.19, None)]),
    ("Discese per tipo", "PREREG_SHOCK_PETROLIO.md", 6, [("Tipo B paura di crescita", 1.41, None)]),
    ("Ribilanciamento (manutenzione, non timing)", "PREREG_RIBILANCIAMENTO.md", 4, []),
]


def p_da_t(t: float) -> float:
    """p bilaterale da t (normale: i t sono di Newey-West su campioni grandi)."""
    return math.erfc(abs(t) / math.sqrt(2))


def bh_soglia(p: np.ndarray, q: float = 0.10, dipendenza: bool = False) -> float:
    """Soglia di Benjamini-Hochberg (o Benjamini-Yekutieli se dipendenza=True)."""
    m = len(p)
    c = sum(1.0 / i for i in range(1, m + 1)) if dipendenza else 1.0
    ps = np.sort(p)
    ok = ps <= (np.arange(1, m + 1) * q / (m * c))
    return float(ps[np.where(ok)[0].max()]) if ok.any() else 0.0


def costruisci() -> tuple[pd.DataFrame, dict]:
    righe = []
    for fam, fonte, n, risultati in FAMIGLIE:
        for nome, t, fuori in risultati:
            righe.append(dict(famiglia=fam, fonte=fonte, prova=nome, t=t, fuori_campione=fuori))
    d = pd.DataFrame(righe)
    # p di tutte le prove: quelle note con il loro t, le altre (non riportate) prudenzialmente p = 0,5
    n_tot = sum(f[2] for f in FAMIGLIE)
    p_noti = [p_da_t(t) for t in d.t]
    p_altri = [0.5] * (n_tot - len(p_noti))
    p2000 = []
    if os.path.exists(CSV2000):
        c = pd.read_csv(CSV2000)
        p2000 = list(c["p"].astype(float))
    tutti = np.array(p_noti + p_altri + p2000)
    info = dict(prove_totali=len(tutti), prove_2000=len(p2000),
                soglia_bh=bh_soglia(tutti, 0.10), soglia_by=bh_soglia(tutti, 0.10, dipendenza=True),
                soglia_bonferroni=0.10 / len(tutti))
    d["p"] = [p_da_t(t) for t in d.t]
    d["bh_globale"] = d.p <= info["soglia_bh"]
    d["by_globale"] = d.p <= info["soglia_by"]
    d["t3"] = d.t.abs() >= 3
    d["promosso"] = (d.t3 | d.by_globale) & (d.fuori_campione == True)  # noqa: E712
    return d, info


def tabella_md(d: pd.DataFrame, info: dict) -> str:
    out = [f"Prove totali: **{info['prove_totali']}** (di cui {info['prove_2000']} della ricerca a 2000 prove). "
           f"Soglia p globale: BH {info['soglia_bh']:.2e}, BY {info['soglia_by']:.2e}, Bonferroni {info['soglia_bonferroni']:.1e}.",
           "", "| Prova | t | BH globale | BY globale | t ≥ 3 | Fuori campione | Esito |", "|---|---|---|---|---|---|---|"]
    for r in d.sort_values("t", key=abs, ascending=False).itertuples():
        fc = {True: "sì", False: "no", None: "n.d."}.get(r.fuori_campione, "n.d.")
        esito = "**promosso**" if r.promosso else ("candidato" if (r.t3 or r.bh_globale) else "no")
        out.append(f"| {r.prova} | {r.t:+.2f} | {'sì' if r.bh_globale else 'no'} | {'sì' if r.by_globale else 'no'} | "
                   f"{'sì' if r.t3 else 'no'} | {fc} | {esito} |")
    return "\n".join(out)


if __name__ == "__main__":
    d, info = costruisci()
    print(info)
    print(d[["prova", "t", "p", "bh_globale", "by_globale", "t3", "fuori_campione", "promosso"]].to_string(index=False))
    print()
    print(tabella_md(d, info))
