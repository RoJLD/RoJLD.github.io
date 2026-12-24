#!/usr/bin/env python3
"""build_pwa.py — le site installable : `manifest.webmanifest` et `sw.js`.

CE QUE ÇA DONNE. robin-denis.com s'installe sur un téléphone ou un poste comme une
application, et le CV et le profil s'ouvrent sans réseau.

CE QUE LE SERVICE WORKER FAIT, et rien d'autre :

  * il ne connaît que `chemins()` : les pages du sitemap et la courte liste
    `RESSOURCES`, toutes suivies par git, donc déjà publiques. Toute autre
    requête lui échappe et va au réseau comme sans lui : `/academy/` (servie par un
    autre dépôt sur le même domaine, cf. `servi_ailleurs`), les domaines tiers, une
    page écartée du sitemap. Rien de privé ne peut entrer dans son cache ;
  * réseau d'abord, en revalidant auprès du serveur (`cache: 'no-cache'`) : en ligne,
    le visiteur a toujours la version publiée. La copie ne sert que si le réseau manque ;
  * la copie hors ligne est datée par une empreinte du contenu. Publier une page
    change `sw.js`, donc le navigateur réinstalle la copie entière et jette l'ancienne ;
  * cette empreinte est aussi dans l'adresse demandée à l'installation (`?v=`). Cloudflare
    garde les .pdf, .js et images une dizaine de minutes et ignore `no-cache` : à l'adresse
    nue, il pouvait mettre le CV d'avant dans la copie neuve (mesuré le 2026-12-23).

POURQUOI L'ENREGISTREMENT TESTE LE DOMAINE. L'aperçu du cockpit sert ces mêmes pages
sur 127.0.0.1:8011 en y injectant son jeton d'écriture : un service worker enregistré
là garderait le jeton sur disque. `tete()` n'enregistre donc que sur l'hôte de `CNAME`,
et l'aperçu refuse en plus de servir `/sw.js` (`tools/cockpit/apercu.py`).

LES ICÔNES ne sont pas refaites ici : ce sont des images commitées, dessinées une fois
par `tools/make_icons.py` (Pillow), pour que ce générateur reste en bibliothèque standard.

Appelé EN DERNIER par `build_site.build()` : l'empreinte porte sur les pages que les
autres générateurs viennent d'écrire. Après `tools/cv/build_cv_bank.py`, qui réécrit les
PDF, relancer `build_site.py` (gardé par `test_pwa.py`).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOND = "#060a12"   # --bg-0 du thème sombre, celui que la page sert par défaut

ICONES = (
    ("images/icons/icon-192.png", "192x192", "any"),
    ("images/icons/icon-512.png", "512x512", "any"),
    ("images/icons/icon-maskable-512.png", "512x512", "maskable"),
)
ICONE_APPLE = "images/icons/apple-touch-icon.png"

# Ce que les pages chargent, en plus d'elles-mêmes : le profil, le CV complet dans les
# deux langues, et les scripts locaux. Les CV par profil (`cv/prefab/quant_*.pdf`…) restent
# en ligne : 660 Ko chacun, pour une copie que le visiteur n'a pas demandée.
RESSOURCES = (
    "assets/js/cv-export.js",
    "assets/js/cv-render.js",
    "assets/js/cv-select.js",
    "assets/js/cv-templates.js",
    "cv/prefab/full_en.pdf",
    "cv/prefab/full_fr.pdf",
    "cv/prefab/index.json",
    "demos/widgets/bs.html",
    "demos/widgets/bs.js",
    "demos/widgets/mc.html",
    "demos/widgets/mc.js",
    "images/icons/icon-192.png",
    "manifest.webmanifest",
    "photo_avatar.jpg",
    "profile.json",
)
BINAIRES = (".pdf", ".jpg", ".png")


class PwaError(RuntimeError):
    """Le générateur refuse d'écrire une copie hors ligne qu'il ne peut pas garantir."""


def fichiers() -> dict[str, str]:
    """{chemin servi: fichier du dépôt} — les pages du sitemap, puis `RESSOURCES`."""
    import build_sitemap
    out = {}
    for rel in build_sitemap.pages_suivies():
        if rel not in build_sitemap.PAS_DES_PAGES_D_ATTERRISSAGE:
            out[build_sitemap.url_de(rel, "x").removeprefix("https://x")] = rel
    for rel in RESSOURCES:
        out["/" + rel] = rel
    return out


def chemins() -> list[str]:
    return sorted(fichiers())


def empreinte(manifeste: str) -> str:
    """Empreinte du contenu servi hors ligne, égale sur tous les postes : les fins de
    ligne des textes sont normalisées (un poste Windows les écrit en CRLF)."""
    h = hashlib.sha256()
    for chemin, rel in sorted(fichiers().items()):
        if rel == "manifest.webmanifest":
            octets = manifeste.encode("utf-8")   # pas encore sur disque au premier build
        else:
            p = ROOT / rel
            if not p.is_file():
                raise PwaError(f"ressource hors ligne absente du dépôt : {rel}")
            octets = p.read_bytes()
        if not rel.endswith(BINAIRES):
            octets = octets.replace(b"\r\n", b"\n")
        h.update(f"{chemin}\0{len(octets)}\0".encode("utf-8") + octets)
    return h.hexdigest()[:16]


def rendu_manifeste(profile: dict) -> str:
    ident = profile["identity"]
    nom = f"{ident['first_name']} {ident['last_name']}"
    return json.dumps({
        "id": "/",
        "name": nom,
        "short_name": nom,
        "description": ident["tagline"]["fr"],
        "lang": "fr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": FOND,
        "theme_color": FOND,
        "icons": [{"src": "/" + src, "sizes": taille, "type": "image/png", "purpose": usage}
                  for src, taille, usage in ICONES],
    }, ensure_ascii=False, indent=2) + "\n"


SW = """\
// Généré par tools/build_pwa.py — ne pas modifier à la main.
// Réseau d'abord, copie locale si le réseau manque. Seuls les chemins ci-dessous, tous
// publics, passent par ici ; toute autre requête va au réseau comme sans ce fichier.
const PREFIXE = 'robin-denis-site-';
const VERSION = '__VERSION__';
const CACHE = PREFIXE + VERSION;
const CHEMINS = new Set(__CHEMINS__);

