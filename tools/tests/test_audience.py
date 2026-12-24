"""La mesure d'audience (tools/audience.py) : une balise par page, sous le nom servi."""
import re
import subprocess
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SITE / "tools"))

import audience  # noqa: E402
import build_sitemap  # noqa: E402

# Toute balise du service, quelle que soit sa forme : un ancien nom resté dans une page compte aussi.
SERVICE = re.compile(r"<script[^>]*plausible\.io[^>]*>")


def _pages():
    out = subprocess.run(["git", "-C", str(SITE), "ls-files", "*.html"], capture_output=True, text=True, check=True)
    return [p for p in out.stdout.splitlines() if not p.startswith(build_sitemap.HORS_SITE)]


def test_le_nom_envoye_est_le_domaine_servi():
    assert f'data-domain="{(SITE / "CNAME").read_text(encoding="utf-8").strip()}"' in audience.balise()


def test_chaque_page_d_atterrissage_porte_la_balise_une_fois():
    pages = [p for p in _pages() if p not in build_sitemap.PAS_DES_PAGES_D_ATTERRISSAGE]
    assert "index.html" in pages and "graph/index.html" in pages
    for page in pages:
        texte = (SITE / page).read_text(encoding="utf-8")
        assert texte.count(audience.balise()) == 1, page
        assert len(SERVICE.findall(texte)) == 1, page
        assert texte.index(audience.balise()) < texte.index("</head>"), page


def test_les_pages_ecartees_n_en_portent_aucune():
    """Les widgets s'affichent dans /demos/ : une balise y compterait la visite deux fois."""
    for page in build_sitemap.PAS_DES_PAGES_D_ATTERRISSAGE:
        assert not SERVICE.search((SITE / page).read_text(encoding="utf-8")), page
