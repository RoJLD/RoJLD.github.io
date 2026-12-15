"""Lecture d'une fiche de poste SANS IA : un dictionnaire (cv_lexique.json) et des règles.

Robin, 2026-12-15 : ajuster un CV à une offre, c'est chercher des mots, leurs synonymes, et
trier. Ce module fait exactement cela, en bibliothèque standard, hors ligne, et rend toujours
le même résultat pour la même fiche.

Il rend le MÊME objet que `cv_target.extract_job_context` (le `job_context`), avec deux clés de
plus : `match` (ce qui a été reconnu, couvert, demandé sans être au profil) et les choix de mise
en avant (`projects_ids`). L'IA garde sa prise : `cv_target.cibler` choisit entre dictionnaire,
dictionnaire + IA et IA seule.

Trois règles tenues ici :
- rien n'est ajouté au CV : un mot demandé et absent du profil est SIGNALÉ (`match.manquants`),
  jamais glissé dans le document ;
- une fiche trop pauvre (moins de `MIN_TERMES` termes distincts) rend le cfg de repli, donc le
  garde `ciblage_degrade` refuse la livraison comme avant ;
- entreprise et intitulé sont recopiés MOT POUR MOT de la fiche, ou laissés vides.
"""
from __future__ import annotations

import copy
import functools
import json
import math
import pathlib
import re
import unicodedata
from typing import Any, Iterable, Optional

LEXIQUE = pathlib.Path(__file__).resolve().parent / "cv_lexique.json"

MIN_TERMES = 3             # en dessous, la fiche n'a pas été lue : repli refusé, jamais livré
_MAX_PROJETS = 2
_MAX_EXIGENCES = 8
_MAX_EXIGENCE_CHARS = 200
_POIDS = {"demande": 1.5, "neutre": 1.0, "entreprise": 0.4}
_POIDS_SOUHAITE = 0.5
_MAX_FICHE = 40_000      # au-delà, ce n'est plus une offre : le reste n'est pas lu

_PUCE = re.compile(r"^\s*(?:[•·‣▪◦]\s*|(?:[-*–—]|\d{1,2}[.)])\s+)")
# Frontières : `C` ne doit pas sortir de `C++`, ni `R` de `R&D`, ni `java` de `javascript`.
_AVANT, _APRES = r"(?<![\w+#&.])", r"(?![\w+#]|&\w)"


def sans_accent(s: str) -> str:
    """Minuscules, sans accent, apostrophes et tirets unifiés ; longueur NON conservée."""
    s = s.replace("’", "'").replace("‑", "-").replace("–", "-").replace(" ", " ")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


def _motif(mot: str) -> str:
    """Motif d'un mot du dictionnaire : pluriel toléré sur chaque mot, espaces et tirets souples."""
    morceaux = []
    for m in re.split(r"[ ]+", sans_accent(mot).strip()):
        p = re.escape(m).replace(r"\-", r"[- ]?")
        morceaux.append(p + ("(?:s|x|es)?" if m[-1:].isalpha() and len(m) > 2 else ""))
    return _AVANT + r"[\s-]+".join(morceaux) + _APRES


@functools.lru_cache(maxsize=4)
def _charger(chemin: str, _mtime: float) -> dict:
    d = json.loads(pathlib.Path(chemin).read_text(encoding="utf-8"))
    ids = [t["id"] for t in d["termes"]]
    if len(ids) != len(set(ids)):
        raise ValueError("cv_lexique.json : deux termes portent le même id")
    for t in d["termes"]:
        t["_re"] = re.compile("|".join(_motif(m) for m in t.get("mots") or []) or r"(?!)")
        t["_exact"] = re.compile("|".join(_AVANT + re.escape(m) + r"s?" + _APRES
                                          for m in t.get("exact") or []) or r"(?!)")
        t["_regex"] = re.compile(t.get("regex") or r"(?!)", re.M)
        t["_outils"] = [(m, re.compile(_motif(m))) for m in t.get("outils") or []]
        t["_sauf"] = re.compile("|".join(_motif(m) for m in t.get("sauf") or []) or r"(?!)")
    d["_souhaite"] = re.compile("|".join(_motif(m) for m in d["souhaite"]))
    d["_marches"] = {k: re.compile("|".join(_motif(m) for m in v)) for k, v in d["marches"].items()}
    d["_titres"] = re.compile("|".join(_motif(m) for m in d["titres"]))
    d["_entetes"] = {sans_accent(m): k for k, v in d["sections"].items() for m in v}
    return d


