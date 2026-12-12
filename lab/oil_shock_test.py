"""Test preregistrato: momentum al contrario dopo le discese, per tipo (PREREG_SHOCK_PETROLIO.md).

Lancio: python -m lab.oil_shock_test   → lab/oil_shock_risultati.json
"""
import json
import os

import numpy as np
import pandas as pd

TAGLIO = "2026-12-11"


def scarica():
    import yfinance as yf
    out = {}
    for k, t in {"spx": "^GSPC", "mib": "FTSEMIB.MI", "wti": "CL=F"}.items():
        c = yf.download(t, start="2000-01-01", end="2026-12-12", progress=False, auto_adjust=False)["Close"]
        c = c.iloc[:, 0] if isinstance(c, pd.DataFrame) else c
        out[k] = c.dropna()
    return out


def eventi(cond, idx, gap=21):
    ev, ultimo = [], None
    for t in idx[cond.reindex(idx).fillna(False).values]:
        p = idx.get_loc(t)
        if ultimo is None or p - ultimo >= gap:
            ev.append(t)
            ultimo = p
        # dentro il gruppo: non si aggiorna l'ultimo, il gruppo resta ancorato al primo giorno
    return ev


def bh(pvals, q=0.10):
    p = np.array(pvals)
    order = np.argsort(p)
    m = len(p)
    soglia = np.zeros(m, dtype=bool)
    kmax = -1
    for r, i in enumerate(order, 1):
        if p[i] <= q * r / m:
            kmax = r
    for r, i in enumerate(order, 1):
        soglia[i] = r <= kmax
    return soglia.tolist()


def analizza(px, ev, h, taglio_hold):
    """Eccessi a h sedute, ingresso alla chiusura t+1."""
    lp = np.log(px)
    fw = (lp.shift(-(h + 1)) - lp.shift(-1)).dropna()  # da t+1 a t+1+h
    base = fw[fw.index < taglio_hold]
    mu = base.mean()
    pre = [t for t in ev if t < taglio_hold and t in fw.index]
    post = [t for t in ev if t >= taglio_hold and t in fw.index]
    x = fw.loc[pre] - mu
    n = len(x)
    t = float(x.mean() / (x.std(ddof=1) / np.sqrt(n))) if n > 2 else float("nan")
    from math import erf, sqrt
    p = 1 - 0.5 * (1 + erf(t / sqrt(2))) if n > 2 else 1.0  # unilaterale, approssimazione normale
    return {"n": n, "eccesso_medio_%": round(float(np.expm1(x.mean())) * 100, 2) if n else None,
            "rend_medio_%": round(float(np.expm1(fw.loc[pre].mean())) * 100, 2) if n else None,
            "incond_%": round(float(np.expm1(mu)) * 100, 2), "t": round(t, 2), "p": round(p, 4),
            "peggiore_%": round(float(np.expm1(fw.loc[pre].min())) * 100, 1) if n else None,
            "quota_positivi": round(float((fw.loc[pre] > 0).mean()), 2) if n else None,
            "holdout_n": len(post), "holdout_eccesso_%": round(float(np.expm1((fw.loc[post] - mu).mean())) * 100, 2) if post else None}


def main():
    s = scarica()
    idx = s["spx"].index.intersection(s["wti"].index)
    spx = s["spx"].reindex(idx)
    wti = s["wti"].reindex(idx).where(lambda v: v > 0)
    r5 = spx / spx.shift(5) - 1
    o5 = wti / wti.shift(5) - 1
    taglio_hold = idx[-504]
    mib = s["mib"]
    res = {"periodo": [str(idx[0].date()), str(idx[-1].date())], "holdout_da": str(taglio_hold.date())}

    def tipi(eq, oil):
        return {"A_hormuz": (r5 <= eq) & (o5 >= oil), "B_paura_crescita": (r5 <= eq) & (o5 <= -oil), "C_tutte": (r5 <= eq)}

    prim = {}
    pv, chiavi = [], []
    for nome, cond in tipi(-0.03, 0.05).items():
        ev = eventi(cond, idx)
        prim[nome] = {"date_eventi": [str(t.date()) for t in ev]}
        for h in (21, 63):
            a = analizza(spx, ev, h, taglio_hold)
            prim[nome][f"spx_h{h}"] = a
            pv.append(a["p"])
            chiavi.append((nome, h))
        prim[nome]["mib_h21"] = analizza(mib, [t for t in ev if t in mib.index], 21, taglio_hold)
        if nome == "A_hormuz":
            prim[nome]["wti_h21"] = analizza(wti.dropna(), ev, 21, taglio_hold)
            prim[nome]["wti_h63"] = analizza(wti.dropna(), ev, 63, taglio_hold)
    sig = bh(pv)
    for (nome, h), ok in zip(chiavi, sig):
        prim[nome][f"spx_h{h}"]["BH_significativo"] = bool(ok)

    sens = {}
    for (eq, oil) in ((-0.02, 0.03), (-0.04, 0.08)):
        for nome, cond in tipi(eq, oil).items():
            ev = eventi(cond, idx)
            a = analizza(spx, ev, 21, taglio_hold)
            sens[f"{nome}_{eq}_{oil}"] = {"n": a["n"], "eccesso_%": a["eccesso_medio_%"], "t": a["t"]}
    res["sensibilita_h21"] = sens

    esiti = {}
    for nome in prim:
        a = prim[nome]["spx_h21"]
        m = prim[nome]["mib_h21"]
        segno = np.sign(a["eccesso_medio_%"] or 0)
        c = {
            "1_eventi>=12": a["n"] >= 12,
            "2_t>=2_BH": bool(a["t"] >= 2 and a["BH_significativo"]),
            "3_mib_stesso_segno": bool(m["eccesso_medio_%"] is not None and np.sign(m["eccesso_medio_%"]) == segno),
            "4_holdout": "non valutabile" if a["holdout_n"] == 0 else bool(np.sign(a["holdout_eccesso_%"]) == segno),
            "5_sensibilita": all(np.sign(v["eccesso_%"] or 0) == segno for k, v in sens.items() if k.startswith(nome)),
        }
        esiti[nome] = {"criteri": c, "esito": "ACCESO" if all(v is True for v in c.values()) else "SPENTO"}
    res["primari"] = prim
    res["esiti"] = esiti
    res["oggi"] = {"data": str(idx[-1].date()), "spx_5g_%": round(float(r5.iloc[-1]) * 100, 2), "wti_5g_%": round(float(o5.iloc[-1]) * 100, 2),
                   "spx_21g_%": round(float(spx.iloc[-1] / spx.iloc[-22] - 1) * 100, 2)}
    with open(os.path.join(os.path.dirname(__file__), "oil_shock_risultati.json"), "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    sint = {n: {"esito": esiti[n]["esito"], "criteri": esiti[n]["criteri"],
                "spx_h21": {k: prim[n]["spx_h21"][k] for k in ("n", "eccesso_medio_%", "t", "BH_significativo", "peggiore_%", "quota_positivi", "holdout_n", "holdout_eccesso_%")},
                "spx_h63": {k: prim[n]["spx_h63"][k] for k in ("n", "eccesso_medio_%", "t")},
                "mib_h21": {k: prim[n]["mib_h21"][k] for k in ("n", "eccesso_medio_%", "t")}} for n in prim}
    print(json.dumps({"oggi": res["oggi"], "esiti": sint, "sensibilita": sens,
                      "wti_dopo_A": {h: prim["A_hormuz"][f"wti_h{h}"] for h in (21, 63)}}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
