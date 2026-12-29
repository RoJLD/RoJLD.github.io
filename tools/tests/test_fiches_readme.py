# tools/tests/test_fiches_readme.py
"""Lecture des fiches écrites dans les README et comparaison au catalogue. Hors ligne."""
import copy
import json
import pathlib
import sys
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import fiches_readme as f

TAGS = {"python", "quant", "open-source"}
DOMAINES = {"quant", "dev"}
META = {"id": "mon-outil", "titre": {"fr": "Outil de mesure", "en": "Measurement tool"},
        "tags": ["python", "quant"], "domains": ["quant"]}
FR, EN = "Mesure l'écart entre deux séries.", "Measures the gap between two series."


def readme(meta=None, fr=FR, en=EN, avant="# mon-outil\n\n", apres="\n\n## Install\n\n- `pip install x`\n"):
    meta = META if meta is None else meta
    brut = meta if isinstance(meta, str) else json.dumps(meta, ensure_ascii=False)
    return (f"{avant}<!-- fiche-site {brut} -->\n\n<!-- fiche:en -->\n{en}\n<!-- /fiche:en -->\n\n"
            f"<!-- fiche:fr -->\n{fr}\n<!-- /fiche:fr -->{apres}")


def lire(texte):
    return f.lire_fiche(texte, tags_connus=TAGS, domaines_connus=DOMAINES)


def depot(nom="mon-outil", **kw):
    return {"name": nom, "full_name": f"RoJLD/{nom}", "html_url": f"https://github.com/RoJLD/{nom}",
            "fork": False, "archived": False, "private": False, **kw}


def catalogue(*projets):
    return {"projects": list(projets), "project_tag_labels": dict.fromkeys(TAGS, "x"),
            "domains": [{"id": d} for d in sorted(DOMAINES)]}


def projet_repris(**kw):
    """Projet du site tel que l'étape d'application l'écrira : champs du README + empreinte."""
    fiche, _ = lire(readme())
    champs = f.champs_depuis_fiche(fiche, depot())
    p = {"id": "mon-outil", "type": "personal", "name": champs["name"], "summary": champs["summary"],
         "tags": champs["tags"], "domains": champs["domains"], "links": {"github": champs["github"]},
         "fiche": {"depot": "RoJLD/mon-outil", "sha256": f.empreinte(champs)}}
    p.update(kw)
    return p


def comparer(cat, textes, depots=None):
    depots = depots or [depot()]
    return f.comparer(cat, depots, {f"rojld/{n.lower()}": t for n, t in textes.items()})


def seule(entrees):
    assert len(entrees) == 1, entrees
    return entrees[0]


# ── lecture ──────────────────────────────────────────────────────────────────

def test_fiche_complete_lue():
    fiche, erreurs = lire(readme())
    assert erreurs == []
    assert fiche == {"id": "mon-outil", "nom": None, "titre": META["titre"],
                     "resume": {"fr": FR, "en": EN}, "tags": ["python", "quant"], "domains": ["quant"]}


def test_paragraphes_et_fins_de_ligne_windows_ramenes_a_une_ligne():
    fiche, erreurs = lire(readme(fr="Une phrase\ncoupée.\n\nUne autre.").replace("\n", "\r\n"))
    assert erreurs == []
    assert fiche["resume"]["fr"] == "Une phrase coupée. Une autre."


@pytest.mark.parametrize("texte", [None, "", "# Titre\n\nUn README sans fiche.\n<!-- autre commentaire -->"])
def test_sans_marqueur_pas_de_fiche_ni_d_erreur(texte):
    assert lire(texte) == (None, [])


@pytest.mark.parametrize("cloture", ["```", "~~~", "````"])
def test_format_cite_dans_un_bloc_de_code_ignore(cloture):
    assert lire(f"# Doc\n\n{cloture}markdown\n{readme()}\n{cloture}\n") == (None, [])


