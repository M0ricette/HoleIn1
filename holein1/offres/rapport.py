"""Récap Markdown des offres du jour, lisible sur GitHub en attendant la page privée."""
from __future__ import annotations

MAX_NOUVELLES = 25

NOMS = {"wttj": "Welcome to the Jungle", "apec": "APEC", "csp": "Choisir le service public",
        "emploi_territorial": "Emploi Territorial", "hellowork": "HelloWork",
        "francetravail": "France Travail", "talent": "Talent.com"}


def _ligne(o: dict) -> str:
    infos = " · ".join(filter(None, [o.get("entreprise"), o.get("lieu"), o.get("contrat"), o.get("salaire")]))
    raisons = ", ".join(o.get("raisons") or [])
    return f"- **{o['score']}** · [{o['titre']}]({o['url']})  \n  {infos}  \n  _{raisons}_ · {NOMS.get(o['source'], o['source'])}"


def rapport_markdown(donnees: dict) -> str:
    offres = donnees["offres"]
    nouvelles = [o for o in offres if o.get("nouvelle")]
    deja = [o for o in offres if not o.get("nouvelle")]
    out = [f"## Offres du {donnees['jour']}", ""]
    out.append(f"{len(nouvelles)} nouvelle(s) offre(s) au-dessus du seuil, {len(deja)} déjà vue(s) et toujours en ligne.")
    out.append("")
    if nouvelles:
        out += ["### Nouvelles", ""] + [_ligne(o) for o in nouvelles[:MAX_NOUVELLES]] + [""]
        if len(nouvelles) > MAX_NOUVELLES:
            out += [f"<details><summary>{len(nouvelles) - MAX_NOUVELLES} autres nouveautés</summary>", ""]
            out += [_ligne(o) for o in nouvelles[MAX_NOUVELLES:]] + ["", "</details>", ""]
    if deja:
        out += ["<details><summary>Déjà vues</summary>", ""] + [_ligne(o) for o in deja[:30]] + ["", "</details>", ""]
    out += ["### État des sources", "", "| Source | Offres lues | Pertinentes sur le titre | Fiches lues | Erreurs |",
            "|---|---|---|---|---|"]
    for nom, b in donnees["bilan"].items():
        out.append(f"| {NOMS.get(nom, nom)} | {b['vues']} | {b['candidates']} | {b['details']} | {len(b['erreurs'])} |")
    erreurs = [(n, e) for n, b in donnees["bilan"].items() for e in b["erreurs"]]
    if erreurs:
        out += ["", "<details><summary>Détail des erreurs</summary>", ""] + [f"- {NOMS.get(n, n)} : {e}" for n, e in erreurs] + ["", "</details>"]
    return "\n".join(out) + "\n"
