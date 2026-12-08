"""Veille cyber du matin.

    python -m holein1.veille --sortie donnees

Lit les flux de veille depuis le passage précédent, fait choisir les sujets du jour et rédiger le
topo d'entretien par Claude, et ajoute les alertes du CERT-FR et les failles exploitées du catalogue
CISA.

Sorties, dans le repo de données :
    veille/AAAA-MM-JJ.json et .md   veille du jour
    veille/dernier.md               dernière veille
    veille/topos.json               tous les topos, pour réviser avant un entretien
    veille/etat.json                date du dernier passage et sujets déjà pris pour le topo
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from holein1.offres.http import nouvelle_session
from holein1.veille import flux, rapport
from holein1.veille.synthese import regrouper, synthetiser

log = logging.getLogger("holein1.veille")
MEMOIRE_TOPOS = 10  # sujets de topo récents rappelés au modèle pour éviter les redites


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sortie", default="donnees")
    ap.add_argument("--heures", type=int, default=30, help="fenêtre du premier passage, en heures")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    dossier = Path(args.sortie) / "veille"
    dossier.mkdir(parents=True, exist_ok=True)
    f_etat = dossier / "etat.json"
    etat = json.loads(f_etat.read_text(encoding="utf-8")) if f_etat.exists() else {"dernier_passage": None, "topos": []}
    maintenant = datetime.now(timezone.utc)
    # Six heures de recouvrement avec le passage précédent, au plus trois jours en arrière
    depuis = datetime.fromisoformat(etat["dernier_passage"]) - timedelta(hours=6) if etat["dernier_passage"] \
        else maintenant - timedelta(hours=args.heures)
    depuis = max(depuis, maintenant - timedelta(days=3))

    session = nouvelle_session()
    articles, bilan = flux.lire(session, depuis)
    try:
        failles = flux.failles_exploitees(session, depuis.date())
        bilan["CISA KEV"] = {"lus": len(failles), "recents": len(failles), "erreur": None}
    except Exception as e:
        failles = []
        bilan["CISA KEV"] = {"lus": 0, "recents": 0, "erreur": e.__class__.__name__}

    alertes = [{"titre": a.titre, "lien": a.lien, "date": a.date} for a in articles if a.categorie == "alerte"]
    groupes = regrouper([a for a in articles if a.categorie != "alerte"])
    synthese, modele = synthetiser(groupes, etat["topos"][-MEMOIRE_TOPOS:])

    jour = datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()
    d = {"jour": jour, "depuis": depuis.isoformat(), "modele": modele, **synthese,
         "alertes_certfr": alertes, "failles_exploitees": failles, "bilan": bilan}
    (dossier / f"{jour}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    md = rapport.rapport_markdown(d)
    (dossier / f"{jour}.md").write_text(md, encoding="utf-8")
    (dossier / "dernier.md").write_text(md, encoding="utf-8")

    if d["topo"]:
        f_topos = dossier / "topos.json"
        topos = json.loads(f_topos.read_text(encoding="utf-8")) if f_topos.exists() else []
        topos = [t for t in topos if t.get("jour") != jour] + [{"jour": jour, **d["topo"]}]
        f_topos.write_text(json.dumps(topos, ensure_ascii=False, indent=1), encoding="utf-8")
        etat["topos"] = (etat["topos"] + [d["topo"]["titre"]])[-MEMOIRE_TOPOS:]
    etat["dernier_passage"] = maintenant.isoformat()
    f_etat.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")

    log.info("%d articles récents en %d sujets possibles ; %d retenus, topo %s, %d failles CISA", len(articles),
             len(groupes), len(d["sujets"]), "rédigé" if d["topo"] else "absent", len(failles))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(rapport.resume_public(d))
    return 0 if articles else 1


if __name__ == "__main__":
    sys.exit(main())
