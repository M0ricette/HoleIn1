"use strict";
// HoleIn1 : page du matin. Le récap du jour est figé à la publication (data/recap.json) ; le suivi des
// candidatures, les notes et la to-do sont lus et écrits en direct dans le repo de données privé.

const NOMS_SOURCES = {
  wttj: "Welcome to the Jungle", apec: "APEC", csp: "Choisir le service public", emploi_territorial: "Emploi Territorial",
  hellowork: "HelloWork", francetravail: "France Travail", talent: "Talent.com", alertes_mail: "Alertes mail",
  linkedin: "LinkedIn", indeed: "Indeed",
};
const STATUTS = ["Envoyée", "Entretien", "Test", "Refusée", "Acceptée", "Abandonnée", "Expirée", "Offre clôturée"];
const ENTETES_DEFAUT = ["Statut", "Date de candidature", "Structure", "Nom du poste", "Lien du poste", "CV",
  "Lettre de motivation", "Plateforme", "Recruteur", "Date de relance", "Date entretien"];

const etat = { recap: null, cand: null, notes: null, todo: null };

// --- outils ---------------------------------------------------------------

const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const lienSur = (u) => (/^https?:\/\//i.test(u || "") ? esc(u) : "#");
const norm = (t) => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
const urlCle = (u) => { try { const x = new URL(u); return (x.host.replace(/^www\./, "") + x.pathname.replace(/\/$/, "")).toLowerCase(); } catch { return ""; } };
const aujourdhui = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const versFr = (iso) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");
const dateLongue = (iso) => (iso ? new Date(iso + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }) : "");
const lireLocal = (cle, defaut) => { try { return JSON.parse(localStorage.getItem(cle)) ?? defaut; } catch { return defaut; } };
const ecrireLocal = (cle, v) => { try { localStorage.setItem(cle, JSON.stringify(v)); } catch { /* stockage indisponible */ } };

let minuteur;
function message(texte) {
  const m = $("#message");
  m.textContent = texte;
  m.classList.add("visible");
  clearTimeout(minuteur);
  minuteur = setTimeout(() => m.classList.remove("visible"), 3200);
}

// --- API des fichiers modifiables ----------------------------------------------

async function lireFichier(nom) {
  const r = await fetch(`/api/fichier?nom=${encodeURIComponent(nom)}`, { credentials: "same-origin" });
  if (r.status === 401) { location.reload(); throw new Error("session expirée"); }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erreur || `erreur ${r.status}`);
  return r.json();
}

