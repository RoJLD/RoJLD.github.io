"""`/graph/` dans un navigateur : le script pose les places prévues pour le téléphone, puis les rend.

`test_build_graph.py` garde les places calculées ; seul un moteur de rendu dit si la page les
applique. Sans Playwright, ces cas sautent (cf. `oracle_playwright`)."""
import functools
import http.server
import json
import pathlib
import sys
import threading

import pytest

ICI = pathlib.Path(__file__).resolve()
sys.path[:0] = [str(ICI.parents[1]), str(ICI.parent)]
import build_graph as bg  # noqa: E402
import oracle_playwright  # noqa: E402

# Par nœud : le centre du disque en unités du dessin, puis les rectangles à l'écran.
RELEVE = """() => ({
  viewBox: document.getElementById('graph').getAttribute('viewBox'),
  dmSans: [...document.fonts].some(f => f.family.includes('DM Sans') && f.status === 'loaded'),
  cadre: (r => [r.left, r.top, r.right, r.bottom])(document.querySelector('.g-stage').getBoundingClientRect()),
  zoom: (r => [r.left, r.top, r.right, r.bottom])(document.querySelector('.g-zoom').getBoundingClientRect()),
  noeuds: [...document.querySelectorAll('.gnode')].map(g => {
    const m = g.transform.baseVal.getItem(0).matrix, r = e => {
      const b = g.querySelector(e).getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
    return {id: g.dataset.id, x: m.e, y: m.f, disque: r('circle'), texte: r('text')}; }),
  aretes: [...document.querySelectorAll('.gedge')].map(l => [l.dataset.s, l.dataset.t,
    ...['x1', 'y1', 'x2', 'y2'].map(a => +l.getAttribute(a))]),
})"""


