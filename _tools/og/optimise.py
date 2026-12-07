"""Allège les images générées : 256 couleurs avec libimagequant, sans perte visible.

    python3 optimise.py [--seulement motif] [--sortie dossier]

Dépendances : Pillow et imagequant (pip install pillow imagequant).
"""
import json
import pathlib
import sys

import imagequant
from PIL import Image, ImageChops

from nettoie import nettoie

ici = pathlib.Path(__file__).resolve().parent
args = sys.argv[1:]


def option(nom, defaut):
    return args[args.index("--" + nom) + 1] if "--" + nom in args else defaut


sortie = pathlib.Path(option("sortie", ici.parents[1] / "src" / "images"))
seulement = option("seulement", "")

for image in json.loads((ici / "images.json").read_text(encoding="utf-8")):
    if seulement not in image["fichier"]:
        continue
    chemin = sortie / image["fichier"]
    source = Image.open(chemin).convert("RGBA")
    avant = chemin.stat().st_size
    reduite = imagequant.quantize_pil_image(source, dithering_level=1.0, max_colors=256, min_quality=0, max_quality=100)
    ecart = max(haut for _, haut in ImageChops.difference(source.convert("RGB"), reduite.convert("RGB")).getextrema())
    # Image opaque : la palette est réécrite sans couche de transparence.
    opaque = Image.frombytes("P", reduite.size, reduite.tobytes())
    opaque.putpalette(reduite.getpalette("RGB"))
    opaque.save(chemin, "PNG", optimize=True)
    nettoie(chemin)
    print(f"{image['fichier']:44} {avant // 1024:4} Ko -> {chemin.stat().st_size // 1024:3} Ko, écart maximal {ecart}/255")
