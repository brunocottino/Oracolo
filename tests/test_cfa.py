"""Moduli CFA, senza rete:
  - registro delle prove (BH/BY globali)
  - attese di rendimento: roll-down, Grinold-Kroner, allocazione ricampionata
  - certificati worst-of: casi limite del Monte Carlo
  - stress test a fattori, diario non modificabile, Brinson
  - ribilanciamento: costi e tasse
Esecuzione:  python tests/test_cfa.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402,F401

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import certificates as C  # noqa: E402
import cme  # noqa: E402
import diario  # noqa: E402
import stress  # noqa: E402
from lab import registro  # noqa: E402


def test_registro_soglie():
    p = np.array([1e-6, 0.01, 0.02, 0.5, 0.9])
    assert registro.bh_soglia(p, 0.10) == 0.02
    assert registro.bh_soglia(p, 0.10, dipendenza=True) <= registro.bh_soglia(p, 0.10)
    d, info = registro.costruisci()
    assert info["prove_totali"] > 2000 and d["promosso"].sum() >= 1


def test_roll_down_e_gk():
    piatta = {1: 3.0, 2: 3.0, 5: 3.0, 10: 3.0}
    assert abs(cme.roll_down(piatta, 5) - 3.0) < 1e-9          # curva piatta: solo il rendimento
    ripida = {1: 2.0, 2: 2.5, 5: 3.0, 10: 4.0}
    assert cme.roll_down(ripida, 10) > 4.0                     # curva inclinata: roll-down positivo
    g = cme.grinold_kroner(0.02, 2.0, 0.015, 30, 30)
    assert abs(g["totale"] - 5.5) < 1e-9 and g["valutazione"] == 0


def test_allocazione_vincoli():
    rng = np.random.default_rng(1)
    classi = list(cme.PROXY)
    ret = pd.DataFrame(rng.normal(0.004, 0.03, (120, len(classi))), columns=classi)
    ret["Liquidità euro"] = 0.0
    att = pd.DataFrame({"attesa": np.linspace(2, 6, len(classi))}, index=classi)
    w = cme.allocazione(att, ret, n=40)
    assert abs(w.sum() - 1) < 1e-6 and w.max() <= cme.MAX_PESO + 1e-6 and w.min() >= -1e-9


def test_certificato_casi_limite():
    d = [str(x.date()) for x in pd.date_range("2027-01-01", periods=12, freq="MS")]
    t = C.Termini(nominale=100, cedola=1.0, date_oss=d, soglia_cedola=0.6, barriera=0.6, oggi="2026-12-01")
    sicuro = C.simula(t, C.Mercato(livelli=[5.0, 5.0], vol=[0.01, 0.01], tasso=0.0), n=2000)
    assert abs(sicuro["valore"] - 112) < 0.5 and sicuro["p_prossima_cedola"] == 1.0
    perso = C.simula(t, C.Mercato(livelli=[0.3, 2.0], vol=[0.01, 0.01], tasso=0.0), n=2000)
    assert abs(perso["valore"] - 30) < 1.0 and perso["p_barriera_rotta"] == 1.0
    t.strike = 0.5                                              # strike al 50%: rimborso = 30/50
    assert abs(C.simula(t, C.Mercato(livelli=[0.3, 2.0], vol=[0.01, 0.01], tasso=0.0), n=2000)["valore"] - 60) < 1.5


def test_stress_ipotetici():
    b = pd.DataFrame({k: [1.0 if k == "azioni" else 0.0] for k in stress.FATTORI}, index=["X"])
    r = stress.ipotetici(b, {"X": 1.0})
    assert abs(r["Recessione (azioni −25%)"] + 25) < 1e-9


def test_diario_catena():
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "d.jsonl")
        diario.aggiungi("SPY", "compra", 0.5, "prova", True, percorso=p, quando="2026-01-02T10:00:00+00:00")
        diario.aggiungi("IEF", "compra", 0.3, "prova", True, percorso=p, quando="2026-01-03T10:00:00+00:00")
        assert diario.verifica(p)[0]
        try:
            diario.aggiungi("XYZ", "compra", 0.1, "ancoraggio", False, percorso=p)
            raise AssertionError("acquisto non bloccato")
        except ValueError:
            pass
        righe = open(p).read().splitlines()
        v = json.loads(righe[0]); v["peso"] = 0.9; righe[0] = json.dumps(v)
        open(p, "w").write("\n".join(righe) + "\n")
        assert not diario.verifica(p)[0]                        # modifica a posteriori scoperta


def test_brinson_somma():
    wp = pd.Series({"A": 0.6, "B": 0.4}); rp = pd.Series({"A": 0.10, "B": 0.02})
    wb = pd.Series({"A": 0.5, "B": 0.5}); rb = pd.Series({"A": 0.08, "B": 0.03})
    b = diario.brinson(wp, rp, wb, rb)
    assert abs(b.loc["totale"].sum() - ((wp * rp).sum() - (wb * rb).sum())) < 1e-12


if __name__ == "__main__":
    sys.exit(1 if common.run_module(globals()) else 0)
