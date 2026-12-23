"""Attese di rendimento per classe di attivo (Capital Market Expectations, CFA III) e allocazione robusta.

Non è un segnale di timing: sono attese a lungo termine (1 anno per i bond, 10 anni per le azioni)
costruite con i "mattoni" classici, solo da fonti gratuite senza chiave:
- liquidità: T-bill 3 mesi (FRED DGS3MO), €STR (BCE);
- titoli di Stato: rendimento a scadenza + scivolamento sulla curva in un anno (roll-down),
  curva USA da FRED (DGS2/5/10/30), curva euro AAA dalla BCE (YC 2/5/10/30 anni);
- azioni USA: Grinold-Kroner = dividend yield + inflazione attesa (FRED T10YIE) + crescita reale degli utili
  (lungo periodo, Shiller) + variazione del CAPE (metà del ritorno verso la mediana di 30 anni in 10 anni);
- oro: nessun flusso di cassa → attesa = inflazione attesa (ipotesi dichiarata).
Per un investitore in euro gli attivi in dollari coperti dal cambio rendono il rendimento locale
meno il differenziale dei tassi a breve (parità coperta dei tassi).

Allocazione: media-varianza ricampionata (Michaud) con utilità U = E - 0,5·λ·σ² (λ = 3),
solo posizioni lunghe, massimo 60% per classe. Le covarianze vengono dai prezzi mensili
di ETF rappresentativi (Yahoo), usati solo come misura del rischio.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LAMBDA = 3.0
MAX_PESO = 0.60
N_RICAMPIONI = 300

# classe -> ETF usato solo per stimare volatilità e correlazioni
PROXY = {
    "Liquidità euro": None,
    "Stato euro 2 anni": "SHY",
    "Stato euro 5 anni": "IEI",
    "Stato euro 10 anni": "IEF",
    "Treasury 5 anni coperto": "IEI",
    "Treasury 10 anni coperto": "IEF",
    "Azioni USA": "SPY",
    "Oro": "GLD",
}


def roll_down(curva: dict[float, float], scad: float) -> float:
    """Rendimento atteso a 1 anno (%) di un titolo a scadenza `scad`, curva invariata:
    rendimento + duration (≈ scad-1 per titoli quasi alla pari) × calo del rendimento a scad-1."""
    xs = sorted(curva)
    y = float(np.interp(scad, xs, [curva[x] for x in xs]))
    y1 = float(np.interp(max(scad - 1, xs[0]), xs, [curva[x] for x in xs]))
    dur = max(scad - 1, 0.5) * 0.9
    return y + dur * (y - y1)


def grinold_kroner(dy: float, infl: float, g_reale: float, cape: float, cape_target: float, anni: int = 10) -> dict:
    """Attesa nominale annua (%) delle azioni, scomposta nei mattoni."""
    val = ((cape_target / cape) ** (1 / anni) - 1) * 100
    tot = dy * 100 + infl + g_reale * 100 + val
    return dict(dividendi=dy * 100, inflazione=infl, crescita_reale=g_reale * 100, valutazione=val, totale=tot)


def raccogli() -> dict:
    """Scarica i mattoni (rete). Ritorna un dict pronto per attese()."""
    from sources import ecb, fred, shiller
    import data

    us = {k: fred.ultimo(s)[1] for k, s in [(0.25, "DGS3MO"), (2, "DGS2"), (5, "DGS5"), (10, "DGS10"), (30, "DGS30")]}
    eu = {}
    for k in (1, 2, 5, 10, 30):
        ecb.SERIE.setdefault(f"euro{k}y", (f"YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{k}Y", f"Stato AAA euro {k} anni"))
        eu[k] = ecb.ultimo(f"euro{k}y")[1]
    estr = ecb.ultimo("estr")[1]
    infl = fred.ultimo("T10YIE")[1]
    sp, _ = data.get_history("^GSPC")
    df = shiller.dati()
    sh = shiller.stima_oggi(df, float(sp["close"].iloc[-1]))
    e = df["E"].dropna()
    cpi = df["CPI"].dropna()
    reale = (e / cpi.reindex(e.index)).dropna()
    anni = (reale.index[-1] - reale.index[0]).days / 365.25
    g_lungo = (reale.iloc[-1] / reale.iloc[0]) ** (1 / anni) - 1
    prezzi = {}
    for tk in sorted({p for p in PROXY.values() if p}):
        h, _ = data.get_history(tk)
        prezzi[tk] = h["adj"] if "adj" in h else h["close"]
    return dict(us=us, eu=eu, estr=estr, infl=infl, shiller=sh, g_lungo=g_lungo, prezzi=prezzi)


def attese(m: dict) -> pd.DataFrame:
    """Tabella delle attese (% annuo, in euro, coperte dove indicato)."""
    us = {k: v for k, v in m["us"].items() if v is not None}
    eu = {k: v for k, v in m["eu"].items() if v is not None}
    diff = us[0.25] - m["estr"]                    # costo/beneficio annuo della copertura del cambio
    sh = m["shiller"]
    gk = grinold_kroner(sh["dividend_yield"], m["infl"], m["g_lungo"], sh["cape_oggi"],
                        (sh["cape_oggi"] + sh["cape_mediana_30a"]) / 2)
    righe = [
        ("Liquidità euro", m["estr"], "€STR"),
        ("Stato euro 2 anni", roll_down(eu, 2), "BCE AAA + roll-down"),
        ("Stato euro 5 anni", roll_down(eu, 5), "BCE AAA + roll-down"),
        ("Stato euro 10 anni", roll_down(eu, 10), "BCE AAA + roll-down"),
        ("Treasury 5 anni coperto", roll_down(us, 5) - diff, f"FRED + roll-down − copertura {diff:.2f}"),
        ("Treasury 10 anni coperto", roll_down(us, 10) - diff, f"FRED + roll-down − copertura {diff:.2f}"),
        ("Azioni USA", gk["totale"], "Grinold-Kroner 10 anni (in dollari, cambio non coperto)"),
        ("Oro", m["infl"], "ipotesi: solo inflazione attesa"),
    ]
    t = pd.DataFrame(righe, columns=["classe", "attesa", "fonte"]).set_index("classe")
    t.attrs["gk"] = gk
    t.attrs["shiller"] = sh
    return t


def rischio(prezzi: dict) -> pd.DataFrame:
    """Rendimenti mensili delle classi (proxy ETF); la liquidità ha rischio zero."""
    px = pd.DataFrame(prezzi).dropna()
    r = px.resample("ME").last().pct_change().dropna()
    out = pd.DataFrame(index=r.index)
    for classe, tk in PROXY.items():
        out[classe] = 0.0 if tk is None else r[tk]
    return out


def ottimo(mu: np.ndarray, cov: np.ndarray, max_peso: float = MAX_PESO, lam: float = LAMBDA) -> np.ndarray:
    from scipy.optimize import minimize
    n = len(mu)
    f = lambda w: -(w @ mu - 0.5 * lam * w @ cov @ w)
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    w0 = np.full(n, 1 / n)
    res = minimize(f, w0, bounds=[(0, max_peso)] * n, constraints=cons, method="SLSQP")
    return res.x if res.success else w0


def allocazione(att: pd.DataFrame, ret_m: pd.DataFrame, n: int = N_RICAMPIONI, seed: int = 0) -> pd.Series:
    """Media-varianza ricampionata: bootstrap dei mesi per la covarianza, attese con rumore pari
    all'incertezza (±1 punto per i bond, ±3 punti per azioni e oro), media dei pesi ottimi."""
    rng = np.random.default_rng(seed)
    classi = list(att.index)
    mu0 = att["attesa"].values / 100
    incert = np.array([0.003 if c == "Liquidità euro" else 0.03 if c in ("Azioni USA", "Oro") else 0.01 for c in classi])
    R = ret_m[classi].values
    pesi = []
    for _ in range(n):
        idx = rng.integers(0, len(R), len(R))
        cov = np.cov(R[idx].T) * 12
        mu = mu0 + rng.normal(0, incert)
        pesi.append(ottimo(mu, cov))
    return pd.Series(np.mean(pesi, axis=0), index=classi)


def rapporto() -> tuple[pd.DataFrame, pd.Series, dict]:
    m = raccogli()
    att = attese(m)
    ret_m = rischio(m["prezzi"])
    w = allocazione(att, ret_m)
    vol = ret_m[list(att.index)].std() * np.sqrt(12) * 100
    att["volatilità"] = vol
    att["peso"] = w * 100
    return att, w, m


if __name__ == "__main__":
    import db
    db.init()
    att, w, m = rapporto()
    sh = att.attrs["shiller"]
    print(f"CAPE stimato oggi {sh['cape_oggi']:.1f} (ultimo dato Shiller {sh['ultimo_dato']}: {sh['cape_ultimo']:.1f}), "
          f"mediana 30 anni {sh['cape_mediana_30a']:.1f}, dividendi {sh['dividend_yield']*100:.2f}%")
    print("Grinold-Kroner:", {k: round(v, 2) for k, v in att.attrs["gk"].items()})
    print(att.round(2).to_string())
