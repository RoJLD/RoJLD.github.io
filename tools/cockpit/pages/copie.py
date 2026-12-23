"""Ce checkout du site est-il en retard sur GitHub ? — ce que lit le bandeau de `layout.BANDEAU`.

Une route à part, et pas un calcul dans la page : comparer exige un `git fetch`, qui peut
durer. La page s'affiche tout de suite, le bandeau arrive ensuite."""
from __future__ import annotations

import json

from tools.cockpit import config, publication

RACINE = config.SITE_ROOT   # les tests le rebindent sur un dépôt temporaire


def get_copie(h) -> None:
    try:
        c = publication.copie(RACINE)
    except Exception as exc:  # noqa: BLE001 — git absent, dépôt illisible : affiché, jamais avalé
        c = {"niveau": "inconnu", "commande": None,
             "message": f"Copie du site non comparée à GitHub : {type(exc).__name__}: {exc}"}
    h._send(200, "application/json; charset=utf-8", json.dumps(c, ensure_ascii=False).encode("utf-8"),
            {"Cache-Control": "no-store"})
