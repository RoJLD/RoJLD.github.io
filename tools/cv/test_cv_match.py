"""Lecture d'une fiche SANS IA (cv_match) et choix du mode (cv_target.cibler). Fiches inventées."""
from __future__ import annotations

import copy
import json
import pathlib

import pytest

import cv_match
import cv_render
import cv_select
import cv_target

_PROFIL = pathlib.Path(__file__).resolve().parents[2] / "profile.json"

FICHE_FR = """Analyste quantitatif options, premier poste (inventé)

Rejoignez Banque Exemple, à Paris.

Vos missions
- Construire des payoffs de warrants et contribuer à la structuration
- Entretenir le moteur de valorisation, en Python et en C++

Votre profil
- Calcul stochastique et Monte-Carlo
- Murex serait un plus
"""
FICHE_DEV = """Back-end Software Engineer

Responsibilities
- Build REST APIs in Java and Python, with unit tests and CI/CD
- Run microservices on Kubernetes and AWS
Requirements
- Strong SQL, Git and Docker
"""


@pytest.fixture
def profil():
    return {
        "domains": [{"id": d} for d in ("quant", "risk", "finance", "data", "dev", "infra")],
        "experiences": [
            {"id": "a", "company": "Alpha SA", "title": "Dev", "start": "2024", "domains": ["dev"],
             "relevance": {"quant": 0.2, "risk": 0.1, "dev": 0.9, "general": 0.5},
             "bullets": {"fr": ["Rédaction de rapports", "API REST en Python"], "en": ["Wrote reports", "REST API in Python"]}},
            {"id": "b", "company": "Beta SA", "title": "Quant", "start": "2022", "domains": ["quant"],
             "relevance": {"quant": 0.9, "risk": 0.4, "dev": 0.2, "general": 0.5},
             "bullets": {"fr": ["Pricing par Monte-Carlo"], "en": ["Monte Carlo pricing"]}},
        ],
        "projects": [
            {"id": "pfe", "name": "PFE", "type": "academic", "date": "2025", "domains": ["quant"],
             "cv": {"title": {"fr": "Projet de couverture", "en": "Hedging project"},
                    "bullets": {"fr": ["Stratégies de couverture par collar, modèle de Heston"], "en": ["Collar hedging, Heston model"]}}},
            {"id": "robot", "name": "Robot", "type": "personal", "cv": {"bullets": {"fr": ["Pince imprimée"], "en": ["Printed gripper"]}}},
            {"id": "sans-puce", "name": "Pricer", "type": "academic", "summary": "Pricing de produits dérivés"},
        ],
        "skills": {"programming": [{"name": "Java"}, {"name": "C++"}, {"name": "Python"}], "finance": [{"name": "Trésorerie"}]},
    }


def lire(fiche, profil):
    return cv_target.cibler(fiche, profil, "dictionnaire")


def ids(vue):
    return {x["id"] for x in vue}


# ── le dictionnaire lui-même ─────────────────────────────────────────────────

def test_le_dictionnaire_ne_vise_que_des_domaines_et_cles_du_profil():
    p = json.loads(_PROFIL.read_text(encoding="utf-8"))
    doms, cles = set(cv_target.known_domains(p)), set(cv_target.known_relevance_keys(p))
    for t in cv_match.lexique()["termes"]:
        assert set(t["domaines"]) <= doms, t["id"]
        assert set(t["cles"]) <= cles, t["id"]
        assert t.get("mots") or t.get("exact"), t["id"]


def test_chaque_mot_du_dictionnaire_se_retrouve_lui_meme():
    lex = cv_match.lexique()
    for t in lex["termes"]:
        for m in (t.get("mots") or []) + (t.get("exact") or []):
            assert t["id"] in cv_match.termes_de(f"Nous cherchons {m}, vraiment.", lex), (t["id"], m)


@pytest.mark.parametrize("phrase, absent", [
    ("You will excel at what you do and react quickly", "vba"), ("You will react quickly", "js"),
    ("R&D and research teams", "r"), ("our obligations to clients", "taux"),
    ("une transformation digitale ambitieuse", "exotiques"), ("accounting for transaction costs", "comptabilite"),
    ("unstructured data, well structured code", "structures"), ("he derives value from it", "derives"),
    ("an oracle network for DeFi", "plsql"), ("JavaScript only", "java"), ("C++ only", "csharp"),
    ("valorisation des données clients", "pricing"), ("en conformité avec le RGPD", "reglementaire"), ("Paris, FRA", "taux"),
    ("Go live in March", "go"), ("R&D, recherche", "r"),
])
def test_faux_amis(phrase, absent):
    assert absent not in cv_match.termes_de(phrase, cv_match.lexique())


