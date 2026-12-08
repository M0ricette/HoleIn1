// Garde du site : tout passe par ici, pages, données et API. Sans session valide, seule la page
// de connexion répond. La session est un cookie signé (HMAC), valable 30 jours.
const COOKIE = "holein1";
const DUREE = 30 * 24 * 3600;
const enc = new TextEncoder();

const CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; " +
  "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'";
const CSP_CONNEXION = "default-src 'none'; style-src 'unsafe-inline'; font-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'";

async function hmac(cle, message) {
  const k = await crypto.subtle.importKey("raw", enc.encode(cle), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(message)));
}
const hex = (o) => [...o].map((x) => x.toString(16).padStart(2, "0")).join("");

function egal(a, b) {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a[i] ^ b[i];
  return r === 0;
}

async function signature(env, exp) {
  // La clé de session dérive du mot de passe : changer le mot de passe ferme toutes les sessions
  const cle = hex(await hmac(env.SITE_PASSWORD, "holein1-session"));
  return hex(await hmac(cle, String(exp)));
}

async function sessionValide(env, valeur) {
  const [exp, sig] = (valeur || "").split(".");
  if (!exp || !sig || !/^\d+$/.test(exp) || Number(exp) < Date.now() / 1000) return false;
  return egal(enc.encode(await signature(env, exp)), enc.encode(sig));
}

async function motDePasseCorrect(env, propose) {
  // Comparaison de deux empreintes de même longueur, en temps constant
  const a = await hmac("holein1-mdp", propose || "");
  const b = await hmac("holein1-mdp", env.SITE_PASSWORD);
  return egal(a, b);
}

function lireCookie(request) {
  const m = (request.headers.get("cookie") || "").match(new RegExp(`(?:^|;\\s*)${COOKIE}=([^;]+)`));
  return m ? m[1] : null;
}

function avecEntetes(reponse, csp = CSP) {
  const r = new Response(reponse.body, reponse);
  r.headers.set("Content-Security-Policy", csp);
  r.headers.set("X-Content-Type-Options", "nosniff");
  r.headers.set("Referrer-Policy", "no-referrer");
  r.headers.set("X-Frame-Options", "DENY");
  r.headers.set("Cache-Control", "no-store");
  r.headers.set("X-Robots-Tag", "noindex, nofollow");
  return r;
}

function pageConnexion(erreur = "", statut = 200) {
  const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>HoleIn1</title>
<style>
@font-face{font-family:Schibsted;src:url(/fonts/schibsted.woff2) format("woff2-variations");font-weight:400 900}
body{margin:0;min-height:100vh;display:grid;place-items:center;font-family:Schibsted,system-ui,sans-serif;background:#16213a;color:#e8ecf4;-webkit-font-smoothing:antialiased}
form{width:min(340px,86vw)}
.marque{display:flex;align-items:center;gap:10px;font-weight:700;font-size:1.25rem;color:#fff;margin:0 0 6px}
.balle{width:30px;height:30px;border-radius:50%;background:#ffc233;color:#16213a;display:grid;place-items:center;font-size:.875rem;font-weight:800}
.sous{margin:0 0 24px;color:#a3aec6}
input{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid #2f3d5e;border-radius:7px;font:inherit;font-size:1rem;background:#1f2b48;color:#fff}
input:focus{outline:2px solid #ffc233;outline-offset:2px}
button{margin-top:10px;width:100%;padding:10px;border:0;border-radius:7px;background:#ffc233;color:#16213a;font:inherit;font-weight:650;font-size:1rem;cursor:pointer;transition:transform 160ms cubic-bezier(.23,1,.32,1)}
button:active{transform:scale(.97)}
p.erreur{color:#ff9b9b;margin:12px 0 0}
</style></head><body><form method="post" action="/connexion">
<h1 class="marque"><span class="balle">1</span>HoleIn1</h1><p class="sous">Le récap du matin de Simon.</p><input type="password" name="mot_de_passe" placeholder="Mot de passe" autocomplete="current-password" autofocus required>
<button>Entrer</button>${erreur ? `<p class="erreur">${erreur}</p>` : ""}</form></body></html>`;
  return avecEntetes(new Response(html, { status: statut, headers: { "content-type": "text/html; charset=utf-8" } }), CSP_CONNEXION);
}

export async function onRequest(context) {
  const { request, env, next } = context;
  const url = new URL(request.url);

  if (!env.SITE_PASSWORD || env.SITE_PASSWORD.length < 12) {
    return avecEntetes(new Response("Site non configuré : mot de passe absent ou trop court.", { status: 503 }));
  }

  if (url.pathname === "/connexion" && request.method === "POST") {
    const form = await request.formData().catch(() => null);
    if (form && await motDePasseCorrect(env, String(form.get("mot_de_passe") || ""))) {
      const exp = Math.floor(Date.now() / 1000) + DUREE;
      return avecEntetes(new Response(null, { status: 303, headers: {
        location: "/",
        "set-cookie": `${COOKIE}=${exp}.${await signature(env, exp)}; Path=/; Max-Age=${DUREE}; HttpOnly; Secure; SameSite=Strict`,
      } }));
    }
    await new Promise((r) => setTimeout(r, 1200)); // freine les essais en série
    return pageConnexion("Mot de passe incorrect.", 401);
  }

  if (url.pathname === "/deconnexion") {
    return avecEntetes(new Response(null, { status: 303, headers: {
      location: "/", "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict`,
    } }));
  }

  // Les polices sont publiques (licence libre) : la page de connexion s'en sert
  if (url.pathname.startsWith("/fonts/") && request.method === "GET") return next();

  if (!(await sessionValide(env, lireCookie(request)))) {
    if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/data/")) {
      return avecEntetes(new Response(JSON.stringify({ erreur: "non connecté" }), { status: 401,
        headers: { "content-type": "application/json" } }));
    }
    return pageConnexion();
  }
  return avecEntetes(await next());
}
