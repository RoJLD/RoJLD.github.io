#!/usr/bin/env python3
"""doigt.py — les tailles de commande au doigt, écrites une seule fois pour toutes les pages.

La règle est celle du kit des apps : une commande fait au moins 24 px dans un sens (WCAG 2.5.8) et
44 px dans l'autre. Elle ne vaut que sous `(pointer:coarse)`, un écran qu'on touche : à la souris,
rien ne change. `tools/tests/test_telephone_navigateur.py` lit chaque page et la tient.

Chaque générateur pose `CSS` à la fin de sa feuille de style, `build_site` entre les marqueurs
`/* BUILD:doigt */` de l'accueil. À spécificité égale, la dernière règle gagne : elle reste la dernière.
"""
CSS = (
    "@media(pointer:coarse){"
    ".nav-r a{min-width:44px;padding-block:8px}"
    ".ctrl-btn,.theme-btn,.g-zoom button,.modal-x{width:44px;height:44px}"
    ".modal-x{top:4px;right:6px}"
    ".nav-back,.d-links .p-link,.testi a{display:inline-flex;align-items:center;min-height:44px}"
    ".bs-mini input[type=range]{height:32px;margin-bottom:4px}"
    "}"
)