def lexique(chemin: Optional[pathlib.Path] = None) -> dict:
    """Le dictionnaire, relu dès que le fichier change (on l'enrichit sans redémarrer)."""
    p = pathlib.Path(chemin or LEXIQUE)
    return _charger(str(p), p.stat().st_mtime)


def termes_de(texte: str, lex: dict) -> dict[str, int]:
    """{id du terme: nombre d'occurrences} dans un texte quelconque."""
    plat, out = sans_accent(texte), {}
    for t in lex["termes"]:
        lu = t["_sauf"].sub(" ", plat) if t.get("sauf") else plat
        n = len(t["_re"].findall(lu)) + len(t["_exact"].findall(texte)) + len(t["_regex"].findall(texte))
        if n:
            out[t["id"]] = n
    return out


# ── la fiche ─────────────────────────────────────────────────────────────────

def _entete(ligne: str, lex: dict) -> Optional[str]:
    """« demande » ou « entreprise » si la ligne est un titre de partie connu, sinon None."""
    s = sans_accent(_PUCE.sub("", ligne)).strip(" :.?!*#[]")
    return lex["_entetes"].get(s) if len(s) <= 60 else None


def _est_titre_de_partie(brute: str, suivante: str) -> bool:
    """Une ligne courte, sans puce ni point final, suivie d'une puce : le titre d'une partie inconnue."""
    s = brute.strip()
    return len(s) <= 60 and not _PUCE.match(brute) and not s.endswith((".", ",", ";", "!", "?")) and bool(_PUCE.match(suivante))


def _lignes(fiche: str, lex: dict) -> list[dict]:
    """Chaque ligne utile : texte, partie de l'offre, souhaité ou exigé, ses termes."""
    partie, plus, out = "neutre", False, []
    brutes = [b for b in fiche.splitlines() if b.strip()]
    for i, brute in enumerate(brutes):
        e = _entete(brute, lex)
        if not e and i and _est_titre_de_partie(brute, brutes[i + 1] if i + 1 < len(brutes) else ""):
            e = "demande" if lex["_souhaite"].search(sans_accent(brute)) else "neutre"
            if not lex["_titres"].search(sans_accent(brute)):
                partie, plus = e, e == "demande"
                continue
            e = None
        if e:
            partie, plus = e, bool(lex["_souhaite"].search(sans_accent(brute)))
            continue
        texte = " ".join(_PUCE.sub("", brute).split())
        if texte:
            out.append({"texte": texte, "partie": partie, "puce": bool(_PUCE.match(brute)),
                        "souhaite": plus or bool(lex["_souhaite"].search(sans_accent(texte))),
                        "termes": termes_de(texte, lex)})
    return out


def _poids(lignes: list[dict]) -> dict[str, float]:
    """Poids de chaque terme : sa partie, sa force (exigé ou souhaité), ses répétitions amorties."""
    brut: dict[str, float] = {}
    for li in lignes:
        p = _POIDS[li["partie"]] * (_POIDS_SOUHAITE if li["souhaite"] else 1.0)
        for tid, n in li["termes"].items():
            brut[tid] = brut.get(tid, 0.0) + p * min(n, 2)
    return {k: round(1 + math.log(v, 2) if v > 1 else v, 2) for k, v in brut.items()}


_ETIQUETTE = re.compile(r"^(?:recrutement ouvert|offre d'emploi|offre|poste|position|job title|title|role|titre(?: du poste)?|"
                        r"intitul[ée](?: du poste)?)\s*(?:[-–—]\s+|:\s*)(.+)$", re.I)