@pytest.mark.parametrize("phrase, terme", [
    ("Modèles stochastiques", "modeles-sto"), ("STOCHASTIC MODELS", "modeles-sto"), ("produits  dérivés", "derives"),
    ("Python/C++.", "cpp"), ("fixed-income desk", "taux"), ("software-engineering", "genie-log"), ("R, SAS, Python", "r"),
    ("R, SAS, Python", "sas"), ("3 years of Go", "go"), ("risques opérationnels", "risque-op"), ("daily VaR", "risque-marche"), ("Monte Carlo", "monte-carlo"), ("(SQL, PL/SQL)", "plsql"),
])
def test_variantes_reconnues(phrase, terme):
    assert terme in cv_match.termes_de(phrase, cv_match.lexique())


# ── la fiche ─────────────────────────────────────────────────────────────────

def test_lecture_complete(profil):
    c = lire(FICHE_FR, profil)
    assert c["relevance_key"] == "quant" and c["market"] == "FR"
    assert c["company"] == "Banque Exemple"
    assert c["job_title"] == "Analyste quantitatif options, premier poste (inventé)"
    assert all(r in FICHE_FR for r in c["requirements"]) and c["requirements"]
    m = c["match"]
    assert {"pricing", "monte-carlo"} <= ids(m["couverts"])
    assert {"structures", "payoffs"} <= ids(m["manquants"])
    assert [x["souhaite"] for x in m["manquants"] if x["id"] == "outils-marche"] == [True]
    assert [x["faible"] for x in m["couverts"] if x["id"] == "cpp"] == [True]      # citée, jamais prouvée
    assert 0 < m["couverture"] < 100


def test_autre_offre_autre_cv(profil):
    q, d = lire(FICHE_FR, profil), lire(FICHE_DEV, profil)
    assert (q["relevance_key"], d["relevance_key"]) == ("quant", "dev")
    assert [e["id"] for e in cv_select.select_experiences(profil, q)] == ["b", "a"]
    assert [e["id"] for e in cv_select.select_experiences(profil, d)] == ["a", "b"]   # aucune écartée


def test_meme_fiche_meme_resultat(profil):
    assert lire(FICHE_FR, profil) == lire(FICHE_FR, profil)


@pytest.mark.parametrize("fiche", ["", "   ", "Bonjour, on recrute !", "Python"])
def test_fiche_trop_pauvre_est_refusee(profil, fiche):
    from tools.cockpit.pages import cv as page
    c = lire(fiche, profil)
    assert page.ciblage_degrade(c) and not page.verdict_ciblage(c)["livrer"]


def test_un_cabinet_n_est_pas_l_employeur(profil):
    f = "Acme Recrutement recherche, pour le compte de son client, un quant Python, SQL, pricing."
    assert lire(f, profil)["company"] is None


def test_possessif_et_employeurs_multiples_restent_vides(profil):
    assert lire("Join Acme’s Growth team. Python, SQL, Docker.", profil)["company"] is None
    assert lire("Chez Alpha et plus tard chez Gamma. Python, SQL, Docker.", profil)["company"] is None


# ── le document : réordonné, jamais augmenté ──────────────────────────────────

def test_le_cv_ne_dit_rien_de_plus(profil):
    avant = copy.deepcopy(profil)
    c, scv = cv_target.targeted_structured_cv(FICHE_DEV, profil, "fr", mode="dictionnaire")
    assert profil == avant                                                   # le profil n'est pas touché
    assert [s["bullets"] for s in scv["sections"]][0] == ["API REST en Python", "Rédaction de rapports"]
    assert sorted(scv["skills_top"]) == sorted(["Java", "C++", "Python", "Trésorerie"])
    assert scv["skills_top"][:3] == ["Java", "Python", "C++"]                # la catégorie demandée passe devant
    rendu = cv_render.render_html(scv)
    for x in c["match"]["manquants"]:
        assert x["fr"] not in rendu


def test_un_mot_banal_ne_deplace_pas_une_puce(profil):
    """Python est demandé par l'offre quant, mais ce n'est pas son cœur : l'ordre de Robin reste."""
    scv = cv_target.targeted_structured_cv(FICHE_FR, profil, "fr", mode="dictionnaire")[1]
    assert [s["bullets"] for s in scv["sections"] if s["company"] == "Alpha SA"] == [["Rédaction de rapports", "API REST en Python"]]


