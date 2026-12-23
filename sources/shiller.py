"""Dati di Robert Shiller (Yale), download pubblico senza registrazione: S&P 500 dal 1871 con prezzo,
dividendi, utili, inflazione e CAPE. Serve per le attese di rendimento delle azioni USA (cme.py).

Il file pubblico può essere in ritardo (oggi termina a settembre 2023): `ultimo()` stima il CAPE attuale
portando avanti la media decennale degli utili reali con la sua crescita degli ultimi 10 anni
e usando il prezzo di oggi. È una stima e va dichiarata come tale."""
import io

import numpy as np
import pandas as pd

from sources import common

URL = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"


def parse(content: bytes) -> pd.DataFrame:
    x = pd.read_excel(io.BytesIO(content), sheet_name="Data", header=7, engine="xlrd")
    x = x[pd.to_numeric(x["Date"], errors="coerce").notna()].copy()
    for c in ["Date", "P", "D", "E", "CPI", "CAPE"]:
        x[c] = pd.to_numeric(x[c], errors="coerce")
    anno = np.floor(x["Date"]).astype(int)
    mese = np.round((x["Date"] - anno) * 100).astype(int).clip(1, 12)
    x.index = pd.to_datetime(dict(year=anno, month=mese, day=1))
    return x[["P", "D", "E", "CPI", "CAPE"]]


def dati(ttl=7 * 24 * 3600) -> pd.DataFrame:
    def fetch():
        r = common.get(URL, timeout=60, tries=2)
        return parse(r.content).reset_index().astype({"index": str}).to_dict("list")
    d = common.cached("shiller:ie_data", ttl, fetch)
    if not d:
        return pd.DataFrame()
    df = pd.DataFrame(d)
    return df.set_index(pd.to_datetime(df.pop("index")))


def stima_oggi(df: pd.DataFrame, prezzo_oggi: float, cpi_crescita_annua: float = 0.025) -> dict:
    """CAPE, rendimento da dividendi e crescita reale degli utili, portati a oggi."""
    c = df.dropna(subset=["CAPE"])
    ult = c.index[-1]
    e10_real = c["P"].iloc[-1] / c["CAPE"].iloc[-1]          # E10 reale ai prezzi dell'ultimo mese
    g10 = (c["P"].iloc[-1] / c["CAPE"].iloc[-1]) / (c["P"].iloc[-121] / c["CAPE"].iloc[-121] *
                                                   c["CPI"].iloc[-1] / c["CPI"].iloc[-121])
    g_real = g10 ** (1 / 10) - 1                               # crescita reale annua della E10
    anni = (pd.Timestamp.today() - ult).days / 365.25
    infl = (1 + cpi_crescita_annua) ** anni
    e10_oggi = e10_real * infl * (1 + g_real) ** anni         # E10 in dollari di oggi
    d = df.dropna(subset=["D"])
    dy_ult = d["D"].iloc[-1] / d["P"].iloc[-1]
    d_oggi = d["D"].iloc[-1] * ((1 + g_real) * (1 + cpi_crescita_annua)) ** ((pd.Timestamp.today() - d.index[-1]).days / 365.25)
    cape_30 = c["CAPE"].iloc[-360:].median()
    return dict(ultimo_dato=str(ult.date()), cape_ultimo=float(c["CAPE"].iloc[-1]), cape_oggi=float(prezzo_oggi / e10_oggi),
                cape_mediana_30a=float(cape_30), dividend_yield=float(d_oggi / prezzo_oggi), dy_ultimo_dato=float(dy_ult),
                crescita_reale_utili=float(g_real), stima=anni > 0.25)