_AUTRE_ETIQUETTE = re.compile(r"^(?:department|département|team|équipe|reports? to|category|catégorie|location|lieu|company|entreprise|"
                              r"contract|contrat|salary|salaire)\s*:", re.I)
_PHRASE = re.compile(r"\b(?:we|you|us|our|your|nous|vous|notre|votre|il|elle|is|are|will|sera|serez|recherch\w+|recrut(?:e|ons|ent)|"
                     r"looking|hiring|seeking|join|rejoign\w+)\b", re.I)


def _titre(lignes: list[dict], lex: dict) -> Optional[str]:
    """L'intitulé, recopié de l'une des premières lignes ; None plutôt qu'une phrase."""
    for li in lignes[:12]:
        s = re.sub(r"^#+\s*|^\*\*|\*\*$|^\[|\]$", "", li["texte"]).strip()
        if _AUTRE_ETIQUETTE.match(s):
            continue
        m = _ETIQUETTE.match(s)
        s = (m.group(1) if m else s).strip()
        if li["puce"] or len(s) > 90 or s.endswith((".", "?", "!", ":")) or _PHRASE.search(s):
            continue
        court = re.split(r"\s+[—|]\s+", s)[0]   # « Quant Researcher — London » : le lieu n'est pas l'intitulé
        for c in (court, s):
            if lex["_titres"].search(sans_accent(c)):
                return c
    return None


_NOM = r"([A-ZÉÈÀ][\w&'’-]*(?:[ \t]+(?:[A-ZÉÈÀ][\w&'’-]*|de|du|des|la|le|et|and|of|&)){0,4})"
_ENTREPRISE = (re.compile(r"\b[Cc]hez\s+" + _NOM), re.compile(r"\b(?:[Jj]oin|[Rr]ejoindre|[Rr]ejoignez)\s+" + _NOM),
               re.compile(r"^" + _NOM + r"\s+(?:recherche|recrute|is hiring|is looking for|is seeking)\b"))
_CABINET = re.compile(r"on behalf of|pour le compte de|\b(?:notre|son|ses|our|its|their) clients?\b|recruitment (?:firm|agency)|"
                      r"cabinet de recrutement|chasseur de têtes|executive search", re.I)
_PAS_UN_NOM = re.compile(r"^(?:us|our|the|a|an|this|these|on|il|elle|ils|nous|notre|nos|vous|votre|vos|cette|cet|ce|ces|la|le|les|un|une|"
                         r"l'\w+|d'\w+|my|your|we|you|who|why|how|what)\b|\b(?:team|equipe|desk|department|departement|service|recherche)\b")
_EXPERIENCE = re.compile(r"\b(?:exp[ée]rience|travaill[ée]|worked|passage|stage)\b", re.I)


def _entreprise(fiche: str, lex: dict) -> Optional[str]:
    """L'employeur, mot pour mot, seulement s'il est seul, nommé, et qu'aucun cabinet ne s'interpose."""
    if _CABINET.search(fiche):
        return None
    noms = []
    for brute in fiche.splitlines():
        ligne = " ".join(_PUCE.sub("", brute).split())
        if not ligne or _EXPERIENCE.search(ligne):
            continue
        for r in _ENTREPRISE:
            for m in r.finditer(ligne):
                n = re.sub(r" (?:de|du|des|la|le|et|and|of|&)$", "", m.group(1)).rstrip(",'’")
                plat = sans_accent(n)
                if re.search(r"['’]s\b", n):   # « join Acme's Growth team » : l'équipe, pas l'employeur
                    continue
                if n and len(n) <= 80 and not _PAS_UN_NOM.search(plat) and n not in noms \
                        and not any(v.fullmatch(plat) for v in lex["_marches"].values()):
                    noms.append(n)
    return noms[0] if len(noms) == 1 else None


def _marche(fiche: str, lex: dict) -> Optional[str]:
    """Le marché, s'il est le plus cité sans ex aequo."""
    plat = sans_accent(fiche)
    n = sorted(((len(r.findall(plat)), k) for k, r in lex["_marches"].items()), reverse=True)
    return n[0][1] if n and n[0][0] and (len(n) < 2 or n[0][0] > n[1][0]) else None


