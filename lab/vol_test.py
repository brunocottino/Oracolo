"""Test preregistrato del semaforo di volatilità (PREREG_VOLATILITA.md, v1).

Lancio:  python -m lab.vol_test            (scarica i dati e li congela in data/vol_test/)
         python -m lab.vol_test --offline  (riusa i CSV congelati)
Uscita:  lab/vol_test_risultati.json + riepilogo a schermo.
"""
import hashlib
import itertools
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

TAGLIO = "2026-12-09"
CARTELLA = os.path.join(os.path.dirname(__file__), "..", "data", "vol_test")
TICKERS = {"tr": "^SP500TR", "put": "^PUT", "spx": "^GSPC", "vix": "^VIX",
           "vix3m": "^VIX3M", "irx": "^IRX", "eurusd": "EURUSD=X"}
SOGLIE = {"vix_lo": 16.0, "vix_hi": 30.0, "verde": 0.92, "rosso": 1.00, "ivrv": 3.0}
PESI = {"ROSSO": (0.5, 0.0, 0.5), "VERDE": (0.0, 1.0, 0.0), "GIALLO": (1.0, 0.0, 0.0)}  # (tr, put, bill)
SCENARI = {"decisivo": dict(c_put=0.005, c_eq=0.001, fee=0.01, tax=0.26),
           "base": dict(c_put=0.0025, c_eq=0.0005, fee=0.0, tax=0.0)}
INIZIO_VIX3M = pd.Timestamp("2006-07-17")
SEED = 42


