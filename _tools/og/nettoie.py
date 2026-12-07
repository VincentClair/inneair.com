"""Retire des images de partage tout ce qui ne sert pas à les afficher.

    python3 nettoie.py                  les images listées dans images.json
    python3 nettoie.py a.png b.png      les fichiers donnés

Un PNG est une suite de blocs. Seuls sont gardés l'en-tête (IHDR), la palette (PLTE, tRNS),
les pixels (IDAT) et la fin (IEND). Tout le reste est retiré : textes, dates, EXIF, profils,
signature de provenance C2PA (bloc caBX), et les octets ajoutés après le bloc de fin.
Les pixels ne sont pas touchés. Prévu pour les images générées ici, qui n'ont pas de profil
de couleur. Bibliothèque standard seulement.
"""
import json
import pathlib
import struct
import sys

SIGNATURE = b"\x89PNG\r\n\x1a\n"
GARDES = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}


def nettoie(chemin):
    """Réécrit le fichier s'il contient autre chose que l'image. Renvoie ce qui a été retiré."""
    donnees = pathlib.Path(chemin).read_bytes()
    if not donnees.startswith(SIGNATURE):
        raise ValueError(f"{chemin} n'est pas un PNG")
    position, gardes, retires, fini = len(SIGNATURE), [SIGNATURE], [], False
    while position < len(donnees) and not fini:
        taille, nom = struct.unpack(">I4s", donnees[position : position + 8])
        fin = position + 12 + taille
        if fin > len(donnees):
            raise ValueError(f"{chemin} : bloc {nom!r} tronqué")
        if nom in GARDES:
            gardes.append(donnees[position:fin])
        else:
            retires.append(f"{nom.decode('latin-1')} ({taille} octets)")
        fini = nom == b"IEND"
        position = fin
    if not fini:
        raise ValueError(f"{chemin} : pas de bloc de fin")
    if position < len(donnees):
        retires.append(f"{len(donnees) - position} octets après la fin de l'image")
    if retires:
        pathlib.Path(chemin).write_bytes(b"".join(gardes))
    return retires


if __name__ == "__main__":
    ici = pathlib.Path(__file__).resolve().parent
    fichiers = [pathlib.Path(f) for f in sys.argv[1:]] or [
        ici.parents[1] / "src" / "images" / image["fichier"] for image in json.loads((ici / "images.json").read_text(encoding="utf-8"))
    ]
    for fichier in fichiers:
        retires = nettoie(fichier)
        print(f"{fichier.name:44} {'retiré : ' + ', '.join(retires) if retires else 'rien à retirer'}")
