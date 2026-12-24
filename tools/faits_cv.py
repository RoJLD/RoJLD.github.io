"""Un fait du CV ne se publie par PR qu'avec l'accord de Robin sur les lignes changées.

Compare deux versions de `profile.json` (la branche visée, et ce que la fusion y mettrait),
nomme chaque fait changé, avant et après, et refuse tant qu'un commit de la PR ne porte pas
l'accord pour EXACTEMENT ces changements :

    Accord-CV: <empreinte> <référence de la décision>

L'empreinte dépend des chemins et des valeurs : une ligne retouchée ensuite en change la
valeur, et l'ancien accord ne vaut plus rien. Règle et mode d'emploi : docs/faits-du-cv.md.

    python tools/faits_cv.py [--base origin/main] [--tete HEAD]

Sortie : 0 rien à accorder ou accord trouvé, 1 accord manquant, 2 comparaison impossible.
Stdlib seule : le contrôle GitHub le lance sans rien installer."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata

FICHIER = "profile.json"
CLE_ACCORD = "Accord-CV"

# Tout ce qui n'est pas listé ici est un FAIT : un champ nouveau est donc protégé d'office.
# Un chemin vaut pour tout ce qu'il contient ; « * » vaut pour n'importe quel élément.
# N'y ont pas leur place, malgré les apparences : les libellés (un texte libre que le CV et le site
# affichent), les `domains` et la `relevance` (tools/cv/cv_select.py choisit par eux les
# expériences d'un CV : les changer peut en retirer un emploi).
PRESENTATION = (
    ("$schema",), ("$version",), ("$updated",), ("meta", "schema_version"),
    ("projects", "*", "featured"),
)


class ComparaisonImpossible(Exception):
    """On ne sait pas ce qui change : c'est un refus, jamais un laissez-passer."""


class _Absent:
    def __repr__(self) -> str:
        return "(absent)"


ABSENT = _Absent()


# --- comparer ---------------------------------------------------------------------------------

def lire_profil(texte: str, ou: str) -> dict:
    """Le profil, ou ComparaisonImpossible. Une clé en double est refusée : la lecture n'en
    garderait qu'une, et l'autre passerait sans être vue."""
    def sans_doublon(paires):
        cles = [c for c, _ in paires]
        doubles = sorted({c for c in cles if cles.count(c) > 1})
        if doubles:
            raise ValueError(f"clé en double : {', '.join(doubles)}")
        return dict(paires)

    def refuser(constante):
        raise ValueError(f"valeur non JSON : {constante}")

    try:
        profil = json.loads(texte, object_pairs_hook=sans_doublon, parse_constant=refuser)
    except (ValueError, RecursionError) as exc:
        raise ComparaisonImpossible(f"{FICHIER} illisible ({ou}) : {exc}") from None
    if not isinstance(profil, dict):
        raise ComparaisonImpossible(f"{FICHIER} illisible ({ou}) : un objet est attendu")
    return profil


