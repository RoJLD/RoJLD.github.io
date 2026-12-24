"""L'accueil et les démos dans un navigateur : défiler, prendre le CV au clavier, imprimer, nommer un curseur.

Quatre gestes de visiteur que la lecture du HTML ne juge pas. Sans Playwright, ces cas sautent
(cf. `oracle_playwright`)."""
import functools
import http.server
import pathlib
import sys
import threading

import pytest

ICI = pathlib.Path(__file__).resolve()
RACINE = ICI.parents[2]
sys.path.insert(0, str(ICI.parent))
import oracle_playwright  # noqa: E402

FOCUS_DANS = "s => !!document.activeElement.closest(s)"


class _Muet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Muet, directory=str(RACINE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture(scope="module")
def navigateur():
    oracle_playwright.porte()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(navigateur, site):
    ctx = navigateur.new_context(viewport={"width": 1440, "height": 900})
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(site) else r.abort())
    p = ctx.new_page()
    p.goto(site + "/")
    p.wait_for_load_state("networkidle")                 # le bouton CV n'ouvre sa fenêtre qu'une fois ses données lues
    yield p
    ctx.close()


def test_la_molette_au_dessus_de_la_frise_fait_defiler_la_page(page):
    """Le 2026-12-24, la frise prenait toute la molette : 25 crans, et la page ne bougeait pas."""
    page.evaluate("document.getElementById('journeyScroll').scrollIntoView({block: 'center', behavior: 'instant'})")
    r = page.locator("#journeyScroll").bounding_box()
    page.mouse.move(r["x"] + r["width"] / 2, r["y"] + 10)
    avant = page.evaluate("scrollY")
    page.mouse.wheel(0, 300)
    page.wait_for_function("y => scrollY > y + 200", arg=avant, timeout=5000)


def test_glisser_la_frise_la_parcourt_sans_ouvrir_de_fenetre(page):
    """Lâcher la souris au-dessus d'un jalon ouvrait sa fenêtre."""
    page.locator("#journeyScroll").scroll_into_view_if_needed()
    r = page.locator("#journeyScroll").bounding_box()
    page.mouse.move(r["x"] + 500, r["y"] + 60)
    page.mouse.down()
    page.mouse.move(r["x"] + 350, r["y"] + 60, steps=3)
    page.mouse.up()
    assert page.evaluate("document.getElementById('journeyScroll').scrollLeft") == pytest.approx(150, abs=2)
    assert page.locator(".modal-ov.open").count() == 0
    page.mouse.click(r["x"] + 350, r["y"] + 60)
    assert page.locator(".modal-ov.open").count() == 1


def test_le_cv_s_obtient_au_clavier(page):
    """Il fallait 24 Tab pour atteindre la première option, derrière une fenêtre jamais annoncée."""
    page.focus(".pill[data-cv]")
    page.keyboard.press("Enter")
    fenetre = page.get_by_role("dialog", name="Télécharger le CV")
    assert fenetre.is_visible() and page.evaluate(FOCUS_DANS, ".cvx-modal")
    textes = []
    for _ in range(4):                                   # trois options, puis retour à la première
        page.keyboard.press("Tab")
        textes.append(page.evaluate("document.activeElement.querySelector('b').textContent"))
    assert textes == ["CV complet", "Par profil", "Composer", "CV complet"]
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("document.activeElement.querySelector('b').textContent") == "Par profil"
    page.keyboard.press("Enter")                         # la vue change : le focus reste dans la fenêtre
    assert page.evaluate(FOCUS_DANS, ".cvx-modal")
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    with page.expect_download() as d:
        page.keyboard.press("Enter")
    assert d.value.suggested_filename.endswith("_fr.pdf")
    assert not fenetre.is_visible() and page.evaluate("document.activeElement.matches('.pill[data-cv]')")


def test_une_fenetre_de_la_frise_garde_le_focus_puis_le_rend(page):
    jalon = page.locator(".ht-item").nth(3)
    jalon.focus()
    page.keyboard.press("Enter")
    titre = page.locator(".modal-ov.open h3").inner_text()
    assert page.get_by_role("dialog", name=titre).is_visible()
    for _ in range(3):
        page.keyboard.press("Tab")
        assert page.evaluate(FOCUS_DANS, ".modal-ov.open")
    page.keyboard.press("Escape")
    assert page.locator(".modal-ov.open").count() == 0
    assert jalon.evaluate("e => e === document.activeElement")
    page.keyboard.press("Tab")                           # la page est de nouveau libre
    assert page.locator(".ht-item").nth(4).evaluate("e => e === document.activeElement")


def test_deux_fenetres_ouvertes_de_suite_rendent_la_touche_tab(page):
    """Une aide technique peut activer un jalon derrière la fenêtre ouverte."""
    page.evaluate("[2, 3].forEach(i => document.querySelectorAll('.ht-item')[i].click())")
    page.keyboard.press("Escape")
    vus = set()
    for _ in range(3):
        page.keyboard.press("Tab")
        assert not page.evaluate(FOCUS_DANS, ".modal-ov")
        vus.add(page.evaluate("document.activeElement.outerHTML"))
    assert len(vus) == 3


def test_l_accueil_imprime_montre_chaque_section_en_clair(page):
    """Une section pas encore défilée s'imprimait blanche."""
    page.locator(".ht-item").first.click()               # une fenêtre ouverte ne couvre pas la feuille
    page.set_viewport_size({"width": 720, "height": 1000})
    page.emulate_media(media="print")
    assert not page.locator(".modal-ov.open").is_visible()
    cadre = page.locator("#journeyScroll").evaluate("e => e.scrollWidth - e.clientWidth")
    assert cadre <= 0, "la frise imprimée est coupée"
    page.evaluate("dispatchEvent(new Event('beforeprint'))")
    assert set(page.evaluate("[...document.querySelectorAll('.rv')].map(e => getComputedStyle(e).opacity)")) == {"1"}
    assert page.get_attribute("html", "data-theme") == "light"
    page.evaluate("dispatchEvent(new Event('afterprint'))")
    assert page.get_attribute("html", "data-theme") == "dark"
    assert page.evaluate("localStorage.getItem('theme')") is None


def test_chaque_curseur_de_demo_a_un_nom(page, site):
    page.goto(site + "/demos/")
    for ident, nom in (("slS", "Spot"), ("slK", "Strike"), ("slV", "Volatilité"), ("slT", "Maturité")):
        assert page.locator(f"#{ident}").evaluate("e => e.labels.length === 1 && e.labels[0].textContent").startswith(nom)
