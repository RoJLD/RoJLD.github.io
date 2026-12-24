"""Tests SP0 keystone. Modèle réframé : PAS de parité byte (les copies avaient dérivé) —
on teste que le rendu vient de profile.json, que l'i18n contenu est bilingue, que le build
est idempotent et fail-loud, et que les clés-chrome i18n sont préservées."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import build_site as bs  # noqa: E402


# ── Moteur ────────────────────────────────────────────────────────────────────
def test_inject_replaces_between_markers():
    t = "A<!-- BUILD:x -->OLD<!-- /BUILD:x -->B"
    assert bs.inject(t, "<!-- BUILD:x -->", "<!-- /BUILD:x -->", "NEW") == \
        "A<!-- BUILD:x -->NEW<!-- /BUILD:x -->B"

def test_inject_missing_marker_fails_loud():
    import pytest
    with pytest.raises(bs.BuildError):
        bs.inject("no markers", "<!-- BUILD:x -->", "<!-- /BUILD:x -->", "NEW")

def test_inject_idempotent():
    t = "A<!-- BUILD:x -->OLD<!-- /BUILD:x -->B"
    once = bs.inject(t, "<!-- BUILD:x -->", "<!-- /BUILD:x -->", "NEW")
    assert bs.inject(once, "<!-- BUILD:x -->", "<!-- /BUILD:x -->", "NEW") == once

def test_fmt_date_bilingual():
    assert bs.fmt_date("2026-03", "fr") == "Mars 2026"
    assert bs.fmt_date("2026-03", "en") == "March 2026"

def test_fmt_date_failloud():
    import pytest
    with pytest.raises(bs.BuildError):
        bs.fmt_date("mars", "fr")


# ── Rendu #blog depuis profile.json ───────────────────────────────────────────
def test_render_blog_from_profile():
    p = bs.load_profile()
    html = bs.render_blog(p)
    pub = [a for a in p["articles"] if a.get("status") != "soon"]
    soon = [a for a in p["articles"] if a.get("status") == "soon"]
    for a in pub:
        assert a["title"]["fr"] in html and f'href="{a["url"]}"' in html
    for a in soon:
        assert a["title"]["fr"] in html
        assert 'data-i18n="blog_soon"' in html  # badge « À venir »
    # une carte soon n'est PAS un lien <a> cliquable
    if soon:
        assert 'style="opacity:.55;cursor:default"' in html

def test_gen_i18n_blog_bilingual():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_blog(p, "fr"), bs.gen_i18n_blog(p, "en")
    assert p["articles"][0]["title"]["fr"] in fr
    assert p["articles"][0]["title"]["en"] in en
    assert "blog1_title" in fr and "blog1_desc" in fr


# ── Rendu #interests depuis profile.json ──────────────────────────────────────
def test_render_interests_from_profile():
    p = bs.load_profile()
    html = bs.render_interests(p)
    for L in p["languages"]:
        assert bs.esc(L["name"]["fr"]) in html and L["flag"] in html
        assert f'data-i18n="lang_{L["code"]}"' in html
    for it in p["interests"]:
        assert bs.esc(it["fr"]) in html  # esc : & -> &amp; (HTML valide)

def test_gen_i18n_langs_ints_bilingual():
    p = bs.load_profile()
    assert p["languages"][0]["name"]["fr"] in bs.gen_i18n_langs(p, "fr")
    assert p["languages"][0]["name"]["en"] in bs.gen_i18n_langs(p, "en")
    assert p["interests"][0]["fr"] in bs.gen_i18n_ints(p, "fr")
    assert p["interests"][0]["en"] in bs.gen_i18n_ints(p, "en")


# ── Rendu #testimonials depuis profile.json ───────────────────────────────────
def test_render_testimonials_from_profile():
    p = bs.load_profile()
    html = bs.render_testimonials(p)
    for i, r in enumerate(p["recommendations"], start=1):
        assert bs.esc(r["text"]["fr"]) in html
        assert r["author"] in html and r["initials"] in html
        assert f'data-i18n="testi{i}"' in html
        for m, d in enumerate(r["docs"], start=1):
            assert d["path"] in html and f'data-i18n="testi{i}_doc{m}"' in html

def test_gen_i18n_testi_bilingual():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_testi(p, "fr"), bs.gen_i18n_testi(p, "en")
    assert p["recommendations"][0]["text"]["fr"] in fr
    assert p["recommendations"][0]["text"]["en"] in en
    assert "testi1_doc1" in fr


# ── Rendu #experience depuis profile.json (bilingue déjà, CV-consommé) ────────
def test_fmt_range_bilingual():
    assert bs.fmt_range("2026-02", "2026-08", "fr") == "Février – Août 2026"
    assert bs.fmt_range("2026-02", "2026-08", "en") == "February – August 2026"

def test_render_experience_from_profile():
    p = bs.load_profile()
    html = bs.render_experience(p)
    for i, e in enumerate(p["experiences"], start=1):
        assert bs.esc(e["title"]["fr"]) in html
        assert f'data-i18n="exp{i}_title"' in html and f'data-i18n="exp{i}_per"' in html
        assert e["company"] in html
        for j in range(1, len(e["bullets"]["fr"]) + 1):
            assert f'data-i18n="exp{i}_b{j}"' in html

def test_gen_i18n_exp_bilingual():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_exp(p, "fr"), bs.gen_i18n_exp(p, "en")
    assert p["experiences"][0]["title"]["fr"] in fr
    assert p["experiences"][0]["title"]["en"] in en
    assert "Février" in fr and "February" in en  # dates résolues par langue


# ── Build intégré (index.html instrumenté réel) ───────────────────────────────
def _built():
    p = bs.load_profile()
    html = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    return bs.build_html(html, p), p

def test_build_fills_markers_and_content_present():
    out, p = _built()
    for name in ["blog", "interests", "testimonials", "experience", "education", "journey", "demos"]:
        assert f"<!-- BUILD:{name} -->" in out and f"<!-- /BUILD:{name} -->" in out
    for r in p["recommendations"]:
        assert r["author"] in out
    for e in p["experiences"]:
        assert e["company"] in out
    for a in p["articles"]:
        assert a["title"]["fr"] in out
    for L in p["languages"]:
        assert bs.esc(L["name"]["fr"]) in out
    for it in p["interests"]:
        assert bs.esc(it["fr"]) in out

def test_build_idempotent():
    p = bs.load_profile()
    html = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    once = bs.build_html(html, p)
    assert bs.build_html(once, p) == once

def test_chrome_i18n_preserved():
    out, _ = _built()
    # clés-chrome NON générées → toujours présentes, intactes
    assert 'sec_blog: "Articles & Notes"' in out
    assert "nav_exp:" in out
    assert 'blog_soon: "À venir"' in out  # badge label reste chrome


# ── Rendu #education depuis profile.json (restructuré, bilingue, NON CV-lu) ────
def test_education_has_prepa_entry():
    p = bs.load_profile()
    ids = [e["id"] for e in p["education"]]
    # Prépa remontée dans la donnée (était affichage-only) ; ERASMUS ajouté par l'import D8 (fait 7)
    assert ids == ["ece", "erasmus-ruse", "prepa"]

def test_render_education_from_profile():
    p = bs.load_profile()
    html = bs.render_education(p)
    for i, e in enumerate(p["education"], start=1):
        assert bs.esc(bs._bi(e["title"], "fr")) in html
        assert f'data-i18n="edu{i}_title"' in html and f'data-i18n="edu{i}_org"' in html
        assert f'<span class="per">{bs.esc(e["period"])}</span>' in html
    # ECE a des cours (dont le 1er désormais traduisible) + un capstone
    assert 'data-i18n="edu1_courses_label"' in html
    assert 'data-i18n="edu1_c1"' in html  # bug latent corrigé : 1er cours a une clé
    assert 'data-i18n="edu1_pfe_role"' in html and 'data-i18n="edu1_pfe_desc"' in html
    assert 'onclick="sub(this,event)"' in html  # handler collapsible préservé
    # ERASMUS (edu2) et prépa (edu3) ont des cours depuis l'import D8, mais aucun capstone
    assert 'data-i18n="edu2_courses_label"' in html and 'data-i18n="edu3_courses_label"' in html
    assert 'data-i18n="edu2_pfe_label"' not in html and 'data-i18n="edu3_pfe_label"' not in html

def test_render_education_pfe_shows_summary_not_long_desc():
    p = bs.load_profile()
    html = bs.render_education(p)
    cap = p["education"][0]["capstone"]
    assert bs.esc(bs._bi(cap["summary"], "fr")) in html          # texte live (court)
    assert bs.esc(bs._bi(cap["description"], "fr")) not in html  # desc longue réservée SP1

def test_gen_i18n_edu_bilingual():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_edu(p, "fr"), bs.gen_i18n_edu(p, "en")
    assert p["education"][0]["title"]["fr"] in fr
    assert p["education"][0]["title"]["en"] in en
    # 1er cours traduit dans les deux langues (était FR-only avant le fix)
    assert p["education"][0]["courses"][0]["fr"] in fr
    assert p["education"][0]["courses"][0]["en"] in en
    assert "edu1_c1" in fr and "edu2_title" in en

def test_build_education_integrated():
    p = bs.load_profile()
    html = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    out = bs.build_html(html, p)
    assert "<!-- BUILD:education -->" in out and "<!-- /BUILD:education -->" in out
    for e in p["education"]:
        assert bs.esc(bs._bi(e["title"], "fr")) in out
    assert 'sec_edu: "Formation"' in out   # label de section reste chrome
    assert "edu1_courses_label:" in out    # ancien cours_cles migré en contenu généré


# ── Rendu #parcours (frise journey ; champs statiques OU bilingues) ───────────
def test_journey_present_and_shaped():
    p = bs.load_profile()
    assert len(p["journey"]) == 8
    for j in p["journey"]:
        assert j["kind"] in ("edu", "proj", "exp")
        assert set(j.keys()) >= {"year", "kind", "label", "sub"}

def test_render_journey_from_profile():
    p = bs.load_profile()
    html = bs.render_journey(p)
    for i, j in enumerate(p["journey"], start=1):
        # La balise suit la DONNÉE, pas une constante : un jalon à `ref` ouvre une modale,
        # donc c'est un <button> (atteignable au clavier) ; sans `ref` il n'ouvre rien et
        # reste un <div>. Écrire `<button` en dur ferait rougir à tort le jour où la frise
        # gagne un jalon non cliquable — et écrire `<div` en dur laissait passer le défaut
        # mesuré le 2026-10-15 (140 tabulations, zéro jalon atteint).
        ouvre = '<button type="button" class=' if j.get("ref") else "<div class="
        assert f'{ouvre}"{bs._HT_CLS[j["kind"]]}"' in html
        for name, val in (("year", j["year"]), ("label", j["label"]), ("sub", j["sub"])):
            if isinstance(val, dict):
                assert f'data-i18n="ht_j{i}_{name}"' in html
                assert bs.esc(bs._bi(val, "fr")) in html
            else:
                assert bs.esc(val) in html
    # champ statique = PAS de data-i18n (année, lieu)
    assert '<span class="ht-year">2019</span>' in html
    # <span> et non <div> : le modèle de contenu d'un <button> exige du contenu phrasé.
    assert '<span class="ht-sub">Bouygues Telecom</span>' in html

def test_gen_i18n_journey_only_bilingual_keys():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_journey(p, "fr"), bs.gen_i18n_journey(p, "en")
    # ELYSIUM (item 7) : year + label + sub tous bilingues
    assert "ht_j7_year" in fr and "ht_j7_label" in fr and "ht_j7_sub" in fr
    # item 1 : year statique → PAS de clé year ; label bilingue → clé label
    assert "ht_j1_label" in fr and "ht_j1_year" not in fr
    assert p["journey"][3]["label"]["en"] in en  # "Treasurer & Dev"

def test_build_journey_integrated():
    p = bs.load_profile()
    html = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    out = bs.build_html(html, p)
    assert "<!-- BUILD:journey -->" in out and "<!-- /BUILD:journey -->" in out
    assert "sec_parcours:" in out    # titre de section reste chrome
    assert "journey_hint:" in out    # hint reste chrome
    assert 'data-i18n="ht_j1_label"' in out


# ── Rendu #demos (méta data-driven ; widgets JS-bound préservés) ──────────────
def test_demos_present():
    p = bs.load_profile()
    assert [d["id"] for d in p["demos"]] == ["bs", "mc"]

def test_render_demos_teaser():
    p = bs.load_profile()
    html = bs.render_demos(p)
    for d in p["demos"]:
        assert f'href="/demos/#{d["id"]}"' in html          # teaser -> /demos/
        assert bs.esc(d["title"]) in html and bs.esc(d["category"]) in html
        assert f'data-i18n="{d["id"]}_desc"' in html

def test_gen_i18n_demos_bilingual():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_demos(p, "fr"), bs.gen_i18n_demos(p, "en")
    assert p["demos"][0]["desc"]["fr"] in fr and p["demos"][0]["desc"]["en"] in en
    assert "bs_desc" in fr and "mc_desc" in en

def test_homepage_demos_is_teaser_no_widgets():
    p = bs.load_profile()
    out = bs.build_html((bs.ROOT / "index.html").read_text(encoding="utf-8"), p)
    for d in p["demos"]:
        assert f'/demos/#{d["id"]}' in out                  # teaser cliquable
    assert 'id="mcCanvas"' not in out and 'oninput="bsCalc()"' not in out  # widgets partis

def test_index_html_no_demo_js():
    src = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    for fn in ("function bsCalc", "function mcRun", "function normCdf", "let currentMC"):
        assert fn not in src, fn


def test_build_also_generates_projects_page():
    import build_projects as bp
    p = bs.load_profile()
    out = bp.build_projects(p, write=False)
    assert 'id="derivatives-pricer"' in out and 'id="monte-carlo-gbm"' in out
    import build_site, inspect
    assert "build_projects" in inspect.getsource(build_site.build)


# ── SP1 modals + frise cliquable ──────────────────────────────────────────────
def test_modals_generated_for_each_ref():
    p = bs.load_profile()
    html = bs.render_modals(p)
    refs = {j["ref"] for j in p["journey"]}
    for r in refs:
        assert f'id="{bs._ref_slug(r)}"' in html, r
    assert html.count('class="modal-ov"') == len(refs)  # 7 uniques
    assert html.count("modal-x") == len(refs)

def test_experience_and_education_modals_reuse_section_keys():
    html = bs.render_modals(bs.load_profile())
    assert 'data-i18n="exp3_title"' in html   # manco = experiences[2] -> exp3
    assert 'data-i18n="edu1_title"' in html    # ece = education[0] -> edu1

def test_project_modal_bilingual_keys():
    p = bs.load_profile()
    fr, en = bs.gen_i18n_modals(p, "fr"), bs.gen_i18n_modals(p, "en")
    assert "mproj_pfe_hedging_summary" in fr and "mproj_pfe_hedging_summary" in en
    assert "mproj_elysium_name" in fr

def test_journey_items_clickable():
    html = bs.render_journey(bs.load_profile())
    assert html.count('onclick="openModal(') == 8
    assert 'data-ref="experience:manco_2024"' in html

def test_build_injects_modals_and_ui():
    p = bs.load_profile()
    html = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    out = bs.build_html(html, p)
    assert "<!-- BUILD:modals -->" in out and "<!-- /BUILD:modals -->" in out
    assert 'id="modal-experience-manco_2024"' in out
    assert "function openModal" in out and "function closeModal" in out
    assert ".modal-ov{" in out
    assert "mproj_pfe_hedging_summary:" in out

def test_saved_en_reapplies_lang_after_dom_ready():
    # régression SP1 : modals (fin de body) traduits au chargement EN initial
    p = bs.load_profile()
    html = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    out = bs.build_html(html, p)
    assert "DOMContentLoaded" in out
    assert out.count("applyLang('en')") >= 2  # immédiat + re-apply DCL


def test_build_also_generates_explorer_page():
    import build_browse as bbr
    p = bs.load_profile()
    out = bbr.build_browse(p, write=False)
    n = sum(len(p[k]) for k in ("projects", "demos", "articles", "experiences",
                                "education", "recommendations"))
    assert n >= 20 and out.count('class="e-card"') == n and '<title>Explorer' in out
    import build_site, inspect
    assert "build_browse" in inspect.getsource(build_site.build)


def test_nav_explorer_link_everywhere():
    import build_projects as bp, build_demos as bd
    p = bs.load_profile()
    assert 'href="/explorer/"' in bp.build_projects(p, write=False)
    assert 'href="/explorer/"' in bd.build_demos(p, write=False)
    assert 'href="/explorer/"' in (bs.ROOT / "index.html").read_text(encoding="utf-8")


def test_build_also_generates_highlights_page():
    import build_highlights as bhl
    p = bs.load_profile()
    out = bhl.build_highlights(p, write=False)
    assert '<title>Highlights' in out and out.count('class="h-card"') > 0
    import build_site, inspect
    assert "build_highlights" in inspect.getsource(build_site.build)


def test_nav_highlights_link_everywhere():
    import build_projects as bp, build_demos as bd, build_browse as bb
    p = bs.load_profile()
    assert 'href="/highlights/"' in bp.build_projects(p, write=False)
    assert 'href="/highlights/"' in bd.build_demos(p, write=False)
    assert 'href="/highlights/"' in bb.render_browse_page(p)
    assert 'href="/highlights/"' in (bs.ROOT / "index.html").read_text(encoding="utf-8")


def test_nav_academy_link_everywhere():
    """Le lien `/academy/` survit au retrait de la page (spec Academy § 9.3).

    Depuis le 2026-10-14 la page n'est plus générée ici : le dépôt-projet
    RoJLD/academy la sert sous le même domaine (cf. tools/servi_ailleurs.py).
    Le lien, lui, ne change pas — sur chaque générateur de nav et sur l'accueil.
    Le générateur du graphe manquait à cette liste quand la page était encore
    d'ici (la garde paramétrée de test_liens_internes le couvrait) ; il y entre.
    """
    import build_projects as bp, build_demos as bd, build_browse as bb, build_highlights as bh
    import build_graph as bg
    p = bs.load_profile()
    assert 'href="/academy/"' in bp.build_projects(p, write=False)
    assert 'href="/academy/"' in bd.build_demos(p, write=False)
    assert 'href="/academy/"' in bb.render_browse_page(p)
    assert 'href="/academy/"' in bh.render_highlights_page(p)
    assert 'href="/academy/"' in bg.build_graph(p, write=False)
    assert 'href="/academy/"' in (bs.ROOT / "index.html").read_text(encoding="utf-8")


def test_build_also_generates_graph_page():
    import build_graph as bg
    p = bs.load_profile()
    out = bg.build_graph(p, write=False)
    assert '<title>Graphe du profil' in out and out.count('class="gnode"') > 0
    import build_site, inspect
    assert "build_graph" in inspect.getsource(build_site.build)


def test_nav_has_graph_link():
    import build_projects as bp, build_demos as bd, build_browse as bb, build_highlights as bh
    p = bs.load_profile()
    assert 'href="/graph/"' in bp.build_projects(p, write=False)
    assert 'href="/graph/"' in bd.build_demos(p, write=False)
    assert 'href="/graph/"' in bb.render_browse_page(p)
    assert 'href="/graph/"' in bh.render_highlights_page(p)
    assert 'href="/graph/"' in (bs.ROOT / "index.html").read_text(encoding="utf-8")


# ── Articles : cartes bilingues + ordre de génération ─────────────────────────

def test_carte_article_porte_les_deux_langues():
    import build_site
    markup = build_site.render_blog(build_site.load_profile())
    assert 'data-article-fr="articles/couverture-dynamique.html"' in markup
    assert 'data-article-en="articles/couverture-dynamique.en.html"' in markup


def test_carte_replie_sur_le_fr_si_traduction_absente(monkeypatch):
    """Quand la page anglaise n'existe pas, les deux attributs pointent le FR.
    Promettre une page absente produirait un 404 sur un lien public."""
    import build_site, pathlib
    vrai_exists = pathlib.Path.exists
    monkeypatch.setattr(pathlib.Path, "exists",
                        lambda self: False if self.name.endswith(".en.html") else vrai_exists(self))
    markup = build_site.render_blog(build_site.load_profile())
    assert 'data-article-en="articles/couverture-dynamique.html"' in markup
    assert ".en.html" not in markup


def test_articles_generes_avant_index():
    """`render_blog` teste l'existence de la page EN sur disque : si les articles
    étaient générés APRÈS index.html (comme tous les autres builders de
    `build()`, huit le 2026-10-20), une
    construction sur clone frais figerait des liens FR que seule une seconde
    construction corrigerait. L'ordre est donc une contrainte, pas un détail."""
    import inspect, build_site
    src = inspect.getsource(build_site.build)
    assert src.index("import build_articles") < src.index("out = build_html("), \
        "build_articles doit précéder build_html"