def test_marqueur_cite_en_ligne_ignore_a_cote_d_une_vraie_fiche():
    fiche, erreurs = lire(readme(apres="\n\nLe marqueur `<!-- fiche:fr -->` ouvre le bloc.\n"))
    assert erreurs == [] and fiche["id"] == "mon-outil"


@pytest.mark.parametrize("texte, attendu", [
    (readme().split("<!-- fiche:fr -->")[0], "fiche:fr : bloc manquant"),
    (readme().replace("<!-- /fiche:fr -->", ""), "fiche:fr : marqueur non fermé"),
    (readme().replace("<!-- /fiche:en -->", ""), "fiche:en : marqueur non fermé"),
    (readme().replace("<!-- fiche:en -->", ""), "/fiche:en : fermé sans être ouvert"),
    (readme() + "<!-- fiche:fr -->x<!-- /fiche:fr -->", "fiche:fr : bloc en double"),
    (readme() + "<!-- fiche:de -->x<!-- /fiche:de -->", "fiche:de : langue inconnue"),
    (readme() + "<!-- fiche-site {} -->", "fiche-site : commentaire en double"),
    (readme().replace("<!-- fiche-site", "<!-- fiche_site"), "fiche-site : commentaire manquant"),
    (readme(meta="{pas du json}"), "fiche-site : JSON invalide"),
    (readme(meta="[1]"), "fiche-site : objet JSON attendu"),
    (readme(fr=" "), "fiche:fr : vide"),
    (readme(fr="a" * 451), "fiche:fr : 451 caractères, 450 au plus"),
    (readme(fr="Un <b>gras</b>."), "fiche:fr : HTML interdit"),
    (readme(fr="Un [lien](https://x.y)."), "fiche:fr : Markdown interdit"),
    (readme(fr="- une\n- liste"), "fiche:fr : Markdown interdit"),
    (readme(fr="## Titre"), "fiche:fr : Markdown interdit"),
    (readme(fr="Lance `outil`."), "fiche:fr : code interdit"),
])
def test_bloc_fautif_refuse_avec_sa_cause(texte, attendu):
    fiche, erreurs = lire(texte)
    assert fiche is None
    assert any(e.startswith(attendu) for e in erreurs), erreurs


@pytest.mark.parametrize("change, attendu", [
    ({"id": "Mon Outil"}, "id : minuscules"),
    ({"id": 3}, "id : minuscules"),
    ({"titre": {"fr": "Seul"}}, "titre : {fr, en} attendu"),
    ({"titre": {"fr": "x" * 81, "en": "x"}}, "titre.fr : 81 caractères"),
    ({"tags": []}, "tags : liste non vide"),
    ({"tags": ["python", "python"]}, "tags : doublon"),
    ({"tags": ["inconnu"]}, "tags : inconnu du site : inconnu"),
    ({"domains": ["cuisine"]}, "domains : inconnu du site : cuisine"),
    ({"nom": 4}, "nom : texte attendu"),
    ({"github": "https://github.com/x/y"}, "fiche-site : champ inconnu : github"),
])
def test_metadonnee_fautive_refusee(change, attendu):
    fiche, erreurs = lire(readme(meta={**META, **change}))
    assert fiche is None
    assert any(e.startswith(attendu) for e in erreurs), erreurs


def test_metadonnee_manquante_refusee():
    _, erreurs = lire(readme(meta={k: v for k, v in META.items() if k != "tags"}))
    assert erreurs == ["fiche-site : champ manquant : tags"]


def test_texte_ordinaire_accepte():
    """Ponctuation courante d'une vraie fiche : ni Markdown, ni HTML."""
    texte = "PBO (validation croisée), tests de Romano-Wolf & White : p < 0,05 ; snake_case, 3 * 4, C++."
    fiche, erreurs = lire(readme(fr=texte))
    assert erreurs == [] and fiche["resume"]["fr"] == texte


# ── classement ───────────────────────────────────────────────────────────────

