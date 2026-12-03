# Images de partage (Open Graph)

Dix-sept images de 1200 × 630 : `images/og-inneair.png` (image par défaut) et `images/og/*.png`
(une par page). Ce dossier les génère à partir de la charte du site.

## Régénérer

```sh
_tools/og/generer.sh                      # toutes les images, écrites dans images/
_tools/og/generer.sh --seulement somfy    # une seule
```

La relecture se fait ensuite avec `git diff --stat` et en ouvrant les fichiers.

## Les fichiers

- `images.json` : les textes. ` ` est une espace insécable, `\n` un retour à la ligne voulu.
- `og.css` : la mise en page. Trois gabarits : `accueil`, `page` (titre et carte de couleur), `personne`.
- `build.js` : compose chaque image et la photographie. Il lit dans le site les polices
  (`assets/fonts`), les variables `--color-*` du `:root` (`assets/css/main.css`), le logo
  (`images/inneair-logo-*.svg`), le dessin du déroulé et le portrait. Il ajuste chaque chiffre à sa carte et s'arrête si un texte déborde.
- `optimise.py` : ramène chaque image à 256 couleurs, environ 60 Ko.
- `nettoie.py` : retire d'un PNG tout ce qui n'est pas l'image (métadonnées, signature de provenance).

Changer la teinte dans `main.css` puis relancer `generer.sh` suffit à recolorer toutes les images.

## Signes

Les chiffres sont composés avec la police du site, qui ne contient que le latin courant.
Un signe absent (« ≈ » par exemple) serait pris dans une police du système : écrire « ~ ».

## Dépendances

- Node avec Playwright (`npm install playwright`, puis `npx playwright install chromium`).
- Python avec Pillow et imagequant (`pip install pillow imagequant`).

## Quand l'assistant génère les images

Les fichiers transférés depuis sa session reçoivent une signature de provenance (bloc C2PA).
Après le transfert : `python3 _tools/og/nettoie.py`.

## Publication

GitHub Pages construit le site avec Jekyll, qui laisse de côté les dossiers dont le nom
commence par `_` : ce dossier est dans le dépôt, pas sur le site.