def _exigences(lignes: list[dict]) -> list[str]:
    """Les lignes de l'offre qui demandent quelque chose de reconnu, recopiées une fois, dans l'ordre."""
    vues = list({li["texte"]: li for li in lignes if li["termes"]}.values())
    cand = [li for li in vues if li["partie"] != "entreprise" and len(li["texte"]) > 12] or vues
    demande = [li for li in cand if li["partie"] == "demande"] or cand
    rang = sorted(range(len(demande)), key=lambda i: (-len(demande[i]["termes"]), i))[:_MAX_EXIGENCES]
    return [demande[i]["texte"][:_MAX_EXIGENCE_CHARS].rstrip() for i in sorted(rang)]


def _propre(s: Optional[str]) -> Optional[str]:
    """Sans caractère invisible ni de contrôle, 120 caractères au plus (ces champs partent dans la lettre)."""
    s = "".join(c for c in s or "" if c.isprintable()).strip()[:120].strip()
    return s or None


_INCONNU = re.compile(r"(?<![\w.+/&])(?:[A-Z][a-z]+[A-Z][A-Za-z]{1,9}|[A-Z]{2,6})(?![\w+/&])")
_BANALS = {"CDI", "CDD", "VIE", "RH", "HR", "CV", "EU", "UK", "US", "USA", "BAC", "II", "III", "IV", "NB", "FAQ", "LinkedIn",
           "PhD", "MSc", "BSc", "MBA", "AM", "PM", "OK", "ID", "IT", "AI", "IA", "NYC", "EMEA", "APAC", "USD", "EUR", "GBP", "CHF",
           "STEM", "LLC", "SAS", "JD", "ATS", "URL", "API"}


def _inconnus(lignes: list[dict], lex: dict) -> list[str]:
    """Sigles et noms techniques que le dictionnaire ne connaît pas : de quoi l'enrichir."""
    vus: list[str] = []
    for li in lignes:
        if li["partie"] == "entreprise" or li["texte"].isupper():
            continue
        for m in _INCONNU.findall(li["texte"]):
            if m not in _BANALS and m not in vus and not termes_de(m, lex):
                vus.append(m)
    return vus[:12]


# ── le profil ────────────────────────────────────────────────────────────────

def _textes(v: Any) -> Iterable[str]:
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _textes(x)
    elif isinstance(v, list):
        for x in v:
            yield from _textes(x)


def termes_experience(exp: dict, lex: dict) -> set[str]:
    return set(termes_de("\n".join(_textes([exp.get(k) for k in ("title", "bullets", "skills_used", "keywords")])), lex))


def termes_projet(p: dict, lex: dict) -> set[str]:
    return set(termes_de("\n".join(_textes([p.get(k) for k in ("name", "summary", "impact", "stack", "bullets", "cv")])), lex))


def termes_profil(profile: dict, lex: dict) -> dict[str, list[str]]:
    """{terme: où il est PROUVÉ dans le profil}. « compétence » seule = citée sans preuve."""
    ou: dict[str, list[str]] = {}

    def noter(ids: Iterable[str], lieu: str) -> None:
        for i in ids:
            if lieu not in ou.setdefault(i, []):
                ou[i].append(lieu)

    for e in profile.get("experiences") or []:
        noter(termes_experience(e, lex), str(e.get("company") or e.get("id") or "expérience"))
    for p in profile.get("projects") or []:
        if isinstance(p, dict):
            noter(termes_projet(p, lex), "projet " + str(p.get("id") or ""))
    noter(termes_de("\n".join(_textes(profile.get("education"))), lex), "formation")
    noter(termes_de("\n".join(_textes([profile.get("languages"), profile.get("certifications")])), lex), "langues et certifications")
    noter(termes_de("\n".join(_textes(profile.get("skills"))), lex), "compétence")
    return ou


# ── le contexte de ciblage ───────────────────────────────────────────────────