def test_carte_soon_reste_non_cliquable():
    """Un article `soon` n'a pas d'URL : il ne doit porter aucun attribut de lien.

    Corpus SYNTHÉTIQUE (un `soon` + un publié). Le test lisait auparavant le
    corpus réel, qui ne contient qu'un seul article `soon` : le publier — ce
    que demande la tâche H17 — faisait disparaître la carte observée et rendait
    ce test rouge pour une raison sans rapport avec la règle qu'il défend.
    """
    import build_site
    p = build_site.load_profile()
    p["articles"] = [
        {"id": "a_venir", "title": {"fr": "T", "en": "T"}, "desc": {"fr": "D", "en": "D"},
         "date": "2026-08", "tags": [], "status": "soon"},
        {"id": "publie", "title": {"fr": "P", "en": "P"}, "desc": {"fr": "D", "en": "D"},
         "date": "2026-03", "tags": [], "status": "published",
         "url": "articles/couverture-dynamique.html"},
    ]
    markup = build_site.render_blog(p)
    soon = [c for c in markup.split("<") if "opacity:.55" in c]
    assert soon, "la carte `soon` a disparu"
    assert markup.count("data-article-fr") == 1


def test_echec_du_builder_articles_remonte(monkeypatch):
    """Zero Masking : si la génération des articles échoue, build() doit s'arrêter.

    Un mutant remplaçant le `raise BuildError` par `pass` survivait à toute la
    suite : la construction se serait poursuivie en vert avec des pages d'articles
    périmées ou absentes, et rien ne l'aurait dit."""
    import pytest
    import build_articles

    def _boum(*a, **k):
        raise RuntimeError("boum")

    monkeypatch.setattr(build_articles, "build_articles", _boum)
    with pytest.raises(bs.BuildError, match="articles"):
        bs.build(write=False)


