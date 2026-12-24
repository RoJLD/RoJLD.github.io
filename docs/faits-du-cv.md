# Changer un fait du CV

`profile.json` est la source des faits que le site et les CV affichent. Deux chemins pour en changer un :

- **le cockpit**, l'outil de Robin sur son PC : il publie directement sur `main`, sans contrôle, puisque c'est lui qui écrit ;
- **une PR**, préparée par une session : elle attend l'accord de Robin sur les lignes changées.

## Ce qui est un fait

Tout ce que contient `profile.json`, sauf la courte liste `PRESENTATION` de `tools/faits_cv.py` : `$schema`, `$version`,
`$updated`, `meta.schema_version` et la mise en avant d'un projet (`featured`). Un champ nouveau est un fait tant que cette
liste ne dit pas le contraire. Les libellés, les `domains` et la `relevance` sont des faits : les premiers s'affichent, les
autres décident quelles expériences paraissent dans un CV.

L'ordre des éléments d'une liste est libre. Aucun texte affiché ne doit donc en dépendre.

## Le parcours d'une PR

Il faut git 2.38 ou plus récent.

```bash
git fetch origin
python tools/faits_cv.py            # compare origin/main et le résultat de la fusion de HEAD
```

La commande lit les commits, pas les fichiers en cours de modification. Elle nomme chaque fait changé, sa valeur avant et
après, et donne une **empreinte** de 16 caractères qui ne vaut que pour ces chemins et ces valeurs. Un caractère qui ne se
voit pas est écrit en clair (`\u00a0` : espace insécable).

La session montre ces lignes et l'empreinte à Robin avec l'outil de question ; sa réponse est enregistrée dans son
journal de décisions, privé, sous une référence `ddr-...`. **Cette décision cite l'empreinte.** La session ajoute ensuite :

```bash
git commit --allow-empty -m "Accord de Robin sur les faits changés" --trailer "Accord-CV: <empreinte> <ddr-...>"
```

La référence est publique : elle ne doit rien dire du contenu de la réponse.

| Sortie | Sens |
|---|---|
| 0 | aucun fait changé, ou accord trouvé pour exactement ces lignes |
| 1 | accord manquant, ou donné pour d'autres lignes |
| 2 | comparaison impossible (JSON illisible, clé en double, conflit, fichier absent, commit introuvable, git trop ancien) : c'est un refus |

## Le contrôle sur GitHub

`.github/workflows/faits-du-cv.yml` lance la même commande à chaque PR, avec le script de `main`. Il n'arrête la fusion
qu'une fois ce réglage fait, par Robin :

1. *Settings > Branches > Add classic branch protection rule*, motif `main` ;
2. cocher *Require status checks to pass before merging* et choisir `faits-du-cv`. GitHub ne le propose que si ce contrôle
   a réussi dans les sept derniers jours ;
3. laisser *Do not allow bypassing the above settings* **décoché** : le cockpit pousse sur `main` avec les droits
   d'administrateur de Robin.

Une PR ouverte avant l'arrivée du contrôle ne l'a pas encore : modifier son titre ou y pousser un commit le lance.

## Ce que le contrôle n'empêche pas

- Un accord inventé. Il se voit : aucune décision de Robin ne cite cette empreinte. Qui relit la PR le vérifie.
- Une PR qui modifie le fichier du contrôle lui-même, `.github/workflows/faits-du-cv.yml` : à relire de près.
- Une fusion forcée ou un push direct sur `main` : une session utilise le même compte que Robin.
- Un fait écrit ailleurs que dans `profile.json` : `site_texts.json`, un article, un PDF, ou une page générée retouchée à
  la main.
- Une branche fusionnée longtemps après son contrôle : il compare à `main` au moment où il tourne.

## Après la fusion : les copies

Fusionner une PR ne rafraîchit ni `cv.md` et `config/profile.yml` (career-ops), ni les PDF de `cv/prefab/`, ni les pages
générées que la PR n'a pas reconstruites. Sur le PC du cockpit, mettre la copie du site à jour (`git pull --ff-only`), puis
**recharger la page du cockpit** : un onglet resté ouvert garde l'ancien profil, et sa sauvegarde le remettrait. Ensuite :

- une **sauvegarde gouvernée** dans `/cms` refait tout : les pages, les PDF, `cv.md` et `config/profile.yml` ;
- ou, à la main : le bouton « Projeter vers career-ops » (`python -m tools.cockpit.projection --ecrire`) pour `cv.md` et
  `config/profile.yml`, une sauvegarde dans `/edit` avec « Régénérer la banque préfab » cochée pour les PDF, et
  `python tools/build_site.py` pour les pages.

Ce qui a été refait dans le site se publie ensuite depuis le cockpit. Un `cv.md` modifié à la main n'est jamais remplacé
sans que Robin le demande.
