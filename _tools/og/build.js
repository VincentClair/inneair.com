// Génère les images de partage (Open Graph, 1200 × 630) du site, dans src/images/.
//
//   node build.js [--seulement motif] [--sortie dossier]
//
// Les textes sont dans images.json, la mise en page dans og.css. Les polices, le logo, le dessin
// du déroulé, le portrait et les couleurs (variables --color-* du :root) sont lus dans le site
// lui-même (src/) : rien n'est copié ici.

const fs = require('fs');
const http = require('http');
const path = require('path');

function charge(nom) {
	for (const p of [nom, '/opt/npm-tools/node_modules/' + nom]) {
		try {
			return require(p);
		} catch (e) {
			/* essai suivant */
		}
	}
	throw new Error(`Module introuvable : ${nom} (npm install ${nom})`);
}

const { chromium } = charge('playwright');

const ici = __dirname;
const site = path.resolve(ici, '../../src');
const args = process.argv.slice(2);
const option = (nom, defaut) => {
	const i = args.indexOf('--' + nom);
	return i >= 0 ? args[i + 1] : defaut;
};

const sortie = path.resolve(option('sortie', path.join(site, 'images')));
const seulement = option('seulement', '');

const echappe = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const texte = (t) => echappe(t).replace(/\n/g, '<br>');
const chiffre = (t) => texte(t).replace(/→/g, '<span class="fleche">→</span>');

// Les variables de couleur du site, reprises telles quelles.
function couleursDuSite() {
	const chemin = path.join(site, 'assets/css/main.css');
	const bloc = fs.readFileSync(chemin, 'utf8').match(/:root\s*{([^}]*)}/);
	const couleurs = (bloc ? bloc[1] : '').match(/--color-[a-z-]+:\s*[^;]+;/g) || [];
	if (!couleurs.length) throw new Error(`Pas de variable --color-* dans le :root de ${chemin}`);
	return `:root{${couleurs.join('')}}`;
}

function deroule() {
	const svg = fs.readFileSync(path.join(site, 'images/visuels/deroule.svg'), 'utf8');
	const symbole = svg.match(/<symbol id="deroule">([\s\S]*?)<\/symbol>/);
	if (!symbole) throw new Error('Symbole #deroule introuvable dans images/visuels/deroule.svg');
	return `<svg viewBox="0 0 1440 280" preserveAspectRatio="none" aria-hidden="true">${symbole[1]}</svg>`;
}

const entete = (image) =>
	`<div class="entete"><span class="logo"></span>${
		image.rubrique ? `<span class="rubrique">${texte(image.rubrique)}</span>` : ''
	}</div>`;

const cle = (image) =>
	`<div class="cle"><strong>${chiffre(image.chiffre)}</strong><span class="legende">${texte(image.legende)}</span></div>`;

const corps = {
	accueil: (image) => `<body class="accueil">
${entete(image)}
<div class="ouverture"><p class="libelle">${texte(image.libelle)}</p><h1>${texte(image.titre)}</h1><p class="intro">${texte(image.intro)}</p></div>
<div class="deroule">${deroule()}<span class="noeud"></span></div>
</body>`,

	page: (image) => `<body class="page">
<div class="cadre">
<div class="texte">${entete(image)}
<div><p class="libelle">${texte(image.libelle)}</p>
<h1>${
		image.nom
			? `<span class="nom">${texte(image.nom)}</span> <span class="sujet">${texte(image.sujet)}</span>`
			: `<span class="titre${image.titre.length > 40 ? ' titre--long' : ''}">${texte(image.titre)}</span>`
	}</h1></div></div>
${cle(image)}
</div>
</body>`,

	personne: (image) => `<body class="personne">
<div class="cadre">
<div class="texte">${entete(image)}
<div><img class="portrait" src="${image.portrait}" alt="">
<p class="libelle">${texte(image.libelle)}</p>
<h1><span class="nom">${texte(image.nom)}</span></h1>
<p class="phrase">${texte(image.phrase)}</p></div></div>
${cle(image)}
</div>
</body>`,
};

const gabarit = (image, couleurs) => `<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>${echappe(image.fichier)}</title>
<style>${couleurs}</style><link rel="stylesheet" href="/image-en-cours.css"></head>
${corps[image.gabarit](image)}</html>`;

