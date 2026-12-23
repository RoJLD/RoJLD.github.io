#!/usr/bin/env python3
"""Icônes de l'application installée : l'éclair du favicon, sur le fond sombre du site.

Outil lancé à la main (Pillow), jamais par le build : les images sont commitées.

    python tools/make_icons.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

DOSSIER = Path(__file__).resolve().parents[1] / "images" / "icons"
FOND, ECLAIR = "#060a12", "#3b82f6"   # --bg-0 et --accent du thème sombre
# Éclair dans un carré unité, centré.
FORME = ((.60, .04), (.18, .56), (.47, .56), (.38, .96), (.82, .40), (.52, .40))
SURECHANTILLON = 4


def icone(taille: int, part: float) -> Image.Image:
    """Carré plein (les systèmes arrondissent eux-mêmes) ; `part` = place de l'éclair."""
    n = taille * SURECHANTILLON
    img = Image.new("RGB", (n, n), FOND)
    marge = n * (1 - part) / 2
    ImageDraw.Draw(img).polygon([(marge + x * n * part, marge + y * n * part) for x, y in FORME], fill=ECLAIR)
    return img.resize((taille, taille), Image.LANCZOS)


if __name__ == "__main__":
    DOSSIER.mkdir(parents=True, exist_ok=True)
    # Une icône « maskable » peut être rognée jusqu'à un disque de 80 % : l'éclair y tient.
    for nom, taille, part in (("icon-192.png", 192, .72), ("icon-512.png", 512, .72),
                              ("icon-maskable-512.png", 512, .56), ("apple-touch-icon.png", 180, .66)):
        icone(taille, part).save(DOSSIER / nom, optimize=True)
        print(DOSSIER / nom)