class _Muet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Muet, directory=str(bg.ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/graph/"
    srv.shutdown()


@pytest.fixture(scope="module")
def navigateur():
    oracle_playwright.porte()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


def _se_touchent(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > .5 and min(a[3], b[3]) - max(a[1], b[1]) > .5


def _verifier(page, fmt, quoi):
    page.evaluate("document.fonts.ready")
    vu = page.evaluate(RELEVE)
    prevu = json.loads(page.locator("#graph-data").text_content())
    f = prevu["formats"][fmt]
    assert vu["viewBox"] == f"0 0 {f['w']} {f['h']}", quoi
    assert [[n["x"], n["y"]] for n in vu["noeuds"]] == [p[:2] for p in f["places"]], quoi
    ou = {n["id"]: [n["x"], n["y"]] for n in vu["noeuds"]}
    assert all([x1, y1] == ou[s] and [x2, y2] == ou[t] for s, t, x1, y1, x2, y2 in vu["aretes"]), quoi
    c = vu["cadre"]
    for i, n in enumerate(vu["noeuds"]):
        d = n["disque"]
        assert c[0] <= d[0] and c[1] <= d[1] and d[2] <= c[2] and d[3] <= c[3], (quoi, n["id"])
        assert not _se_touchent(d, vu["zoom"]), (quoi, n["id"], "sous les boutons de zoom")
        assert not [m["id"] for m in vu["noeuds"][:i] if _se_touchent(d, m["disque"])], (quoi, n["id"])
    if vu["dmSans"]:                    # hors ligne, une autre police sert, d'une autre largeur
        for i, n in enumerate(vu["noeuds"]):
            assert not _se_touchent(n["texte"], vu["zoom"]), (quoi, n["id"], "texte sous les boutons de zoom")
            mal = [m["id"] for j, m in enumerate(vu["noeuds"]) if i != j and (
                _se_touchent(n["texte"], m["disque"]) or _se_touchent(n["texte"], m["texte"]))]
            assert not mal, (quoi, n["id"], mal)


@pytest.mark.parametrize("largeur,hauteur,fmt", [
    (390, 844, "telephone"), (390, 740, "telephone"), (360, 640, "telephone"), (320, 568, "telephone"),
    (640, 900, "telephone"),
    (768, 1024, "bureau"), (1280, 720, "bureau"), (1440, 900, "bureau")])
def test_les_places_prevues_sont_a_l_ecran_dans_les_deux_langues(navigateur, site, largeur, hauteur, fmt):
    page = navigateur.new_page(viewport={"width": largeur, "height": hauteur})
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(site)
    _verifier(page, fmt, "fr")
    page.evaluate("toggleLang()")
    _verifier(page, fmt, "en")
    assert not erreurs
    page.close()


def test_sur_un_telephone_le_noeud_suit_le_doigt_et_la_molette_garde_les_proportions(navigateur, site):
    page = navigateur.new_page(viewport={"width": 390, "height": 844})
    page.goto(site)
    disque = page.locator('.gnode[data-id="domain:quant"] circle')
    disque.scroll_into_view_if_needed()
    a = disque.bounding_box()
    x, y = a["x"] + a["width"] / 2, a["y"] + a["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y + 20, steps=3)
    page.mouse.up()
    b = disque.bounding_box()
    assert (b["x"] - a["x"], b["y"] - a["y"]) == pytest.approx((30, 20), abs=1)
    page.mouse.wheel(0, -100)
    page.wait_for_function("document.getElementById('graph').getAttribute('viewBox') !== '0 0 540 780'")
    w, h = map(float, page.get_attribute("#graph", "viewBox").split()[2:])
    assert w < 540 and h / w == pytest.approx(780 / 540)
    page.close()


def test_un_safari_ancien_garde_la_page_entiere(navigateur, site):
    """Avant la version 14, `matchMedia` n'y a pas `addEventListener` : l'appeler arrêtait le script."""
    page = navigateur.new_page(viewport={"width": 390, "height": 844})
    page.add_init_script("MediaQueryList.prototype.addEventListener = undefined")
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(site)
    assert not erreurs
    _verifier(page, "telephone", "Safari ancien")
    page.close()


def test_tourner_le_telephone_change_de_dessin_et_le_zoom_garde_ses_proportions(navigateur, site):
    page = navigateur.new_page(viewport={"width": 390, "height": 844})
    page.goto(site)
    page.click("#zoomIn")
    x, y, w, h = map(float, page.get_attribute("#graph", "viewBox").split())
    assert w == pytest.approx(540 * .8) and h / w == pytest.approx(780 / 540)
    page.set_viewport_size({"width": 844, "height": 390})
    page.wait_for_selector('#graph[viewBox="0 0 1000 700"]')
    _verifier(page, "bureau", "tourné")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_selector('#graph[viewBox="0 0 540 780"]')
    _verifier(page, "telephone", "revenu")
    page.close()


@pytest.fixture(params=[(1440, 900, False), (390, 844, True)], ids=["souris", "doigt"])
def pointeur(request, navigateur, site):
    """(page, appuyer sur un nœud) : un vrai clic de souris, ou un vrai toucher."""
    w, h, tactile = request.param
    page = navigateur.new_page(viewport={"width": w, "height": h}, has_touch=tactile, is_mobile=tactile)
    page.goto(site)

    def appuyer(nid):
        disque = page.locator(f'.gnode[data-id="{nid}"] circle')
        disque.tap() if tactile else disque.click()
    yield page, appuyer
    page.close()


def _panneau(page):
    return page.locator("#pTitle").inner_text() if page.locator("#panel").is_visible() else None


def test_un_clic_sur_un_noeud_ouvre_son_panneau(pointeur):
    """Le 2026-12-24, la souris n'ouvrait rien : `setPointerCapture` envoie le clic au SVG entier."""
    page, appuyer = pointeur
    appuyer("project:elysium")
    assert _panneau(page).startswith("ELYSIUM")
    page.keyboard.press("Escape")
    assert _panneau(page) is None
    appuyer("skill:Python")
    assert _panneau(page) == "Python"


def test_un_clic_sans_pointeur_ouvre_aussi_le_panneau(navigateur, site):
    """Celui d'une aide technique : aucun `pointerdown` ne le précède."""
    page = navigateur.new_page(viewport={"width": 1440, "height": 900})
    page.goto(site)
    page.dispatch_event('.gnode[data-id="skill:Python"] circle', "click", {"bubbles": True})
    assert _panneau(page) == "Python"
    page.close()


@pytest.mark.parametrize("largeur,hauteur", [(1440, 900), (1280, 720), (390, 844)])
def test_un_long_panneau_tient_dans_le_cadre(navigateur, site, largeur, hauteur):
    """Le cadre coupe ce qui dépasse : la croix ou le lien des nœuds les plus liés étaient hors d'atteinte."""
    page = navigateur.new_page(viewport={"width": largeur, "height": hauteur})
    page.goto(site)
    a_portee = """s => { const e = document.querySelector(s), r = e.getBoundingClientRect();
      return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) === e; }"""
    for nid in ("domain:dev", "education:ece", "domain:quant", "domain:data"):
        page.evaluate("id => openPanel(byId[id])", nid)
        page.locator(".g-stage").scroll_into_view_if_needed()
        p, c = page.locator("#panel").bounding_box(), page.locator(".g-stage").bounding_box()
        assert c["y"] <= p["y"] and p["y"] + p["height"] <= c["y"] + c["height"], nid
        assert page.evaluate(a_portee, ".gp-close"), nid
        z = page.locator(".g-zoom").bounding_box()       # un téléphone garde le panneau ET le zoom
        assert not _se_touchent(*([r["x"], r["y"], r["x"] + r["width"], r["y"] + r["height"]] for r in (p, z))), nid
        page.mouse.move(p["x"] + 40, p["y"] + 40)
        page.mouse.wheel(0, 2000)                        # un vrai défilement, celui qu'a le visiteur
        page.wait_for_function("(() => { const p = document.getElementById('panel');"
                               " return p.scrollTop + p.clientHeight >= p.scrollHeight - 1; })()")
        assert page.evaluate(a_portee, "#pGo"), nid
    page.close()


def test_en_mode_cv_un_clic_choisit_un_domaine_et_un_autre_l_enleve(pointeur):
    page, appuyer = pointeur
    page.click("#cvToggle")
    assert page.locator("#compose").is_disabled()
    appuyer("domain:quant")
    appuyer("domain:risk")
    assert page.evaluate("[...picked].sort()") == ["domain:quant", "domain:risk"]
    assert page.locator(".gnode.pick").count() == 2
    assert page.locator("#compose").inner_text().endswith("(2)") and page.locator("#compose").is_enabled()
    assert _panneau(page) is None
    appuyer("domain:risk")
    assert page.evaluate("[...picked]") == ["domain:quant"]
    appuyer("skill:Python")                              # hors domaine : son panneau, comme hors mode CV
    assert _panneau(page) == "Python"


def _glisser(page, x, y, dx, dy):
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=3)
    page.mouse.up()


def test_ni_un_petit_glisser_ni_un_clic_dans_le_vide_n_ouvrent_de_panneau(navigateur, site):
    page = navigateur.new_page(viewport={"width": 1440, "height": 900})
    page.goto(site)
    a = page.locator('.gnode[data-id="domain:quant"] circle').bounding_box()
    x, y = a["x"] + a["width"] / 2, a["y"] + a["height"] / 2
    _glisser(page, x, y, 6, 4)                           # 7 px : à peine plus que la tolérance de 5
    b = page.locator('.gnode[data-id="domain:quant"] circle').bounding_box()
    assert (b["x"] - a["x"], b["y"] - a["y"]) == pytest.approx((6, 4), abs=1)
    assert _panneau(page) is None
    page.mouse.click(x + 6, y + 4)                       # le glisser n'a pas mangé le clic suivant
    assert _panneau(page) == "Finance quantitative"
    page.keyboard.press("Escape")
    cadre = page.locator("#graph").bounding_box()
    page.mouse.click(cadre["x"] + 15, cadre["y"] + 15)   # le vide, juste après un nœud
    assert _panneau(page) is None
    _glisser(page, cadre["x"] + 15, cadre["y"] + 15, 40, 20)
    assert _panneau(page) is None
    assert page.get_attribute("#graph", "viewBox") != "0 0 1000 700"    # le dessin a bien glissé
    page.close()
