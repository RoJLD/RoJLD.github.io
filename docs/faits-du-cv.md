# Changer un fait du CV

`profile.json` est la source des faits que le site et les CV affichent. Deux chemins pour en changer un :

- **le cockpit**, l'outil de Robin sur son PC : il publie directement sur `main`, sans contrôle, puisque c'est lui qui écrit ;
- **une PR**, préparée par une session : elle attend l'accord de Robin sur les lignes changées.

## Ce qui est un fait

Tout ce que contient `profile.json`, sauf la courte liste `PRESENTATION` de `tools/faits_cv.py` : version et date du
fichier, libellés des filtres et des titres, domaines, pertinence, mise en avant d'un projet. Un champ nouveau est un fait
tant que cette liste ne dit pas le contraire. L'ordre des éléments d'une liste est de la présentation.

## Le parcours d'une PR

```bash
git fetch origin
python tools/faits_cv.py            # compare origin/main et le résultat de la fusion de HEAD
```

La commande lit les commits, pas les fichiers en cours de modification. Elle nomme chaque fait changé, sa valeur avant et
après, et donne une **empreinte** de 16 caractères qui ne vaut que pour ces chemins et ces valeurs. Un caractère
invisible est écrit en clair (`\u00a0` : espace insécable).

La session montre ces lignes et l'empreinte à Robin avec l'outil de question ; sa réponse est enregistrée dans son
journal de décisions, privé, sous une référence `ddr-...`. **Cette décision cite l'empreinte.** La session ajoute ensuite :

```bash
git commit --allow-empty -m "Accord de Robin sur les faits changés" --trailer "Accord-CV: <empreinte> <ddr-...>"
```

La référence est publique : elle ne doit rien dire du contenu de la réponse. Fusionner avec un commit de fusion.

| Sortie | Sens |
|---|---|
| 0 | aucun fait changé, ou accord trouvé pour exactement ces lignes |
| 1 | accord manquant, ou donné pour d'autres lignes |
| 2 | comparaison impossible (JSON illisible, clé en double, conflit, fichier absent) : c'est un refus |

## Le contrôle sur GitHub

`.github/workflows/faits-du-cv.yml` lance la même commande à chaque PR, avec la version de `main`. Il n'arrête la fusion
qu'une fois ce réglage fait, par Robin : *Settings > Branches > Add classic branch protection rule*, motif `main`, cocher
*Require status checks to pass before merging* et choisir `faits-du-cv`. Laisser *Do not allow bypassing the above
settings* **décoché** : le cockpit pousse sur `main` avec les droits d'administrateur de Robin.

## Ce que le contrôle n'empêche pas

- Un accord inventé. Il se voit : aucune décision de Robin ne cite cette empreinte. Qui relit la PR le vérifie.
- Une fusion forcée ou un push direct sur `main` : une session utilise le même compte que Robin.
- Un fait écrit ailleurs que dans `profile.json` : `site_texts.json`, un article, un PDF, ou une page générée retouchée à
  la main.
- Une branche fusionnée longtemps après son contrôle : il compare à `main` au moment où il tourne.

## Après la fusion : les copies

Fusionner une PR ne rafraîchit ni `cv.md` et `config/profile.yml` (career-ops), ni les PDF de `cv/prefab/`. Sur le PC du
cockpit, mettre d'abord la copie du site à jour (`git pull --ff-only`), puis :

- une **sauvegarde gouvernée** dans `/cms` refait tout : le site, les PDF, `cv.md` et `config/profile.yml` ;
- ou, à la main : le bouton « Projeter vers career-ops » (`python -m tools.cockpit.projection --ecrire`) pour `cv.md` et
  `config/profile.yml`, et une sauvegarde avec « Régénérer la banque préfab » cochée pour les PDF.

Les PDF refaits se publient ensuite depuis le cockpit. Un `cv.md` modifié à la main n'est jamais écrasé sans le dire.