def test_deux_langues_gardent_le_meme_ordre(profil):
    fr = cv_target.targeted_structured_cv(FICHE_DEV, profil, "fr", mode="dictionnaire")[1]
    en = cv_target.targeted_structured_cv(FICHE_DEV, profil, "en", mode="dictionnaire")[1]
    assert en["sections"][0]["bullets"] == ["REST API in Python", "Wrote reports"]
    assert len(fr["sections"]) == len(en["sections"])


def test_seuls_les_projets_rediges_et_appeles_entrent(profil):
    c, scv = cv_target.targeted_structured_cv(FICHE_FR.replace("Monte-Carlo", "couverture dynamique"), profil, "fr", mode="dictionnaire")
    assert c["projects_ids"] == ["pfe"]
    assert scv["projects"][0]["name"] == "Projet de couverture" and scv["projects"][0]["bullets"]
    html = cv_render.render_html(scv)
    assert "Projets</h2>" in html and "collar" in html


def test_le_cv_public_n_a_pas_de_section_projets(profil):
    scv = cv_select.build_structured_cv(profil, profil["experiences"], "fr", {})
    assert "projects" not in scv and "Projets</h2>" not in cv_render.render_html(scv)


# ── la prise IA ──────────────────────────────────────────────────────────────

def _ia(**champs):
    base = {"relevance_key": "risk", "min_relevance": 0.4, "domains_in": ["risk"], "keywords": ["kdb"],
            "company": None, "job_title": None, "requirements": [], "register": "formel", "market": None}
    return lambda _prompt: json.dumps({**base, **champs})


def test_un_complete_fn_sans_mode_reste_l_ia(profil):
    assert cv_target.cibler(FICHE_FR, profil, complete_fn=_ia()) == cv_target.extract_cfg(FICHE_FR, profil, complete_fn=_ia())


def test_le_dictionnaire_n_appelle_jamais_l_ia(profil):
    def boum(_p):
        raise AssertionError("l'IA ne doit pas être appelée")
    assert cv_target.cibler(FICHE_FR, profil, "dictionnaire", boum)["match"]["lu_par"] == "dictionnaire"


def test_mixte_complete_sans_rien_retirer(profil):
    fiche = FICHE_FR.replace("Rejoignez Banque Exemple, à Paris.", "Banque Exemple, à Paris.")
    seul = lire(fiche, profil)
    assert seul["company"] is None
    c = cv_target.cibler(fiche, profil, "mixte", _ia(company="Banque Exemple", market="UK"))
    assert c["company"] == "Banque Exemple" and c["market"] == "FR"          # trouvé : gardé ; absent : complété
    assert c["relevance_key"] == seul["relevance_key"] and "risk" in c["domains_in"] and "kdb" in c["keywords"]
    assert c["register"] == "formel" and c["match"]["lu_par"] == "dictionnaire + IA"


def test_mixte_une_entreprise_inventee_est_rejetee(profil):
    c = cv_target.cibler(FICHE_DEV, profil, "mixte", _ia(company="Société Fantôme"))
    assert c["company"] is None


def test_mixte_garde_le_dictionnaire_quand_l_ia_se_tait(profil):
    def panne(_p):
        raise RuntimeError("injoignable")
    c = cv_target.cibler(FICHE_FR, profil, "mixte", panne)
    assert c["match"]["couverture"] and "sans réponse" in c["match"]["ia"]


def test_mode_par_defaut_et_mode_inconnu(profil, monkeypatch):
    monkeypatch.delenv("CV_CIBLAGE", raising=False)
    assert cv_target.mode_par_defaut() == "dictionnaire"
    monkeypatch.setenv("CV_CIBLAGE", "mixte")
    assert cv_target.mode_par_defaut() == "mixte"
    monkeypatch.setenv("CV_CIBLAGE", "nimporte")
    assert cv_target.mode_par_defaut() == "dictionnaire"
    with pytest.raises(ValueError):
        cv_target.cibler(FICHE_FR, profil, "nimporte")


def test_analyse_de_la_page(profil):
    from tools.cockpit.pages import cv as page
    a = page.analyser_offre(FICHE_FR, profil, "fr", "dictionnaire")
    assert a["degrade"] is False and a["experiences"] == ["Beta SA", "Alpha SA"]
    assert page.analyser_offre("rien", profil)["degrade"] is True
    assert page.mode_demande({"mode": "ia"}) == "ia" and page.mode_demande({"mode": ["x"]}) is None
    assert "__MODES__" not in page._page() and 'value="dictionnaire" selected' in page._page()