def test_sources_manquantes_signalees_en_production(capsys, monkeypatch):
    """I1. `build_articles` retourne les manques, une docstring l'exige et un test
    le vérifie — mais le SEUL appelant de production jetait le retour. La garantie
    Zero Masking n'existait que dans le test. Émettre n'est pas garder.

    Le manque est injecté plutôt que prélevé dans profile.json : c'est le CÂBLAGE
    qu'on garde, pas le contenu. Adossé aux données réelles, ce test cassait dès
    qu'un article changeait de statut — et surtout il serait devenu vert par
    disparition du spécimen, sans que le câblage soit retesté.
    """
    import build_articles
    monkeypatch.setattr(build_articles, "build_articles",
                        lambda *a, **k: ([], ["fantome [en]"]))
    bs.build(write=False)
    sortie = capsys.readouterr().out
    assert "source d'article absente" in sortie
    assert "fantome [en]" in sortie


def test_le_build_regenere_la_page_404_sans_ecrire_quand_on_le_lui_interdit(monkeypatch):
    """`build()` appelle `build_404`, et lui transmet `write`.

    Le CÂBLAGE est ce qui est gardé ici, pas le rendu. La porte « Publier » du
    cockpit lance `tools/build_site.py` et rien d'autre : un fichier dérivé qui
    n'a pas d'écrivain dans cette porte dérive (leçon du 2026-10-15, la même qui
    a fait brancher `build_sitemap` ici). Et un `write=True` câblé en dur ferait
    écrire `404.html` à chaque test qui appelle `build(write=False)`.
    """
    import build_404
    appels = []
    monkeypatch.setattr(build_404, "build_404",
                        lambda *a, **k: appels.append((a, k)) or "")
    bs.build(write=False)
    assert appels == [((), {"write": False})], (
        f"build() n'appelle pas build_404(write=False) une fois et une seule : {appels}")


