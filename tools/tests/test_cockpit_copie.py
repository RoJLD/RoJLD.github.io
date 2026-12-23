"""Le cockpit dit à l'ouverture que sa copie du site est en retard sur GitHub, avec LA commande.

Le cockpit tourne sur deux postes : un profil édité sur une copie en retard diverge, et on ne
l'apprenait qu'en publiant. Exercé contre de vrais dépôts git (un origin nu, deux clones), et
la commande affichée est réellement lancée."""
import json
import shlex
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2]
if str(SITE) not in sys.path:
    sys.path.insert(0, str(SITE))
import oracle_playwright  # noqa: E402
from tools.cockpit import publication, server  # noqa: E402
from tools.cockpit.pages import accueil, copie, layout  # noqa: E402


def _g(racine, *args):
    return subprocess.run(["git", "-C", str(racine), *args], capture_output=True, text=True, check=True).stdout


def _clone(origin, dossier):
    subprocess.run(["git", "clone", "-q", str(origin), str(dossier)], check=True, capture_output=True)
    _g(dossier, "config", "user.email", "test@example.org")
    _g(dossier, "config", "user.name", "Test")
    _g(dossier, "symbolic-ref", "HEAD", "refs/heads/main")
    return dossier


def _commit(clone, contenu, pousser=True):
    (clone / "profile.json").write_text(contenu, encoding="utf-8")
    _g(clone, "add", "-A")
    _g(clone, "commit", "-q", "-m", contenu)
    if pousser:
        _g(clone, "push", "-q", "origin", "HEAD:main")


@pytest.fixture
def postes(tmp_path, monkeypatch):
    """(ce poste, l'autre poste), à jour l'un et l'autre. Un espace dans le chemin, exprès."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    autre = _clone(origin, tmp_path / "autre")
    _commit(autre, "un")
    ici = _clone(origin, tmp_path / "mon site")
    monkeypatch.setattr(copie, "RACINE", ici)
    return ici, autre


def test_une_copie_a_jour_ne_dit_rien(postes):
    assert publication.copie(postes[0]) == {"niveau": "a_jour", "message": "", "commande": None}


def test_une_avance_seule_ne_dit_rien(postes):
    _commit(postes[0], "local", pousser=False)
    assert publication.copie(postes[0])["niveau"] == "a_jour"


def test_un_retard_est_dit_et_sa_commande_met_a_jour(postes):
    ici, autre = postes
    _commit(autre, "deux")
    _commit(autre, "trois")
    c = publication.copie(ici)
    assert c["niveau"] == "retard" and "en retard de 2 commits sur GitHub" in c["message"]
    subprocess.run(shlex.split(c["commande"], posix=True), check=True, capture_output=True)
    assert (ici / "profile.json").read_text(encoding="utf-8") == "trois"
    assert publication.copie(ici)["niveau"] == "a_jour"


def test_un_retard_avec_des_modifications_ici_les_annonce(postes):
    ici, autre = postes
    _commit(autre, "deux")
    (ici / "profile.json").write_text("en cours", encoding="utf-8")
    c = publication.copie(ici)
    assert "en retard de 1 commit sur" in c["message"] and "1 fichier(s) modifié(s) ici" in c["message"]
    refus = subprocess.run(shlex.split(c["commande"]), capture_output=True)
    assert refus.returncode != 0 and (ici / "profile.json").read_text(encoding="utf-8") == "en cours"


def test_une_divergence_est_dite_sans_commande(postes):
    ici, autre = postes
    _commit(ici, "local", pousser=False)
    _commit(autre, "deux")
    c = publication.copie(ici)
    assert c["niveau"] == "divergence" and c["commande"] is None
    assert "1 commit(s) ici seulement, 1 sur GitHub seulement" in c["message"]


def test_hors_de_main_la_commande_ramene_sur_main(postes):
    ici, autre = postes
    _g(ici, "checkout", "-q", "-b", "essai")
    _commit(autre, "deux")
    c = publication.copie(ici)
    assert c["niveau"] == "retard" and "la branche essai" in c["message"] and c["commande"].endswith(" switch main")


def test_github_injoignable_est_dit_jamais_tu(postes, tmp_path):
    ici, autre = postes
    _g(ici, "remote", "set-url", "origin", str(tmp_path / "absent.git"))
    c = publication.copie(ici)
    assert c["niveau"] == "inconnu" and c["commande"] is None and "non comparée à GitHub : " in c["message"]


def test_un_retard_deja_connu_reste_dit_sans_reseau(postes, tmp_path):
    ici, autre = postes
    _commit(autre, "deux")
    _g(ici, "fetch", "-q", "origin")
    _g(ici, "remote", "set-url", "origin", str(tmp_path / "absent.git"))
    c = publication.copie(ici)
    assert c["niveau"] == "retard" and "dernier relevé connu" in c["message"]


@pytest.mark.parametrize("page, attendu", [("accueil", True), ("cms", True), ("edit", True), ("site", True),
                                           ("atelier", False), ("career-ops", False), ("anthropos", False)])
def test_le_bandeau_est_sur_l_accueil_et_les_pages_d_edition(page, attendu):
    assert ('id="copie"' in layout.render("__NAV__", "t", page=page)) is attendu


@pytest.fixture
def base(postes, monkeypatch):
    monkeypatch.setattr(accueil, "CARTES", [accueil.carte_profil])
    srv = server.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _copie(base):
    with urllib.request.urlopen(base + "/copie", timeout=20) as r:
        assert r.status == 200 and r.headers["Cache-Control"] == "no-store"
        return json.loads(r.read().decode("utf-8"))


def test_la_route_rend_l_etat_et_les_quatre_pages_la_lisent(base, postes):
    _commit(postes[1], "deux")
    assert _copie(base)["niveau"] == "retard"
    for chemin in ("/", "/cms", "/edit", "/site"):
        with urllib.request.urlopen(base + chemin, timeout=20) as r:
            assert "fetch('/copie')" in r.read().decode("utf-8"), chemin


def test_une_erreur_imprevue_est_rendue_au_bandeau(base, monkeypatch):
    def casse(racine):
        raise FileNotFoundError("git")

    monkeypatch.setattr(publication, "copie", casse)
    c = _copie(base)
    assert c["niveau"] == "inconnu" and "FileNotFoundError: git" in c["message"]


def test_le_bandeau_se_voit_dans_un_navigateur(base, postes):
    """Muet à jour ; en retard, le message et la commande sont lisibles ; muet après la commande."""
    oracle_playwright.porte()
    from playwright.sync_api import sync_playwright
    ici, autre = postes
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        erreurs = []
        page.on("pageerror", lambda e: erreurs.append(str(e)))

        def ouvrir(chemin):
            with page.expect_response("**/copie"):
                page.goto(base + chemin, wait_until="load")
            page.wait_for_timeout(100)
            return page.locator("#copie")

        assert not ouvrir("/").is_visible()
        _commit(autre, "deux")
        for chemin in ("/", "/cms", "/edit", "/site"):
            bandeau = ouvrir(chemin)
            assert bandeau.is_visible(), chemin
            assert "en retard de 1 commit" in bandeau.text_content(), chemin
            assert bandeau.locator("code").text_content() == f'git -C "{ici}" pull --ff-only origin main', chemin
        subprocess.run(shlex.split(bandeau.locator("code").text_content()), check=True, capture_output=True)
        assert not ouvrir("/").is_visible()
        assert erreurs == []
        b.close()
