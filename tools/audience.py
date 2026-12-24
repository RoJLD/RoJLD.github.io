"""La mesure d'audience du site : une seule balise, posée par chaque générateur de page.

Plausible (service externe, sans cookie), gardé par Robin le 2026-12-24. Le nom envoyé est celui
de `CNAME`, le domaine servi : jusque-là, la page d'accueil était seule à porter la balise, sous
l'ancien nom `rojld.github.io`. Le compte Plausible doit porter le même nom, sinon le service
écarte les visites sans rien en dire.

Pas de balise dans les deux widgets de démonstration : affichés dans `/demos/`, ils compteraient
la visite une seconde fois. Ni dans la 404, ni dans les quatre outils autonomes que les moteurs
n'indexent pas. L'aperçu du cockpit la bloque par sa CSP (`tools/cockpit/apercu.py`).
"""
from __future__ import annotations

import html

SCRIPT = "https://plausible.io/js/script.js"


def balise() -> str:
    import build_sitemap
    return f'<script defer data-domain="{html.escape(build_sitemap.hote())}" src="{SCRIPT}"></script>'