// Un serveur local, le temps de la génération : il sert le site tel quel (polices, portrait),
// la page de l'image en cours et sa feuille de styles (og.css), sans écrire de fichier temporaire.
const types = { '.css': 'text/css', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp' };
let pageCourante = '';
const serveur = http.createServer((requete, reponse) => {
	const chemin = decodeURIComponent(new URL(requete.url, 'http://localhost').pathname);
	if (chemin === '/image-en-cours.html') {
		reponse.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
		return reponse.end(pageCourante);
	}
	if (chemin === '/image-en-cours.css') {
		reponse.writeHead(200, { 'Content-Type': 'text/css' });
		return reponse.end(fs.readFileSync(path.join(ici, 'og.css')));
	}
	const fichier = path.join(site, chemin);
	if (!fichier.startsWith(site + path.sep) || !fs.existsSync(fichier) || !fs.statSync(fichier).isFile()) {
		reponse.writeHead(404);
		return reponse.end();
	}
	reponse.writeHead(200, { 'Content-Type': types[path.extname(fichier)] || 'application/octet-stream' });
	reponse.end(fs.readFileSync(fichier));
});

// Dans la page : ajuste le chiffre à sa carte, puis vérifie que rien ne déborde.
function ajuste() {
	const rapport = { alertes: [] };
	const carte = document.querySelector('.cle');
	if (carte) {
		const fort = carte.querySelector('strong');
		const legende = carte.querySelector('.legende');
		const style = getComputedStyle(carte);
		const haut = carte.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
		const depart = parseFloat(getComputedStyle(fort).fontSize);
		const hauteur = () => fort.offsetHeight + legende.offsetHeight + parseFloat(getComputedStyle(legende).marginTop);
		const deborde = () => fort.scrollWidth > fort.clientWidth + 0.5;
		let taille = depart;
		const pose = (t) => {
			taille = t;
			fort.style.fontSize = t + 'px';
		};
		// Sur une ligne tant que le chiffre reste grand ; sinon sur plusieurs lignes, équilibrées.
		while (deborde() && taille > 72) pose(taille - 1);
		if (deborde()) {
			fort.classList.add('plusieurs-lignes');
			pose(depart);
			const lignes = () => Math.round(fort.offsetHeight / (taille * 1.02));
			while ((deborde() || hauteur() > haut || lignes() > 3) && taille > 40) pose(taille - 1);
		}
		rapport.chiffre = taille;
		rapport.lignes = Math.round(fort.offsetHeight / (taille * 1.02));
		if (deborde() || hauteur() > haut) rapport.alertes.push('le chiffre ou sa légende déborde de la carte');
	}
	const colonne = document.querySelector('.texte');
	if (colonne) {
		const [tete, bloc] = colonne.children;
		const libre = colonne.clientHeight - tete.offsetHeight - bloc.offsetHeight;
		rapport.respiration = Math.round(libre);
		if (libre < 40) rapport.alertes.push(`la colonne de texte est trop pleine (${Math.round(libre)} px entre le logo et le titre)`);
		for (const e of bloc.querySelectorAll('.nom, .sujet, .titre, .libelle, .phrase')) {
			if (e.scrollWidth > e.clientWidth + 0.5) rapport.alertes.push(`« ${e.textContent.trim().slice(0, 30)} » dépasse de la colonne`);
		}
	}
	const ouverture = document.querySelector('.ouverture');
	if (ouverture) {
		const bas = ouverture.getBoundingClientRect().bottom;
		const dessin = document.querySelector('.deroule').getBoundingClientRect().top;
		rapport.respiration = Math.round(dessin - bas);
		if (dessin - bas < 8) rapport.alertes.push('le texte touche le dessin');
	}
	return rapport;
}

(async () => {
	const images = JSON.parse(fs.readFileSync(path.join(ici, 'images.json'), 'utf8')).filter((i) => i.fichier.includes(seulement));
	const couleurs = couleursDuSite();
	await new Promise((pret) => serveur.listen(0, '127.0.0.1', pret));
	const adresse = `http://127.0.0.1:${serveur.address().port}/image-en-cours.html`;
	const navigateur = await chromium.launch({
		executablePath: fs.existsSync('/usr/bin/google-chrome') ? '/usr/bin/google-chrome' : undefined,
		args: ['--no-sandbox', '--font-render-hinting=none'],
	});
	const onglet = await navigateur.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
	const manquants = [];
	onglet.on('response', (r) => r.status() >= 400 && manquants.push(`${r.status()} ${new URL(r.url()).pathname}`));
	let alertes = 0;
	for (const image of images) {
		pageCourante = gabarit(image, couleurs);
		await onglet.goto(adresse, { waitUntil: 'load' });
		const polices = await onglet.evaluate(async () => {
			await document.fonts.ready;
			return [...document.fonts].filter((f) => f.status === 'error').map((f) => f.family);
		});
		if (polices.length || manquants.length) throw new Error(`Ressources non chargées : ${[...polices, ...manquants].join(', ')}`);
		const rapport = await onglet.evaluate(ajuste);
		const cible = path.join(sortie, image.fichier);
		fs.mkdirSync(path.dirname(cible), { recursive: true });
		await onglet.screenshot({ path: cible, type: 'png' });
		const detail = [rapport.chiffre ? `chiffre ${rapport.chiffre} px sur ${rapport.lignes} ligne(s)` : '', `respiration ${rapport.respiration} px`]
			.filter(Boolean)
			.join(', ');
		console.log(`${image.fichier.padEnd(44)} ${detail}`);
		for (const a of rapport.alertes) {
			alertes += 1;
			console.log(`   ⚠ ${a}`);
		}
	}
	await navigateur.close();
	serveur.close();
	console.log(`${images.length} image(s) dans ${sortie}${alertes ? `, ${alertes} alerte(s)` : ''}`);
	process.exit(alertes ? 1 : 0);
})().catch((erreur) => {
	console.error(erreur.message);
	process.exit(1);
});