def test_echec_du_builder_404_remonte(monkeypatch):
    """Zero Masking : un échec du générateur de la 404 arrête la construction.

    Avalé, il laisserait la porte « Publier » verte avec un `404.html` périmé —
    une nav qui ne serait plus celle des autres pages, sur la seule page d'un
    visiteur qui a déjà perdu son chemin.
    """
    import build_404

    def _boum(*a, **k):
        raise RuntimeError("boum")

    monkeypatch.setattr(build_404, "build_404", _boum)
    with pytest.raises(bs.BuildError, match="404"):
        bs.build(write=False)


def test_les_trois_surfaces_portent_le_href_bilingue():
    """I5. index #blog, explorer et highlights annoncent tous l'article et ont tous
    une bascule FR/EN. N'en câbler qu'une laisse les deux autres traduire le titre
    puis envoyer l'anglophone sur la page française."""
    import build_browse, build_highlights
    profile = bs.load_profile()

    idx = bs.render_blog(profile)
    assert 'data-article-en="articles/couverture-dynamique.en.html"' in idx

    browse = build_browse.build_browse(profile, write=False)
    assert 'data-href-en="/articles/couverture-dynamique.en.html"' in browse
    assert "data-href-fr" in browse

    hl = build_highlights.build_highlights(profile, write=False)
    assert 'data-href-en="/articles/couverture-dynamique.en.html"' in hl