async function ecrireFichier(nom, contenu, sha) {
  const r = await fetch("/api/fichier", {
    method: "PUT", credentials: "same-origin",
    headers: { "content-type": "application/json", "x-holein1": "1" },
    body: JSON.stringify({ nom, contenu, sha }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(d.erreur || `erreur ${r.status}`), { statut: r.status });
  return d.sha;
}

// --- CSV, au même format que le module Python : point-virgule, UTF-8 avec BOM ---------

function lireCSV(texte) {
  texte = (texte || "").replace(/^﻿/, "");
  if (!texte.trim()) return { entetes: [...ENTETES_DEFAUT], lignes: [] };
  const premiere = texte.split(/\r?\n/, 1)[0];
  const sep = (premiere.match(/;/g) || []).length >= (premiere.match(/,/g) || []).length ? ";" : ",";
  const lignes = [];
  let ligne = [], champ = "", guillemets = false;
  for (let i = 0; i < texte.length; i++) {
    const c = texte[i];
    if (guillemets) {
      if (c === '"' && texte[i + 1] === '"') { champ += '"'; i++; }
      else if (c === '"') guillemets = false;
      else champ += c;
    } else if (c === '"') guillemets = true;
    else if (c === sep) { ligne.push(champ); champ = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && texte[i + 1] === "\n") i++;
      ligne.push(champ); lignes.push(ligne); ligne = []; champ = "";
    } else champ += c;
  }
  if (champ || ligne.length) { ligne.push(champ); lignes.push(ligne); }
  const entetes = lignes.shift().map((h) => (norm(h) === "contacter via linkedin" ? "Plateforme" : h.trim()));
  return { entetes, lignes: lignes.filter((l) => l.some((v) => v.trim())) };
}

function ecrireCSV({ entetes, lignes }) {
  const cellule = (v) => (/[;"\r\n]/.test(v ?? "") ? `"${String(v).replace(/"/g, '""')}"` : (v ?? ""));
  return "﻿" + [entetes, ...lignes].map((l) => entetes.map((_, i) => cellule(l[i])).join(";")).join("\r\n") + "\r\n";
}

const colonne = (nom) => etat.cand.entetes.findIndex((h) => norm(h) === norm(nom));
const valeur = (ligne, nom) => { const i = colonne(nom); return i >= 0 ? ligne[i] || "" : ""; };

// --- Excel : un .xlsx minimal écrit à la main, sans bibliothèque externe ------------

const CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
const crc32 = (o) => { let c = 0xffffffff; for (const b of o) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };

function zip(fichiers) {
  const enc = new TextEncoder(), parts = [], central = [];
  let decalage = 0;
  for (const [nom, texte] of fichiers) {
    const n = enc.encode(nom), d = enc.encode(texte), crc = crc32(d);
    const local = new DataView(new ArrayBuffer(30));
    [[0, 0x04034b50, 4], [4, 20, 2], [6, 0x0800, 2], [8, 0, 2], [10, 0, 2], [12, 0x21, 2], [14, crc, 4],
      [18, d.length, 4], [22, d.length, 4], [26, n.length, 2], [28, 0, 2]]
      .forEach(([o, v, t]) => (t === 4 ? local.setUint32(o, v, true) : local.setUint16(o, v, true)));
    const c = new DataView(new ArrayBuffer(46));
    [[0, 0x02014b50, 4], [4, 20, 2], [6, 20, 2], [8, 0x0800, 2], [10, 0, 2], [12, 0, 2], [14, 0x21, 2], [16, crc, 4],
      [20, d.length, 4], [24, d.length, 4], [28, n.length, 2], [30, 0, 2], [32, 0, 2], [34, 0, 2], [36, 0, 2],
      [38, 0, 4], [42, decalage, 4]]
      .forEach(([o, v, t]) => (t === 4 ? c.setUint32(o, v, true) : c.setUint16(o, v, true)));
    parts.push(new Uint8Array(local.buffer), n, d);
    central.push(new Uint8Array(c.buffer), n);
    decalage += 30 + n.length + d.length;
  }
  const taille = central.reduce((s, p) => s + p.length, 0);
  const fin = new DataView(new ArrayBuffer(22));
  [[0, 0x06054b50, 4], [8, fichiers.length, 2], [10, fichiers.length, 2], [12, taille, 4], [16, decalage, 4]]
    .forEach(([o, v, t]) => (t === 4 ? fin.setUint32(o, v, true) : fin.setUint16(o, v, true)));
  return new Blob([...parts, ...central, new Uint8Array(fin.buffer)],
    { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}

function xlsx({ entetes, lignes }) {
  const x = (t) => esc(t).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "");
  const lettre = (i) => { let s = ""; for (i++; i; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + ((i - 1) % 26)) + s; return s; };
  const rangee = (l, r) => `<row r="${r}">` + entetes.map((_, i) =>
    `<c r="${lettre(i)}${r}" t="inlineStr"${r === 1 ? ' s="1"' : ""}><is><t xml:space="preserve">${x(l[i] ?? "")}</t></is></c>`).join("") + "</row>";
  const feuille = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetData>${[entetes, ...lignes].map((l, i) => rangee(l, i + 1)).join("")}</sheetData></worksheet>`;
  return zip([
    ["[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`],
    ["_rels/.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ["xl/workbook.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Candidatures" sheetId="1" r:id="rId1"/></sheets></workbook>`],
    ["xl/_rels/workbook.xml.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],
    ["xl/styles.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`],
    ["xl/worksheets/sheet1.xml", feuille],
  ]);
}

function telecharger(blob, nom) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: nom });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// --- suivi des candidatures -------------------------------------------------

async function chargerCandidatures() {
  const { contenu, sha } = await lireFichier("candidatures.csv");
  etat.cand = { ...lireCSV(contenu), sha };
}

async function sauverCandidatures(modifier) {
  // On relit le fichier juste avant d'écrire, pour ne pas écraser une mise à jour faite par le récap du matin
  await chargerCandidatures();
  modifier();
  try {
    etat.cand.sha = await ecrireFichier("candidatures.csv", ecrireCSV(etat.cand), etat.cand.sha);
  } catch (e) {
    await chargerCandidatures();
    throw e;
  } finally {
    afficherCandidatures();
    afficherOffres();
  }
}

function dejaPostulee(o) {
  if (o.deja_postule) return o.deja_postule;
  if (!etat.cand) return null;
  const cle = urlCle(o.url);
  const l = cle && etat.cand.lignes.find((x) => urlCle(valeur(x, "Lien du poste")) === cle);
  return l ? valeur(l, "Date de candidature") || "date inconnue" : null;
}

async function ajouterCandidature({ structure, poste, lien, plateforme, date }) {
  await sauverCandidatures(() => {
    const ligne = etat.cand.entetes.map(() => "");
    const mettre = (nom, v) => { const i = colonne(nom); if (i >= 0) ligne[i] = v; };
    mettre("Statut", "Envoyée");
    mettre("Date de candidature", versFr(date));
    mettre("Structure", structure);
    mettre("Nom du poste", poste);
    mettre("Lien du poste", lien || "");
    mettre("Plateforme", plateforme || "");
    etat.cand.lignes.push(ligne);
  });
}

function afficherCandidatures() {
  const boite = $("#cand-table");
  if (!etat.cand) { boite.innerHTML = '<p class="ligne vide">Chargement du suivi…</p>'; return; }
  const iStatut = colonne("Statut");
  const compte = {};
  etat.cand.lignes.forEach((l) => { const s = l[iStatut] || "Sans statut"; compte[s] = (compte[s] || 0) + 1; });
  const tries = Object.entries(compte).sort((a, b) => b[1] - a[1]).slice(0, 4);
  $("#cand-stats").innerHTML = [[etat.cand.lignes.length, etat.cand.lignes.length > 1 ? "candidatures" : "candidature"],
    ...tries.map(([s, n]) => [n, s.toLowerCase()])].map(([n, l]) => `<span class="chiffre"><b>${n}</b>${esc(l)}</span>`).join("");
  const filtre = norm($("#cand-recherche").value);
  const lignes = etat.cand.lignes.map((l, i) => [l, i])
    .filter(([l]) => !filtre || norm(l.join(" ")).includes(filtre))
    .sort((a, b) => cleDate(valeur(b[0], "Date de candidature")) - cleDate(valeur(a[0], "Date de candidature")) || b[1] - a[1]);
  if (!lignes.length) { boite.innerHTML = '<p class="ligne vide">Aucune candidature ne correspond.</p>'; return; }
  boite.innerHTML = `<table><thead><tr><th>Date</th><th>Structure</th><th>Poste</th><th>Statut</th><th>Plateforme</th></tr></thead><tbody>` +
    lignes.map(([l, i]) => {
      const statut = valeur(l, "Statut");
      const options = [...new Set([...STATUTS, statut].filter(Boolean))]
        .map((s) => `<option${s === statut ? " selected" : ""}>${esc(s)}</option>`).join("");
      const lien = valeur(l, "Lien du poste");
      const poste = lien ? `<a href="${lienSur(lien)}" target="_blank" rel="noopener noreferrer">${esc(valeur(l, "Nom du poste"))}</a>` : esc(valeur(l, "Nom du poste"));
      return `<tr><td class="date-c">${esc(valeur(l, "Date de candidature"))}</td><td>${esc(valeur(l, "Structure"))}</td><td>${poste}</td>` +
        `<td>${iStatut >= 0 ? `<select data-ligne="${i}">${statut ? "" : "<option selected></option>"}${options}</select>` : ""}</td>` +
        `<td>${esc(valeur(l, "Plateforme"))}</td></tr>`;
    }).join("") + "</tbody></table>";
}

function cleDate(t) {
  const m = String(t).match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/) || String(t).match(/^(\d{1,2})\/(\d{4})$/);
  if (!m) return 0;
  return m.length === 4 ? Number(m[3]) * 10000 + Number(m[2]) * 100 + Number(m[1]) : Number(m[2]) * 10000 + Number(m[1]) * 100;
}

// --- offres ---------------------------------------------------------------

const masquees = new Set(lireLocal("holein1.masquees", []));
const pl = (n, un, plusieurs, aucun) => (n === 0 && aucun ? aucun : `${n} ${n > 1 ? plusieurs : un}`);

function carteOffre(o) {
  const postule = dejaPostulee(o);
  const infos = [o.entreprise, o.lieu, o.contrat, o.salaire].filter(Boolean).map(esc).join(", ");
  const marques = (postule ? `<span class="marque-mot jaune">déjà postulé le ${esc(postule)}</span>` : "") +
    (o.secteur_public ? '<span class="marque-mot">public</span>' : "");
  const raisons = (o.raisons || []).filter((r) => !r.startsWith("déjà postulé")).join(", ");
  return `<div class="ligne offre${masquees.has(o.cle) ? " masquee" : ""}">
    <div class="score${o.score < 65 ? " moyen" : ""}" title="Score de l'offre">${esc(o.score)}</div>
    <div><div>${marques}<a class="titre" href="${lienSur(o.url)}" target="_blank" rel="noopener noreferrer">${esc(o.titre)}</a></div>
      <div class="meta">${infos}</div>
      <div class="raisons">${esc(raisons)}${raisons ? ", " : ""}vue sur ${esc(NOMS_SOURCES[o.source] || o.source)}</div></div>
    <div class="boutons"><button data-candidater="${esc(o.cle)}">Candidater</button>
      <button class="secondaire" data-masquer="${esc(o.cle)}">${masquees.has(o.cle) ? "Réafficher" : "Masquer"}</button></div>
  </div>`;
}

function afficherOffres() {
  if (!etat.recap) return;
  const texte = norm($("#f-texte").value), contrat = $("#f-contrat").value;
  const liste = etat.recap.offres.filter((o) =>
    (!$("#f-nouvelles").checked || o.nouvelle) &&
    ($("#f-postulees").checked || !dejaPostulee(o)) &&
    ($("#f-masquees").checked || !masquees.has(o.cle)) &&
    (!contrat || (o.contrat || "Non précisé") === contrat) &&
    (!texte || norm(`${o.titre} ${o.entreprise} ${o.lieu}`).includes(texte)));
  $("#offres-compte").textContent = `${pl(liste.length, "offre affichée", "offres affichées")} sur ${etat.recap.offres.length}.`;
  $("#offres-liste").innerHTML = liste.map(carteOffre).join("") || '<p class="ligne vide">Aucune offre avec ces filtres.</p>';
  afficherAccueil();
}

// Clic sur « Candidater » : on ouvre l'offre, et au retour sur l'onglet on demande si c'est fait
function candidater(cle) {
  const o = etat.recap.offres.find((x) => x.cle === cle);
  if (!o) return;
  ecrireLocal("holein1.enCours", { cle, titre: o.titre, entreprise: o.entreprise, url: o.url, source: o.source, t: Date.now() });
  window.open(o.url, "_blank", "noopener,noreferrer");
}

let questionOuverte = false;
async function demanderSiCandidature() {
  const p = lireLocal("holein1.enCours", null);
  if (!p || questionOuverte || Date.now() - p.t < 4000) return;
  questionOuverte = true;
  $("#q-offre").innerHTML = `<b>${esc(p.titre)}</b><br><span class="petit">${esc(p.entreprise || "")}</span>`;
  const d = $("#question");
  d.showModal();
  d.addEventListener("close", async () => {
    questionOuverte = false;
    localStorage.removeItem("holein1.enCours");
    if (d.returnValue !== "oui") return;
    try {
      await ajouterCandidature({ structure: p.entreprise || "Non précisée", poste: p.titre, lien: p.url,
        plateforme: NOMS_SOURCES[p.source] || p.source, date: aujourdhui() });
      message("Candidature ajoutée au suivi.");
    } catch (e) {
      message(`Échec de l'enregistrement : ${e.message}`);
    }
  }, { once: true });
}

// --- mails ----------------------------------------------------------------

const CATEGORIES = [["recruteur", "Recruteurs"], ["action", "À traiter"], ["a_verifier", "À vérifier"], ["info", "Pour info"]];
const TYPES = { entretien: "entretien", refus: "refus", accuse_reception: "accusé de réception", demande: "demande",
  relance: "relance", proposition: "proposition", test: "test", autre: "autre" };

function carteMail(m) {
  const t = m.tri || {};
  const date = m.date ? new Date(m.date).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }) : "";
  const marques = (t.priorite === 1 ? '<span class="marque-mot rouge">urgent</span>' : "") +
    (t.type ? `<span class="marque-mot">${esc(TYPES[t.type] || t.type)}</span>` : "") +
    (t.echeance ? `<span class="marque-mot jaune">avant le ${esc(versFr(t.echeance))}</span>` : "") +
    (t.suivi ? `<span class="marque-mot">${esc(t.suivi)}</span>` : "") +
    (t.a_verifier_dans_suivi ? '<span class="marque-mot jaune">à vérifier dans le suivi</span>' : "");
  const pastille = t.priorite === 1 ? "urgent" : t.categorie || "";
  return `<div class="ligne mail"><span class="pastille ${esc(pastille)}"></span><div>
    ${marques ? `<div class="marques">${marques}</div>` : ""}
    <div class="sujet">${esc(t.resume || m.sujet)}</div>
    <div class="meta">${esc(m.nom_expediteur || m.expediteur)}, ${esc(date)}, <a href="${lienSur(m.lien)}" target="_blank" rel="noopener noreferrer">ouvrir dans Gmail</a></div>
    ${t.action ? `<div class="faire"><b>À faire :</b> ${esc(t.action)}</div>` : ""}</div></div>`;
}

function afficherMails() {
  const mails = etat.recap.mails;
  $("#mails").innerHTML = mails.length ? CATEGORIES.map(([cat, titre]) => {
    const liste = mails.filter((m) => (m.tri?.categorie || "a_verifier") === cat)
      .sort((a, b) => (a.tri?.priorite ?? 2) - (b.tri?.priorite ?? 2));
    return liste.length ? `<section class="module"><div class="tete"><h2>${titre}</h2><span class="nombre">${liste.length}</span></div>
      <div class="liste">${liste.map(carteMail).join("")}</div></section>` : "";
  }).join("") : '<p class="vide">Aucun mail trié ces trois derniers jours.</p>';
}

// --- veille ---------------------------------------------------------------

const THEMES = { attaque: "attaque", vulnerabilite: "vulnérabilité", fuite: "fuite de données", menace: "menace",
  reglementation: "réglementation", politique: "politique", outil: "outil", autre: "divers" };
const sources = (liens) => (liens?.length ? `<div class="sources">${liens.map((l) =>
  `<a href="${lienSur(l.lien)}" target="_blank" rel="noopener noreferrer">${esc(l.source)}</a>`).join("")}</div>` : "");

// Le topo arrive en un seul bloc : on le coupe en deux ou trois paragraphes pour qu'il se lise
function paragraphes(texte) {
  const phrases = String(texte).match(/[^.!?…]+(?:[.!?…]+[»")]?\s*|$)/g) || [texte];
  const n = phrases.length <= 3 ? 1 : phrases.length <= 6 ? 2 : 3, taille = Math.ceil(phrases.length / n);
  const blocs = [];
  for (let i = 0; i < phrases.length; i += taille) blocs.push(phrases.slice(i, i + taille).join("").trim());
  return blocs.map((b) => `<p>${esc(b)}</p>`).join("");
}

function carteTopo(t, avecCopie = true) {
  if (!t) return '<div class="topo"><p class="vide">Pas de topo aujourd\'hui : la veille n\'a pas pu le rédiger.</p></div>';
  const coupe = (t.relance || "").indexOf("?");
  const question = coupe >= 0 ? t.relance.slice(0, coupe + 1) : t.relance;
  const piste = coupe >= 0 ? t.relance.slice(coupe + 1).trim() : "";
  return `<article class="topo"><h3>${esc(t.titre)}</h3>
    <div class="texte">${paragraphes(t.texte)}</div>
    ${t.relance ? `<div class="relance"><p class="question">${esc(question)}</p>${piste ? `<p class="piste">${esc(piste)}</p>` : ""}</div>` : ""}
    ${t.notions?.length ? `<p class="notions">Pour en parler, maîtriser <b>${t.notions.map(esc).join("</b>, <b>")}</b>.</p>` : ""}
    <div class="pied-topo">${avecCopie ? '<button class="secondaire" data-copier-topo>Copier le topo</button>' : ""}${sources(t.liens)}</div></article>`;
}

// Sur l'accueil, seulement le titre et le début : le topo complet est dans Veille
function apercuTopo(t) {
  if (!t) return '<div class="apercu"><p class="vide">Pas de topo ce matin : la veille n\'a pas pu le rédiger.</p></div>';
  const phrases = String(t.texte).match(/[^.!?…]+(?:[.!?…]+[»")]?\s*|$)/g) || [t.texte];
  let debut = "";
  for (const p of phrases) { if (debut && (debut + p).length > 240) break; debut += p; }
  return `<div class="apercu"><h3>${esc(t.titre)}</h3><p>${esc(debut.trim())}</p>
    <button class="secondaire" data-aller="veille">Lire le topo</button></div>`;
}

function afficherVeille() {
  const v = etat.recap.veille;
  if (!v) { $("#veille").innerHTML = '<p class="vide">La veille n\'a pas encore tourné.</p>'; return; }
  const sujets = (v.sujets || []).map((s) => `<div class="ligne sujet-veille">
      <div>${s.importance === 1 ? '<span class="marque-mot rouge">majeur</span>' : ""}<span class="marque-mot">${esc(THEMES[s.theme] || "divers")}</span></div>
      <div class="titre">${esc(s.titre)}</div><div class="corps">${esc(s.resume)} ${esc(s.pourquoi)}</div>${sources(s.liens)}</div>`).join("");
  const alertes = (v.alertes_certfr || []).map((a) => `<div class="ligne"><a href="${lienSur(a.lien)}" target="_blank" rel="noopener noreferrer">${esc(a.titre)}</a></div>`).join("");
  const failles = (v.failles_exploitees || []).slice(0, 15).map((f) => `<div class="ligne"><span class="cve">${esc(f.cve)}</span>, ${esc(f.editeur)} ${esc(f.produit)}
      <div class="meta">${esc(f.nom)}${f.rancongiciel ? ", utilisée par des rançongiciels" : ""}</div></div>`).join("");
  const anciens = (etat.recap.topos || []).slice(0, -1).reverse().map((t) =>
    `<details class="ancien"><summary>${esc(dateLongue(t.jour))}, ${esc(t.titre)}</summary>${carteTopo(t, false)}</details>`).join("");
  const tete = (titre, n) => `<div class="tete"><h2>${titre}</h2>${n ? `<span class="nombre">${n}</span>` : ""}</div>`;
  $("#veille").innerHTML = `<div class="veille">
    <div><section class="module">${carteTopo(v.topo)}</section>
      <section class="module">${tete("À retenir", (v.sujets || []).length)}<div class="liste">${sujets || '<p class="ligne vide">Rien de marquant.</p>'}</div></section></div>
    <div>${alertes ? `<section class="module">${tete("Alertes du CERT-FR")}<div class="liste">${alertes}</div></section>` : ""}
      ${failles ? `<section class="module">${tete("Failles exploitées")}<p class="petit">Ajoutées au catalogue de la CISA, à corriger en priorité.</p><div class="liste">${failles}</div></section>` : ""}
      ${anciens ? `<section class="module">${tete("Topos précédents")}${anciens}</section>` : ""}</div></div>`;
}

// --- notes et to-do --------------------------------------------------------------

async function chargerListe(nom) {
  const { contenu, sha } = await lireFichier(nom);
  let liste = [];
  try { liste = contenu ? JSON.parse(contenu) : []; } catch { /* fichier abîmé : on repart d'une liste vide */ }
  return { liste: Array.isArray(liste) ? liste : [], sha };
}

async function modifierListe(cle, nom, changer) {
  etat[cle] = await chargerListe(nom);
  changer(etat[cle].liste);
  etat[cle].sha = await ecrireFichier(nom, JSON.stringify(etat[cle].liste, null, 1), etat[cle].sha);
  afficherNotes();
  afficherAccueil();
}

const nouvelId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

function ligneTodo(t) {
  const depassee = t.echeance && !t.fait && t.echeance < aujourdhui();
  return `<li class="ligne${t.fait ? " fait" : ""}"><input type="checkbox" data-todo="${esc(t.id)}"${t.fait ? " checked" : ""} aria-label="Fait">
    <span>${esc(t.texte)}</span>${t.echeance ? `<span class="echeance${depassee ? " depassee" : ""}">${esc(versFr(t.echeance))}</span>` : ""}
    <button class="lien suppr" data-suppr-todo="${esc(t.id)}" aria-label="Supprimer la tâche"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg></button></li>`;
}

function afficherNotes() {
  if (etat.todo) {
    const l = [...etat.todo.liste].sort((a, b) => a.fait - b.fait || (a.echeance || "9").localeCompare(b.echeance || "9"));
    $("#todo-liste").innerHTML = l.map(ligneTodo).join("") || '<li class="ligne vide">Rien à faire pour l\'instant.</li>';
  }
  if (etat.notes) {
    $("#notes-liste").innerHTML = [...etat.notes.liste].reverse().map((n) => `<div class="ligne note">${esc(n.texte)}
      <div class="pied"><span>${esc(new Date(n.date).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" }))}</span>
      <button class="lien" data-suppr-note="${esc(n.id)}">Supprimer</button></div></div>`).join("") || '<p class="ligne vide">Pas encore de note.</p>';
  }
}

// --- accueil ----------------------------------------------------------------

// Dates du suivi, écrites jj/mm/aaaa
function dateSuivi(t) {
  const m = String(t || "").match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/);
  return m ? new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1])) : null;
}
const joursDepuis = (d) => Math.round((new Date(aujourdhui() + "T00:00:00") - d) / 86400000);

// Ce que le suivi demande de faire : entretiens à venir et candidatures restées sans réponse
function aSuivre() {
  if (!etat.cand) return null;
  const entretiens = [], relances = [];
  for (const l of etat.cand.lignes) {
    const statut = norm(valeur(l, "Statut"));
    const rdv = dateSuivi(valeur(l, "Date entretien"));
    if (rdv && joursDepuis(rdv) <= 0) entretiens.push({ l, rdv });
    const envoi = dateSuivi(valeur(l, "Date de candidature"));
    if (statut === "envoyee" && envoi && joursDepuis(envoi) >= 14 && joursDepuis(envoi) <= 45) relances.push({ l, jours: joursDepuis(envoi) });
  }
  entretiens.sort((a, b) => a.rdv - b.rdv);
  relances.sort((a, b) => b.jours - a.jours);
  return { entretiens, relances };
}

function afficherAccueil() {
  const r = etat.recap;
  if (!r) return;
  const urgents = r.mails.filter((m) => ["recruteur", "action"].includes(m.tri?.categorie))
    .sort((a, b) => (a.tri?.priorite ?? 2) - (b.tri?.priorite ?? 2));
  const nouvelles = r.offres.filter((o) => o.nouvelle && !dejaPostulee(o) && !masquees.has(o.cle));
  const taches = etat.todo ? etat.todo.liste.filter((t) => !t.fait) : null;
  const suivi = aSuivre();

  const morceaux = [`<b>${pl(urgents.length, "mail", "mails", "aucun mail")}</b> à traiter`,
    `<b>${pl(nouvelles.length, "nouvelle offre", "nouvelles offres", "aucune nouvelle offre")}</b>`];
  if (suivi?.entretiens.length) morceaux.push(`<b>${pl(suivi.entretiens.length, "entretien", "entretiens")}</b> à venir`);
  const ancien = r.jour && r.jour !== aujourdhui() ? ` Récap préparé ${esc(dateLongue(r.jour))}.` : "";
  const jour = dateLongue(aujourdhui());
  etat.resume = `${jour.charAt(0).toUpperCase() + jour.slice(1)}. ${morceaux.slice(0, -1).join(", ")} et ${morceaux.at(-1)}.${ancien}`;
  if ($("#accueil").classList.contains("actif")) $("#resume").innerHTML = etat.resume;

  const tete = (titre, n, aller, lien) => `<div class="tete"><h2>${titre}</h2>${n ? `<span class="nombre">${n}</span>` : ""}
    ${aller ? `<button class="lien voir" data-aller="${aller}">${lien}</button>` : ""}</div>`;
  const quand = (d) => { const j = -joursDepuis(d); return j === 0 ? "aujourd'hui" : j === 1 ? "demain"
    : d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }); };
  const lignesSuivi = suivi === null ? '<p class="ligne vide">Chargement du suivi…</p>' : [
    ...suivi.entretiens.slice(0, 3).map(({ l, rdv }) => `<div class="ligne"><span><b>Entretien</b>, ${esc(valeur(l, "Structure"))}</span>
      <span class="quand${-joursDepuis(rdv) <= 2 ? " proche" : ""}">${esc(quand(rdv))}</span></div>`),
    ...suivi.relances.slice(0, 3).map(({ l, jours }) => `<div class="ligne"><span>Relancer ${esc(valeur(l, "Structure"))}
      <span class="meta">${esc(valeur(l, "Nom du poste"))}</span></span><span class="quand">il y a ${jours} jours</span></div>`),
  ].join("") || '<p class="ligne vide">Rien à relancer, aucun entretien prévu.</p>';

  $("#accueil").innerHTML = `<div class="colonnes">
    <div>
      <section class="module">${tete("Le topo du jour")}${apercuTopo(r.veille?.topo)}</section>
      <section class="module">${tete("À traiter", urgents.length, urgents.length > 4 ? "mails" : "", "Voir tous les mails")}
        <div class="liste">${urgents.slice(0, 4).map(carteMail).join("") || '<p class="ligne vide">Rien d\'urgent dans la boîte.</p>'}</div></section>
      <section class="module">${tete("Offres du jour", nouvelles.length, nouvelles.length > 3 ? "offres" : "", "Voir toutes les offres")}
        <div class="liste">${nouvelles.slice(0, 3).map(carteOffre).join("") || '<p class="ligne vide">Pas de nouvelle offre ce matin.</p>'}</div></section>
    </div>
    <div>
      <section class="module suivi">${tete("Suivi", "", "candidatures", "Toutes les candidatures")}<div class="liste">${lignesSuivi}</div></section>
      <section class="module">${tete("À faire", taches?.length || "", "notes", "Notes et to-do")}<ul class="todo liste">${taches === null ? '<li class="ligne vide">Chargement…</li>'
        : taches.slice(0, 5).map(ligneTodo).join("") || '<li class="ligne vide">Rien à faire pour l\'instant.</li>'}</ul></section>
    </div></div>`;
}

// --- démarrage et événements --------------------------------------------------------

function changerOnglet(nom) {
  document.querySelectorAll(".onglet").forEach((s) => s.classList.toggle("actif", s.id === nom));
  document.querySelectorAll("#onglets button").forEach((b) => b.classList.toggle("actif", b.dataset.onglet === nom));
  const titres = { offres: "Offres", mails: "Mails", veille: "Veille cyber", candidatures: "Candidatures", notes: "Notes et to-do" };
  $("#titre-page").textContent = nom === "accueil" ? (etat.titreJour || "") : titres[nom];
  $("#resume").innerHTML = nom === "accueil" ? (etat.resume || "") : "";
  history.replaceState(null, "", `#${nom}`);
  window.scrollTo(0, 0);
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("button, input[type=checkbox], a[data-aller]");
  if (!b) return;
  if (b.tagName === "A") e.preventDefault();
  if (b.dataset.onglet) changerOnglet(b.dataset.onglet);
  else if (b.dataset.aller) changerOnglet(b.dataset.aller);
  else if (b.dataset.candidater) candidater(b.dataset.candidater);
  else if (b.dataset.masquer) {
    const c = b.dataset.masquer;
    masquees.has(c) ? masquees.delete(c) : masquees.add(c);
    ecrireLocal("holein1.masquees", [...masquees]);
    afficherOffres();
  } else if (b.hasAttribute("data-copier-topo")) {
    await navigator.clipboard.writeText(etat.recap.veille.topo.texte).catch(() => {});
    message("Topo copié.");
  } else if (b.dataset.todo || b.dataset.supprTodo || b.dataset.supprNote) {
    try {
      if (b.dataset.todo) await modifierListe("todo", "todo.json", (l) => { const t = l.find((x) => x.id === b.dataset.todo); if (t) t.fait = !t.fait; });
      if (b.dataset.supprTodo) await modifierListe("todo", "todo.json", (l) => l.splice(l.findIndex((x) => x.id === b.dataset.supprTodo) >>> 0, 1));
      if (b.dataset.supprNote) await modifierListe("notes", "notes.json", (l) => l.splice(l.findIndex((x) => x.id === b.dataset.supprNote) >>> 0, 1));
    } catch (err) { message(`Échec : ${err.message}`); }
  }
});

document.addEventListener("change", async (e) => {
  const s = e.target.closest("select[data-ligne]");
  if (!s) return;
  const i = Number(s.dataset.ligne), avant = etat.cand.lignes[i].slice();
  try {
    await sauverCandidatures(() => {
      // Après relecture, on retrouve la même ligne par son contenu, au cas où le fichier aurait bougé
      const j = etat.cand.lignes.findIndex((l) => l.join("\u0001") === avant.join("\u0001"));
      if (j < 0) throw new Error("la ligne a changé entre-temps");
      etat.cand.lignes[j][colonne("Statut")] = s.value;
    });
    message(`Statut passé à « ${s.value} ».`);
  } catch (err) { message(`Échec : ${err.message}`); }
});

function formulaires() {
  $("#cand-form").date.value = aujourdhui();
  $("#cand-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, bouton = f.querySelector("button");
    bouton.disabled = true;
    try {
      await ajouterCandidature(Object.fromEntries(new FormData(f)));
      f.reset();
      f.date.value = aujourdhui();
      message("Candidature ajoutée.");
    } catch (err) { message(`Échec : ${err.message}`); } finally { bouton.disabled = false; }
  });
  $("#todo-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, d = Object.fromEntries(new FormData(f));
    try {
      await modifierListe("todo", "todo.json", (l) => l.push({ id: nouvelId(), texte: d.texte.trim(), echeance: d.echeance || null, fait: false }));
      f.reset();
    } catch (err) { message(`Échec : ${err.message}`); }
  });
  $("#note-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, texte = f.texte.value.trim();
    try {
      await modifierListe("notes", "notes.json", (l) => l.push({ id: nouvelId(), texte, date: new Date().toISOString() }));
      f.reset();
      message("Note enregistrée.");
    } catch (err) { message(`Échec : ${err.message}`); }
  });
  ["#f-texte", "#f-contrat", "#f-nouvelles", "#f-postulees", "#f-masquees"].forEach((s) => $(s).addEventListener("input", afficherOffres));
  $("#cand-recherche").addEventListener("input", afficherCandidatures);
  $("#cand-csv").addEventListener("click", () => etat.cand &&
    telecharger(new Blob([ecrireCSV(etat.cand)], { type: "text/csv;charset=utf-8" }), `candidatures-${aujourdhui()}.csv`));
  $("#cand-xlsx").addEventListener("click", () => etat.cand && telecharger(xlsx(etat.cand), `candidatures-${aujourdhui()}.xlsx`));
}

