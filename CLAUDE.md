# Ce dépôt : robin-denis.com

Dépôt **public**, servi par GitHub Pages : chaque fusion dans `main` publie. Rien de privé n'y entre, ni dans le
code, ni dans un commit, ni dans le texte d'une PR.

## Les faits du CV : l'accord de Robin d'abord

`profile.json` dit qui est Robin, sur ce site et dans les CV qu'il envoie. **Une session n'y change aucun fait sans son
accord sur les lignes exactes**, donné avant la fusion. Le code et la mise en page restent libres.

1. Committer le changement sur sa branche, puis lancer `python tools/faits_cv.py`. Sortie 0 : rien à demander.
2. Sinon, montrer à Robin les lignes affichées (avant, après) et leur empreinte, avec l'outil de question.
3. Après son oui, et seulement après, ajouter le commit d'accord que la commande indique.

Une ligne retouchée ensuite demande un nouvel accord. Ne jamais écrire un accord que Robin n'a pas donné, ne jamais
forcer la fusion (`gh pr merge --admin`) ni pousser sur `main` pour éviter le contrôle. Allonger la liste
`PRESENTATION` de `tools/faits_cv.py`, c'est décider qu'un champ n'est plus un fait : cela demande aussi son accord.

Détails, limites, et ce qu'il faut rafraîchir après la fusion : `docs/faits-du-cv.md`.

## Tests

`python -m pytest tools/tests tools/cv -q` (dépendances : `requirements.txt`, `tools/cv/requirements-atelier.txt`, `pytest`).