def test_les_trois_bascules_reecrivent_le_href():
    """Le marquage ne sert à rien sans le JS qui le consomme — la carte resterait
    sur le FR. Vérifié sur les trois pages générées.

    On épingle l'expression de mapping, pas seulement la présence du sélecteur :
    une bascule qui lit systématiquement le FR, ou qui intervertit les deux
    langues, laisse le sélecteur intact et passerait un test de présence.
    """
    import build_browse, build_highlights
    profile = bs.load_profile()
    idx = bs.build_html((bs.ROOT / "index.html").read_text(encoding="utf-8"), profile)
    assert "querySelectorAll('[data-article-fr]')" in idx
    # L'attribut lu doit dépendre de `lang` — figer sur 'data-article-fr' enverrait
    # l'anglophone sur la page française.
    assert "'data-article-' + lang" in idx
    for page in (build_browse.build_browse(profile, write=False),
                 build_highlights.build_highlights(profile, write=False)):
        assert "querySelectorAll('[data-href-fr][data-href-en]')" in page
        # L'ordre des deux branches porte tout le sens : interverti, le lecteur
        # français atterrit sur l'anglais et réciproquement.
        assert "lang === 'fr' ? el.dataset.hrefFr : el.dataset.hrefEn" in page


# ── Le registre des sections est-il BRANCHÉ ? ─────────────────────────────────
#
# Mesuré par mutation : retirer n'importe quelle entrée de `HTML_SECTIONS` ou de
# `I18N_SECTIONS` — `footer`, mais aussi `demos` ou `experience` — laissait la
# suite entière verte (458 passed). Rien ne reliait « la section est enregistrée »
# à « le build entretient réellement cette zone ».
#
# Ce n'est pas une subtilité : c'est le mécanisme exact du défaut que H5 a
# corrigé. La date du pied de page vivait HORS zone BUILD, donc hors d'atteinte
# du build, et elle est restée figée quatre mois sans que rien ne la signale.
# Une section désenregistrée retombe précisément dans cet état — l'artefact
# publié reste juste le jour de la mutation (les tests qui comparent l'artefact
# à sa source passent), puis dérive en silence à la première donnée modifiée.
#
# L'oracle : périmer la zone dans une COPIE en mémoire d'index.html, rebâtir, et
# exiger que le build l'ait réécrite avec ce que la source produit aujourd'hui.
#
# ATTENTION — première version de ces tests, écrite puis RÉFUTÉE par la mesure :
# ils bouclaient sur `sorted(bs.HTML_SECTIONS)`. Retirer une entrée du registre
# retirait donc AUSSI le cas de test correspondant, et la suite passait de 458 à
# 486 verts sans jamais rougir. Un test dont l'énumération vient de l'objet muté
# ne peut pas détecter sa disparition : il faut l'ancrer sur un témoin
# INDÉPENDANT. Ici, `index.html` — les marqueurs `<!-- BUILD:x -->` de l'artefact
# publié disent quelles zones existent, et le registre doit toutes les couvrir.

_PERIME = "ZONE-PERIMEE-PAR-LE-TEST"

_MARQ_HTML = re.compile(r"<!-- BUILD:([a-z_]+) -->")
_MARQ_I18N = re.compile(r"/\* BUILD:i18n_([a-z_]+)_(fr|en) \*/")


def _index_html() -> str:
    return (bs.ROOT / "index.html").read_text(encoding="utf-8")


def _zones_html() -> list[str]:
    return sorted(set(_MARQ_HTML.findall(_index_html())))


def _zones_i18n() -> list[tuple[str, str]]:
    return sorted(set(_MARQ_I18N.findall(_index_html())))


def _perimer(html: str, ouvre: str, ferme: str) -> str:
    assert ouvre in html and ferme in html, f"marqueur absent d'index.html : {ouvre}"
    i, j = html.index(ouvre) + len(ouvre), html.index(ferme)
    assert i <= j, f"marqueurs croisés : {ouvre}"
    return html[:i] + _PERIME + html[j:]


def _entre(html: str, ouvre: str, ferme: str) -> str:
    i, j = html.index(ouvre) + len(ouvre), html.index(ferme)
    return html[i:j]


def test_index_html_declare_bien_des_zones_a_batir():
    """Garde-fou : une énumération vide validerait tout en n'exerçant rien."""
    assert len(_zones_html()) >= 8, _zones_html()
    assert len(_zones_i18n()) >= 16, _zones_i18n()
    assert "footer" in _zones_html()
    assert ("footer", "fr") in _zones_i18n()


# ── Statut du hero (pastille verte) ───────────────────────────────────────────
#
# Écrit en dur à trois endroits d'index.html (le span, puis une entrée par langue
# du dict i18n), le statut a affiché « Actuellement : … @ ALTEN » un mois après la
# fin du stage. Même mécanisme que la date du pied de page (H5) : une chaîne hors
# zone BUILD est hors d'atteinte du build, et corriger profile.json ne change
# rien à la page servie.

def test_le_statut_du_hero_est_une_zone_batie():
    assert "status" in _zones_html()
    assert ("status", "fr") in _zones_i18n()
    assert ("status", "en") in _zones_i18n()


def test_le_statut_publie_vient_de_identity_status():
    # L'attendu vient de la DONNÉE, jamais de la fonction de rendu : un test qui
    # recopie l'implémentation ne peut pas diverger d'elle.
    profile = bs.load_profile()
    out = bs.build_html(_index_html(), profile)
    st = profile["identity"]["status"]
    assert _entre(out, "<!-- BUILD:status -->", "<!-- /BUILD:status -->") == bs.esc(st["fr"])
    for lang in ("fr", "en"):
        region = _entre(out, f"/* BUILD:i18n_status_{lang} */", f"/* /BUILD:i18n_status_{lang} */")
        assert f"status: {json.dumps(st[lang], ensure_ascii=False)}," in region


def test_un_statut_modifie_ne_laisse_aucune_copie_en_dur():
    """Muter la donnée doit changer TOUTES les occurrences : s'il reste une clé
    `status:` hors de sa région, l'anglais (ou le français) resterait figé."""
    profile = copy.deepcopy(bs.load_profile())
    profile["identity"]["status"] = {"fr": "STATUT-TEST-FR", "en": "STATUT-TEST-EN"}
    out = bs.build_html(_index_html(), profile)
    # Zone par zone, et avec des valeurs qui ne coïncident avec AUCUN texte déjà
    # présent : sur le profil réel, la copie en dur et la donnée étaient identiques,
    # si bien qu'une zone jamais réécrite passait l'oracle « vient de la donnée ».
    assert _entre(out, "<!-- BUILD:status -->", "<!-- /BUILD:status -->") == "STATUT-TEST-FR"
    assert "STATUT-TEST-FR" in _entre(out, "/* BUILD:i18n_status_fr */", "/* /BUILD:i18n_status_fr */")
    assert "STATUT-TEST-EN" in _entre(out, "/* BUILD:i18n_status_en */", "/* /BUILD:i18n_status_en */")
    hors_zones = out
    for ouvre, ferme in (("<!-- BUILD:status -->", "<!-- /BUILD:status -->"),
                         ("/* BUILD:i18n_status_fr */", "/* /BUILD:i18n_status_fr */"),
                         ("/* BUILD:i18n_status_en */", "/* /BUILD:i18n_status_en */")):
        hors_zones = _perimer(hors_zones, ouvre, ferme)
    # Non ancrée en début de ligne : le dict porte déjà des lignes à plusieurs clés
    # (`nav_*`), et une copie `status:` collée derrière `hero_tag:` gagnerait (la
    # dernière clé d'un littéral l'emporte) sans qu'une regex `^\s*status:` la voie.
    assert not re.search(r"(?<![\w.$-])[\"']?status[\"']?\s*:", hors_zones), (
        "une entrée `status:` du dict i18n vit hors de sa région BUILD")
    assert 'data-i18n="status">' + "<!-- BUILD:status -->" in hors_zones, (
        "le span du hero doit porter la zone BUILD:status, sans texte hors zone")