def test_depot_sans_fiche_n_est_pas_un_ecart():
    entrees = comparer(catalogue(), {"mon-outil": "# rien"})
    assert seule(entrees)["etat"] == f.SANS_FICHE
    assert not f.a_un_ecart(entrees)


def test_nouvelle_fiche_prend_son_lien_de_github():
    e = seule(comparer(catalogue(), {"mon-outil": readme()}))
    assert e["etat"] == f.NOUVELLE
    assert e["fiche"]["name"]["fr"] == "mon-outil — Outil de mesure"
    assert e["fiche"]["github"] == "https://github.com/RoJLD/mon-outil"


def test_nom_facultatif_remplace_le_nom_du_depot():
    e = seule(comparer(catalogue(), {"mon-outil": readme(meta={**META, "nom": "MonOutil"})}))
    assert e["fiche"]["name"]["en"] == "MonOutil — Measurement tool"


def test_fiche_reprise_et_inchangee_a_jour():
    entrees = comparer(catalogue(projet_repris()), {"mon-outil": readme()})
    assert seule(entrees)["etat"] == f.A_JOUR
    assert not f.a_un_ecart(entrees)


def test_readme_change_depuis_la_reprise_modifiee():
    e = seule(comparer(catalogue(projet_repris()), {"mon-outil": readme(fr="Nouveau texte.")}))
    assert e["etat"] == f.MODIFIEE and not e.get("premiere_reprise")
    assert e["diff"] == [{"champ": "summary.fr", "site": FR, "readme": "Nouveau texte."}]


@pytest.mark.parametrize("texte", [readme(), readme(fr="Nouveau texte.")])
def test_site_modifie_a_la_main_conflit(texte):
    p = projet_repris(summary={"fr": "Retouché sur le site.", "en": EN})
    assert seule(comparer(catalogue(p), {"mon-outil": texte}))["etat"] == f.CONFLIT


def test_meme_retouche_des_deux_cotes_a_jour():
    p = projet_repris(summary={"fr": "Même texte.", "en": EN})
    assert seule(comparer(catalogue(p), {"mon-outil": readme(fr="Même texte.")}))["etat"] == f.A_JOUR


def test_champs_hors_fiche_sans_effet():
    p = projet_repris(featured=True, cv={"group": "personal"}, date="2025", snippet={"file": "x"})
    p["links"]["demo"] = "demos/#x"
    assert seule(comparer(catalogue(p), {"mon-outil": readme()}))["etat"] == f.A_JOUR


def test_projet_saisi_a_la_main_signale_comme_premiere_reprise():
    p = projet_repris(name="mon-outil — Ancien titre", summary="Ancien.")
    del p["fiche"]
    e = seule(comparer(catalogue(p), {"mon-outil": readme()}))
    assert e["etat"] == f.MODIFIEE and e["premiere_reprise"]
    assert {d["champ"] for d in e["diff"]} == {"name.fr", "name.en", "summary.fr", "summary.en"}


def test_projet_sans_lien_rattache_par_son_identifiant():
    """Cas d'AGAGI : décrit sur le site, sans lien vers son dépôt."""
    p = {"id": "mon-outil", "name": "X", "summary": "Y", "tags": [], "domains": []}
    e = seule(comparer(catalogue(p), {"mon-outil": readme()}))
    assert e["etat"] == f.MODIFIEE and e["premiere_reprise"]
    assert "github" in {d["champ"] for d in e["diff"]}


def test_identifiant_pris_par_un_autre_depot_refuse():
    p = {"id": "mon-outil", "links": {"github": "https://github.com/RoJLD/ailleurs"}}
    e = seule(comparer(catalogue(p), {"mon-outil": readme()}))
    assert e["etat"] == f.INVALIDE and "pris par un autre dépôt" in e["erreurs"][0]


def test_depot_deja_nomme_autrement_refuse():
    p = {"id": "ancien-nom", "links": {"github": "https://github.com/RoJLD/mon-outil"}}
    e = seule(comparer(catalogue(p), {"mon-outil": readme()}))
    assert e["etat"] == f.INVALIDE and "ancien-nom" in e["erreurs"][0]


