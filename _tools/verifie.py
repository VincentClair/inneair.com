#!/usr/bin/env python3
"""Vérifie la cohérence du site : à lancer avant un commit.

    python3 _tools/verifie.py              le rapport ; code de sortie 1 s'il y a une erreur
    python3 _tools/verifie.py --corrige    met d'abord à jour les dates du sitemap

Erreurs (elles bloquent un commit) :
  - un lien, une image ou une ancre qui ne mène nulle part ;
  - une classe utilisée dans une page mais déclarée nulle part ;
  - un sitemap qui ne correspond pas aux pages (page absente, adresse sans page, date en retard) ;
  - une image de partage absente, aux mauvaises dimensions ou qui contient autre chose que l'image.
Avertissements (à ranger, sans urgence) :
  - un fichier que rien ne référence ;
  - une classe, une variable, une police ou une animation déclarée dans le CSS et jamais utilisée.

Le site est le dossier src/ : c'est lui qui est publié, sans ses fichiers et dossiers cachés
(nom en « . »). Les pages de travail de _tools/pages-de-travail/ ne sont pas publiées ; elles
sont vérifiées comme si elles étaient à la racine du site, où _tools/sert.py les sert en local.

Bibliothèque standard seulement.
"""
import datetime
import html.parser
import json
import pathlib
import re
import struct
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET

RACINE = pathlib.Path(__file__).resolve().parents[1]
SITE = RACINE / "src"
TRAVAIL = RACINE / "_tools" / "pages-de-travail"
DOMAINE = "https://" + (SITE / "CNAME").read_text(encoding="utf-8").strip()
ESPACE = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

# Fichiers attendus par l'hébergeur, les navigateurs ou les robots, sans lien depuis une page.
CONVENUS = {"CNAME", "robots.txt", "sitemap.xml", "404.html", "favicon.ico", "apple-touch-icon.png"}
# Attributs qui portent une adresse, et attributs qui désignent un identifiant de la même page.
ADRESSES = {"href", "src", "poster", "data", "action"}
IDENTIFIANTS = {"popovertarget", "for", "aria-controls", "aria-labelledby", "aria-describedby", "commandfor"}
ADRESSES_META = {"og:image", "og:url", "twitter:image"}

erreurs, avertissements = [], []


def fichiers(dossier):
    for chemin in sorted(dossier.rglob("*")):
        relatif = chemin.relative_to(dossier)
        if chemin.is_file() and not any(partie[0] == "." for partie in relatif.parts):
            yield relatif


def reel(relatif):
    """Le fichier servi à cette adresse : celui du site, à défaut une page de travail."""
    return SITE / relatif if (SITE / relatif).exists() else TRAVAIL / relatif


class Page(html.parser.HTMLParser):
    """Ce qu'une page utilise : adresses, classes, identifiants, styles, données structurées."""

    def __init__(self, relatif, travail=False):
        super().__init__(convert_charrefs=True)
        self.relatif, self.travail = relatif, travail
        self.adresses, self.renvois, self.classes, self.ids = [], [], set(), set()
        self.robots, self.canonique, self.metas = "", None, {}
        self.styles, self.donnees, self._bloc = [], [], None
        self.feed(reel(relatif).read_text(encoding="utf-8"))

    def handle_starttag(self, balise, attributs):
        a = {nom: valeur or "" for nom, valeur in attributs}
        self.classes.update(a.get("class", "").split())
        if "id" in a:
            self.ids.add(a["id"])
        for nom in ADRESSES & a.keys():
            self.adresses.append(a[nom])
        for nom in IDENTIFIANTS & a.keys():
            self.renvois.extend(a[nom].split())
        for candidat in a.get("srcset", "").split(","):
            if candidat.strip():
                self.adresses.append(candidat.split()[0])
        self.adresses.extend(re.findall(r"url\(\s*['\"]?([^'\")]+)", a.get("style", "")))
        if balise == "meta":
            cle = a.get("property") or a.get("name") or ""
            self.metas[cle] = a.get("content", "")
            if cle == "robots":
                self.robots = a.get("content", "")
            if cle in ADRESSES_META:
                self.adresses.append(a.get("content", ""))
        if balise == "link" and a.get("rel") == "canonical":
            self.canonique = a.get("href")
        if balise == "style":
            self._bloc = self.styles
        if balise == "script" and a.get("type") == "application/ld+json":
            self._bloc = self.donnees

    def handle_endtag(self, balise):
        if balise in ("style", "script"):
            self._bloc = None

    def handle_data(self, texte):
        if self._bloc is not None:
            self._bloc.append(texte)

    @property
    def indexable(self):
        return not self.travail and "noindex" not in self.robots and self.relatif.name != "404.html"

    @property
    def adresse(self):
        chemin = self.relatif.as_posix()
        return DOMAINE + "/" + (chemin[: -len("index.html")] if chemin.endswith("index.html") else chemin)