async function demarrer() {
  formulaires();
  const onglet = location.hash.slice(1);
  if (document.getElementById(onglet)?.classList.contains("onglet")) changerOnglet(onglet);
  try {
    const r = await fetch("/data/recap.json", { credentials: "same-origin", cache: "no-store" });
    if (r.status === 401) { location.reload(); return; }
    etat.recap = await r.json();
  } catch {
    $("#accueil").innerHTML = '<p class="vide">Le récap du jour est introuvable.</p>';
    return;
  }
  etat.titreJour = `${new Date().getHours() >= 18 ? "Bonsoir" : "Bonjour"} Simon`;
  if ($("#accueil").classList.contains("actif")) $("#titre-page").textContent = etat.titreJour;
  const contrats = [...new Set(etat.recap.offres.map((o) => o.contrat || "Non précisé"))].sort();
  $("#f-contrat").innerHTML += contrats.map((c) => `<option>${esc(c)}</option>`).join("");
  afficherMails();
  afficherVeille();
  afficherOffres();
  afficherCandidatures();
  const resultats = await Promise.allSettled([
    chargerCandidatures().then(() => { afficherCandidatures(); afficherOffres(); }),
    chargerListe("todo.json").then((t) => { etat.todo = t; }),
    chargerListe("notes.json").then((n) => { etat.notes = n; }),
  ]);
  afficherNotes();
  afficherAccueil();
  const echec = resultats.find((x) => x.status === "rejected");
  if (echec) message(`Données en direct indisponibles : ${echec.reason.message}`);
  demanderSiCandidature();
}

document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") demanderSiCandidature(); });
window.addEventListener("focus", demanderSiCandidature);
demarrer();
