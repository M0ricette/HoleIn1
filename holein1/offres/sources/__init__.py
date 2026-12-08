"""Sources d'offres. Chaque source sait lister des offres pour une requête, et compléter
une offre (description complète) quand la liste n'en donne qu'un aperçu.

Logique de collecte adaptée de JobScout (MIT) : https://github.com/latenightsbeats1208-pixel/jobscout
"""
from __future__ import annotations

import requests

from holein1.offres.modele import Offre


class Source:
    nom: str = ""
    # Nombre de pages de résultats lues par requête
    pages: int = 2
    # True si la liste donne déjà la description complète (pas de requête de détail)
    description_dans_liste: bool = False

    def lister(self, session: requests.Session, requete: str, page: int) -> list[Offre]:
        raise NotImplementedError

    def completer(self, session: requests.Session, offre: Offre) -> Offre:
        return offre


def toutes_les_sources() -> list[Source]:
    from holein1.offres.sources.wttj import WTTJ
    from holein1.offres.sources.apec import Apec
    from holein1.offres.sources.csp import ChoisirLeServicePublic
    from holein1.offres.sources.emploi_territorial import EmploiTerritorial
    from holein1.offres.sources.hellowork import HelloWork
    from holein1.offres.sources.francetravail import FranceTravail
    from holein1.offres.sources.talent import Talent
    from holein1.offres.sources.alertes_mail import AlertesMail

    return [AlertesMail(), WTTJ(), Apec(), ChoisirLeServicePublic(), EmploiTerritorial(), HelloWork(),
            FranceTravail(), Talent()]
