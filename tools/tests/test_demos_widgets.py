"""Les démos de /demos/ exécutées dans node : le pricer dit juste, la simulation ne casse pas.

Mesuré en ligne le 2026-12-17 : « 1000 paths » laissait un graphique vide. `Math.min(...valeurs)`
passait 253 000 arguments à la fonction, d'où `RangeError: Maximum call stack size exceeded`.
Aucun test n'exécutait le JS des widgets ; ceux-ci le font, sur les fichiers servis.
"""
import json
import math
import pathlib
import subprocess

import pytest

from oracle_node import porte

ROOT = pathlib.Path(__file__).resolve().parents[2]
WIDGETS = ROOT / "demos" / "widgets"

_DOM = """
const els = {};
let points = 0;
const ctx = new Proxy({}, {
  get: (t, k) => k in t ? t[k] : (...a) => {
    if (k === 'moveTo' || k === 'lineTo') { if (!a.every(Number.isFinite)) throw new Error('point non fini'); points++; }
  },
  set: (t, k, v) => { t[k] = v; return true; },
});
const el = (id) => els[id] = els[id] || {
  value: '', textContent: '', classList: { add() {}, remove() {} },
  getContext: () => ctx, getBoundingClientRect: () => ({ width: 340, height: 180 }),
};
globalThis.window = { devicePixelRatio: 1 };
globalThis.document = {
  getElementById: el, querySelectorAll: () => [],
  documentElement: { getAttribute: () => 'dark' },
};
"""


def _node(script: str):
    porte()
    r = subprocess.run(["node", "-"], input=_DOM + script, capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


@pytest.mark.parametrize("n", [50, 200, 1000])
def test_chaque_bouton_dessine_toutes_ses_trajectoires(n):
    js = (WIDGETS / "mc.js").read_text(encoding="utf-8")
    assert f"mcRun({n})" in (WIDGETS / "mc.html").read_text(encoding="utf-8")
    points = _node(js + f"\nmcRun({n}); console.log(JSON.stringify(points));")
    # n trajectoires et leur moyenne, 253 points chacune ; 5 lignes de grille de 2 points
    assert points == (n + 1) * 253 + 10


def _reference(S, K, v, T, r=0.05):
    def cdf(x):
        return 0.5 * math.erfc(-x / math.sqrt(2))
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    call = S * cdf(d1) - K * math.exp(-r * T) * cdf(d2)
    return call, call - S + K * math.exp(-r * T), cdf(d1)


def test_le_pricer_suit_black_scholes_et_n_affiche_jamais_de_prix_negatif():
    js = (WIDGETS / "bs.js").read_text(encoding="utf-8")
    cas = [(S, K, v, m) for S in (50, 75, 100, 130, 200) for K in (50, 90, 100, 150, 200)
           for v in (5, 20, 45, 80) for m in (1, 6, 12, 36)]
    lus = _node(js + f"""
const out = {json.dumps(cas)}.map(([S, K, v, m]) => {{
  el('slS').value = S; el('slK').value = K; el('slV').value = v; el('slT').value = m;
  bsCalc();
  return ['callP', 'putP', 'deltaV', 'bsT'].map(i => el(i).textContent);
}});
console.log(JSON.stringify(out));""")
    for (S, K, v, m), (call, put, delta, duree) in zip(cas, lus, strict=True):
        attendu = _reference(S, K, v / 100, m / 12)
        for texte, valeur in zip((call, put, delta), attendu, strict=True):
            assert not texte.startswith("-"), (S, K, v, m, texte)
            assert abs(float(texte) - valeur) < 0.0051, (S, K, v, m, texte, valeur)
        assert duree == f"{m} mois"


def test_le_taux_utilise_est_affiche():
    assert "r=.05" in (WIDGETS / "bs.js").read_text(encoding="utf-8")
    assert "r = 5 %" in (WIDGETS / "bs.html").read_text(encoding="utf-8")