def test_meme_identifiant_dans_deux_depots_refuse_des_deux_cotes():
    entrees = comparer(catalogue(), {"mon-outil": readme(), "copie": readme()}, [depot(), depot("copie")])
    assert [e["etat"] for e in entrees] == [f.INVALIDE, f.INVALIDE]
    assert all("plusieurs dépôts" in e["erreurs"][0] for e in entrees)


@pytest.mark.parametrize("refus", [{"fork": True}, {"archived": True}, {"private": True},
                                   {"full_name": "autre/mon-outil"}])
def test_depot_hors_perimetre_jamais_propose(refus):
    entrees = f.comparer(catalogue(), [depot(**refus)],
                         {"rojld/mon-outil": readme(), "autre/mon-outil": readme()})
    assert entrees == []


@pytest.mark.parametrize("depots, textes, cause", [
    ([depot("autre")], {}, "n'est plus public"),
    ([depot(archived=True)], {"mon-outil": readme()}, "n'est plus public"),
    ([depot()], {"mon-outil": "# sans fiche"}, "ne porte plus de fiche"),
])
def test_fiche_orpheline_signalee(depots, textes, cause):
    entrees = [e for e in comparer(catalogue(projet_repris()), textes, depots) if e["etat"] != f.SANS_FICHE]
    e = seule(entrees)
    assert e["etat"] == f.ORPHELINE and e["id"] == "mon-outil" and cause in e["erreurs"][0]


def test_projet_saisi_a_la_main_jamais_orphelin():
    p = projet_repris()
    del p["fiche"]
    assert comparer(catalogue(p), {}, [depot("autre")]) == [{"depot": "RoJLD/autre", "id": None, "etat": f.SANS_FICHE}]


def test_fiche_devenue_invalide_reste_invalide_pas_orpheline():
    e = seule(comparer(catalogue(projet_repris()), {"mon-outil": readme(fr="")}))
    assert e["etat"] == f.INVALIDE


def test_comparer_ne_modifie_pas_le_catalogue():
    cat = catalogue(projet_repris())
    avant = copy.deepcopy(cat)
    comparer(cat, {"mon-outil": readme(fr="Nouveau texte.")})
    assert cat == avant


# ── rapport ──────────────────────────────────────────────────────────────────

def test_rapport_d_une_nouvelle_fiche_montre_le_texte_et_les_rappels():
    r = f.rendre_rapport(comparer(catalogue(), {"mon-outil": readme()}))
    assert FR in r and EN in r
    assert all(rappel in r for rappel in f.RAPPELS)


def test_rapport_sans_ecart():
    r = f.rendre_rapport(comparer(catalogue(projet_repris()), {"mon-outil": readme()}))
    assert "Aucun écart." in r and f.RAPPELS[0] not in r


# ── amorce ───────────────────────────────────────────────────────────────────

def test_amorce_d_un_depot_absent_du_site():
    bloc = f.amorcer(depot("Mon_Outil"), catalogue(), '[project]\ndescription = "Does a thing."\n')
    assert '"id": "mon-outil"' in bloc and "Does a thing." in bloc and "À COMPLÉTER" in bloc


@pytest.mark.parametrize("pyproject", [None, "pas du toml =", "[tool.x]\n"])
def test_amorce_sans_description_exploitable(pyproject):
    assert "TO COMPLETE" in f.amorcer(depot(), catalogue(), pyproject)


def test_amorce_d_un_projet_du_site_se_relit_sans_difference():
    p = projet_repris(name={"fr": "Mon Outil — Outil de mesure", "en": "Mon Outil — Measurement tool"})
    del p["fiche"]
    e = seule(comparer(catalogue(p), {"mon-outil": f.amorcer(depot(), catalogue(p))}))
    assert e["premiere_reprise"] and e["diff"] == []


