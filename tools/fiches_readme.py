# tools/fiches_readme.py
"""fiches_readme.py — lit la fiche de projet écrite dans le README de chaque dépôt public
et la compare à profile.json. RAPPORT SEUL : n'écrit jamais, ni ici ni sur GitHub.

Le texte d'un projet s'écrit une seule fois, en tête de son README, visible sur GitHub :

    <!-- fiche-site {"id": "mon-outil", "titre": {"fr": "…", "en": "…"},
                     "tags": ["python"], "domains": ["dev"]} -->

    <!-- fiche:en -->
    One or two plain sentences.
    <!-- /fiche:en -->

    <!-- fiche:fr -->
    Une ou deux phrases simples.
    <!-- /fiche:fr -->

Un dépôt sans bloc n'est pas proposé : l'absence vaut refus. `nom` est facultatif (défaut : le
nom du dépôt). Les marqueurs cités dans du code (bloc clôturé ou code en ligne) sont ignorés.

Même patron que sync_github_projects.py : fonctions pures + main() fin, réseau injectable.

Usage (depuis la racine du repo site) :
    python tools/fiches_readme.py                   # rapport ; 0 en phase, 1 écart, 2 lecture impossible
    python tools/fiches_readme.py --json            # sortie machine
    python tools/fiches_readme.py --amorcer <depot> # affiche un bloc à compléter
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from typing import Callable, Optional

_TOOLS = pathlib.Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import sync_github_projects as sync  # noqa: E402

LANGS = ("fr", "en")
RESUME_MAX = 450
TITRE_MAX = 80
A_COMPLETER = {"fr": "À COMPLÉTER", "en": "TO COMPLETE"}   # posé par --amorcer, refusé à la lecture
CLES_REQUISES = {"id", "titre", "tags", "domains"}
CLES = CLES_REQUISES | {"nom"}

A_JOUR, NOUVELLE, MODIFIEE, CONFLIT = "a_jour", "nouvelle", "modifiee", "conflit"
INVALIDE, SANS_FICHE, ORPHELINE = "invalide", "sans_fiche", "orpheline"
# `sans_fiche` n'est pas un écart : c'est un choix.
ECARTS = (CONFLIT, INVALIDE, ORPHELINE, NOUVELLE, MODIFIEE)
LIBELLES = {
    CONFLIT: "Conflit : texte du site modifié à la main depuis la reprise",
    INVALIDE: "Fiche invalide",
    ORPHELINE: "Orpheline : sur le site, plus dans un README public",
    NOUVELLE: "Nouvelle fiche",
    MODIFIEE: "Fiche à reprendre",
    A_JOUR: "À jour",
    SANS_FICHE: "Sans fiche",
}
# Ce qu'aucun script ne peut vérifier.
RAPPELS = (
    "les droits sur le code t'appartiennent",
    "l'aide d'un LLM ou d'autres contributeurs est mentionnée",
    "les chiffres cités sont exacts",
)

_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_CODE = re.compile(r"^(?P<f>```+|~~~+)[^\n]*\n.*?(?:^(?P=f)[^\n]*$|\Z)|`[^`\n]+`",
                   re.MULTILINE | re.DOTALL)
_MARQUEUR = re.compile(
    r"<!--\s*(?:(?P<meta>fiche-site)\b(?P<json>.*?)|(?P<fin>/?)fiche:(?P<lang>[\w-]*)\s*)-->",
    re.DOTALL)
_HTML = re.compile(r"<[A-Za-z/!]")
_MARKDOWN = re.compile(
    r"\]\(|\*\*|__|`|(?<!\w)[*_]\w|^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\|)", re.MULTILINE)


class LectureImpossible(RuntimeError):
    """GitHub ou le catalogue n'a pas pu être lu : aucun rapport n'est rendu."""


# ── lecture d'un README ──────────────────────────────────────────────────────

def une_ligne(texte: str) -> str:
    return " ".join(texte.split())


def _masquer_code(texte: str) -> str:
    """Remplace le code par des NUL, longueur et sauts de ligne gardés : un README qui
    DOCUMENTE le format ne doit pas être pris pour une fiche."""
    return _CODE.sub(lambda m: re.sub(r"[^\n]", "\0", m.group(0)), texte)


def _controle_texte(texte: str, quoi: str, maximum: int) -> list[str]:
    if not texte.strip():
        return [f"{quoi} : vide"]
    erreurs = []
    if "\0" in texte:
        erreurs.append(f"{quoi} : code interdit, texte simple attendu")
    if _HTML.search(texte):
        erreurs.append(f"{quoi} : HTML interdit, texte simple attendu")
    if _MARKDOWN.search(texte):
        erreurs.append(f"{quoi} : Markdown interdit, texte simple attendu")
    if any(amorce in texte for amorce in A_COMPLETER.values()):
        erreurs.append(f"{quoi} : texte d'amorce à remplacer")
    n = len(une_ligne(texte))
    if n > maximum:
        erreurs.append(f"{quoi} : {n} caractères, {maximum} au plus")
    return erreurs


def _controle_meta(meta, tags_connus, domaines_connus) -> list[str]:
    if not isinstance(meta, dict):
        return ["fiche-site : objet JSON attendu"]
    erreurs = []
    manquantes = sorted(CLES_REQUISES - set(meta))
    inconnues = sorted(set(meta) - CLES)
    if manquantes:
        erreurs.append("fiche-site : champ manquant : " + ", ".join(manquantes))
    if inconnues:
        erreurs.append("fiche-site : champ inconnu : " + ", ".join(inconnues))
    if "id" in meta and not (isinstance(meta["id"], str) and _ID.match(meta["id"])):
        erreurs.append("id : minuscules, chiffres et tirets attendus")
    if "nom" in meta:
        if isinstance(meta["nom"], str):
            erreurs += _controle_texte(meta["nom"], "nom", TITRE_MAX)
        else:
            erreurs.append("nom : texte attendu")
    if "titre" in meta:
        titre = meta["titre"]
        if not (isinstance(titre, dict) and set(titre) == set(LANGS)
                and all(isinstance(v, str) for v in titre.values())):
            erreurs.append("titre : {fr, en} attendu")
        else:
            for lang in LANGS:
                erreurs += _controle_texte(titre[lang], f"titre.{lang}", TITRE_MAX)
    for cle, connus in (("tags", tags_connus), ("domains", domaines_connus)):
        if cle not in meta:
            continue
        valeurs = meta[cle]
        if not (isinstance(valeurs, list) and valeurs and all(isinstance(v, str) for v in valeurs)):
            erreurs.append(f"{cle} : liste non vide de textes attendue")
            continue
        if len(set(valeurs)) != len(valeurs):
            erreurs.append(f"{cle} : doublon")
        absents = [v for v in valeurs if v not in connus]
        if absents:
            erreurs.append(f"{cle} : inconnu du site : " + ", ".join(absents))
    return erreurs


def lire_fiche(readme: Optional[str], *, tags_connus, domaines_connus) -> tuple[Optional[dict], list[str]]:
    """README -> (fiche, erreurs). (None, []) si le README ne porte aucun marqueur.

    La fiche rendue est {id, nom|None, titre{fr,en}, resume{fr,en}, tags, domains}."""
    texte = _masquer_code((readme or "").replace("\r\n", "\n"))
    marqueurs = list(_MARQUEUR.finditer(texte))
    if not marqueurs:
        return None, []

    erreurs: list[str] = []
    resume: dict[str, str] = {}
    vues: set[str] = set()          # langues au moins ouvertes : « manquant » ne s'ajoute pas à « non fermé »
    ouvert: Optional[tuple[str, int]] = None
    metas: list[str] = []
    for m in marqueurs:
        if m.group("meta"):
            metas.append(m.group("json"))
            continue
        lang = m.group("lang")
        if lang not in LANGS:
            erreurs.append(f"fiche:{lang} : langue inconnue")
            continue
        vues.add(lang)
        if not m.group("fin"):
            if ouvert:
                erreurs.append(f"fiche:{ouvert[0]} : marqueur non fermé")
            ouvert = (lang, m.end())
        elif not ouvert or ouvert[0] != lang:
            erreurs.append(f"/fiche:{lang} : fermé sans être ouvert")
        else:
            if lang in resume:
                erreurs.append(f"fiche:{lang} : bloc en double")
            resume[lang] = texte[ouvert[1]:m.start()]
            ouvert = None
    if ouvert:
        erreurs.append(f"fiche:{ouvert[0]} : marqueur non fermé")
    for lang in LANGS:
        if lang in resume:
            erreurs += _controle_texte(resume[lang], f"fiche:{lang}", RESUME_MAX)
        elif lang not in vues:
            erreurs.append(f"fiche:{lang} : bloc manquant")

    meta = None
    if not metas:
        erreurs.append("fiche-site : commentaire manquant")
    elif len(metas) > 1:
        erreurs.append("fiche-site : commentaire en double")
    else:
        try:
            meta = json.loads(metas[0])
        except json.JSONDecodeError as exc:
            erreurs.append(f"fiche-site : JSON invalide ({exc.msg})")
        else:
            erreurs += _controle_meta(meta, tags_connus, domaines_connus)
    if erreurs:
        return None, erreurs
    return {
        "id": meta["id"],
        "nom": une_ligne(meta["nom"]) if "nom" in meta else None,
        "titre": {lang: une_ligne(meta["titre"][lang]) for lang in LANGS},
        "resume": {lang: une_ligne(resume[lang]) for lang in LANGS},
        "tags": list(meta["tags"]),
        "domains": list(meta["domains"]),
    }, []


# ── comparaison avec le catalogue ────────────────────────────────────────────

def champs_depuis_fiche(fiche: dict, depot: dict) -> dict:
    """Les seuls champs de `projects[]` que le README possède. Le lien vient de GitHub."""
    nom = fiche["nom"] or depot["name"]
    return {
        "name": {lang: f"{nom} — {fiche['titre'][lang]}" for lang in LANGS},
        "summary": dict(fiche["resume"]),
        "tags": list(fiche["tags"]),
        "domains": list(fiche["domains"]),
        "github": depot["html_url"],
    }


def _bilingue(valeur) -> dict:
    """Champ texte OU {fr, en} du catalogue -> {fr, en}."""
    if isinstance(valeur, dict):
        return {lang: une_ligne(str(valeur.get(lang) or "")) for lang in LANGS}
    return {lang: une_ligne(str(valeur or "")) for lang in LANGS}


def champs_depuis_site(projet: dict) -> dict:
    return {
        "name": _bilingue(projet.get("name")),
        "summary": _bilingue(projet.get("summary")),
        "tags": list(projet.get("tags") or []),
        "domains": list(projet.get("domains") or []),
        "github": (projet.get("links") or {}).get("github") or "",
    }


def empreinte(champs: dict) -> str:
    brut = json.dumps(champs, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def differences(site: dict, readme: dict) -> list[dict]:
    diff = []
    for cle in ("name", "summary"):
        for lang in LANGS:
            if site[cle][lang] != readme[cle][lang]:
                diff.append({"champ": f"{cle}.{lang}", "site": site[cle][lang], "readme": readme[cle][lang]})
    for cle in ("tags", "domains", "github"):
        if site[cle] != readme[cle]:
            diff.append({"champ": cle, "site": site[cle], "readme": readme[cle]})
    return diff


def _depot_du_projet(projet: dict) -> Optional[str]:
    """Dépôt auquel le projet est rattaché : celui de sa reprise, sinon son lien GitHub."""
    repris = (projet.get("fiche") or {}).get("depot")
    if repris:
        return repris.lower()
    return sync.normalize_repo_url((projet.get("links") or {}).get("github"))


def _classer(fiche: dict, depot: dict, projets: list) -> dict:
    cle = sync.repo_key(depot)
    lie = next((p for p in projets if _depot_du_projet(p) == cle), None)
    homonyme = next((p for p in projets if p.get("id") == fiche["id"]), None)
    if lie and lie.get("id") != fiche["id"]:
        return {"etat": INVALIDE, "erreurs": [f"id : le site nomme déjà ce dépôt « {lie.get('id')} »"]}
    if homonyme and _depot_du_projet(homonyme) not in (None, cle):
        return {"etat": INVALIDE, "erreurs": [f"id : « {fiche['id']} » est pris par un autre dépôt"]}

    readme = champs_depuis_fiche(fiche, depot)
    projet = lie or homonyme
    if projet is None:
        return {"etat": NOUVELLE, "fiche": readme}
    site = champs_depuis_site(projet)
    diff = differences(site, readme)
    reprise = projet.get("fiche")
    if not reprise:   # projet saisi à la main : la première reprise se valide, même sans différence
        return {"etat": MODIFIEE, "premiere_reprise": True, "diff": diff, "fiche": readme}
    if not diff:
        return {"etat": A_JOUR}
    etat = MODIFIEE if empreinte(site) == reprise.get("sha256") else CONFLIT
    return {"etat": etat, "diff": diff, "fiche": readme}


def comparer(catalogue: dict, depots: list, readmes: dict, *, owner: str = "RoJLD",
             site_repo: str = "RoJLD.github.io") -> list[dict]:
    """Rapport : une entrée {depot, id, etat, …} par dépôt public, puis une par fiche orpheline.

    `readmes` : {'owner/nom' en minuscules: texte | None}. Pur, ne modifie rien."""
    projets = catalogue.get("projects") or []
    tags = set(catalogue.get("project_tag_labels") or {})
    domaines = {d.get("id") for d in catalogue.get("domains") or []}
    entrees: dict[str, dict] = {}
    porteurs: dict[str, list[str]] = {}
    for depot in depots:
        cle = sync.repo_key(depot)
        if (cle.split("/", 1)[0] != owner.lower() or depot.get("private")
                or not sync.is_showcase_candidate(depot, site_repo)):
            continue
        fiche, erreurs = lire_fiche(readmes.get(cle), tags_connus=tags, domaines_connus=domaines)
        entree = {"depot": depot.get("full_name") or cle, "id": fiche["id"] if fiche else None}
        if erreurs:
            entree.update(etat=INVALIDE, erreurs=erreurs)
        elif fiche is None:
            entree.update(etat=SANS_FICHE)
        else:
            entree.update(_classer(fiche, depot, projets))
            porteurs.setdefault(fiche["id"], []).append(cle)
        entrees[cle] = entree

    for pid, cles in porteurs.items():
        if len(cles) > 1:
            noms = ", ".join(sorted(entrees[c]["depot"] for c in cles))
            for c in cles:
                entrees[c] = {"depot": entrees[c]["depot"], "id": pid, "etat": INVALIDE,
                              "erreurs": [f"id : « {pid} » porté par plusieurs dépôts ({noms})"]}

    for p in projets:
        repris = (p.get("fiche") or {}).get("depot")
        if not repris:
            continue
        actuelle = entrees.get(repris.lower())
        if actuelle is None:
            cause = "le dépôt n'est plus public, ou il est archivé"
        elif actuelle["etat"] == SANS_FICHE:
            cause = "le README ne porte plus de fiche"
        else:
            continue
        entrees[repris.lower()] = {"depot": repris, "id": p.get("id"), "etat": ORPHELINE, "erreurs": [cause]}
    return [entrees[c] for c in sorted(entrees)]


def a_un_ecart(entrees: list) -> bool:
    return any(e["etat"] in ECARTS for e in entrees)


def rendre_rapport(entrees: list) -> str:
    lignes = ["=== Fiches des README <-> profile.json ==="]
    for etat in (*ECARTS, A_JOUR, SANS_FICHE):
        groupe = [e for e in entrees if e["etat"] == etat]
        if not groupe:
            continue
        lignes += ["", f"{LIBELLES[etat]} ({len(groupe)}) :"]
        if etat == SANS_FICHE:
            lignes.append("  " + ", ".join(e["depot"].split("/")[-1] for e in groupe))
            continue
        for e in groupe:
            cible = f" -> {e['id']}" if e["id"] else ""
            premiere = " (première reprise d'un projet saisi à la main)" if e.get("premiere_reprise") else ""
            lignes.append(f"  - {e['depot']}{cible}{premiere}")
            lignes += [f"      {err}" for err in e.get("erreurs", [])]
            if etat == NOUVELLE:
                f = e["fiche"]
                lignes += [f"      {lang} : {f['name'][lang]}. {f['summary'][lang]}" for lang in LANGS]
            if e.get("premiere_reprise") and not e["diff"]:
                lignes.append("      texte identique à celui du site")
            for d in e.get("diff", []):
                lignes += [f"      {d['champ']}", f"        site   : {d['site']}", f"        README : {d['readme']}"]
    if any(e["etat"] == NOUVELLE for e in entrees):
        lignes += ["", "À vérifier avant de publier une nouvelle fiche :"] + [f"  - {r}" for r in RAPPELS]
    if not a_un_ecart(entrees):
        lignes += ["", "Aucun écart."]
    return "\n".join(lignes)


# ── amorce ───────────────────────────────────────────────────────────────────

def _description_pyproject(texte: Optional[str]) -> str:
    if not texte:
        return ""
    import tomllib
    try:
        return str((tomllib.loads(texte).get("project") or {}).get("description") or "")
    except tomllib.TOMLDecodeError:
        return ""


def amorcer(depot: dict, catalogue: dict, pyproject: Optional[str] = None) -> str:
    """Bloc à compléter, prérempli depuis le site si le projet y est, sinon depuis pyproject.toml."""
    cle = sync.repo_key(depot)
    projet = next((p for p in catalogue.get("projects") or [] if _depot_du_projet(p) == cle), None)
    meta = {"id": re.sub(r"[^a-z0-9]+", "-", depot["name"].lower()).strip("-"),
            "titre": dict(A_COMPLETER), "tags": [], "domains": []}
    resume = {"fr": A_COMPLETER["fr"], "en": _description_pyproject(pyproject) or A_COMPLETER["en"]}
    if projet:
        site = champs_depuis_site(projet)
        noms = {lang: site["name"][lang].partition(" — ") for lang in LANGS}
        meta["id"] = projet["id"]
        if noms["fr"][2] and noms["fr"][0] != depot["name"]:
            meta["nom"] = noms["fr"][0]
        meta["titre"] = {lang: noms[lang][2] or noms[lang][0] for lang in LANGS}
        meta["tags"], meta["domains"] = site["tags"], site["domains"]
        resume = site["summary"]
        # Un champ en texte simple est en français : le recopier en anglais publierait du français.
        if not isinstance(projet.get("name"), dict):
            meta["titre"]["en"] = A_COMPLETER["en"]
        if not isinstance(projet.get("summary"), dict):
            resume["en"] = A_COMPLETER["en"]
    blocs = [f"<!-- fiche-site {json.dumps(meta, ensure_ascii=False)} -->"]
    blocs += [f"<!-- fiche:{lang} -->\n{resume[lang]}\n<!-- /fiche:{lang} -->" for lang in ("en", "fr")]
    return "\n\n".join(blocs)


# ── réseau et ligne de commande ──────────────────────────────────────────────

def lire_fichier_gh(chemin_api: str) -> Optional[str]:
    """Contenu brut d'un fichier par `gh api`, None s'il n'existe pas.

    Tout autre échec lève : un README illisible ne doit jamais passer pour « sans fiche »,
    sinon une panne de réseau déclarerait orphelines toutes les fiches du site."""
    import subprocess
    try:
        cp = subprocess.run(["gh", "api", chemin_api, "-H", "Accept: application/vnd.github.raw"],
                            capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    except FileNotFoundError:
        raise LectureImpossible("gh CLI introuvable : installez GitHub CLI (https://cli.github.com).") from None
    except subprocess.TimeoutExpired:
        raise LectureImpossible(f"délai dépassé : {chemin_api}") from None
    if cp.returncode == 0:
        return cp.stdout.decode("utf-8", errors="replace")
    erreur = cp.stderr.decode("utf-8", errors="replace").strip()
    if "HTTP 404" in erreur:
        return None
    raise LectureImpossible(f"{chemin_api} : {erreur or 'échec de gh api'}")


def _lire_catalogue(chemin: pathlib.Path) -> dict:
    try:
        catalogue = json.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise LectureImpossible(f"source introuvable : {chemin}") from None
    except json.JSONDecodeError as exc:
        raise LectureImpossible(f"JSON invalide ({chemin}) : {exc}") from None
    if not isinstance(catalogue, dict):
        raise LectureImpossible("la source doit être un objet JSON (clé « projects »)")
    return catalogue


def main(argv: Optional[list] = None, depots_fn: Optional[Callable[[str], list]] = None,
         fichier_fn: Optional[Callable[[str], Optional[str]]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Rapport des fiches écrites dans les README publics.")
    ap.add_argument("--user", default="RoJLD")
    ap.add_argument("--site-repo", default="RoJLD.github.io")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("--catalog", default=None, help="chemin profile.json (défaut : celui du repo)")
    ap.add_argument("--amorcer", default=None, metavar="DEPOT", help="affiche un bloc à compléter pour DEPOT")
    args = ap.parse_args(argv)
    for flux in (sys.stdout, sys.stderr):   # console cp1252 : les accents du diff doivent rester lisibles
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    fichier = fichier_fn or lire_fichier_gh

    try:
        catalogue = _lire_catalogue(pathlib.Path(args.catalog) if args.catalog else _TOOLS.parent / "profile.json")
        try:
            depots = (depots_fn or sync.fetch_repos_gh)(args.user)
        except SystemExit as exc:
            raise LectureImpossible(str(exc)) from None
        publics = {sync.repo_key(d): d for d in depots
                   if not d.get("private") and sync.is_showcase_candidate(d, args.site_repo)}
        if args.amorcer:
            cle = args.amorcer.lower() if "/" in args.amorcer else f"{args.user}/{args.amorcer}".lower()
            if cle not in publics:
                raise LectureImpossible(
                    f"{args.amorcer} : pas un dépôt public de {args.user} (forks et archives exclus)")
            print(amorcer(publics[cle], catalogue, fichier(f"repos/{cle}/contents/pyproject.toml")))
            print("\nTags du site : " + ", ".join(sorted(catalogue.get("project_tag_labels") or {}))
                  + "\nDomaines du site : "
                  + ", ".join(sorted(d["id"] for d in catalogue.get("domains") or [])), file=sys.stderr)
            return 0
        readmes = {cle: fichier(f"repos/{cle}/readme") for cle in publics}
        entrees = comparer(catalogue, depots, readmes, owner=args.user, site_repo=args.site_repo)
    except LectureImpossible as exc:
        print(f"Lecture impossible : {exc}", file=sys.stderr)
        return 2
    print(json.dumps(entrees, ensure_ascii=False, indent=2) if args.as_json else rendre_rapport(entrees))
    return 1 if a_un_ecart(entrees) else 0


if __name__ == "__main__":
    raise SystemExit(main())