class Styles:
    """Ce qu'une feuille de styles déclare et utilise."""

    def __init__(self, texte):
        texte = re.sub(r"/\*.*?\*/", "", texte, flags=re.S)
        self.classes, self.ids, self.polices, self.animations = set(), set(), set(), set()
        # Chaque « { » est précédé de son en-tête : un sélecteur, ou une règle en @.
        for entete, corps in re.findall(r"([^{};]+)\{([^{}]*)", texte):
            entete = entete.strip()
            if entete.startswith("@font-face"):
                self.polices.update(re.findall(r"font-family:\s*[\"']?([^\"';]+)", corps))
            elif entete.startswith("@keyframes"):
                self.animations.add(entete.split()[1])
            elif not entete.startswith("@"):
                sans_chaines = re.sub(r"\"[^\"]*\"|'[^']*'", "", entete)
                self.classes.update(re.findall(r"\.(-?[_a-zA-Z][\w-]*)", sans_chaines))
                self.ids.update(re.findall(r"#(-?[_a-zA-Z][\w-]*)", sans_chaines))
        self.variables = set(re.findall(r"(?<![\w-])(--[\w-]+)\s*:", texte))
        self.variables_lues = set(re.findall(r"var\(\s*(--[\w-]+)", texte))
        hors_polices = re.sub(r"@font-face\s*\{[^}]*\}", "", texte)
        self.polices_lues = set(re.findall(r"[\"']([^\"']+)[\"']", " ".join(re.findall(r"(?:font-family|--font[\w-]*|font)\s*:([^;}]+)", hors_polices))))
        self.animations_lues = set(re.findall(r"[\w-]+", " ".join(re.findall(r"animation(?:-name)?\s*:([^;}]+)", texte))))
        self.adresses = re.findall(r"url\(\s*['\"]?([^'\")]+)", texte)


def cible(adresse, depuis):
    """Le fichier du site visé par une adresse, et son ancre ; None pour une adresse extérieure."""
    if adresse.startswith(DOMAINE):
        adresse = adresse[len(DOMAINE) :] or "/"
    morceaux = urllib.parse.urlsplit(adresse)
    if morceaux.scheme or adresse.startswith("//"):
        return None
    chemin = urllib.parse.unquote(morceaux.path)
    if not chemin:
        return depuis, morceaux.fragment
    relatif = pathlib.PurePosixPath(chemin.lstrip("/")) if chemin.startswith("/") else pathlib.PurePosixPath(depuis).parent / chemin
    parties = []
    for partie in relatif.parts:
        if partie == "..":
            parties.pop() if parties else None
        elif partie != ".":
            parties.append(partie)
    fichier = pathlib.Path(*parties) if parties else pathlib.Path()
    if chemin.endswith("/") or reel(fichier).is_dir():
        fichier = fichier / "index.html"
    return fichier, morceaux.fragment


def blocs_png(chemin):
    donnees = chemin.read_bytes()
    position, noms = 8, []
    while position + 8 <= len(donnees):
        taille, nom = struct.unpack(">I4s", donnees[position : position + 8])
        noms.append(nom.decode("latin-1"))
        position += 12 + taille
        if nom == b"IEND":
            break
    return noms, struct.unpack(">II", donnees[16:24]), len(donnees) - position


def date_git(relatif):
    """Date du dernier changement du contenu d'une page : celle du commit qui a apporté son contenu
    actuel, aujourd'hui si ce contenu n'est dans aucun commit. Déplacer ou renommer le fichier sans
    le modifier ne change pas la date."""

    def git(*arguments):
        return subprocess.run(["git", *arguments], cwd=RACINE, capture_output=True, text=True, check=True).stdout.strip()

    try:
        contenu = git("hash-object", "--", str(SITE / relatif))
        return git("log", "-1", "-M100%", "--diff-filter=AM", "--format=%cs", "--find-object=" + contenu) or datetime.date.today().isoformat()
    except (OSError, subprocess.CalledProcessError):
        return None


