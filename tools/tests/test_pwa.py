"""Le site installable : manifeste, icônes, service worker (tools/build_pwa.py).

Trois promesses gardées : la copie hors ligne contient le CV et le profil, elle ne contient
que ce que git publie déjà, et le visiteur en ligne a toujours la version du serveur.
Le service worker est EXÉCUTÉ dans node, puis dans un vrai navigateur quand il y en a un."""
import functools
import http.server
import json
import struct
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2]
for p in (SITE, SITE / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import build_pwa  # noqa: E402
import build_site  # noqa: E402
import build_sitemap  # noqa: E402
import corpus_publie  # noqa: E402
import oracle_node  # noqa: E402
import oracle_playwright  # noqa: E402
import servi_ailleurs  # noqa: E402


def _suivis() -> set:
    out = subprocess.run(["git", "-C", str(SITE), "ls-files", "-z"], capture_output=True, check=True).stdout
    return set(out.decode("utf-8").split("\0"))


# ── Les fichiers publiés ──────────────────────────────────────────────────────

def test_les_deux_fichiers_du_depot_sont_a_jour():
    """`sw.js` porte l'empreinte des pages : une page changée sans rebuild rougit ici."""
    manifeste, sw = build_pwa.build_pwa(build_site.load_profile(), write=False)
    remede = " != génération fraîche ; relancez tools/build_site.py"
    assert (SITE / "manifest.webmanifest").read_text(encoding="utf-8") == manifeste, "manifest.webmanifest" + remede
    assert (SITE / "sw.js").read_text(encoding="utf-8") == sw, "sw.js" + remede


def test_le_manifeste_permet_l_installation():
    m = json.loads((SITE / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["name"] == "Robin Denis" and m["display"] == "standalone"
    assert m["start_url"] == "/" and m["scope"] == "/"
    # Chromium exige une icône de 192 px et une de 512 px, d'usage « any ».
    assert {"192x192", "512x512"} <= {i["sizes"] for i in m["icons"] if i["purpose"] == "any"}
    assert any(i["purpose"] == "maskable" for i in m["icons"])


def test_les_icones_ont_la_taille_annoncee_et_sont_suivies():
    m = json.loads((SITE / "manifest.webmanifest").read_text(encoding="utf-8"))
    attendues = {i["src"].lstrip("/"): i["sizes"] for i in m["icons"]}
    attendues[build_pwa.ICONE_APPLE] = "180x180"
    for rel, taille in attendues.items():
        entete = (SITE / rel).read_bytes()[:24]
        assert entete[:8] == b"\x89PNG\r\n\x1a\n", rel
        assert "%dx%d" % struct.unpack(">II", entete[16:24]) == taille, rel
        assert rel in _suivis(), f"{rel} n'est pas suivie par git : GitHub Pages ne la servira pas"


# ── Ce que la copie contient ──────────────────────────────────────────────────

def test_la_copie_contient_le_cv_et_le_profil():
    assert {"/", "/profile.json", "/highlights/", "/cv/prefab/full_fr.pdf",
            "/cv/prefab/full_en.pdf"} <= set(build_pwa.chemins())


def test_la_copie_ne_contient_que_du_public():
    """Tout fichier est suivi par git (donc déjà servi), aucun ne vient des outils ni du cockpit."""
    intrus = sorted(set(build_pwa.fichiers().values()) - _suivis())
    assert intrus == [], f"hors ligne mais pas publiés : {intrus}"
    for chemin in build_pwa.chemins():
        assert not chemin.startswith(("/tools/", "/docs/", "/letters/", "/data/", "/recommandations/")), chemin
        assert "cockpit" not in chemin and servi_ailleurs.depot_qui_sert(chemin) is None, chemin


def test_chaque_ressource_locale_chargee_par_une_page_est_dans_la_copie():
    """Une page servie hors ligne sans son script serait une page cassée."""
    from html.parser import HTMLParser
    from urllib.parse import urljoin

    class _Src(HTMLParser):
        def __init__(self):
            super().__init__()
            self.vus = []

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if a.get("src"):
                self.vus.append(a["src"])
            if tag == "link" and a.get("rel") in ("stylesheet", "manifest"):
                self.vus.append(a["href"])

    connus, vus = set(build_pwa.chemins()), set()
    for chemin, rel in build_pwa.fichiers().items():
        if rel.endswith(".html"):
            lecteur = _Src()
            lecteur.feed((SITE / rel).read_text(encoding="utf-8"))
            vus |= {urljoin(chemin, s) for s in lecteur.vus if not s.startswith(("http", "data:", "//"))}
    assert "/assets/js/cv-render.js" in vus and "/photo_avatar.jpg" in vus   # contre-vacuité
    assert vus <= connus, f"chargées par une page, absentes de la copie : {sorted(vus - connus)}"


def test_l_empreinte_suit_le_contenu_et_ignore_les_fins_de_ligne(tmp_path, monkeypatch):
    monkeypatch.setattr(build_pwa, "ROOT", tmp_path)
    monkeypatch.setattr(build_pwa, "fichiers", lambda: {"/": "index.html"})
    page = tmp_path / "index.html"
    page.write_bytes(b"a\nb\n")
    lf = build_pwa.empreinte("{}")
    page.write_bytes(b"a\r\nb\r\n")
    assert build_pwa.empreinte("{}") == lf          # un poste Windows écrit le même sw.js
    page.write_bytes(b"a\nc\n")
    assert build_pwa.empreinte("{}") != lf
    page.unlink()
    with pytest.raises(build_pwa.PwaError, match="index.html"):
        build_pwa.empreinte("{}")


# ── Le câblage ────────────────────────────────────────────────────────────────

def test_le_build_appelle_build_pwa_en_dernier_et_transmet_write(monkeypatch):
    appels = []
    monkeypatch.setattr(build_sitemap, "build_sitemap", lambda *a, **k: appels.append("sitemap"))
    monkeypatch.setattr(build_pwa, "build_pwa", lambda *a, **k: appels.append(("pwa", k)))
    build_site.build(write=False)
    assert appels == ["sitemap", ("pwa", {"write": False})]


def test_echec_du_builder_pwa_remonte(monkeypatch):
    def _boum(*a, **k):
        raise RuntimeError("boum")

    monkeypatch.setattr(build_pwa, "build_pwa", _boum)
    with pytest.raises(build_site.BuildError, match="application installable"):
        build_site.build(write=False)


def test_le_cockpit_publie_les_deux_fichiers():
    """Hors du périmètre, le premier « Publier » serait refusé : le build réécrit sw.js."""
    from tools.cockpit import publication
    assert publication.dans_perimetre("sw.js") and publication.dans_perimetre("manifest.webmanifest")


def test_l_accueil_n_enregistre_que_sur_le_domaine_publie():
    """L'aperçu du cockpit sert cette page avec son jeton d'écriture : jamais de copie là."""
    page = (SITE / "index.html").read_text(encoding="utf-8")
    script = page[page.index("<!-- BUILD:pwa -->"):page.index("<!-- /BUILD:pwa -->")]
    assert f'location.hostname === "{build_sitemap.hote()}"' in script
    assert page.count("serviceWorker.register(") == script.count("serviceWorker.register(") == 1


# ── Le service worker, exécuté dans node ──────────────────────────────────────

_HARNAIS = r"""
const fs = require('fs'), vm = require('vm');
const ORIGINE = 'https://robin-denis.com';
const ecouteurs = {}, stock = new Map([['robin-denis-site-ancienne', new Map()], ['academy-v1', new Map()]]);
let reseau = 'ok';
const appels = [];
class Rep {
  constructor(corps, status, date) { this.corps = corps; this.status = status; this.date = date; this.headers = { get: (n) => n === 'last-modified' ? date : null }; }
  clone() { return new Rep(this.corps, this.status, this.date); }
}
class Req { constructor(url, o) { this.url = new URL(url, ORIGINE).href; this.method = (o && o.method) || 'GET'; this.cache = o && o.cache; } }
// Cloudflare garde .pdf, .js, .jpg et .png environ dix minutes, à l'adresse exacte : juste après
// une publication il y rend le fichier d'avant, sauf à une adresse qu'il n'a jamais vue.
const DATES = { ancien: 'Thu, 24 Dec 2026 08:00:00 GMT', ok: 'Thu, 24 Dec 2026 15:00:00 GMT', neuf: 'Thu, 24 Dec 2026 15:00:02 GMT', sansdate: null };
async function fetch(req, o) {
  if (typeof req === 'string') req = new Req(req, o);
  appels.push({ url: req.url, cache: (o && o.cache) || req.cache });
  if (reseau === 'coupe') throw new TypeError('Failed to fetch');
  const u = new URL(req.url), version = /\.(pdf|js|jpg|png)$/.test(u.pathname) && !u.search ? 'ancien' : reseau;
  return new Rep(version + ' ' + u.pathname, reseau === 'panne' ? 503 : 200, DATES[version]);
}
const ouvrir = (nom) => { if (!stock.has(nom)) stock.set(nom, new Map()); const m = stock.get(nom); return {
  put: async (k, r) => { m.set(k, r); }, match: async (k) => m.get(k),
  addAll: async (rs) => { for (const r of rs) m.set(new URL(r.url).pathname, await fetch(r)); } }; };
const caches = { open: async (n) => ouvrir(n), keys: async () => [...stock.keys()], delete: async (n) => stock.delete(n),
  match: async (k, o) => stock.has(o.cacheName) ? stock.get(o.cacheName).get(k) : undefined };
const self = { location: { origin: ORIGINE }, clients: { claim: async () => {} }, skipWaiting: async () => {},
  addEventListener: (n, f) => { ecouteurs[n] = f; } };
vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), { self, caches, fetch, URL, Request: Req, Set, Promise, console });
async function emettre(nom, extra) {
  const attentes = []; let reponse = null;
  ecouteurs[nom]({ ...extra, waitUntil: (p) => attentes.push(p), respondWith: (p) => { reponse = p; } });
  let r = null;
  if (reponse) { try { const x = await reponse; r = { corps: x.corps, status: x.status }; } catch (e) { r = { erreur: e.message }; } }
  await Promise.all(attentes);
  return r;
}
const visite = (url, method) => emettre('fetch', { request: new Req(url, { method }) });
(async () => {
  const s = {};
  await emettre('install'); s.precache = appels.splice(0);
  await emettre('activate'); s.caches = [...stock.keys()];
  reseau = 'neuf'; s.enligne = await visite('/profile.json'); s.revalide = appels.splice(0);
  s.pdfEnLigne = await visite('/cv/prefab/full_fr.pdf');
  reseau = 'sansdate'; await visite('/highlights/');
  reseau = 'panne'; s.panne = await visite('/profile.json');
  reseau = 'coupe'; s.horsligne = await visite('/profile.json?x=1'); s.pdf = await visite('/cv/prefab/full_fr.pdf');
  s.script = await visite('/assets/js/cv-render.js'); s.sansdate = await visite('/highlights/');
  s.ignores = {};
  for (const [u, m] of [['/academy/', 'GET'], ['/match.html', 'GET'], ['/nexiste', 'GET'], ['/__cockpit/publication', 'GET'],
                        ['https://plausible.io/profile.json', 'GET'], ['/profile.json', 'POST']])
    s.ignores[m + ' ' + u] = await visite(u, m);
  reseau = 'panne'; s.installEnPanne = await emettre('install').then(() => 'installé', () => 'refusée');
  reseau = 'coupe'; s.apresPanne = await visite('/cv/prefab/full_fr.pdf');
  console.log(JSON.stringify(s));
})();
"""


@pytest.fixture(scope="module")
def sw_execute(tmp_path_factory):
    node = oracle_node.porte()
    harnais = tmp_path_factory.mktemp("sw") / "harnais.js"
    harnais.write_text(_HARNAIS, encoding="utf-8")
    cp = subprocess.run([node, str(harnais), str(SITE / "sw.js")], capture_output=True, text=True,
                        encoding="utf-8", timeout=60)
    assert cp.returncode == 0, cp.stderr
    return json.loads(cp.stdout)


def test_l_installation_demande_tout_a_l_adresse_de_cette_publication(sw_execute):
    pre = sw_execute["precache"]
    version = build_pwa.empreinte((SITE / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert sorted(a["url"].removeprefix("https://robin-denis.com") for a in pre) \
        == [f"{c}?v={version}" for c in build_pwa.chemins()]
    assert {a["cache"] for a in pre} == {"no-cache"}


def test_le_cache_de_cloudflare_ne_met_pas_un_ancien_cv_hors_ligne(sw_execute):
    """Hors ligne, l'adresse SANS empreinte rend le fichier de cette publication : ni l'installation
    ni une ouverture en ligne juste après (Cloudflare rend encore l'ancien) n'y mettent l'ancien."""
    assert sw_execute["pdfEnLigne"]["corps"] == "ancien /cv/prefab/full_fr.pdf"   # contre-vacuité
    assert sw_execute["pdf"] == {"corps": "ok /cv/prefab/full_fr.pdf", "status": 200}
    assert sw_execute["script"] == {"corps": "ok /assets/js/cv-render.js", "status": 200}


def test_une_reponse_sans_date_est_gardee(sw_execute):
    assert sw_execute["sansdate"]["corps"] == "sansdate /highlights/"


def test_une_installation_incomplete_est_refusee_et_n_abime_rien(sw_execute):
    assert sw_execute["installEnPanne"] == "refusée"
    assert sw_execute["apresPanne"]["corps"] == "ok /cv/prefab/full_fr.pdf"


def test_l_activation_jette_nos_anciennes_copies_et_laisse_celles_de_l_academy(sw_execute):
    assert "robin-denis-site-ancienne" not in sw_execute["caches"]
    assert "academy-v1" in sw_execute["caches"] and len(sw_execute["caches"]) == 2


def test_en_ligne_le_serveur_repond_toujours(sw_execute):
    assert sw_execute["enligne"] == {"corps": "neuf /profile.json", "status": 200}
    assert [a["cache"] for a in sw_execute["revalide"]] == ["no-cache"]


def test_hors_ligne_la_derniere_version_vue_est_servie(sw_execute):
    """La version « neuf » vue en ligne remplace celle de l'installation ; une panne 503 n'y entre pas."""
    assert sw_execute["panne"]["status"] == 503
    assert sw_execute["horsligne"] == {"corps": "neuf /profile.json", "status": 200}


def test_toute_autre_requete_echappe_au_service_worker(sw_execute):
    assert len(sw_execute["ignores"]) == 6
    assert [u for u, r in sw_execute["ignores"].items() if r is not None] == []


# ── Dans un vrai navigateur ───────────────────────────────────────────────────

def test_l_accueil_et_le_profil_s_ouvrent_sans_reseau():
    """Une visite, puis le serveur s'arrête. Hors du domaine publié la page n'enregistre rien
    d'elle-même (c'est ce qui protège l'aperçu) : le test le constate, puis enregistre à la main."""
    oracle_playwright.porte()
    from playwright.sync_api import sync_playwright

    class _Muet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Muet, directory=str(SITE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
            page = b.new_page()
            page.goto(base + "/", wait_until="load")
            assert page.evaluate("navigator.serviceWorker.getRegistrations().then(r => r.length)") == 0
            page.evaluate("navigator.serviceWorker.register('/sw.js')"
                          ".then(() => navigator.serviceWorker.ready).then(() => true)")
            srv.shutdown(); srv.server_close()
            page.goto(base + "/", wait_until="load")
            assert page.title() == "Robin Denis, Ingénierie Financière & Quantitative"
            assert page.evaluate("fetch('/profile.json').then(r => r.json()).then(p => p.identity.last_name)") == "Denis"
            assert page.evaluate("fetch('/cv/prefab/full_fr.pdf').then(r => r.arrayBuffer()).then(b => b.byteLength)") \
                == (SITE / "cv/prefab/full_fr.pdf").stat().st_size
            page.goto(base + "/highlights/", wait_until="load")
            assert "Robin" in page.title()
            assert page.evaluate("location.href") == base + "/highlights/"   # sans l'empreinte de l'installation
            assert page.evaluate("fetch('/match.html').then(() => 'servi', () => 'absent')") == "absent"
            b.close()
    finally:
        srv.server_close()


def test_les_pages_hors_ligne_sont_celles_du_corpus_publie():
    """Témoin indépendant : le disque. Une page de la nav partagée absente de la copie rougit."""
    pages = {rel for rel in build_pwa.fichiers().values() if rel.endswith("index.html")}
    nav = {rel for rel in corpus_publie.pages_de_la_nav_partagee() if rel != corpus_publie.PAGE_D_ERREUR}
    assert nav and nav <= pages, sorted(nav - pages)
