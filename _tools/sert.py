#!/usr/bin/env python3
"""Sert le site en local, tel qu'il est publié, avec les pages de travail en plus.

    python3 _tools/sert.py            http://localhost:3000
    python3 _tools/sert.py 8080       sur un autre port

Le dossier src/ est servi à la racine. Les pages de _tools/pages-de-travail/ s'y ajoutent, à la
racine elles aussi (/design-system.html, /variantes-couleur.html) : elles lisent le CSS, les
polices et les images du site aux mêmes adresses que lui, et la page des variantes ouvre les
pages du site dans son cadre. Pour le site seul, sans les pages de travail : npx serve src.

Comme sur GitHub Pages, une adresse sans fichier reçoit 404.html et un dossier sans index.html
n'est pas listé. Le navigateur ne garde rien en cache. Bibliothèque standard seulement.
"""
import functools
import http.server
import os
import pathlib
import sys

RACINE = pathlib.Path(__file__).resolve().parents[1]
SITE = RACINE / "src"
TRAVAIL = RACINE / "_tools" / "pages-de-travail"


class Service(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".webp": "image/webp", ".woff2": "font/woff2"}

    def translate_path(self, path):
        chemin = super().translate_path(path)
        if not os.path.exists(chemin):
            travail = TRAVAIL / pathlib.Path(chemin).relative_to(SITE)
            if travail.is_file():
                return str(travail)
        return chemin

    def list_directory(self, path):
        self.send_error(404)

    def send_error(self, code, message=None, explain=None):
        page = SITE / "404.html"
        if code != 404 or not page.is_file():
            return super().send_error(code, message, explain)
        corps = page.read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    try:
        serveur = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Service, directory=str(SITE)))
    except OSError as probleme:
        sys.exit(f"Le port {port} n'est pas disponible ({probleme.strerror}) : python3 _tools/sert.py <autre port>")
    print(f"http://localhost:{port}   (Ctrl+C pour arrêter)")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