def test_les_sous_pages_datent_leur_pied_de_page_depuis_updated():
    """Deux dates coexistaient : `$updated` (accueil) et `projects_meta.updated`
    (projects, explorer, highlights, graph). La seconde, jamais avancée, affichait
    2026-07-08 sur des pages régénérées le 2026-09-28. Une seule date, `$updated`."""
    import build_browse, build_graph, build_highlights, build_projects
    profile = copy.deepcopy(bs.load_profile())
    profile["$updated"] = "2031-01-02"
    profile.get("projects_meta", {}).pop("updated", None)
    for nom, page in (("projects", build_projects.build_projects(profile, write=False)),
                      ("explorer", build_browse.build_browse(profile, write=False)),
                      ("highlights", build_highlights.build_highlights(profile, write=False)),
                      ("graph", build_graph.build_graph(profile, write=False))):
        assert "2031-01-02" in page, f"le pied de page de /{nom}/ ne lit pas $updated"


def test_le_build_refuse_un_poste_en_cours_echu(tmp_path):
    """Rejoue l'incident : sur origin/main, ALTEN était `current` avec une fin en
    2026-08 et rien ne s'y opposait. Le build du 5 septembre doit refuser, avant
    toute écriture, au lieu de publier « présent »."""
    profile = copy.deepcopy(bs.load_profile())
    alten = next(e for e in profile["experiences"] if e["id"] == "alten_2026")
    alten.update({"end": "2026-08", "current": True})
    profile["$updated"] = "2026-07-07"
    src = tmp_path / "profile.json"
    src.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(bs.BuildError, match="alten_2026"):
        bs.build(profile_path=src, write=False, today="2026-09-05")
    # …et le même profil passe tant que la fin prévue n'est pas atteinte.
    bs.build(profile_path=src, write=False, today="2026-07-20")


def test_le_statut_est_echappe_en_html_et_en_js():
    """Attendus écrits À LA MAIN : comparés à `bs.esc`/`json.dumps`, un rendu qui
    oublierait d'échapper resterait vert (les vraies données n'ont ni `"` ni `<`).
    Un `"` non échappé casse le littéral ; un `</script>` ferme le script qui porte
    tout le dictionnaire i18n."""
    profile = copy.deepcopy(bs.load_profile())
    profile["identity"]["status"] = {"fr": 'Dispo "quant" & <R&D>',
                                     "en": "x </script><script>alert(1)</script>"}
    out = bs.build_html(_index_html(), profile)
    assert _entre(out, "<!-- BUILD:status -->", "<!-- /BUILD:status -->") == \
        'Dispo "quant" &amp; &lt;R&amp;D&gt;'
    assert 'status: "Dispo \\"quant\\" & \\u003cR&D>",' in \
        _entre(out, "/* BUILD:i18n_status_fr */", "/* /BUILD:i18n_status_fr */")
    assert out.count("</script") == _index_html().count("</script"), (
        "une donnée a injecté une balise </script> dans la page")


@pytest.mark.parametrize("nom", _zones_html())
def test_le_build_reecrit_chaque_zone_declaree_par_lartefact(nom):
    profile = bs.load_profile()
    assert nom in bs.HTML_SECTIONS, (
        f"index.html déclare la zone BUILD:{nom}, qu'aucune section enregistrée "
        "ne produit — son contenu ne sera plus jamais mis à jour")
    ouvre, ferme = f"<!-- BUILD:{nom} -->", f"<!-- /BUILD:{nom} -->"
    out = bs.build_html(_perimer(_index_html(), ouvre, ferme), profile)
    assert _PERIME not in out, (
        f"la zone BUILD:{nom} n'est plus réécrite par le build — la zone existe "
        "dans la page servie mais plus rien ne l'entretient")
    assert _entre(out, ouvre, ferme) == bs.HTML_SECTIONS[nom](profile), (
        f"la zone BUILD:{nom} ne porte pas ce que sa fonction de rendu produit")


@pytest.mark.parametrize("nom,lang", _zones_i18n())
def test_le_build_reecrit_chaque_region_i18n_declaree(nom, lang):
    profile = bs.load_profile()
    assert nom in bs.I18N_SECTIONS, (
        f"index.html déclare la région i18n_{nom}_{lang}, qu'aucun générateur "
        "enregistré ne produit — la traduction figera")
    ouvre, ferme = f"/* BUILD:i18n_{nom}_{lang} */", f"/* /BUILD:i18n_{nom}_{lang} */"
    out = bs.build_html(_perimer(_index_html(), ouvre, ferme), profile)
    assert _PERIME not in out, (
        f"la région i18n_{nom}_{lang} n'est plus réécrite par le build")
    assert _entre(out, ouvre, ferme) == bs.I18N_SECTIONS[nom](profile, lang), (
        f"la région i18n_{nom}_{lang} ne porte pas ce que son générateur produit")


