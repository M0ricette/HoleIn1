"""Recherche d'offres du matin.

    python -m holein1.offres                 # toutes les sources
    python -m holein1.offres --sources wttj,csp --max-details 10
    python -m holein1.offres --essai         # n'enregistre rien en base

Sorties dans donnees/ : offres.db (mémoire), offres/AAAA-MM-JJ.json et offres/AAAA-MM-JJ.md.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from holein1 import candidatures
from holein1.offres.http import nouvelle_session, pause
from holein1.offres.modele import Offre
from holein1.offres.rapport import rapport_markdown, resume_public
from holein1.offres.scoring import charger_profil, pertinente_sur_titre, scorer, RACINE
from holein1.offres.sources import toutes_les_sources
from holein1.offres.stockage import Stockage
from holein1.offres.texte import normaliser

log = logging.getLogger("holein1.offres")

# Types de contrat venant du JSON-LD ou des sites, ramenés aux libellés du profil
CONTRATS = {
    "full time": None, "temps plein": None, "other": None, "part time": "Temps partiel",
    "intern": "Stage", "internship": "Stage", "temporary": "CDD", "contractor": "Freelance",
    "profession liberale": "Freelance", "contrat a duree indeterminee": "CDI",
    "contrat a duree determinee": "CDD", "volunteer": "Bénévolat",
}


def contrat_normalise(contrat: str | None) -> str | None:
    if not contrat:
        return None
    cle = normaliser(contrat).replace("_", " ").replace("-", " ")
    return CONTRATS[cle] if cle in CONTRATS else contrat


def marquer_deja_postule(o: Offre, suivi) -> None:
    c = suivi.pour_offre(o.titre, o.entreprise, o.url, o.source_id) if suivi else None
    if c:
        o.deja_postule = c.date or "date inconnue"
        o.raisons.append(f"déjà postulé le {o.deja_postule}" + (f", {c.statut.lower()}" if c.statut else ""))


def collecter(sources, profil, session, max_details: int, suivi=None) -> tuple[list[Offre], dict]:
    bilan = {}
    retenues: dict[str, Offre] = {}
    for src in sources:
        debut, vues, erreurs, bloquee = time.time(), {}, [], False
        for requete in profil.requetes:
            if bloquee:
                break
            for page in range(src.pages):
                try:
                    lot = src.lister(session, requete, page)
                except requests.HTTPError as e:
                    code = e.response.status_code if e.response is not None else None
                    if code in (401, 403, 429):  # le site refuse les serveurs GitHub : inutile d'insister
                        erreurs.append(f"accès refusé ({code}), source ignorée pour aujourd'hui")
                        bloquee = True
                        break
                    erreurs.append(f"{requete!r} p{page + 1} : HTTP {code}")
                    break
                except Exception as e:  # une source en panne ne bloque pas les autres
                    erreurs.append(f"{requete!r} p{page + 1} : {e.__class__.__name__} {str(e)[:120]}")
                    break
                for o in lot:
                    o.contrat = contrat_normalise(o.contrat)
                    vues.setdefault(o.source_id, o)
                pause(0.5, 1.2)
                if len(lot) < 10:
                    break
        candidates = [o for o in vues.values() if pertinente_sur_titre(o, profil)]
        details = 0
        for o in candidates:
            if not src.description_dans_liste and details < max_details:
                src.completer(session, o)
                details += 1
                pause()
            scorer(o, profil)
            marquer_deja_postule(o, suivi)
            if o.score >= profil.seuil:
                ancienne = retenues.get(o.cle)
                if not ancienne or o.score > ancienne.score:
                    retenues[o.cle] = o
        bilan[src.nom] = {"vues": len(vues), "candidates": len(candidates), "details": details,
                          "erreurs": erreurs, "duree_s": round(time.time() - debut)}
        log.info("%s : %d vues, %d candidates, %d erreurs", src.nom, len(vues), len(candidates), len(erreurs))
    return sorted(retenues.values(), key=lambda o: (-o.score, o.publiee_le or "")), bilan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", help="liste séparée par des virgules (par défaut : toutes)")
    ap.add_argument("--max-details", type=int, default=40, help="fiches détail téléchargées au plus par source")
    ap.add_argument("--sortie", default=str(RACINE / "donnees"))
    ap.add_argument("--essai", action="store_true", help="n'enregistre rien en base")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    profil = charger_profil()
    sources = toutes_les_sources()
    if args.sources:
        voulues = set(args.sources.split(","))
        sources = [s for s in sources if s.nom in voulues]

    try:
        suivi = candidatures.charger()
    except Exception as e:  # le Sheet est un bonus : la recherche continue sans lui
        log.warning("Google Sheet des candidatures illisible : %s", e.__class__.__name__)
        suivi = None
    if suivi:
        log.info("%d candidatures lues dans le Google Sheet", len(suivi.candidatures))

    offres, bilan = collecter(sources, profil, nouvelle_session(), args.max_details, suivi)

    jour = datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()
    sortie = Path(args.sortie)
    (sortie / "offres").mkdir(parents=True, exist_ok=True)
    nouvelles = set()
    if not args.essai:
        st = Stockage(sortie / "offres.db")
        for o in offres:
            if st.enregistrer(o, jour):
                nouvelles.add(o.cle)
        st.valider()
    else:
        nouvelles = {o.cle for o in offres}

    donnees = {
        "jour": jour,
        "bilan": bilan,
        "offres": [{**o.vers_dict(), "nouvelle": o.cle in nouvelles} for o in offres],
    }
    (sortie / "offres" / f"{jour}.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    md = rapport_markdown(donnees)
    (sortie / "offres" / f"{jour}.md").write_text(md, encoding="utf-8")
    (sortie / "offres" / "dernier.md").write_text(md, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        # Le repo de code est public : le résumé d'exécution ne montre que des chiffres
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(resume_public(donnees))
    log.info("%d offres retenues dont %d nouvelles", len(offres), len(nouvelles))
    toutes_en_panne = bilan and all(b["vues"] == 0 and b["erreurs"] for b in bilan.values())
    return 1 if toutes_en_panne else 0


if __name__ == "__main__":
    sys.exit(main())
