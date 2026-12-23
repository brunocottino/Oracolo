"""Prove di stress e rischio di coda di un portafoglio (CFA III, gestione del rischio).

- Scenari storici: rendimento effettivo di ogni titolo nella finestra (se il titolo non esisteva,
  si usa il suo beta verso l'S&P 500 × il calo dell'S&P 500).
- Scenari ipotetici a fattori: beta di ogni titolo verso 5 fattori (azioni, tassi, petrolio, dollaro,
  semiconduttori) stimati sui rendimenti settimanali degli ultimi 3 anni, moltiplicati per lo shock.
- VaR e CVaR (expected shortfall) storici al 95% su orizzonte mensile.
Nessun dato personale: il portafoglio è un input {ticker: peso}.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

STORICI = {
    "Crisi 2008 (ott 2007 → mar 2009)": ("2007-10-09", "2009-03-09"),
    "Covid (feb → mar 2020)": ("2020-02-19", "2020-03-23"),
    "Tassi 2022 (gen → ott 2022)": ("2022-01-03", "2022-10-12"),
    "Agosto 2024 (carry trade yen)": ("2024-07-16", "2024-08-05"),
}

FATTORI = {"azioni": "SPY", "tassi": "IEF", "petrolio": "USO", "dollaro": "UUP", "chip": "SOXX"}

# shock in rendimento del fattore (proxy ETF); tassi: IEF −4% ≈ +50 punti base sul decennale
IPOTETICI = {
    "Hormuz chiuso (petrolio +30%)": {"petrolio": 0.30, "azioni": -0.08, "tassi": -0.03, "dollaro": 0.03, "chip": -0.12},
    "Divieto chip verso la Cina": {"chip": -0.25, "azioni": -0.06},
    "Tassi +100 punti base": {"tassi": -0.08, "azioni": -0.07, "dollaro": 0.02},
    "Dollaro +10%": {"dollaro": 0.10, "azioni": -0.03},
    "Recessione (azioni −25%)": {"azioni": -0.25, "tassi": 0.06, "petrolio": -0.30, "chip": -0.35},
}


def _prezzi(tickers):
    import data
    out = {}
    for t in tickers:
        try:
            h, _ = data.get_history(t)
            out[t] = h["adj"] if "adj" in h else h["close"]
        except Exception:
            continue
    return pd.DataFrame(out).sort_index().ffill()


def beta_fattori(px: pd.DataFrame, tickers: list, anni: int = 3) -> pd.DataFrame:
    r = np.log(px.resample("W-FRI").last()).diff().dropna(how="all").iloc[-52 * anni:]
    F = r[list(FATTORI.values())].dropna()
    X = np.column_stack([np.ones(len(F)), F.values])
    righe = {}
    for t in tickers:
        y = r[t].reindex(F.index)
        ok = y.notna().values
        if ok.sum() < 52:
            righe[t] = {k: (1.0 if k == "azioni" else 0.0) for k in FATTORI}
            continue
        b = np.linalg.lstsq(X[ok], y.values[ok], rcond=None)[0][1:]
        righe[t] = dict(zip(FATTORI, b))
    return pd.DataFrame(righe).T


def storici(px: pd.DataFrame, pesi: dict) -> pd.Series:
    sp = px[FATTORI["azioni"]]
    out = {}
    for nome, (a, b) in STORICI.items():
        tot = 0.0
        sp_r = sp.asof(pd.Timestamp(b)) / sp.asof(pd.Timestamp(a)) - 1
        for t, w in pesi.items():
            s = px[t].dropna()
            if len(s) and s.index[0] <= pd.Timestamp(a):
                r = s.asof(pd.Timestamp(b)) / s.asof(pd.Timestamp(a)) - 1
            else:   # non esisteva: beta verso l'S&P 500
                rr = np.log(px[[t, FATTORI["azioni"]]].resample("W-FRI").last()).diff().dropna()
                beta = rr.cov().iloc[0, 1] / rr.iloc[:, 1].var() if len(rr) > 52 else 1.0
                r = beta * sp_r
            tot += w * r
        out[nome] = tot * 100
    return pd.Series(out)


def ipotetici(betas: pd.DataFrame, pesi: dict) -> pd.Series:
    out = {}
    for nome, shock in IPOTETICI.items():
        tot = 0.0
        for t, w in pesi.items():
            tot += w * sum(betas.loc[t, k] * v for k, v in shock.items())
        out[nome] = tot * 100
    return pd.Series(out)


def var_cvar(px: pd.DataFrame, pesi: dict, livello: float = 0.95) -> dict:
    m = px[list(pesi)].resample("ME").last().pct_change().dropna()
    port = m @ pd.Series(pesi)
    q = np.quantile(port, 1 - livello)
    return dict(var=float(-q * 100), cvar=float(-port[port <= q].mean() * 100), mesi=len(port),
                peggior_mese=float(port.min() * 100))


def rapporto(pesi: dict) -> dict:
    tickers = list(pesi)
    px = _prezzi(sorted(set(tickers) | set(FATTORI.values())))
    pesi = {t: w for t, w in pesi.items() if t in px}
    s = sum(pesi.values())
    pesi = {t: w / s for t, w in pesi.items()}
    betas = beta_fattori(px, list(pesi))
    return dict(storici=storici(px, pesi), ipotetici=ipotetici(betas, pesi), rischio=var_cvar(px, pesi), beta=betas)


if __name__ == "__main__":
    import db
    db.init()
    esempio = {"SPY": 0.45, "IEF": 0.35, "GLD": 0.10, "XLE": 0.10}   # portafoglio tipo, non personale
    r = rapporto(esempio)
    print("Storici (%):\n", r["storici"].round(1).to_string())
    print("Ipotetici (%):\n", r["ipotetici"].round(1).to_string())
    print("Rischio mensile:", {k: round(v, 2) for k, v in r["rischio"].items()})