# ── a11y : les ouvreurs de la frise sont atteignables au clavier ─────────────
# Mesuré sur la page servie le 2026-10-15 (Chromium 145, 1440×900) : 140 tabulations
# depuis `body`, ZÉRO jalon de frise atteint, et `element.focus()` sur un `div.ht-item`
# laisse `document.activeElement` sur `body` — donc Entrée et Espace n'ouvrent rien.
# Les 8 vignettes de « Mon Parcours » n'existent pas pour qui n'a pas de souris.
def _ouvreurs_de_frise(texte):
    """(tag, attrs) de chaque élément qui OUVRE une modale de frise, vus par un parseur.

    Le témoin ne peut pas être la chaîne `'<button'` cherchée dans le rendu : ce serait
    le générateur recopié dans son test. C'est `html.parser` (stdlib) qui dit quels
    éléments portent `onclick="openModal(…)"` ; le test ne fait que juger CEUX-LÀ.
    Même façon de procéder que `_ancres_selon_un_parseur` (test_liens_internes.py).
    """
    from html.parser import HTMLParser

    class _Collecteur(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.vus = []

        def handle_starttag(self, tag, attrs):
            d = dict(attrs)
            if "ht-item" in (d.get("class") or "").split() \
                    and (d.get("onclick") or "").startswith("openModal("):
                self.vus.append((tag, d))

    c = _Collecteur()
    c.feed(texte)
    return c.vus


def _temoins_de_frise():
    """Les deux endroits où la frise existe : le générateur, et la page publiée.

    Les DEUX comptent. `render_journey` dit ce que le prochain build produira ;
    `index.html` dit ce que GitHub Pages sert AUJOURD'HUI — et la zone
    `<!-- BUILD:journey -->` est régénérée, donc un correctif posé dans
    `build_site.py` sans `py -3.13 tools/build_site.py` laisserait le visiteur
    devant les anciens `div`, avec un test vert.
    """
    p = bs.load_profile()
    return p, (("render_journey", bs.render_journey(p)),
               ("index.html publié", (bs.ROOT / "index.html").read_text(encoding="utf-8")))


def test_les_ouvreurs_de_la_frise_sont_des_boutons():
    """Un `div` + `onclick` n'est pas atteignable au clavier ; un `<button>` l'est.

    `<button type="button">` apporte le focus, Entrée, Espace et le rôle ARIA sans une
    ligne de JS — là où un `div` demanderait `tabindex=0`, `role="button"` et un
    gestionnaire de touches à écrire et à entretenir. `type="button"` parce qu'un
    `<button>` sans type vaut `submit`.
    """
    p, temoins = _temoins_de_frise()
    attendus = [j for j in p["journey"] if j.get("ref")]
    assert len(attendus) >= 8, "contre-vacuité : la frise doit porter des jalons cliquables"
    for source, texte in temoins:
        ouvreurs = _ouvreurs_de_frise(texte)
        assert len(ouvreurs) == len(attendus), \
            f"{source}: {len(ouvreurs)} ouvreurs pour {len(attendus)} jalons à `ref`"
        for tag, attrs in ouvreurs:
            assert tag == "button", \
                f"{source}: ouvreur <{tag}> — un div n'est pas focusable ({attrs.get('data-ref')})"
            assert attrs.get("type") == "button", \
                f"{source}: <button> sans type=button ({attrs.get('data-ref')})"


# Propriétés que le navigateur applique à un `<button>` et PAS à un `div`, relevées
# le 2026-10-15 en insérant les deux balises côte à côte dans la vraie frise et en
# diffant leurs 300+ propriétés calculées (Chromium 145). Seules celles-là restent
# après le reset global `*{margin:0;padding:0;box-sizing:border-box}` (index.html:24) :
#   appearance       auto              -> none          (thème natif du système)
#   background-color rgb(240,240,240)  -> transparent
#   border-*         2px outset noir   -> 0
#   color            noir              -> hérité (#e6eaf3 en sombre)
#   font-family      Arial             -> héritée ; .ht-label/.ht-sub ne déclarent
#   font-size        13.3333px            pas de police : sans `font:inherit`, la
#   line-height      normal               largeur de .ht-label passe de 62,19 à 63,28 px
#   text-align       center            -> start
#   unicode-bidi     normal            -> isolate
# `padding` (1px 6px) et `box-sizing` diffèrent sur une page nue mais PAS ici : le
# reset global les couvre déjà — mesuré, ils sont absents du diff en page.
_NEUTRALISATIONS_BOUTON = {
    "appearance": "appearance:none",
    "-webkit-appearance": "-webkit-appearance:none",
    "background": "background:none",
    "border": "border:0",
    "color": "color:inherit",
    "font": "font:inherit",
    "text-align": "text-align:inherit",
    "unicode-bidi": "unicode-bidi:isolate",
}


# Les ENFANTS du jalon ont changé de balise eux aussi (div -> span : le modèle de contenu
# d'un <button> exige du contenu phrasé) et la règle `.ht-item` ne les couvre pas —
# `unicode-bidi` n'est pas une propriété héritée. Mesuré le 2026-10-15 en comparant les
# 484 propriétés calculées des 40 éléments de la frise (8 jalons + 32 enfants) entre
# l'arbre d'avant le lot et celui d'après (Chromium 145, 1440×900, rien de focalisé,
# scrollLeft=0, transitions neutralisées) : la feuille UA de Chromium pose
# `unicode-bidi:isolate` sur un <div> et `normal` sur un <span>, et la propriété passait
# donc de `isolate` à `normal` sur 24 des 40 éléments — les 3 enfants reblottis × 8 jalons.
# `.ht-year` était déjà un <span> avant le lot : elle n'a pas bougé, elle n'est pas ici.
# C'est inerte à l'œil sur du texte latin (#parcours au même SHA-256 à l'octet, 0 rect
# déplacé sur 40) ; on la rétablit quand même, parce que la promesse de ce lot est
# « l'apparence ne change pas », pas « ça ne se voit pas ». Après renfort, la seule
# différence calculée qui reste est voulue : `scroll-margin-inline` 0 -> 6px sur les
# 8 jalons, qui réserve la place de l'anneau de focus.
_NEUTRALISATIONS_ENFANTS = {
    ".ht-dot": {"unicode-bidi": "unicode-bidi:isolate"},
    ".ht-label": {"unicode-bidi": "unicode-bidi:isolate"},
    ".ht-sub": {"unicode-bidi": "unicode-bidi:isolate"},
}


def _declarations(regle):
    """Déclarations d'un bloc CSS, propriété -> valeur, reconnues à leur FRONTIÈRE.

    Pourquoi pas la comparaison d'origine `prop + ":" in regle` : elle cherchait une
    sous-chaîne n'importe où, et une AUTRE déclaration dont le nom finit par celui
    cherché la satisfaisait. Mesuré le 2026-10-15 en posant les deux règles affaiblies
    sur une copie du dépôt : `.ht-item` privée de `appearance:none` mais gardant
    `-webkit-appearance:none` restait VERTE, et privée de `color:inherit` avec un
    `background-color:transparent` restait VERTE aussi. Deux des huit neutralisations
    ne gardaient donc rien.
    Les déclarations CSS sont séparées par `;` : on coupe là — début de bloc, ou après
    un `;`, espaces indifférents — et on compare le nom de propriété ENTIER. La valeur
    est comparée elle aussi : `color:red` neutralise le noir du <button> aussi mal que
    rien du tout, et toute autre graphie (`border:none` pour `border:0`) demande de
    refaire la mesure de parité avant de dire que l'apparence n'a pas changé.
    """
    presentes = {}
    for declaration in regle.split(";"):
        nom, sep, valeur = declaration.partition(":")
        if sep:
            presentes[nom.strip()] = " ".join(valeur.split())
    return presentes


def _neutralisations_manquantes(regle, attendues):
    """Celles de `attendues` (propriété -> déclaration) que `regle` ne porte pas."""
    presentes = _declarations(regle)
    return [declaration for prop, declaration in sorted(attendues.items())
            if presentes.get(prop) != declaration.partition(":")[2]]


def _regle_css(texte, selecteur):
    """Bloc de déclarations de `selecteur{…}` dans une feuille inline, ou None.

    Le sélecteur doit OUVRIR une règle : début de texte, début de ligne, après un `}`
    ou après une `,`. Sans cette frontière, `.ht-dot` serait lu dans
    `.ht-item:hover .ht-dot{…}`, qui ne style que l'état survolé — mesuré sur
    index.html le 2026-10-15 : `.ht-dot{` y apparaît 6 fois et `.ht-label{` 2 fois,
    une seule occurrence chacune étant la règle de base.
    """
    depart = 0
    while True:
        i = texte.find(selecteur + "{", depart)
        if i < 0:
            return None
        avant = texte[:i].rstrip(" \t")
        if not avant or avant[-1] in "\n},":
            return texte[i + len(selecteur) + 1:texte.index("}", i)]
        depart = i + 1


def test_les_boutons_de_la_frise_gardent_lapparence_des_anciens_div():
    """Changer de balise ne doit RIEN changer à l'œil : c'est la condition de la PR.

    Mesuré après correctif (Chromium 145, 1440×900) : 8 rectangles de jalons et
    32 rectangles d'enfants aux mêmes coordonnées document, 24/24 propriétés
    calculées identiques, capture de `#parcours` au même SHA-256 — mais SEULEMENT
    parce que la règle `.ht-item` neutralise chacun des styles par défaut du
    `<button>`. Sans `font:inherit`, la frise repasse en Arial 13,33 px.

    Pas de `skip` si les ouvreurs sont encore des `div` : un skip ici serait une
    garde qui se tait au moment précis où elle sert (doctrine oracle_node.py). La
    balise réellement émise est rappelée dans le message d'échec.

    Le jalon ET ses enfants sont jugés : le jalon a changé de balise (div -> button),
    ses trois enfants reblottis aussi (div -> span), et `.ht-item` ne couvre pas les
    seconds. Mesuré après renfort sur les deux arbres servis : des 484 propriétés
    calculées des 40 éléments de la frise, la seule qui diffère encore est
    `scroll-margin-inline` 0 -> 6px sur les 8 jalons, qui est voulue.
    """
    p = bs.load_profile()
    tags = sorted({t for t, _ in _ouvreurs_de_frise(bs.render_journey(p))})
    index = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    regle = _regle_css(index, ".ht-item")
    assert regle, "index.html n'a plus de règle `.ht-item` — la frise n'est plus stylée"
    manquantes = _neutralisations_manquantes(regle, _NEUTRALISATIONS_BOUTON)
    assert not manquantes, (
        f"les ouvreurs de frise sont des {tags} mais `.ht-item` ne neutralise pas les "
        f"styles par défaut du navigateur : il manque {manquantes}")
    for selecteur, attendues in sorted(_NEUTRALISATIONS_ENFANTS.items()):
        regle_enfant = _regle_css(index, selecteur)
        assert regle_enfant, (
            f"index.html n'a plus de règle `{selecteur}` — l'enfant du jalon n'est plus stylé")
        absentes = _neutralisations_manquantes(regle_enfant, attendues)
        assert not absentes, (
            f"`{selecteur}` est un <span> depuis que le jalon est un <button>, mais sa "
            f"règle ne rétablit pas ce que la feuille UA donnait au <div> : il manque "
            f"{absentes} (mesuré le 2026-10-15 : `unicode-bidi` passait de `isolate` à "
            f"`normal` sur 24 des 40 éléments de la frise)")
    assert ".ht-item:focus-visible{" in index, (
        "un ouvreur focusable sans anneau de focus visible : WCAG 2.4.7 exige qu'on "
        "voie où l'on est (mesuré 5,39:1 en thème sombre, 4,82:1 en clair)")


def test_le_focus_ramene_le_jalon_entier_dans_la_frise():
    """Chrome ne défile `overflow-x:auto` au focus que si l'élément est ENTIÈREMENT caché.

    Mesuré sur la page servie avant l'écouteur : 6 jalons sur 8 entiers à 1920, 1440 et
    1024 px, 5/8 à 768 px, 2/8 à 390 px — on tabule sur une vignette rognée. Avec
    `focusin` + `scrollIntoView` : 8/8 aux cinq largeurs.

    La garde `:focus-visible` n'est pas cosmétique : sans elle, l'écouteur se déclenche
    aussi au `mousedown`, la frise bouge sous le curseur entre `mousedown` et `mouseup`,
    et le clic n'ouvre plus la modale (mesuré sur le 7ᵉ jalon).
    """
    index = (bs.ROOT / "index.html").read_text(encoding="utf-8")
    iife = index[index.index("getElementById('journeyScroll')"):]
    iife = iife[:iife.index("})();")]
    assert "'focusin'" in iife, (
        "la frise ne ramène plus le jalon focalisé dans la vue : on tabule sur une "
        "vignette coupée (mesuré : 2 jalons entiers sur 8 à 390 px)")
    assert "scrollIntoView" in iife
    assert ":focus-visible" in iife, (
        "écouteur `focusin` sans garde `:focus-visible` — il se déclenche au mousedown "
        "et le clic souris n'ouvre plus la modale")


# ── Nature du contrat (2026-12-25) ────────────────────────────────────────────
def test_un_stage_est_annonce_comme_tel_dans_les_deux_langues():
    exp = {"type": "stage", "start": "2024-06", "end": "2024-11"}
    assert bs._per(exp, "fr") == "Stage · Juin – Novembre 2024"
    assert bs._per(exp, "en") == "Internship · June – November 2024"
    assert bs._per({**exp, "type": "cdi"}, "fr") == "Juin – Novembre 2024"


def test_les_outils_ne_citent_plus_les_blocs_personnels():
    racine = TOOLS.parent
    for page in ("match.html", "radar.html", "index.html"):
        texte = (racine / page).read_text(encoding="utf-8")
        assert not re.search(r"hidden_edge|career_goals|ikigai|Hidden Edge|market_premium", texte), page