# ── ce que la relecture du 2026-12-15 a trouvé ────────────────────────────────

_SUITE = "\nRequirements\n- Python, SQL and pricing\n"


@pytest.mark.parametrize("phrase", [
    "Why Join Us?", "Join Our Team", "On recrute un quant !", "L'équipe recherche un quant", "Cabinet Exemple recrute pour son client.",
    "The Research Team is looking for a quant.", "Une expérience chez Alpha serait utile.", "Join Paris"])
def test_un_mot_ordinaire_n_est_pas_l_employeur(profil, phrase):
    assert lire(phrase + _SUITE, profil)["company"] is None


@pytest.mark.parametrize("tete, titre", [
    ("# Quant Developer", "Quant Developer"), ("**Quant Researcher**", "Quant Researcher"), ("Position: Quant Developer", "Quant Developer"),
    ("Titre du poste : Analyste risque", "Analyste risque"), ("We are hiring a Quant Developer", None),
    ("Department: Quantitative Research", None), ("You will work with traders and quants", None)])
def test_intitule_net_ou_rien(profil, tete, titre):
    assert lire(tete + _SUITE, profil)["job_title"] == titre


def test_un_outil_se_prouve_par_son_nom(profil):
    profil["experiences"][0]["bullets"]["fr"].append("Docker")
    profil["experiences"][0]["bullets"]["en"].append("Docker")
    m = lire("Engineer\nRequirements\n- Docker and Terraform\n- Kafka\n- Python, SQL", profil)["match"]
    absents = {x["id"]: x.get("outils") for x in m["manquants"]}
    assert absents["conteneurs"] == ["terraform"] and absents["data-eng"] == ["kafka"]
    assert "conteneurs" in ids(m["couverts"]) and "data-eng" not in ids(m["couverts"]) and m["couverture"] < 60


def test_titres_de_partie_inconnus_et_souhaites(profil):
    c = lire("Quant Developer\nAbout us\nWe are a firm.\nThe adventure\n- Pricing in Python\nNice to have:\n- Murex\n- MATLAB", profil)
    assert "Pricing in Python" in c["requirements"]
    assert {x["id"]: x["souhaite"] for x in c["match"]["manquants"]} == {"outils-marche": True, "matlab": True}


def test_une_fiche_lue_n_est_jamais_refusee(profil):
    from tools.cockpit.pages import cv as page
    assert not page.ciblage_degrade(lire("Python\nSQL\nDocker\nMonte Carlo", profil))


def test_exigences_sans_doublon_et_plafonnees(profil):
    assert len(lire("Quant\n" + "Strong Python, SQL and Docker skills\n" * 30, profil)["requirements"]) <= 2


@pytest.mark.parametrize("reponse", [{"company": None, "domains_in": 3, "keywords": 3}, {"domains_in": ["risk"], "keywords": ["kdb"]}, []])
def test_mixte_survit_a_une_reponse_bancale(profil, reponse):
    c = cv_target.cibler(FICHE_FR, profil, "mixte", lambda _p: json.dumps(reponse))
    assert c["match"]["couverture"]
    if isinstance(reponse, dict) and isinstance(reponse["domains_in"], list):
        assert "risk" in c["domains_in"] and "a complété" in c["match"]["ia"]


def test_texte_hostile_reste_rapide(profil):
    import time
    debut = time.perf_counter()
    for f in ("Python SQL Docker\nchez Acme" + " " * 40000 + "Beta", "Python SQL Docker " * 30000, "Python SQL Docker e" + "\u0301" * 40000):
        lire(f, profil)
    assert time.perf_counter() - debut < 15


def test_caracteres_invisibles_et_emoji_coupe(profil):
    c = lire("Quant Dev\u202eeloper\u200b \ud83d\nchez " + "A" * 3000 + "\nPython SQL Docker", profil)
    assert c["job_title"] == "Quant Developer" and c["company"] is None


def test_docx_projets_personnels_ne_sont_pas_academiques(profil):
    cv_docx = pytest.importorskip("cv_docx")
    profil["projects"][1]["cv"]["bullets"] = {"fr": ["Docker et Kubernetes"], "en": ["Docker and Kubernetes"]}
    scv = cv_target.targeted_structured_cv("Ops\n- Docker, Kubernetes, Linux, Git", profil, "en", mode="dictionnaire")[1]
    assert [x["id"] for x in scv["projects"]] == ["robot"]
    assert "ACADEMIC" not in "\n".join(x.text for x in cv_docx.build_docx(scv).paragraphs).upper()