def test_amorce_ne_recopie_pas_le_francais_en_anglais():
    """Cas d'hmm-studio : nom et résumé du site en texte simple, donc en français."""
    p = projet_repris(name="Mon Outil — Outil de mesure", summary=FR)
    del p["fiche"]
    bloc = f.amorcer(depot(), catalogue(p))
    assert bloc.count(FR) == 1 and bloc.count("Outil de mesure") == 1


def test_amorce_non_completee_refusee():
    fiche, erreurs = lire(f.amorcer(depot(), catalogue()))
    assert fiche is None
    for quoi in ("titre.fr", "titre.en", "fiche:fr", "fiche:en"):
        assert f"{quoi} : texte d'amorce à remplacer" in erreurs


# ── ligne de commande ────────────────────────────────────────────────────────

def _main(tmp_path, cat, textes, *args, depots=None):
    chemin = tmp_path / "profile.json"
    chemin.write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
    avant = chemin.read_bytes()
    code = f.main(["--catalog", str(chemin), *args], depots_fn=lambda _u: depots or [depot()],
                  fichier_fn=lambda api: textes.get(api))
    assert chemin.read_bytes() == avant, "le rapport n'écrit jamais le catalogue"
    return code


README = "repos/rojld/mon-outil/readme"


def test_main_rend_0_en_phase_et_1_sur_un_ecart(tmp_path, capsys):
    assert _main(tmp_path, catalogue(projet_repris()), {README: readme()}) == 0
    assert _main(tmp_path, catalogue(), {README: readme()}) == 1


def test_main_json(tmp_path, capsys):
    assert _main(tmp_path, catalogue(), {README: readme()}, "--json") == 1
    assert json.loads(capsys.readouterr().out)[0]["etat"] == f.NOUVELLE


def test_main_amorcer(tmp_path, capsys):
    assert _main(tmp_path, catalogue(), {}, "--amorcer", "Mon-Outil") == 0
    assert "fiche-site" in capsys.readouterr().out
    assert _main(tmp_path, catalogue(), {}, "--amorcer", "inconnu") == 2


def test_main_panne_de_lecture_rend_2_sans_rapport(tmp_path, capsys):
    """Une panne ne doit pas passer pour « sans fiche » : elle rendrait tout orphelin."""
    chemin = tmp_path / "profile.json"
    chemin.write_text(json.dumps(catalogue(projet_repris())), encoding="utf-8")

    def panne(_api):
        raise f.LectureImpossible("HTTP 503")

    assert f.main(["--catalog", str(chemin)], depots_fn=lambda _u: [depot()], fichier_fn=panne) == 2
    sortie = capsys.readouterr()
    assert sortie.out == "" and "503" in sortie.err


def test_main_gh_absent_ou_catalogue_illisible_rend_2(tmp_path, capsys):
    def gh_absent(_u):
        raise SystemExit("gh CLI introuvable")

    chemin = tmp_path / "profile.json"
    chemin.write_text("{}", encoding="utf-8")
    assert f.main(["--catalog", str(chemin)], depots_fn=gh_absent) == 2
    assert f.main(["--catalog", str(tmp_path / "rien.json")]) == 2
    chemin.write_text("{", encoding="utf-8")
    assert f.main(["--catalog", str(chemin)]) == 2


@pytest.mark.parametrize("code, sortie, erreur, attendu", [
    (0, "# É".encode("utf-8"), b"", "# É"),
    (1, b"", b"gh: Not Found (HTTP 404)", None),
])
def test_lire_fichier_gh(monkeypatch, code, sortie, erreur, attendu):
    import subprocess
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(returncode=code, stdout=sortie, stderr=erreur))
    assert f.lire_fichier_gh("repos/x/y/readme") == attendu


def test_lire_fichier_gh_echec_autre_que_404_leve(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: types.SimpleNamespace(
        returncode=1, stdout=b"", stderr=b"gh: API rate limit exceeded (HTTP 403)"))
    with pytest.raises(f.LectureImpossible, match="403"):
        f.lire_fichier_gh("repos/x/y/readme")