def _canon(valeur) -> str:
    """Forme unique d'une valeur : distingue 1, 1.0, true et "1", que Python dirait parfois égaux."""
    return json.dumps(valeur, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def est_presentation(chemin: tuple) -> bool:
    return any(len(chemin) >= len(motif) and all(m in ("*", c) for m, c in zip(motif, chemin))
               for motif in PRESENTATION)


def _par_id(liste: list):
    """{id: élément} si chaque élément est un objet à `id` texte unique, sinon None."""
    if not all(isinstance(e, dict) and isinstance(e.get("id"), str) for e in liste):
        return None
    index = {e["id"]: e for e in liste}
    return index if len(index) == len(liste) else None


def _listes(avant: list, apres: list, chemin: tuple):
    """L'ordre d'une liste est de la présentation : seuls les éléments ôtés, ajoutés ou changés comptent."""
    ids_avant, ids_apres = _par_id(avant), _par_id(apres)
    if ids_avant is not None and ids_apres is not None:
        yield from _objets(ids_avant, ids_apres, chemin)
        return
    restants = [_canon(e) for e in apres]
    otes = []
    for element in avant:
        forme = _canon(element)
        if forme in restants:
            restants.remove(forme)
        else:
            otes.append(element)
    ajoutes = [json.loads(forme) for forme in restants]
    # Un ôté et un ajouté sont montrés face à face : une puce retouchée se lit avant → après.
    for i in range(max(len(otes), len(ajoutes))):
        yield (chemin + ("[]",), otes[i] if i < len(otes) else ABSENT,
               ajoutes[i] if i < len(ajoutes) else ABSENT)


def _objets(avant: dict, apres: dict, chemin: tuple):
    for cle in [*avant, *(c for c in apres if c not in avant)]:
        yield from _comparer(avant.get(cle, ABSENT), apres.get(cle, ABSENT), chemin + (cle,))


def _comparer(avant, apres, chemin: tuple):
    if est_presentation(chemin):
        return
    if isinstance(avant, dict) and isinstance(apres, dict):
        yield from _objets(avant, apres, chemin)
    elif isinstance(avant, list) and isinstance(apres, list):
        yield from _listes(avant, apres, chemin)
    elif avant is ABSENT or apres is ABSENT or _canon(avant) != _canon(apres):
        yield chemin, avant, apres


def faits_changes(avant: dict, apres: dict) -> list:
    """[(chemin, avant, après)] ; ABSENT d'un côté pour un fait ajouté ou retiré."""
    return list(_comparer(avant, apres, ()))


def empreinte(changements: list) -> str:
    """16 caractères qui ne valent que pour ces chemins et ces valeurs, quel que soit leur ordre."""
    lignes = sorted(_canon([list(chemin)] + [[] if v is ABSENT else [v] for v in (avant, apres)])
                    for chemin, avant, apres in changements)
    return hashlib.sha256("\n".join(lignes).encode("ascii")).hexdigest()[:16]


# --- lire git ---------------------------------------------------------------------------------

def _git(*args, depot=".") -> str:
    try:
        cp = subprocess.run(["git", "-C", str(depot), *args], capture_output=True, stdin=subprocess.DEVNULL,
                            timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ComparaisonImpossible(f"git {args[0]} : {exc}") from None
    if cp.returncode != 0:
        raise ComparaisonImpossible(f"git {args[0]} a échoué : "
                                    + (cp.stderr or cp.stdout).decode("utf-8", "replace").strip()[-500:])
    try:
        return cp.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ComparaisonImpossible(f"git {args[0]} : sortie qui n'est pas de l'UTF-8 ({exc})") from None


def _commit(ref: str, depot) -> str:
    try:
        return _git("rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}", depot=depot).strip()
    except ComparaisonImpossible as exc:
        raise ComparaisonImpossible(f"commit introuvable : {ref!r} (git fetch origin ?). {exc}") from None


def versions(base: str, tete: str, *, depot=".") -> tuple:
    """(profil de la base, profil une fois `tete` fusionnée dans la base). C'est le résultat de la
    fusion qui compte : une branche en retard ne doit pas se voir reprocher les faits de main."""
    base, tete = _commit(base, depot), _commit(tete, depot)
    arbre = _git("merge-tree", "--write-tree", "--name-only", base, tete, depot=depot).splitlines()[0]
    return (lire_profil(_git("cat-file", "blob", f"{base}:{FICHIER}", depot=depot), "branche visée"),
            lire_profil(_git("cat-file", "blob", f"{arbre}:{FICHIER}", depot=depot), "après la fusion"))


def accords(base: str, tete: str, *, depot=".") -> dict:
    """{empreinte: référence} lus dans les commits que la PR ajoute, jamais dans ceux de main."""
    base, tete = _commit(base, depot), _commit(tete, depot)
    sortie = _git("log", f"--format=%(trailers:key={CLE_ACCORD},valueonly,unfold)", f"{base}..{tete}", depot=depot)
    trouves = {}
    for ligne in sortie.splitlines():
        m = re.fullmatch(r"([0-9a-f]{16}) (ddr-[a-z0-9-]+)", ligne.strip())
        if m:
            trouves[m[1]] = m[2]
    return trouves


# --- dire -------------------------------------------------------------------------------------

# Des « lettres » et un « symbole » que Python dit affichables et qui ne dessinent rien.
_BLANCS = frozenset("\u115f\u1160\u2800\u3164\uffa0")


def _se_voit(caractere: str) -> bool:
    """Faux aussi pour un accent combinant ou un sélecteur de variante : « é » en deux caractères
    se lit comme « é » en un seul, et Robin accorderait une ligne sans voir ce qui change."""
    return (caractere.isprintable() and caractere not in _BLANCS
            and not unicodedata.category(caractere).startswith("M"))


def _lisible(valeur) -> str:
    """Une seule ligne, et chaque caractère qui ne se voit pas écrit en clair (\\u00a0, \\u200b…)."""
    if valeur is ABSENT:
        return "(absent)"
    texte = json.dumps(valeur, ensure_ascii=False)
    return "".join(c if _se_voit(c) else "".join(f"\\u{u:04x}" for u in _utf16(c)) for c in texte)


def _utf16(caractere: str) -> list:
    octets = caractere.encode("utf-16-be", "surrogatepass")
    return [int.from_bytes(octets[i:i + 2], "big") for i in range(0, len(octets), 2)]


def _nom(chemin: tuple) -> str:
    return _lisible(".".join(chemin))[1:-1]


def rapport(changements: list) -> str:
    lignes = []
    for chemin, avant, apres in changements:
        lignes += [_nom(chemin), f"  avant : {_lisible(avant)}", f"  après : {_lisible(apres)}"]
    return "\n".join(lignes)


def main(argv=None) -> int:
    for flux in (sys.stdout, sys.stderr):      # console Windows en cp1252 : les faits portent des accents
        try:
            flux.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError):   # flux remplacé (tests, redirection) : il garde son encodage
            pass
    ap = argparse.ArgumentParser(prog="python tools/faits_cv.py",
                                 description="Refuse une PR qui change un fait du CV sans l'accord de Robin")
    ap.add_argument("--base", default="origin/main", help="la branche visée (défaut : origin/main)")
    ap.add_argument("--tete", default="HEAD", help="le dernier commit de la PR (défaut : HEAD)")
    a = ap.parse_args(argv)
    try:
        changements = faits_changes(*versions(a.base, a.tete))
        if not changements:
            print("Aucun fait du CV ne change : pas d'accord à demander.")
            return 0
        cle = empreinte(changements)
        reference = accords(a.base, a.tete).get(cle)
    except ComparaisonImpossible as exc:
        print(f"REFUS : comparaison impossible. {exc}", file=sys.stderr)
        return 2
    print(f"{len(changements)} fait(s) du CV changé(s), empreinte {cle} :\n\n{rapport(changements)}\n")
    if reference:
        print(f"Accord trouvé pour exactement ces lignes : {reference}.")
        return 0
    print("REFUS : aucun commit de cette PR ne porte l'accord de Robin sur ces lignes.\n"
          "Lui montrer ces lignes et cette empreinte ; après son oui, ajouter un commit qui finit par :\n\n"
          f"    {CLE_ACCORD}: {cle} <référence de la décision, ddr-...>\n\n"
          "Mode d'emploi : docs/faits-du-cv.md")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
