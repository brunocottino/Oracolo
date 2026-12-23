"""Certificati worst-of (Express / Cash Collect / Phoenix): valore teorico e probabilità con Monte Carlo.

CFA II-III, derivati: un certificato worst-of è un'obbligazione + una put down-and-in sul peggiore
+ una serie di opzioni digitali (le cedole) + un'opzione di richiamo (autocall). Qui lo simuliamo
direttamente in misura neutrale al rischio: moto browniano geometrico correlato, volatilità
implicita (opzioni Yahoo, `data.get_options`) o, se manca, storica a 1 anno × 1,1.

Il modulo è generico: i termini del singolo certificato (KID / final terms) e le posizioni personali
NON stanno nel repository (vanno in privato/). Rischio emittente e spread denaro-lettera non sono inclusi.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Termini:
    nominale: float                      # es. 100 o 1000
    cedola: float                        # importo per osservazione (in euro sul nominale)
    date_oss: list                       # date di osservazione future (str o Timestamp), l'ultima è il fixing finale
    soglia_cedola: float                 # % del livello iniziale (es. 0.6)
    barriera: float                      # % del livello iniziale per il capitale a scadenza (europea)
    strike: float = 1.0                  # sotto barriera rimborso = nominale × finale / strike (strike < 1: perdita ridotta)
    memoria: bool = True
    autocall: list | None = None         # livello per ogni data (% iniziale) o None se non c'è
    arretrate: int = 0                   # cedole non pagate finora (memoria)
    oggi: str | None = None


@dataclass
class Mercato:
    livelli: list                        # livello attuale di ogni sottostante in % dell'iniziale (es. 0.43)
    vol: list                            # volatilità annue
    corr: np.ndarray | None = None       # matrice di correlazione (default 0,5)
    tasso: float = 0.03                  # tasso privo di rischio (continuo)
    dividendi: list = field(default_factory=list)


def simula(t: Termini, m: Mercato, n: int = 20000, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    oggi = pd.Timestamp(t.oggi) if t.oggi else pd.Timestamp.today().normalize()
    date = [pd.Timestamp(d) for d in t.date_oss if pd.Timestamp(d) > oggi]
    if not date:
        raise ValueError("nessuna osservazione futura")
    tt = np.array([(d - oggi).days / 365.25 for d in date])
    dt = np.diff(np.concatenate([[0.0], tt]))
    k = len(m.livelli)
    vol = np.array(m.vol, float)
    q = np.array(m.dividendi or [0.0] * k, float)
    C = m.corr if m.corr is not None else np.full((k, k), 0.5) + 0.5 * np.eye(k)
    L = np.linalg.cholesky(C)
    S = np.tile(np.array(m.livelli, float), (n, 1))
    vivo = np.ones(n, bool)
    pagato = np.zeros(n)                 # valore attuale dei flussi
    arr = np.full(n, t.arretrate, float)
    p_cedola = []
    p_autocall = []
    for j, (d, h) in enumerate(zip(tt, dt)):
        z = rng.standard_normal((n, k)) @ L.T
        S = S * np.exp((m.tasso - q - 0.5 * vol ** 2) * h + vol * np.sqrt(h) * z)
        w = S.min(axis=1)
        disc = np.exp(-m.tasso * d)
        paga = vivo & (w >= t.soglia_cedola)
        n_ced = np.where(paga, 1 + (arr if t.memoria else 0), 0)
        pagato += n_ced * t.cedola * disc
        arr = np.where(paga, 0, np.where(vivo, arr + 1, arr))
        p_cedola.append(paga.mean())
        ultimo = j == len(tt) - 1
        if t.autocall is not None and not ultimo:
            liv = t.autocall[len(t.date_oss) - len(tt) + j] if len(t.autocall) == len(t.date_oss) else t.autocall[j]
            esce = vivo & (w >= liv)
            pagato += np.where(esce, t.nominale * disc, 0)
            p_autocall.append(esce.mean())
            vivo &= ~esce
        if ultimo:
            rimborso = np.where(w >= t.barriera, t.nominale, t.nominale * w / t.strike)
            pagato += np.where(vivo, rimborso * disc, 0)
            fin = np.where(vivo, rimborso, np.nan)
    finale = fin[~np.isnan(fin)]
    return dict(
        valore=float(pagato.mean()), errore=float(pagato.std() / np.sqrt(n)),
        p_prossima_cedola=float(p_cedola[0]),
        p_barriera_rotta=float(np.mean(np.where(vivo, (S.min(axis=1) < t.barriera), False))),
        p_autocall=float(1 - vivo.mean()) if t.autocall is not None else 0.0,
        cedole_attese=float(np.sum(p_cedola)),
        rimborso_p10=float(np.percentile(finale, 10)) if len(finale) else None,
        rimborso_mediano=float(np.median(finale)) if len(finale) else None,
        osservazioni=len(tt),
    )


def vol_stimata(ticker: str) -> float:
    """Volatilità implicita ATM a ~1 anno se Yahoo ha le opzioni, altrimenti storica 1 anno × 1,1."""
    import data
    import priced
    try:
        opt = data.get_options(ticker)
        s = priced.options_summary(opt, target_days=365) if opt else None
        if s and s.get("iv"):
            return float(s["iv"])
    except Exception:
        pass
    h, _ = data.get_history(ticker)
    r = np.log(h["close"]).diff().dropna().iloc[-252:]
    return float(r.std() * np.sqrt(252) * 1.1)


def correlazione(tickers: list) -> np.ndarray:
    """Correlazione dei rendimenti settimanali degli ultimi 2 anni."""
    import data
    px = pd.DataFrame({t: data.get_history(t)[0]["close"] for t in tickers}).ffill().dropna()
    r = np.log(px.resample("W-FRI").last()).diff().dropna().iloc[-104:]
    return r.corr().values