def _cle(poids: dict[str, float], lex: dict, cles: list[str]) -> str:
    """La clé de pertinence dominante ; « general » si aucune ne se détache."""
    score = {k: 0.0 for k in cles if k != "general"}
    for t in lex["termes"]:
        for k, v in (t.get("cles") or {}).items():
            if t["id"] in poids and k in score:
                score[k] += v * poids[t["id"]]
    ordre = sorted(score.items(), key=lambda x: (-x[1], x[0]))
    if not ordre or ordre[0][1] <= 0:
        return "general" if "general" in cles else cles[0]
    return ordre[0][0]


def _domaines(poids: dict[str, float], lex: dict, connus: list[str]) -> list[str]:
    """Les domaines du profil que l'offre vise, les plus lourds d'abord (quatre au plus)."""
    score: dict[str, float] = {}
    for t in lex["termes"]:
        if t["id"] in poids:
            for d in t.get("domaines") or []:
                if d in connus:
                    score[d] = score.get(d, 0.0) + poids[t["id"]]
    if not score:
        return []
    seuil = max(score.values()) * 0.35
    return [d for d, v in sorted(score.items(), key=lambda x: (-x[1], x[0])) if v >= seuil][:4]


def _projets(profile: dict, poids: dict[str, float], lex: dict) -> list[str]:
    """Les projets que l'offre appelle, parmi ceux dont les puces de CV sont déjà écrites."""
    notes = []
    for p in profile.get("projects") or []:
        if not isinstance(p, dict) or not ((p.get("cv") or {}).get("bullets") or p.get("bullets")):
            continue
        n = sum(poids.get(t, 0.0) for t in termes_projet(p, lex))
        if n > 0:
            notes.append((-round(n, 2), str(p.get("id"))))
    notes.sort()
    if not notes:
        return []
    mieux = -notes[0][0]
    return [i for n, i in notes if -n >= mieux * 0.5][:_MAX_PROJETS]


def lire_offre(fiche: str, profile: dict, cles: list[str], domaines: list[str],
               lex: Optional[dict] = None) -> Optional[dict[str, Any]]:
    """Le `job_context` lu au dictionnaire, ou None si la fiche est trop pauvre pour cibler."""
    lex = lex or lexique()
    fiche = fiche[:_MAX_FICHE].encode("utf-8", "ignore").decode("utf-8")   # une moitié d'emoji ne casse rien
    lignes = _lignes(fiche, lex)
    poids = _poids(lignes)
    if len(poids) < MIN_TERMES:
        return None
    par_id = {t["id"]: t for t in lex["termes"]}
    ou = termes_profil(profile, lex)
    souhaites = {t for li in lignes if li["souhaite"] for t in li["termes"]}
    exiges = {t for li in lignes if not li["souhaite"] for t in li["termes"]}
    tri = sorted(poids, key=lambda i: (-poids[i], i))

    def vue(i: str) -> dict:
        return {"id": i, "fr": par_id[i]["fr"], "en": par_id[i]["en"], "poids": poids[i],
                "souhaite": i in souhaites and i not in exiges, "preuves": ou.get(i, [])[:4],
                "faible": ou.get(i) == ["compétence"]}

    durs = [i for i in tri if not par_id[i].get("souple")]   # les savoir-être ne se comptent pas, ils se racontent
    # Un outil nommé se prouve par SON nom : « Docker » au profil ne couvre pas « Terraform » dans l'offre.
    plat_offre, plat_profil = sans_accent("\n".join(li["texte"] for li in lignes)), sans_accent("\n".join(_textes(
        [profile.get(k) for k in ("experiences", "projects", "education", "skills", "certifications")])))
    couverts, manquants, acquis = [], [], 0.0
    for i in durs:
        cites = [m for m, r in par_id[i]["_outils"] if r.search(plat_offre)]
        absents = [m for m, r in par_id[i]["_outils"] if m in cites and not r.search(plat_profil)]
        if i not in ou or (cites and absents == cites):
            manquants.append({**vue(i), **({"outils": absents} if absents else {})})
            continue
        couverts.append(vue(i))
        acquis += poids[i] * (1 - len(absents) / len(cites) if cites else 1)
        if absents:
            manquants.append({**vue(i), "outils": absents})
    total = sum(poids[i] for i in durs)
    titre, boite, marche = _propre(_titre(lignes, lex)), _propre(_entreprise(fiche, lex)), _marche(fiche, lex)
    exigences = _exigences(lignes)
    return {
        "relevance_key": _cle(poids, lex, cles),
        "min_relevance": 0.0,   # aucune expérience écartée : l'offre décide de l'ordre, pas de ce qui disparaît
        "domains_in": _domaines(poids, lex, domaines),
        "keywords": [par_id[i]["fr"] for i in tri][:20],
        "label": {"fr": "Ciblé (dictionnaire)", "en": "Targeted (dictionary)"},
        "company": boite, "job_title": titre, "requirements": exigences,
        "register": "neutre", "market": marche,
        "_field_provenance": {
            "company": "verbatim" if boite else "absent",
            "job_title": "verbatim" if titre else "absent",
            "requirements": "verbatim" if exigences else "absent",
            "register": "default", "market": "lexique" if marche else "absent"},
        "projects_ids": _projets(profile, poids, lex),
        "match": {"lu_par": "dictionnaire", "poids": poids, "couverts": couverts, "manquants": manquants,
                  "souples": [vue(i) for i in tri if par_id[i].get("souple")], "inconnus": _inconnus(lignes, lex),
                  "couverture": round(100 * acquis / total) if total else 0},
    }