def verifie(corrige):
    du_site = list(fichiers(SITE))
    de_travail = set(fichiers(TRAVAIL)) if TRAVAIL.is_dir() else set()
    for f in sorted(de_travail & set(du_site)):
        erreurs.append(f"_tools/pages-de-travail/{f} : le site a déjà un fichier à cette adresse")
    de_travail -= set(du_site)
    tous = du_site + sorted(de_travail)
    pages = {f: Page(f, travail=f in de_travail) for f in tous if f.suffix == ".html"}
    feuilles = {f: Styles(reel(f).read_text(encoding="utf-8")) for f in tous if f.suffix == ".css"}
    ancres_svg = {f: set(re.findall(r'\bid="([^"]+)"', reel(f).read_text(encoding="utf-8"))) for f in tous if f.suffix == ".svg"}
    references, appels = set(), {}

    def suit(adresse, depuis, origine):
        vise = cible(adresse, depuis)
        if vise is None:
            return
        fichier, ancre = vise
        references.add(fichier)
        appels.setdefault(fichier, set()).add(ancre)
        if not reel(fichier).is_file():
            erreurs.append(f"{origine} : « {adresse} » ne mène à aucun fichier")
        elif ancre and fichier in pages and ancre not in pages[fichier].ids and ancre.lower() != "top":
            erreurs.append(f"{origine} : l'ancre « #{ancre} » n'existe pas dans {fichier}")
        elif ancre and fichier in ancres_svg and ancre not in ancres_svg[fichier]:
            erreurs.append(f"{origine} : « #{ancre} » n'existe pas dans {fichier}")

    # 1. Liens, images, ancres.
    for relatif, page in pages.items():
        for adresse in page.adresses:
            suit(adresse, relatif, relatif)
        for identifiant in page.renvois:
            if identifiant not in page.ids:
                erreurs.append(f"{relatif} : l'identifiant « {identifiant} » n'existe pas dans la page")
        for bloc in page.donnees:
            try:
                donnees = json.loads(bloc)
            except ValueError as probleme:
                erreurs.append(f"{relatif} : données structurées illisibles ({probleme})")
                continue
            for adresse in re.findall(re.escape(DOMAINE) + r"[^\"\s#]*", json.dumps(donnees)):
                suit(adresse, relatif, f"{relatif} (données structurées)")
    for relatif, feuille in feuilles.items():
        for adresse in feuille.adresses:
            suit(adresse, relatif, relatif)

    # 2. Classes : utilisées sans être déclarées, déclarées sans être utilisées.
    declarees = set().union(*(f.classes for f in feuilles.values())) if feuilles else set()
    utilisees = {}
    for relatif, page in pages.items():
        locales = Styles("\n".join(page.styles)).classes
        for classe in page.classes:
            utilisees.setdefault(classe, set()).add(relatif)
            if classe not in declarees and classe not in locales:
                erreurs.append(f"{relatif} : la classe « {classe} » n'est déclarée nulle part")
    indexables = {f for f, p in pages.items() if p.indexable}
    for classe in sorted(declarees):
        ou = utilisees.get(classe, set())
        if not ou:
            avertissements.append(f"CSS : la classe « .{classe} » n'est utilisée par aucune page")
        elif not ou & indexables:
            avertissements.append(f"CSS : la classe « .{classe} » ne sert qu'à {', '.join(sorted(map(str, ou)))}")

    # 3. Variables, polices, animations et identifiants du CSS.
    styles_des_pages = Styles("\n".join("\n".join(p.styles) for p in pages.values()))
    en_ligne = " ".join(reel(f).read_text(encoding="utf-8") for f in pages)
    for relatif, feuille in feuilles.items():
        lues = set().union(*(f.variables_lues for f in feuilles.values())) | styles_des_pages.variables_lues | set(re.findall(r"var\(\s*(--[\w-]+)", en_ligne))
        for variable in sorted(feuille.variables - lues):
            avertissements.append(f"{relatif} : la variable « {variable} » n'est lue nulle part")
        for police in sorted(feuille.polices - feuille.polices_lues):
            avertissements.append(f"{relatif} : la police « {police} » est déclarée et jamais employée")
        for animation in sorted(feuille.animations - feuille.animations_lues):
            avertissements.append(f"{relatif} : l'animation « {animation} » n'est jamais jouée")
        tous_les_ids = set().union(*(p.ids for p in pages.values()))
        for identifiant in sorted(feuille.ids - tous_les_ids):
            avertissements.append(f"{relatif} : le sélecteur « #{identifiant} » ne correspond à aucune page")

    # 4. Fichiers que rien ne référence.
    for relatif in tous:
        if relatif in references or relatif.as_posix() in CONVENUS or relatif.suffix == ".css" and relatif in references:
            continue
        if relatif.name.endswith("-LICENSE.txt"):
            prefixe = relatif.name[: -len("-LICENSE.txt")]
            if any(f.parent == relatif.parent and f.name.startswith(prefixe) and f in references for f in tous):
                continue
        if relatif.suffix == ".html":
            if pages[relatif].indexable:
                avertissements.append(f"{relatif} : aucune page ne mène à cette page")
            continue
        avertissements.append(f"{relatif} : fichier référencé nulle part")

    for relatif in sorted(ancres_svg):
        symboles = set(re.findall(r'<symbol[^>]*\bid="([^"]+)"', reel(relatif).read_text(encoding="utf-8")))
        for symbole in sorted(symboles - appels.get(relatif, set())):
            avertissements.append(f"{relatif} : le symbole « #{symbole} » n'est appelé par aucune page")

    # 5. Sitemap.
    plan = SITE / "sitemap.xml"
    arbre = ET.parse(plan)
    entrees = {url.find(ESPACE + "loc").text.strip(): url.find(ESPACE + "lastmod") for url in arbre.getroot()}
    attendues = {pages[f].adresse: f for f in sorted(indexables)}
    for adresse in attendues.keys() - entrees.keys():
        erreurs.append(f"sitemap.xml : la page {attendues[adresse]} est absente")
    for adresse in entrees.keys() - attendues.keys():
        erreurs.append(f"sitemap.xml : « {adresse} » ne correspond à aucune page indexable")
    texte_plan, change = plan.read_text(encoding="utf-8"), False
    for adresse, relatif in attendues.items():
        if pages[relatif].canonique != adresse:
            erreurs.append(f"{relatif} : l'adresse canonique « {pages[relatif].canonique} » devrait être « {adresse} »")
        date, balise = date_git(relatif), entrees.get(adresse)
        if date and balise is not None and (balise.text or "").strip() < date:
            if corrige:
                motif = r"(<loc>" + re.escape(adresse) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)"
                texte_plan, n = re.subn(motif, lambda m: m.group(1) + date + m.group(2), texte_plan)
                change = change or bool(n)
                print(f"sitemap.xml : {relatif} passe du {balise.text} au {date}")
            else:
                erreurs.append(f"sitemap.xml : {relatif} est daté du {balise.text}, son dernier changement du {date} (--corrige met la date à jour)")
    if change:
        plan.write_text(texte_plan, encoding="utf-8")

    # 6. Images de partage.
    for relatif, page in pages.items():
        image = page.metas.get("og:image")
        vise = cible(image, relatif) if image else None
        if not vise or not reel(vise[0]).is_file() or vise[0].suffix != ".png":
            continue
        noms, dimensions, reste = blocs_png(reel(vise[0]))
        voulues = (int(page.metas.get("og:image:width", 0)), int(page.metas.get("og:image:height", 0)))
        if dimensions != voulues:
            erreurs.append(f"{relatif} : {vise[0]} mesure {dimensions[0]} × {dimensions[1]}, la page annonce {voulues[0]} × {voulues[1]}")
        en_trop = sorted(set(noms) - {"IHDR", "PLTE", "tRNS", "IDAT", "IEND"})
        if en_trop or reste:
            erreurs.append(f"{vise[0]} contient autre chose que l'image ({', '.join(en_trop) or 'octets après la fin'}) : python3 _tools/og/nettoie.py")

    return sum(not p.travail for p in pages.values()), len(du_site), sum(p.travail for p in pages.values())


if __name__ == "__main__":
    nombre_pages, nombre_fichiers, nombre_travail = verifie("--corrige" in sys.argv)
    for titre, lignes in (("Erreurs", erreurs), ("Avertissements", avertissements)):
        uniques = sorted(set(lignes))
        if uniques:
            print(f"\n{titre} ({len(uniques)})")
            for ligne in uniques:
                print("  - " + ligne)
    print(f"\n{nombre_pages} pages, {nombre_fichiers} fichiers, {nombre_travail} page(s) de travail : {len(set(erreurs))} erreur(s), {len(set(avertissements))} avertissement(s)")
    sys.exit(1 if erreurs else 0)