# ---------------------------------------------------------------- dati
def scarica(offline=False):
    os.makedirs(CARTELLA, exist_ok=True)
    info = {}
    serie = {}
    for k, t in TICKERS.items():
        f = os.path.join(CARTELLA, f"{k}.csv")
        if not offline:
            import yfinance as yf
            d = yf.download(t, start="1985-01-01", end=(pd.Timestamp(TAGLIO) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                            progress=False, auto_adjust=False)
            c = d["Close"]
            if isinstance(c, pd.DataFrame):
                c = c.iloc[:, 0]
            c = c.dropna()
            c = c[c.index <= TAGLIO]
            c.rename(k).to_csv(f)
        s = pd.read_csv(f, index_col=0, parse_dates=True).iloc[:, 0].astype(float)
        serie[k] = s
        info[k] = {"ticker": t, "righe": int(len(s)), "primo": str(s.index[0].date()), "ultimo": str(s.index[-1].date()),
                   "sha256": hashlib.sha256(open(f, "rb").read()).hexdigest()}
    return serie, info


def tabella(serie):
    base = pd.concat([serie[k] for k in ("tr", "put", "spx", "vix", "irx")], axis=1, join="inner").sort_index()
    buchi = {k: int(base[k].isna().sum()) for k in base}
    base["vix3m"] = serie["vix3m"].reindex(base.index).ffill(limit=1)
    base["eurusd"] = serie["eurusd"].reindex(base.index).ffill(limit=1)
    r = pd.DataFrame(index=base.index)
    r["tr"] = base["tr"].pct_change()
    r["put"] = base["put"].pct_change()
    d = base["irx"].shift(1) / 100.0
    y = 365 * d / (360 - 91 * d)
    giorni = pd.Series(base.index, index=base.index).diff().dt.days
    r["bill"] = y * giorni / 365.0
    lr = np.log(base["spx"]).diff()
    base["rv20"] = lr.rolling(20).std() * np.sqrt(252) * 100
    base["ratio"] = base["vix"] / base["vix3m"]
    vx = serie["vix"]
    base["proxy"] = (vx / vx.rolling(252).median()).reindex(base.index)
    return base, r.iloc[1:], buchi


# ---------------------------------------------------------------- calendario
def date_decisione(idx):
    """Seduta prima del roll (terzo venerdì; se festivo, seduta precedente)."""
    out = []
    mesi = pd.period_range(idx[0], idx[-1], freq="M")
    for m in mesi:
        primo = m.to_timestamp()
        venerdi = [primo + pd.Timedelta(days=i) for i in range(31)
                   if (primo + pd.Timedelta(days=i)).month == primo.month and (primo + pd.Timedelta(days=i)).weekday() == 4]
        if len(venerdi) < 3:
            continue
        roll = venerdi[2]
        pos = idx.searchsorted(roll, side="right") - 1  # ultima seduta <= roll
        if pos < 1:
            continue
        if idx[pos] != roll and idx[pos] < roll:
            pos_roll = pos          # roll festivo: seduta precedente
        else:
            pos_roll = pos
        out.append(idx[pos_roll - 1])
    return pd.DatetimeIndex(sorted(set(out)))


# ---------------------------------------------------------------- stati
def stato(row, s, ratio_col):
    ratio = row[ratio_col]
    if pd.isna(ratio) or pd.isna(row["vix"]) or pd.isna(row["rv20"]):
        return None
    if ratio > s["rosso"]:
        return "ROSSO"
    if s["vix_lo"] <= row["vix"] <= s["vix_hi"] and ratio < s["verde"] and (row["vix"] - row["rv20"]) > s["ivrv"]:
        return "VERDE"
    return "GIALLO"


def stati(base, dec, s, ratio_col="ratio", ritardo=0):
    out = {}
    idx = base.index
    for d in dec:
        p = idx.get_loc(d) - ritardo
        out[d] = stato(base.iloc[p], s, ratio_col)
    return pd.Series(out, dtype=object)


# ---------------------------------------------------------------- simulazione
def simula(r, dec, pesi_per_periodo, sc):
    """pesi_per_periodo: lista di (tr, put, bill) per ogni periodo dec[k]→dec[k+1].
    Restituisce ricchezza giornaliera netta, rendimenti mensili netti e T-bill mensili."""
    R = r[["tr", "put", "bill"]].values
    anni = r.index.year.values
    pos = r.index.searchsorted(dec, side="right")  # prima seduta dopo ogni data di decisione
    fee_g = sc["fee"] / 252.0
    W = 1.0
    w_prev = None
    ricchezza, date, mens, rf_m = [], [], [], []
    anno_corr, W_anno, perdite = None, 1.0, []
    for k in range(len(dec) - 1):
        i0, i1 = pos[k], pos[k + 1]
        w = np.array(pesi_per_periodo[k], dtype=float)
        if w_prev is not None:
            dput = abs(w[1] - w_prev[1])
            spost = (abs(w[0] - w_prev[0]) + abs(w[2] - w_prev[2]) - dput) / 2
            costo = sc["c_put"] * dput + sc["c_eq"] * max(spost, 0.0)
        else:
            costo = 0.0
        W_inizio = W
        W *= (1 - costo)
        rf_acc = 1.0
        for i in range(i0, i1):
            if anno_corr is None:
                anno_corr, W_anno = anni[i], W_inizio
            if anni[i] != anno_corr:
                W, W_anno, perdite = _tassa(W, W_anno, perdite, anno_corr, sc["tax"])
                anno_corr = anni[i]
            W *= (1 + R[i] @ w) * (1 - fee_g)
            rf_acc *= 1 + R[i, 2]
            ricchezza.append(W)
            date.append(r.index[i])
        mens.append(W / W_inizio - 1)
        rf_m.append(rf_acc - 1)
        w_prev = w
    rd = pd.Series(ricchezza, index=pd.DatetimeIndex(date))
    return rd, pd.Series(mens, index=dec[:-1]), pd.Series(rf_m, index=dec[:-1])


def _tassa(W, W0, perdite, anno, aliquota):
    if aliquota <= 0:
        return W, W, perdite
    g = W - W0
    perdite = [(a, x) for a, x in perdite if anno - a < 4]
    if g < 0:
        perdite.append((anno, -g))
        return W, W, perdite
    resid = g
    nuove = []
    for a, x in perdite:
        usa = min(x, resid)
        resid -= usa
        if x - usa > 0:
            nuove.append((a, x - usa))
    tassa = aliquota * resid
    W -= tassa
    return W, W, nuove


# ---------------------------------------------------------------- metriche
def mppm(rm, rf, rho=3):
    x = ((1 + rm.values) / (1 + rf.values)) ** (1 - rho)
    return float(np.log(np.mean(x)) / ((1 - rho) * (1 / 12)))


def cvar(rm, q=0.05):
    n = max(1, int(np.ceil(q * len(rm))))
    return float(np.sort(rm.values)[:n].mean())


def cagr(rm):
    return float(np.prod(1 + rm.values) ** (12 / len(rm)) - 1)


def maxdd(wd):
    return float((wd / wd.cummax() - 1).min())


def sharpe(rm, rf):
    e = rm.values - rf.values
    return float(e.mean() / e.std(ddof=1) * np.sqrt(12))


def sortino(rm, rf):
    e = rm.values - rf.values
    dn = np.sqrt(np.mean(np.minimum(e, 0) ** 2))
    return float(e.mean() / dn * np.sqrt(12)) if dn > 0 else float("nan")


def bootstrap(ra, rb, rf, blocco=12, n=5000, rho=3, seed=SEED):
    rng = np.random.default_rng(seed)
    T = len(ra)
    a, b, f = ra.values, rb.values, rf.values
    p = 1.0 / blocco
    diffs = np.empty(n)
    for i in range(n):
        idx = np.empty(T, dtype=int)
        idx[0] = rng.integers(T)
        nuovo = rng.random(T) < p
        salti = rng.integers(T, size=T)
        for t in range(1, T):
            idx[t] = salti[t] if nuovo[t] else (idx[t - 1] + 1) % T
        xa = np.mean(((1 + a[idx]) / (1 + f[idx])) ** (1 - rho))
        xb = np.mean(((1 + b[idx]) / (1 + f[idx])) ** (1 - rho))
        diffs[i] = (np.log(xa) - np.log(xb)) / ((1 - rho) / 12)
    return float(np.mean(diffs <= 0))


# ---------------------------------------------------------------- motore
def esegui_strategie(base, r, dec, st, sc, solo=None):
    """Restituisce dict nome -> (ricchezza giornaliera, mensili, rf mensili) e i pesi medi di S2."""
    dec = dec[: len(st)]
    st = st.fillna("GIALLO")  # livello mancante oltre 1 seduta: nessuna azione (dichiarato)
    pes2 = [PESI[x] for x in st.values[:-1]]
    freq = st.values[:-1]
    medio = np.mean(np.array(pes2), axis=0)
    strategie = {
        "S0": [(1, 0, 0)] * len(pes2),
        "S1": [(0, 1, 0)] * len(pes2),
        "S2": pes2,
        "S3": [(0.65, 0, 0.35)] * len(pes2),
        "S4": [tuple(medio)] * len(pes2),
        "S5": [(0.5, 0.5, 0)] * len(pes2),
    }
    out = {k: simula(r, dec, v, sc) for k, v in strategie.items() if solo is None or k in solo}
    return out, medio, freq


def periodo(dec_all, st_all, da, a):
    m = (dec_all >= da) & (dec_all <= a)
    return dec_all[m], st_all[m]


def riassunto(res):
    rd, rm, rf = res
    return {"cagr": round(cagr(rm) * 100, 2), "mppm3": round(mppm(rm, rf, 3) * 100, 2),
            "sharpe": round(sharpe(rm, rf), 2), "sortino": round(sortino(rm, rf), 2),
            "maxdd_giorn": round(maxdd(rd) * 100, 1), "cvar95_mens": round(cvar(rm) * 100, 2),
            "peggior_mese": round(float(rm.min()) * 100, 1), "mesi": int(len(rm))}


def main():
    offline = "--offline" in sys.argv
    serie, info = scarica(offline)
    base, r, buchi = tabella(serie)
    dec_all = date_decisione(base.index)
    st_all = stati(base, dec_all, SOGLIE)

    taglio_hold = base.index[-504]
    primo = dec_all[dec_all > INIZIO_VIX3M][0]
    res = {"dati": info, "buchi": buchi, "data_esecuzione_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "versioni": {"pandas": pd.__version__, "numpy": np.__version__}, "soglie": SOGLIE, "seed": SEED,
           "holdout_da": str(taglio_hold.date()), "principale_da": str(primo.date())}

    # periodo principale: decisioni da primo a inizio holdout (l'ultima data chiude l'ultimo mese)
    dec_p, st_p = periodo(dec_all, st_all, primo, taglio_hold)
    res["stati_mancanti_principale"] = int(pd.isna(st_p).sum())
    criteri = {}
    for nome_sc, sc in SCENARI.items():
        out, medio, freq = esegui_strategie(base, r, dec_p, st_p, sc)
        res[f"principale_{nome_sc}"] = {k: riassunto(v) for k, v in out.items()}
        res[f"principale_{nome_sc}"]["pesi_S4"] = [round(x, 3) for x in medio]
        res[f"principale_{nome_sc}"]["freq_stati"] = pd.Series(freq).value_counts().to_dict()
        if nome_sc == "decisivo":
            OUT = out
    s0, s1, s2, s4 = (riassunto(OUT[k]) for k in ("S0", "S1", "S2", "S4"))
    rm2, rf = OUT["S2"][1], OUT["S2"][2]

    # 1
    c1 = (s2["maxdd_giorn"] > s0["maxdd_giorn"] and abs(s2["cvar95_mens"]) <= 0.8 * abs(s0["cvar95_mens"])
          and s2["cagr"] >= s0["cagr"] - 1.0)
    criteri["1_vs_S0"] = bool(c1)
    # 2-3 bootstrap + Holm
    p_s1 = bootstrap(rm2, OUT["S1"][1], rf)
    p_s4 = bootstrap(rm2, OUT["S4"][1], rf)
    d_s1 = mppm(rm2, rf) - mppm(OUT["S1"][1], rf)
    d_s4 = mppm(rm2, rf) - mppm(OUT["S4"][1], rf)
    ps = sorted([p_s1, p_s4])
    holm = ps[0] < 0.025 and ps[1] < 0.05
    sens = {}
    for bl in (6, 24):
        sens[f"blocco{bl}_p"] = bootstrap(rm2, OUT["S4"][1], rf, blocco=bl)
    for rho in (2, 4):
        sens[f"rho{rho}_diff"] = round((mppm(rm2, rf, rho) - mppm(OUT["S4"][1], rf, rho)) * 100, 2)
    segno_ok = all(v > 0 for k, v in sens.items() if k.startswith("rho")) and d_s4 > 0
    criteri["2_vs_S1"] = bool(d_s1 > 0 and holm)
    criteri["3_vs_S4"] = bool(d_s4 > 0 and holm and segno_ok)
    res["inferenza"] = {"diff_mppm_S2_S1": round(d_s1 * 100, 2), "p_S1": p_s1, "diff_mppm_S2_S4": round(d_s4 * 100, 2),
                        "p_S4": p_s4, "holm_ok": bool(holm), "sensibilita": sens}
    # 4 sottoperiodi
    sotto = [("2006-07-01", "2010-12-31"), ("2011-01-01", "2015-12-31"), ("2016-01-01", "2020-12-31"), ("2021-01-01", "2100-01-01")]
    diffs = []
    for da, a in sotto:
        m = (rm2.index >= da) & (rm2.index <= a)
        diffs.append(round((mppm(rm2[m], rf[m]) - mppm(OUT["S4"][1][m], rf[m])) * 100, 2))
    res["sottoperiodi_diff_S2_S4"] = diffs
    criteri["4_coerenza"] = bool(sum(d > 0 for d in diffs) >= 3)
    # 5 griglia
    pos, tot = 0, 0
    for mult in itertools.product((0.8, 1.0, 1.2), repeat=5):
        s = {k: SOGLIE[k] * m for k, m in zip(SOGLIE, mult)}
        if s["verde"] >= s["rosso"] or s["vix_lo"] >= s["vix_hi"]:
            continue
        st_g = stati(base, dec_p, s)
        o, _, _ = esegui_strategie(base, r, dec_p, st_g, SCENARI["decisivo"], solo=("S2", "S4"))
        tot += 1
        pos += (mppm(o["S2"][1], o["S2"][2]) - mppm(o["S4"][1], o["S4"][2])) > 0
    res["griglia"] = {"positive": int(pos), "valide": int(tot)}
    criteri["5_griglia"] = bool(pos >= 2 / 3 * tot)
    # 6 fuori campione 1996-2006 con proxy
    st_px = stati(base, dec_all, SOGLIE, ratio_col="proxy")
    pre = dec_all[(dec_all >= base["put"].first_valid_index()) & (dec_all <= primo)]
    st_pre = st_px.loc[pre].dropna()
    o_pre, _, fq = esegui_strategie(base, r, st_pre.index, st_pre, SCENARI["decisivo"])
    d_pre = mppm(o_pre["S2"][1], o_pre["S2"][2]) - mppm(o_pre["S4"][1], o_pre["S4"][2])
    res["fuori_campione_1996_2006"] = {k: riassunto(o_pre[k]) for k in ("S0", "S1", "S2", "S4")}
    res["fuori_campione_1996_2006"]["diff_S2_S4"] = round(d_pre * 100, 2)
    res["fuori_campione_1996_2006"]["freq_stati"] = pd.Series(fq).value_counts().to_dict()
    criteri["6_fuori_campione"] = bool(d_pre >= 0)
    # 7 holdout
    dec_h, st_h = periodo(dec_all, st_all, dec_all[dec_all >= taglio_hold][0] if any(dec_all >= taglio_hold) else taglio_hold, base.index[-1])
    dec_h = dec_h.append(pd.DatetimeIndex([base.index[-1]])) if dec_h[-1] != base.index[-1] else dec_h
    st_h = pd.concat([st_h, pd.Series({base.index[-1]: st_h.iloc[-1]})]) if len(st_h) < len(dec_h) else st_h
    o_h, _, fh = esegui_strategie(base, r, dec_h, st_h, SCENARI["decisivo"])
    d_h = mppm(o_h["S2"][1], o_h["S2"][2]) - mppm(o_h["S4"][1], o_h["S4"][2])
    res["holdout"] = {k: riassunto(o_h[k]) for k in ("S0", "S1", "S2", "S4")}
    res["holdout"]["diff_S2_S4"] = round(d_h * 100, 2)
    res["holdout"]["freq_stati"] = pd.Series(fh).value_counts().to_dict()
    criteri["7_holdout"] = bool(d_h >= 0)

    # informativi
    crisi = ["2008-09", "2008-10", "2011-07", "2011-08", "2015-08", "2018-01", "2018-02", "2020-01", "2020-02", "2020-03",
             "2022-01", "2022-05", "2022-09"]
    res["stato_prima_delle_crisi"] = {c: [f"{d.date()}:{st_all[d]}" for d in st_all.index if str(d)[:7] == c] for c in crisi}
    tre = rm2.sort_values(ascending=False).iloc[:3]
    res["tre_mesi_migliori_S2"] = {str(k.date()): round(v * 100, 1) for k, v in tre.items()}
    m = ~((rm2.index >= "2008-01-01") & (rm2.index <= "2009-12-31"))
    res["senza_2008_09_diff_S2_S4"] = round((mppm(rm2[m], rf[m]) - mppm(OUT["S4"][1][m], rf[m])) * 100, 2)
    st_rit = stati(base, dec_p, SOGLIE, ritardo=1)
    o_r, _, _ = esegui_strategie(base, r, dec_p, st_rit, SCENARI["decisivo"])
    res["segnale_t_meno_1_diff_S2_S4"] = round((mppm(o_r["S2"][1], o_r["S2"][2]) - mppm(o_r["S4"][1], o_r["S4"][2])) * 100, 2)
    # H2
    ratio = base["ratio"]
    ev = []
    in_rosso = False
    ultimo = None
    for t, v in ratio.dropna().items():
        if v > 1.0:
            in_rosso = True
        elif in_rosso and v < 0.95:
            in_rosso = False
            if ultimo is None or base.index.get_loc(t) - base.index.get_loc(ultimo) >= 63:
                ev.append(t)
                ultimo = t
    lp = np.log1p(r["put"]).cumsum()
    h2 = {}
    for h in (21, 63):
        fw = (lp.shift(-h) - lp).dropna()
        sel = fw.reindex(ev).dropna()
        sel_p = sel[sel.index < taglio_hold]
        h2[f"h{h}"] = {"episodi": int(len(sel_p)), "media_ep": round(float(np.expm1(sel_p.mean())) * 100, 2) if len(sel_p) else None,
                       "media_incond": round(float(np.expm1(fw[fw.index < taglio_hold].mean())) * 100, 2),
                       "t": round(float((sel_p.mean() - fw[fw.index < taglio_hold].mean()) / (sel_p.std(ddof=1) / np.sqrt(len(sel_p)))), 2) if len(sel_p) > 2 else None,
                       "episodi_holdout": int((sel.index >= taglio_hold).sum())}
    res["H2_dopo_picco"] = h2
    # EUR (informativo): rendimenti mensili S0,S1,S2,S4 convertiti, non coperti
    fx = base["eurusd"]
    try:
        f = fx.reindex(rm2.index).ffill()
        f_end = fx.reindex(list(rm2.index[1:]) + [dec_p[-1]]).ffill().values
        conv = f.values / f_end
        ok = ~np.isnan(conv)
        res["eur_non_coperto"] = {k: {"cagr": round(cagr(pd.Series(((1 + OUT[k][1].values) * conv - 1)[ok])) * 100, 2),
                                      "peggior_mese": round(float(np.min(((1 + OUT[k][1].values) * conv - 1)[ok])) * 100, 1)}
                                  for k in ("S0", "S1", "S2", "S4")}
    except Exception as e:  # pragma: no cover
        res["eur_non_coperto"] = str(e)

    res["criteri"] = criteri
    res["esito"] = "ACCESO" if all(criteri.values()) else "SPENTO"
    with open(os.path.join(os.path.dirname(__file__), "vol_test_risultati.json"), "w") as fh_:
        json.dump(res, fh_, ensure_ascii=False, indent=1, default=str)
    print(json.dumps({"esito": res["esito"], "criteri": criteri, "inferenza": res["inferenza"],
                      "principale_decisivo": res["principale_decisivo"]}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
