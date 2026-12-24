"""Le contrôle des faits du CV (tools/faits_cv.py) : ce qui est un fait, ce que vaut un accord,
et ce que voit une PR une fois fusionnée. Les personnes et les valeurs sont inventées."""
from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path

import pytest

from tools import faits_cv as f

RACINE = Path(__file__).resolve().parents[2]
DDR = "ddr-2026-01-01-exemple"

PROFIL = {
    "$updated": "2026-01-01",
    "domains": [{"id": "quant", "label": {"fr": "Quant"}}],
    "identity": {"first_name": "Camille", "phone": ""},
    "experiences": [
        {"id": "acme", "company": "Acme", "end": None, "domains": ["quant"], "relevance": {"quant": 0.5},
         "bullets": {"fr": ["Équipe de 4 personnes", "Rapport hebdomadaire"]}},
        {"id": "globex", "company": "Globex", "end": "2024", "domains": [], "relevance": {}, "bullets": {"fr": []}},
    ],
    "certifications": ["A", "B"],
}


def change(fonction):
    nouveau = copy.deepcopy(PROFIL)
    fonction(nouveau)
    return f.faits_changes(PROFIL, nouveau)


# --- ce qui est un fait -----------------------------------------------------------------------

def test_un_fait_change_est_nomme_avec_ses_deux_valeurs():
    assert change(lambda p: p["experiences"][0].update(company="Initech")) == [
        (("experiences", "acme", "company"), "Acme", "Initech")]


def test_une_puce_retouchee_se_lit_avant_apres():
    assert change(lambda p: p["experiences"][0]["bullets"]["fr"].__setitem__(0, "Équipe de 5 personnes")) == [
        (("experiences", "acme", "bullets", "fr", "[]"), "Équipe de 4 personnes", "Équipe de 5 personnes")]


def test_un_fait_ajoute_et_un_fait_retire():
    assert change(lambda p: p["certifications"].append("C")) == [(("certifications", "[]"), f.ABSENT, "C")]
    assert change(lambda p: p["certifications"].remove("A")) == [(("certifications", "[]"), "A", f.ABSENT)]
    assert change(lambda p: p["experiences"].pop()) == [
        (("experiences", "globex"), PROFIL["experiences"][1], f.ABSENT)]


def test_un_champ_inconnu_est_un_fait():
    assert change(lambda p: p.update(prix=["Médaille"])) == [(("prix",), f.ABSENT, ["Médaille"])]


def test_absent_nul_et_types_voisins_ne_se_confondent_pas():
    assert change(lambda p: p["experiences"][0].pop("end")) == [(("experiences", "acme", "end"), None, f.ABSENT)]
    for a, b in ((1, True), (1, 1.0), (0, False), ("1", 1)):
        assert f.faits_changes({"x": a}, {"x": b}) == [(("x",), a, b)]
        assert f.faits_changes({"x": [a]}, {"x": [b]}) == [(("x", "[]"), a, b)]


def test_un_doublon_ajoute_dans_une_liste_se_voit():
    assert change(lambda p: p["certifications"].append("A")) == [(("certifications", "[]"), f.ABSENT, "A")]


@pytest.mark.parametrize("fonction", [
    lambda p: p.update({"$updated": "2026-02-02"}),
    lambda p: p["domains"][0]["label"].update(fr="Quantitatif"),
    lambda p: p["experiences"].reverse(),
    lambda p: p["certifications"].reverse(),
    lambda p: p["experiences"][0].update(domains=["data"], relevance={"quant": 0.9}),
])
def test_la_presentation_et_l_ordre_restent_libres(fonction):
    assert change(fonction) == []


def _feuilles(valeur, chemin=(), cles=()):
    """Chaque valeur simple : (son chemin d'accès, son chemin tel que le contrôle le nomme)."""
    if isinstance(valeur, dict):
        for c, v in valeur.items():
            yield from _feuilles(v, chemin + (c,), cles + (c,))
    elif isinstance(valeur, list):
        for i, v in enumerate(valeur):
            yield from _feuilles(v, chemin + (i,), cles + (v["id"] if isinstance(v, dict) and "id" in v else "[]",))
    else:
        yield chemin, cles


