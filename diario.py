"""Diario delle decisioni (CFA III: valutazione dei risultati; finanza comportamentale).

- Ogni decisione si registra PRIMA dell'esecuzione in privato/diario.jsonl (fuori dal repository).
- Non modificabile: ogni riga contiene l'impronta SHA-256 della riga precedente; `verifica()` segnala
  qualsiasi modifica o cancellazione a posteriori.
- Domanda obbligatoria contro l'ancoraggio: "lo comprerei se non avessi mai avuto questa posizione?".
- Risultato del portafoglio "paper" contro l'ETF globale ACWI: rendimento, tracking error,
  information ratio; scomposizione di Brinson (allocazione, selezione, interazione).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

PERCORSO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "privato", "diario.jsonl")
BENCHMARK = "ACWI"
AZIONI = ("compra", "vendi", "tieni")


def _hash(testo: str) -> str:
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def _righe(percorso=PERCORSO) -> list[dict]:
    if not os.path.exists(percorso):
        return []
    with open(percorso, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def aggiungi(ticker: str, azione: str, peso: float, motivo: str, comprerei_da_zero: bool,
             prezzo: float | None = None, percorso=PERCORSO, quando: str | None = None) -> dict:
    """Registra una decisione. peso = quota del portafoglio paper dopo la decisione (0-1)."""
    if azione not in AZIONI:
        raise ValueError(f"azione deve essere una di {AZIONI}")
    if azione == "compra" and not comprerei_da_zero:
        raise ValueError("Acquisto bloccato: hai risposto che non lo compreresti partendo da zero (ancoraggio).")
    righe = _righe(percorso)
    prec = righe[-1]["impronta"] if righe else "0" * 64
    voce = dict(quando=quando or datetime.now(timezone.utc).isoformat(timespec="seconds"), ticker=ticker.upper(),
                azione=azione, peso=float(peso), prezzo=prezzo, motivo=motivo, comprerei_da_zero=bool(comprerei_da_zero),
                precedente=prec)
    voce["impronta"] = _hash(json.dumps(voce, sort_keys=True, ensure_ascii=False))
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "a", encoding="utf-8") as f:
        f.write(json.dumps(voce, ensure_ascii=False) + "\n")
    return voce


def verifica(percorso=PERCORSO) -> tuple[bool, str]:
    prec = "0" * 64
    for i, v in enumerate(_righe(percorso), 1):
        imp = v.get("impronta")
        corpo = {k: x for k, x in v.items() if k != "impronta"}
        if v.get("precedente") != prec or _hash(json.dumps(corpo, sort_keys=True, ensure_ascii=False)) != imp:
            return False, f"riga {i} modificata o catena interrotta"
        prec = imp
    return True, "integro"


def pesi_nel_tempo(righe: list[dict], date: pd.DatetimeIndex) -> pd.DataFrame:
    """Pesi del portafoglio paper a ogni data (l'ultima decisione per titolo vale fino alla successiva)."""
    w = pd.DataFrame(0.0, index=date, columns=sorted({r["ticker"] for r in righe}))
    for r in sorted(righe, key=lambda x: x["quando"]):
        d = pd.Timestamp(r["quando"][:10])
        w.loc[w.index > d, r["ticker"]] = 0.0 if r["azione"] == "vendi" else r["peso"]
    return w


def risultato(prezzi: pd.DataFrame, pesi: pd.DataFrame, bench: pd.Series) -> dict:
    """Rendimento cumulato, contro benchmark, tracking error e information ratio (annualizzati)."""
    r = prezzi.pct_change().fillna(0)
    liquidita = (1 - pesi.sum(axis=1)).clip(lower=0)
    rp = (pesi.shift(1).fillna(0) * r[pesi.columns]).sum(axis=1) + liquidita.shift(1).fillna(1) * 0.0
    rb = bench.pct_change().fillna(0)
    att = rp - rb
    te = att.std() * np.sqrt(252)
    return dict(rendimento=float((1 + rp).prod() - 1), benchmark=float((1 + rb).prod() - 1),
                eccesso=float((1 + rp).prod() - (1 + rb).prod()), tracking_error=float(te),
                information_ratio=float(att.mean() * 252 / te) if te > 0 else float("nan"), sedute=len(rp))


def brinson(wp: pd.Series, rp: pd.Series, wb: pd.Series, rb: pd.Series) -> pd.DataFrame:
    """Brinson-Fachler per segmento: allocazione (wp-wb)(rb_i-Rb), selezione wb(rp-rb), interazione (wp-wb)(rp-rb)."""
    idx = wp.index.union(wb.index)
    wp, rp, wb, rb = (s.reindex(idx).fillna(0) for s in (wp, rp, wb, rb))
    Rb = (wb * rb).sum()
    out = pd.DataFrame({"allocazione": (wp - wb) * (rb - Rb), "selezione": wb * (rp - rb),
                        "interazione": (wp - wb) * (rp - rb)})
    out.loc["totale"] = out.sum()
    return out


if __name__ == "__main__":
    ok, msg = verifica()
    print("Diario:", PERCORSO, "→", msg, f"({len(_righe())} decisioni)")