# ── la mise en avant : réordonner, jamais ajouter ni retirer ──────────────────

def ordre_categories(profile: dict, categories: list[str], poids: dict[str, float],
                     lex: Optional[dict] = None) -> list[str]:
    """Les mêmes catégories de compétences, la plus demandée d'abord ; ordre gardé à égalité."""
    lex = lex or lexique()
    sk = profile.get("skills") or {}

    def note(c: str) -> float:
        return sum(poids.get(t, 0.0) for t in termes_de("\n".join(_textes(sk.get(c))), lex))
    return sorted(categories, key=lambda c: -note(c))


def mettre_en_avant(profile: dict, experiences: list[dict], poids: dict[str, float],
                    cle: str = "general", lex: Optional[dict] = None) -> tuple[dict, list[dict]]:
    """(profil, expériences) copiés, puces et compétences remontées selon l'offre.

    Le tri est STABLE : à égalité, l'ordre choisi par Robin reste. Le contenu est le même, mot
    pour mot ; seul l'ordre change. Une puce ne remonte que par les mots du CŒUR du métier visé
    (clé de pertinence 2 ou plus) : « Python », présent partout, ne la fait pas passer devant."""
    lex = lex or lexique()
    coeur = {t["id"] for t in lex["termes"] if cle == "general" or (t.get("cles") or {}).get(cle, 0) >= 2}

    def note(texte: str) -> float:
        return sum(poids.get(t, 0.0) for t in termes_de(texte, lex))

    def note_puce(texte: str) -> float:
        return sum(poids.get(t, 0.0) for t in termes_de(texte, lex) if t in coeur)

    exps = []
    for e in experiences:
        e = copy.copy(e)
        b = e.get("bullets")
        if isinstance(b, dict):
            # un seul ordre pour toutes les langues : celui de la langue la mieux notée, puce à puce
            langues = [k for k, v in b.items() if isinstance(v, list)]
            n = max((len(b[k]) for k in langues), default=0)
            if langues and all(len(b[k]) == n for k in langues):
                rang = sorted(range(n), key=lambda i: -max(note_puce(str(b[k][i])) for k in langues))
                e["bullets"] = {**b, **{k: [b[k][i] for i in rang] for k in langues}}
        exps.append(e)

    prof = copy.copy(profile)
    sk = profile.get("skills")
    if isinstance(sk, dict):
        def nom(s: Any) -> str:
            return str(s.get("name") if isinstance(s, dict) else s or "")
        prof["skills"] = {c: sorted(v, key=lambda s: -note(nom(s))) if isinstance(v, list) else v for c, v in sk.items()}
    return prof, exps
