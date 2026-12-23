"""Test pre-registrato: ribilanciamento a calendario contro bande (PREREG_RIBILANCIAMENTO.md).

Lancio: python -m lab.rebalance_test   → stampa la tabella e scrive lab/rebalance_risultati.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import config

PORTAFOGLI = {"P1 60/40": {"SPY": 0.60, "IEF": 0.40}, "P2 50/30/20": {"SPY": 0.50, "IEF": 0.30, "GLD": 0.20}}
TASSA = {"SPY": 0.26, "GLD": 0.26, "IEF": 0.125}
REGOLE = ["R0 mai", "R1 mensile", "R2 trimestrale", "R3 annuale", "R4 bande ±5 pt", "R5 bande ±20% rel."]
HOLDOUT = 504


def da_ribilanciare(regola: str, data: pd.Timestamp, w: pd.Series, obiettivo: pd.Series) -> bool:
    if regola.startswith("R0"):
        return False
    if regola.startswith("R1"):
        return True
    if regola.startswith("R2"):
        return data.month in (3, 6, 9, 12)
    if regola.startswith("R3"):
        return data.month == 12
    if regola.startswith("R4"):
        return bool(((w - obiettivo).abs() > 0.05).any())
    if regola.startswith("R5"):
        return bool(((w - obiettivo).abs() > 0.20 * obiettivo).any())
    raise ValueError(regola)


def simula(px: pd.DataFrame, obiettivo: dict, regola: str, costo: float) -> dict:
    """px: prezzi di fine mese (rendimento totale). Costo per lato sul controvalore scambiato."""
    ob = pd.Series(obiettivo)
    tick = list(ob.index)
    q = 100 * ob / px.iloc[0][tick] * (1 - costo)      # quote iniziali (100 di patrimonio, costo d'ingresso)
    carico = px.iloc[0][tick].copy()                   # prezzo di carico medio
    costi = tasse = 0.0
    n_rib = 0
    valori, scost = [], []
    for d, p in px.iloc[1:].iterrows():
        p = p[tick]
        val = q * p
        V = val.sum()
        w = val / V
        scost.append(float((w - ob).abs().sum() / 2))
        if da_ribilanciare(regola, d, w, ob):
            target = ob * V
            delta = target - val
            vend = (-delta).clip(lower=0)
            plus = (vend / p) * (p - carico)
            t = float((plus.clip(lower=0) * pd.Series(TASSA)[tick]).sum())   # minus non compensano
            c = float(delta.abs().sum() * costo)
            Vn = V - t - c
            nuovo = ob * Vn
            acquisti = (nuovo - val).clip(lower=0)
            q_new = nuovo / p
            # carico medio: le quote comprate entrano al prezzo di oggi
            carico = np.where(acquisti > 0, (q * carico + (acquisti / p) * p) / (q + acquisti / p), carico)
            carico = pd.Series(carico, index=tick)
            q = q_new
            costi += c
            tasse += t
            n_rib += 1
        valori.append((d, float((q * p).sum())))
    serie = pd.Series(dict(valori))
    # liquidazione finale: tassa sulle plusvalenze latenti e costo di uscita
    p = px.iloc[-1][tick]
    latenti = float(((q * (p - carico)).clip(lower=0) * pd.Series(TASSA)[tick]).sum())
    finale = serie.iloc[-1] - latenti - serie.iloc[-1] * costo
    anni = (px.index[-1] - px.index[0]).days / 365.25
    r = serie.pct_change().dropna()
    dd = float((serie / serie.cummax() - 1).min())
    return dict(cagr=((finale / 100) ** (1 / anni) - 1) * 100, vol=float(r.std() * np.sqrt(12) * 100), max_dd=dd * 100,
                scostamento=float(np.mean(scost) * 100), ribilanciamenti=n_rib, costi=costi, tasse=tasse + latenti,
                finale=finale)


def prezzi_mensili(tickers):
    import data
    out = {}
    for t in tickers:
        h, _ = data.get_history(t)
        out[t] = h["adj"] if "adj" in h else h["close"]
    return pd.DataFrame(out).dropna()


def esegui():
    costo_base = config.COSTS["commission"] + config.COSTS["half_spread"]
    ris = {}
    for nome, ob in PORTAFOGLI.items():
        gior = prezzi_mensili(list(ob))
        px = gior.resample("ME").last()
        hold = gior.index[-HOLDOUT]
        for scen, costo in [("base", costo_base), ("decisivo", 2 * costo_base)]:
            for regola in REGOLE:
                tutto = simula(px, ob, regola, costo)
                ho = simula(px[px.index >= hold], ob, regola, costo)
                ris[f"{nome}|{scen}|{regola}"] = dict(**{k: round(v, 3) for k, v in tutto.items()},
                                                     cagr_holdout=round(ho["cagr"], 3))
    return ris


def giudica(ris):
    esito = {}
    for regola in ["R4 bande ±5 pt", "R5 bande ±20% rel."]:
        ok = True
        for nome in PORTAFOGLI:
            b = ris[f"{nome}|decisivo|{regola}"]
            a = ris[f"{nome}|decisivo|R3 annuale"]
            c1 = b["cagr"] >= a["cagr"]
            c2 = b["scostamento"] <= a["scostamento"] + 1
            c3 = (b["cagr_holdout"] - a["cagr_holdout"]) >= 0 if c1 else True
            ok &= c1 and c2 and c3
        esito[regola] = "MIGLIORE" if ok else "non migliore"
    return esito


if __name__ == "__main__":
    import db
    db.init()
    ris = esegui()
    for k, v in ris.items():
        print(k, v)
    esito = giudica(ris)
    print(esito)
    with open(os.path.join(os.path.dirname(__file__), "rebalance_risultati.json"), "w") as f:
        json.dump(dict(risultati=ris, esito=esito), f, indent=1, ensure_ascii=False)
