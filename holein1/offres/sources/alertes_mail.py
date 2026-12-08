"""Offres venues des mails d'alerte LinkedIn et Indeed, déposées le matin même par le module mails."""
from __future__ import annotations

import json
import os
from pathlib import Path

from holein1.offres.modele import Offre
from holein1.offres.sources import Source

CHAMPS = set(Offre.__dataclass_fields__) - {"score", "raisons"}


class AlertesMail(Source):
    nom = "alertes_mail"
    pages = 1
    description_dans_liste = True

    def __init__(self, chemin: str | Path | None = None):
        self.chemin = Path(chemin or os.environ.get("HOLEIN1_ALERTES", "donnees/mails/alertes.json"))
        self._lu = False

    def lister(self, session, requete, page):
        # Le fichier est lu une seule fois, quelle que soit la requête
        if self._lu or not self.chemin.exists():
            return []
        self._lu = True
        donnees = json.loads(self.chemin.read_text(encoding="utf-8"))
        return [Offre(**{k: v for k, v in o.items() if k in CHAMPS}) for o in donnees.get("offres", [])]