self.addEventListener('install', (e) => {
  e.waitUntil(installer().then(() => self.skipWaiting()));
});

// L'empreinte dans l'adresse évite la copie que Cloudflare garde du fichier d'avant ; la
// réponse est rangée sous l'adresse sans empreinte. Une seule absente ou coupée, et
// l'installation échoue : la copie précédente continue de servir.
async function installer() {
  const chemins = [...CHEMINS];
  const reponses = await Promise.all(chemins.map((u) => fetch(u + '?v=' + VERSION, { cache: 'no-cache' })));
  const i = reponses.findIndex((r) => r.status !== 200);
  if (i >= 0) throw new Error('copie hors ligne incomplète : ' + chemins[i]);
  const c = await caches.open(CACHE);
  await Promise.all(chemins.map((u, j) => c.put(u, reponses[j])));
}

// Le domaine porte aussi /academy/, d'un autre dépôt : on ne jette que nos propres copies.
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((noms) => Promise.all(noms.filter((n) => n.startsWith(PREFIXE) && n !== CACHE)
      .map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== self.location.origin || !CHEMINS.has(url.pathname)) return;
  e.respondWith(reseauDabord(e, url.pathname));
});

const date = (r) => Date.parse(r.headers.get('last-modified'));

// Juste après une publication, Cloudflare peut rendre l'ancien fichier : il ne remplace pas
// une copie plus récente.
async function garder(chemin, reponse) {
  const c = await caches.open(CACHE);
  const copie = await c.match(chemin);
  if (copie && date(copie) > date(reponse)) return;
  await c.put(chemin, reponse);
}

async function reseauDabord(e, chemin) {
  let reponse;
  try {
    reponse = await fetch(e.request, { cache: 'no-cache' });
  } catch (erreur) {
    const copie = await caches.match(chemin, { cacheName: CACHE });
    if (copie) return copie;
    throw erreur;
  }
  if (reponse.status === 200) e.waitUntil(garder(chemin, reponse.clone()));
  return reponse;
}
"""


def rendu_sw(manifeste: str) -> str:
    return (SW.replace("__VERSION__", empreinte(manifeste))
            .replace("__CHEMINS__", json.dumps(chemins(), ensure_ascii=False, indent=2)))


def tete() -> str:
    """Balises de la région `BUILD:pwa` du `<head>` de l'accueil."""
    import build_sitemap
    hote = json.dumps(build_sitemap.hote())
    return f"""
    <link rel="manifest" href="/manifest.webmanifest">
    <meta name="theme-color" content="{FOND}">
    <link rel="apple-touch-icon" href="/{ICONE_APPLE}">
    <script>
    // Sur le domaine publié seulement : l'aperçu du cockpit sert cette page avec son jeton.
    if ('serviceWorker' in navigator && location.hostname === {hote}) {{
        addEventListener('load', function () {{
            navigator.serviceWorker.register('/sw.js', {{updateViaCache: 'none'}})
                .catch(function (e) {{ console.warn('hors ligne indisponible :', e); }});
        }});
    }}
    </script>
    """


def build_pwa(profile: dict, write: bool = True) -> tuple[str, str]:
    """Rend (manifest.webmanifest, sw.js) et, si `write`, les écrit à la racine."""
    manifeste = rendu_manifeste(profile)
    sw = rendu_sw(manifeste)
    if write:
        (ROOT / "manifest.webmanifest").write_text(manifeste, encoding="utf-8", newline="\n")
        (ROOT / "sw.js").write_text(sw, encoding="utf-8", newline="\n")
    return manifeste, sw


if __name__ == "__main__":
    build_pwa(json.loads((ROOT / "profile.json").read_text(encoding="utf-8")))
    print(f"[build_pwa] OK — {len(chemins())} chemins servis hors ligne")
