"""Lecture de Gmail par IMAP, strictement en lecture seule.

La boîte est ouverte avec EXAMINE et les mails lus avec BODY.PEEK : rien n'est marqué comme lu,
déplacé ni supprimé. L'accès passe par un mot de passe d'application Gmail, révocable à tout moment.
"""
from __future__ import annotations

import imaplib
import re
from datetime import date

from holein1.mails.message import Mail, depuis_octets

SERVEUR = "imap.gmail.com"
TAILLE_LOT = 25


def _date_gmail(d: date) -> str:
    return d.strftime("%Y/%m/%d")


class BoiteGmail:
    def __init__(self, utilisateur: str, mot_de_passe: str):
        self.utilisateur, self.mot_de_passe = utilisateur, mot_de_passe
        self.cnx: imaplib.IMAP4_SSL | None = None

    def __enter__(self):
        self.cnx = imaplib.IMAP4_SSL(SERVEUR)
        self.cnx.login(self.utilisateur, self.mot_de_passe)
        statut, _ = self.cnx.select("INBOX", readonly=True)  # EXAMINE
        if statut != "OK":
            raise RuntimeError("Impossible d'ouvrir la boîte de réception")
        return self

    def __exit__(self, *exc):
        try:
            self.cnx.logout()
        except Exception:
            pass

    def chercher(self, requete_gmail: str) -> list[bytes]:
        """UID des mails correspondant à une recherche au format Gmail (X-GM-RAW)."""
        echappee = requete_gmail.replace("\\", "\\\\").replace('"', '\\"')
        statut, donnees = self.cnx.uid("SEARCH", None, "X-GM-RAW", f'"{echappee}"')
        if statut != "OK" or not donnees or not donnees[0]:
            return []
        return donnees[0].split()

    def lire(self, uids: list[bytes], maximum: int = 200) -> list[Mail]:
        mails = []
        uids = uids[-maximum:]  # les plus récents
        for i in range(0, len(uids), TAILLE_LOT):
            lot = b",".join(uids[i:i + TAILLE_LOT]).decode()
            statut, reponse = self.cnx.uid("FETCH", lot, "(X-GM-THRID BODY.PEEK[])")
            if statut != "OK":
                continue
            for element in reponse:
                if not isinstance(element, tuple):
                    continue
                entete, brut = element
                m = re.search(rb"X-GM-THRID (\d+)", entete)
                mails.append(depuis_octets(brut, m.group(1).decode() if m else None))
        return mails


def requetes(depuis: date) -> dict[str, str]:
    """Deux recherches : les alertes emploi, et tout le reste sauf promotions, réseaux sociaux et envoyés."""
    apres = f"after:{_date_gmail(depuis)}"
    alertes = "from:(jobalerts-noreply@linkedin.com OR jobs-noreply@linkedin.com OR jobalert.indeed.com)"
    return {
        "alertes": f"{apres} {alertes}",
        "courrier": f"{apres} -{alertes} -category:promotions -category:social -from:me",
    }