def test_aucune_valeur_du_vrai_profil_ne_change_sans_etre_vue():
    profil = json.loads((RACINE / "profile.json").read_text(encoding="utf-8"))
    vues = {True: 0, False: 0}
    for chemin, cles in list(_feuilles(profil)):
        parent = profil
        for c in chemin[:-1]:
            parent = parent[c]
        ancienne = parent[chemin[-1]]
        parent[chemin[-1]] = "valeur inventée"
        avant = json.loads((json.dumps(profil)))
        parent[chemin[-1]] = ancienne
        libre = f.est_presentation(cles)
        assert bool(f.faits_changes(profil, avant)) is not libre, cles
        vues[libre] += 1
    assert vues[False] > 500 and vues[True] > 10


def test_chaque_exception_designe_un_champ_du_vrai_profil():
    """Une exception devenue sans objet libérerait en silence un futur champ du même nom."""
    profil = json.loads((RACINE / "profile.json").read_text(encoding="utf-8"))
    for cle, *reste in f.PRESENTATION:
        assert cle in profil
        if reste:
            assert any(reste[-1] in element for element in profil[cle]), (cle, *reste)


# --- l'empreinte ------------------------------------------------------------------------------

def test_l_empreinte_ne_vaut_que_pour_ces_lignes():
    def avec(texte, *autres):
        return f.empreinte([(("a",), "x", texte), *autres])
    assert avec("y") == avec("y")
    autre = (("b",), 1, 2)
    assert avec("y", autre) == f.empreinte([autre, (("a",), "x", "y")])
    toutes = [avec("y"), avec("z"), avec("y", autre), avec(f.ABSENT), avec(None), avec([]),
              f.empreinte([(("a",), "y", "x")]), f.empreinte([(("b",), "x", "y")])]
    assert len(set(toutes)) == len(toutes)


def test_les_caracteres_invisibles_sont_montres():
    assert f._lisible("a\u200bb\u00a0c\nd") == '"a\\u200bb\\u00a0c\\nd"'
    assert f._lisible("Équipe") == '"Équipe"'


# --- un dépôt, une PR -------------------------------------------------------------------------

class Depot:
    def __init__(self, chemin: Path):
        self.chemin = chemin
        self.git("init", "-q", "-b", "main")
        self.commit(PROFIL, "départ")

    def git(self, *args) -> str:
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
               "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
               "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org"}
        return subprocess.run(["git", "-C", str(self.chemin), *args], check=True, capture_output=True, text=True,
                              encoding="utf-8", env=env, stdin=subprocess.DEVNULL).stdout.strip()

    def commit(self, profil, message):
        """`profil` : un dict, un texte brut, ou None pour un commit sans changement (l'accord)."""
        if profil is not None:
            texte = profil if isinstance(profil, str) else json.dumps(profil, ensure_ascii=False, indent=2) + "\n"
            (self.chemin / "profile.json").write_bytes(texte.encode("utf-8"))
            self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def branche(self):
        self.git("switch", "-q", "-c", "pr")

    def accord(self, cle, reference=DDR):
        self.commit(None, f"Accord de Robin\n\nAccord-CV: {cle} {reference}")


@pytest.fixture
def depot(tmp_path, monkeypatch):
    dossier = tmp_path / "depot"
    dossier.mkdir()
    monkeypatch.chdir(dossier)
    d = Depot(dossier)
    d.branche()
    return d


def lancer(capsys):
    code = f.main(["--base", "main", "--tete", "pr"])
    sortie = capsys.readouterr()
    return code, sortie.out + sortie.err


def avec(**identite):
    p = copy.deepcopy(PROFIL)
    p["identity"].update(identite)
    return p


CLE = f.empreinte([(("identity", "first_name"), "Camille", "Dominique")])


def test_refus_sans_accord_puis_accord(depot, capsys):
    depot.commit(avec(first_name="Dominique"), "prénom")
    code, texte = lancer(capsys)
    assert code == 1
    assert "identity.first_name" in texte and '"Camille"' in texte and '"Dominique"' in texte
    assert f"Accord-CV: {CLE}" in texte
    depot.accord(CLE)
    code, texte = lancer(capsys)
    assert code == 0 and DDR in texte


