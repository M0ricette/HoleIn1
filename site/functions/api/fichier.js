// Lecture et écriture des fichiers modifiables depuis le site, directement dans le repo de données
// privé. Le middleware a déjà vérifié la session ; seuls ces trois fichiers sont accessibles.
const FICHIERS = new Set(["candidatures.csv", "notes.json", "todo.json"]);
const TAILLE_MAX = 512 * 1024;

const json = (donnees, status = 200) =>
  new Response(JSON.stringify(donnees), { status, headers: { "content-type": "application/json; charset=utf-8" } });

function adresse(env, nom) {
  const base = env.GITHUB_API || "https://api.github.com";
  return `${base}/repos/${env.DONNEES_REPO}/contents/${nom}`;
}

function entetes(env) {
  return {
    authorization: `Bearer ${env.GH_TOKEN}`,
    accept: "application/vnd.github+json",
    "user-agent": "holein1-site",
    "x-github-api-version": "2022-11-28",
  };
}

function versBase64(texte) {
  const octets = new TextEncoder().encode(texte);
  let s = "";
  for (let i = 0; i < octets.length; i += 0x8000) s += String.fromCharCode(...octets.subarray(i, i + 0x8000));
  return btoa(s);
}

function depuisBase64(b64) {
  const s = atob(b64.replace(/\n/g, ""));
  return new TextDecoder().decode(Uint8Array.from(s, (c) => c.charCodeAt(0)));
}

export async function onRequestGet({ request, env }) {
  const nom = new URL(request.url).searchParams.get("nom");
  if (!FICHIERS.has(nom)) return json({ erreur: "fichier inconnu" }, 400);
  const r = await fetch(adresse(env, nom), { headers: entetes(env) });
  if (r.status === 404) return json({ contenu: null, sha: null });
  if (!r.ok) return json({ erreur: `GitHub a répondu ${r.status}` }, 502);
  const d = await r.json();
  return json({ contenu: depuisBase64(d.content || ""), sha: d.sha });
}

export async function onRequestPut({ request, env }) {
  // En-tête maison et même origine : un autre site ne peut pas déclencher une écriture
  const origine = request.headers.get("origin");
  if (request.headers.get("x-holein1") !== "1" || (origine && origine !== new URL(request.url).origin)) {
    return json({ erreur: "requête refusée" }, 403);
  }
  const corps = await request.json().catch(() => null);
  if (!corps || !FICHIERS.has(corps.nom) || typeof corps.contenu !== "string") return json({ erreur: "requête invalide" }, 400);
  if (corps.contenu.length > TAILLE_MAX) return json({ erreur: "fichier trop gros" }, 413);
  if (corps.nom.endsWith(".json")) {
    try { JSON.parse(corps.contenu); } catch { return json({ erreur: "JSON invalide" }, 400); }
  }
  const envoi = { message: `Site : ${corps.nom} mis à jour`, content: versBase64(corps.contenu) };
  if (corps.sha) envoi.sha = corps.sha;
  const r = await fetch(adresse(env, corps.nom), { method: "PUT", headers: entetes(env), body: JSON.stringify(envoi) });
  if (r.status === 409 || r.status === 422) return json({ erreur: "le fichier a changé entre-temps" }, 409);
  if (!r.ok) return json({ erreur: `GitHub a répondu ${r.status}` }, 502);
  const d = await r.json();
  return json({ sha: d.content.sha });
}
