"""Chaque page publiée, ouverte à la taille d'un téléphone et lue dans un navigateur.

Refusé : une page qui défile de côté, un bloc qui sort de l'écran, un bouton ou un lien isolé trop
petit pour le doigt (moins de 24 px dans un sens, WCAG 2.5.8, ou moins de 44 px dans les deux).
C'est la lecture du kit des apps (app-kit, `kit/web/src/testing/phone.ts`), réduite à ce site ; les
tailles sont posées par `tools/doigt.py`. Mesuré le 2026-12-29 avant elle, à 390 px : 41 défauts sur
neuf pages.

Les pages viennent de `sitemap.xml` : une page ajoutée au site est lue sans toucher à ce fichier.
`match.html` et `radar.html`, outils absents du plan du site, ne le sont pas.
"""
from __future__ import annotations

import functools
import http.server
import re
import socketserver
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import oracle_playwright  # noqa: E402

LARGEURS = (360, 390)  # un petit téléphone Android, un iPhone

_JS = r"""
() => {
  const vue = document.documentElement.clientWidth, out = [];
  const nom = (e) => e.tagName.toLowerCase() + (e.classList[0] ? '.' + e.classList[0] : '') + ' « '
    + (e.getAttribute('aria-label') || e.textContent || e.id || '').replace(/\s+/g, ' ').trim().slice(0, 40) + ' »';
  const visible = (e, r) => r.width >= 2 && r.height >= 2 && getComputedStyle(e).visibility !== 'hidden';
  // Un bloc large est admis dans un cadre qui défile ou qui coupe ; un halo de fond ne se touche pas.
  const tenu = (e) => {
    for (let p = e.parentElement; p && p !== document.body; p = p.parentElement)
      if (getComputedStyle(p).overflowX !== 'visible') return true;
    return false;
  };
  if (document.documentElement.scrollWidth > vue + 1) out.push('la page défile de côté : ' + document.documentElement.scrollWidth + ' px');
  for (const e of document.body.querySelectorAll('*')) {
    if (e.closest('svg') && e.tagName !== 'svg') continue;
    const r = e.getBoundingClientRect();
    if (!visible(e, r)) continue;
    if (r.right > vue + 1 && r.left < vue && getComputedStyle(e).pointerEvents !== 'none' && !tenu(e))
      out.push(nom(e) + " sort de l'écran de " + Math.round(r.right - vue) + ' px');
    if (!e.matches('a[href], button, input, select, textarea, summary, [role="button"]')) continue;
    // Un lien au fil d'une phrase garde sa taille.
    if (e.matches('a') && getComputedStyle(e).display === 'inline'
        && e.parentElement.textContent.trim().length > e.textContent.trim().length) continue;
    if (Math.min(r.width, r.height) < 23.5 || Math.max(r.width, r.height) < 43.5)
      out.push(nom(e) + ' : ' + Math.round(r.width) + ' x ' + Math.round(r.height) + ' px');
  }
  return out;
}
"""


def pages() -> list[str]:
    """Les adresses du plan du site servies par CE dépôt, et la 404. /academy/ a son propre contrôle."""
    adresses = re.findall(r"<loc>https://robin-denis\.com(/[^<]*)</loc>",
                          (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
    return [a for a in adresses if not a.startswith("/academy/")] + ["/404.html"]


class _Muet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site_et_navigateur():
    oracle_playwright.porte()
    from playwright.sync_api import sync_playwright

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(_Muet, directory=str(ROOT)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            navigateur = pw.chromium.launch()
            yield f"http://127.0.0.1:{srv.server_address[1]}", navigateur
            navigateur.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_le_plan_du_site_donne_les_pages():
    """Contre-vacuité : neuf pages le 2026-12-29. Un plan vide ne ferait lire que la 404."""
    assert len(pages()) >= 9 and "/" in pages(), pages()


@pytest.mark.parametrize("largeur", LARGEURS)
@pytest.mark.parametrize("adresse", pages())
def test_la_page_tient_sur_un_telephone(adresse, largeur, site_et_navigateur):
    base, navigateur = site_et_navigateur
    contexte = navigateur.new_context(viewport={"width": largeur, "height": 844}, is_mobile=True, has_touch=True)
    try:
        page = contexte.new_page()
        reponse = page.goto(base + adresse, wait_until="load")
        assert reponse is not None and reponse.status == 200, f"{adresse} : {reponse and reponse.status}"
        page.evaluate("() => document.fonts.ready")
        assert page.evaluate(_JS) == [], f"{adresse} à {largeur} px"
    finally:
        contexte.close()
