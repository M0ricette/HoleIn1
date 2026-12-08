"""Récap Markdown de la veille, lisible dans le repo de données en attendant la page privée."""
from __future__ import annotations

THEMES = {"attaque": "Attaque", "vulnerabilite": "Vulnérabilité", "fuite": "Fuite de données",
          "menace": "Menace", "reglementation": "Réglementation", "politique": "Politique",
          "outil": "Outil", "autre": "Divers"}


def _liens(liens: list[dict]) -> str:
    return " · ".join(f"[{l['source']}]({l['lien']})" for l in liens)


def rapport_markdown(d: dict) -> str:
    out = [f"## Veille cyber du {d['jour']}", ""]
    topo = d.get("topo")
    if topo:
        out += [f"### Topo d'entretien : {topo['titre']}", "", f"> {topo['texte']}", ""]
        if topo.get("relance"):
            out += [f"**Relance probable.** {topo['relance']}", ""]
        if topo.get("notions"):
            out += [f"**À maîtriser :** {', '.join(topo['notions'])}", ""]
        out += [f"Sources : {_liens(topo['liens'])}", ""]
    if d.get("sujets"):
        out += ["### À retenir", ""]
        for s in d["sujets"]:
            marque = "🔴 " if s["importance"] == 1 else ""
            out.append(f"- {marque}**{s['titre']}** · _{THEMES.get(s['theme'], 'Divers')}_  ")
            if s.get("resume"):
                out.append(f"  {s['resume']}" + (f" {s['pourquoi']}" if s.get("pourquoi") else "") + "  ")
            out.append(f"  {_liens(s['liens'])}")
        out.append("")
    if d.get("alertes_certfr"):
        out += ["### Alertes du CERT-FR", ""] + [f"- [{a['titre']}]({a['lien']})" for a in d["alertes_certfr"]] + [""]
    if d.get("failles_exploitees"):
        out += ["### Failles exploitées ajoutées au catalogue CISA", ""]
        for v in d["failles_exploitees"][:15]:
            rancon = " · utilisée par des rançongiciels" if v["rancongiciel"] else ""
            out.append(f"- **{v['cve']}** · {v['editeur']} {v['produit']} · {v['nom']}{rancon}")
        out.append("")
    if not d.get("modele"):
        out += ["_Synthèse sans Claude aujourd'hui : sujets classés par nombre de médias qui en parlent._", ""]
    out += ["<details><summary>État des sources</summary>", "", "| Source | Articles lus | Récents | Erreur |",
            "|---|---|---|---|"]
    for nom, b in d["bilan"].items():
        out.append(f"| {nom} | {b['lus']} | {b['recents']} | {b['erreur'] or ''} |")
    return "\n".join(out + ["", "</details>"]) + "\n"


def resume_public(d: dict) -> str:
    """Seulement des chiffres, pour la page publique de l'exécution GitHub."""
    en_panne = [n for n, b in d["bilan"].items() if b["erreur"]]
    out = [f"## Veille cyber du {d['jour']}", "",
           f"{sum(b['recents'] for b in d['bilan'].values())} articles récents, {len(d['sujets'])} sujets retenus, "
           f"topo {'rédigé' if d.get('topo') else 'absent'}, {len(d.get('failles_exploitees', []))} faille(s) "
           f"exploitée(s) ajoutée(s) au catalogue CISA.", ""]
    if en_panne:
        out += ["Flux en erreur : " + ", ".join(f"{n} ({d['bilan'][n]['erreur']})" for n in en_panne), ""]
    return "\n".join(out) + "\n"
