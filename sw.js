// Généré par tools/build_pwa.py — ne pas modifier à la main.
// Réseau d'abord, copie locale si le réseau manque. Seuls les chemins ci-dessous, tous
// publics, passent par ici ; toute autre requête va au réseau comme sans ce fichier.
const PREFIXE = 'robin-denis-site-';
const VERSION = 'd5d76a1205da7907';
const CACHE = PREFIXE + VERSION;
const CHEMINS = new Set([
  "/",
  "/articles/couverture-dynamique.en.html",
  "/articles/couverture-dynamique.html",
  "/assets/js/cv-export.js",
  "/assets/js/cv-render.js",
  "/assets/js/cv-select.js",
  "/assets/js/cv-templates.js",
  "/cv/prefab/full_en.pdf",
  "/cv/prefab/full_fr.pdf",
  "/cv/prefab/index.json",
  "/demos/",
  "/demos/widgets/bs.html",
  "/demos/widgets/bs.js",
  "/demos/widgets/mc.html",
  "/demos/widgets/mc.js",
  "/explorer/",
  "/graph/",
  "/highlights/",
  "/images/icons/icon-192.png",
  "/manifest.webmanifest",
  "/photo_avatar.jpg",
  "/profile.json",
  "/projects/"
]);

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