def test_une_ligne_retouchee_apres_l_accord_en_redemande_un(depot, capsys):
    depot.commit(avec(first_name="Dominique"), "prénom")
    depot.accord(CLE)
    depot.commit(avec(first_name="Dominique", phone="000"), "téléphone")
    assert lancer(capsys)[0] == 1


@pytest.mark.parametrize("message", [
    f"Accord\n\nAccord-CV: {'0' * 16} {DDR}",
    f"Accord\n\nAccord-CV: {CLE}",
    f"Accord\n\nAccord-CV: {CLE} oui",
    f"Accord\n\nAccord-CV: {CLE} {DDR}\n\nLe paragraphe final n'est pas l'accord.",
])
def test_un_accord_faux_incomplet_ou_mal_place_ne_vaut_rien(depot, capsys, message):
    depot.commit(avec(first_name="Dominique"), "prénom")
    depot.commit(None, message)
    assert lancer(capsys)[0] == 1


def test_un_accord_deja_sur_main_ne_ressert_pas(depot, capsys):
    depot.git("switch", "-q", "main")
    depot.accord(CLE)
    depot.git("switch", "-q", "pr")
    depot.git("merge", "-q", "--ff-only", "main")
    depot.commit(avec(first_name="Dominique"), "prénom")
    assert lancer(capsys)[0] == 1


def test_rien_a_accorder_pour_la_mise_en_page(depot, capsys):
    p = copy.deepcopy(PROFIL)
    p["$updated"] = "2026-03-03"
    p["experiences"].reverse()
    depot.commit(p, "ordre et date")
    (depot.chemin / "style.css").write_text("body{}", encoding="utf-8")
    depot.git("add", "-A")
    depot.commit(None, "style")
    assert lancer(capsys)[0] == 0


def test_un_fait_change_sur_main_n_est_pas_reproche_a_la_branche_en_retard(depot, capsys):
    (depot.chemin / "style.css").write_text("body{}", encoding="utf-8")
    depot.git("add", "-A")
    depot.commit(None, "style")
    depot.git("switch", "-q", "main")
    depot.commit(avec(first_name="Dominique"), "publié depuis le cockpit")
    assert lancer(capsys)[0] == 0


def _double(p):
    return json.dumps(p, ensure_ascii=False).replace('"first_name"', '"first_name": "Dominique", "first_name"', 1)


@pytest.mark.parametrize("contenu", ["{", "[]", '{"x": NaN}', _double(PROFIL)])
def test_un_profil_illisible_est_refuse(depot, capsys, contenu):
    depot.commit(contenu, "cassé")
    code, texte = lancer(capsys)
    assert code == 2 and "comparaison impossible" in texte


def test_un_profil_supprime_un_conflit_ou_une_branche_inconnue_sont_refuses(depot, capsys):
    assert f.main(["--base", "main", "--tete", "nulle-part"]) == 2
    depot.commit(avec(first_name="Dominique"), "prénom")
    depot.git("switch", "-q", "main")
    depot.commit(avec(first_name="Claude"), "autre prénom")
    assert lancer(capsys)[0] == 2
    depot.git("switch", "-q", "-C", "pr", "main")
    depot.git("rm", "-q", "profile.json")
    depot.commit(None, "supprimé")
    assert lancer(capsys)[0] == 2


# --- le contrôle GitHub -----------------------------------------------------------------------

def test_le_controle_github_juge_avec_la_version_de_main_et_ignore_le_cockpit():
    texte = (RACINE / ".github" / "workflows" / "faits-du-cv.yml").read_text(encoding="utf-8")
    lignes = [li.strip() for li in texte.splitlines() if not li.strip().startswith("#")]
    assert "pull_request_target:" in lignes           # le contrôle vient de main, la PR ne peut pas l'affaiblir
    assert not any(li.startswith(("push:", "pull_request:")) for li in lignes)   # le cockpit pousse sur main
    assert not any(li.startswith(("ref:", "paths:", "paths-ignore:")) for li in lignes)
    assert "contents: read" in lignes
    assert "faits-du-cv:" in lignes                   # le nom coché dans les réglages de GitHub
