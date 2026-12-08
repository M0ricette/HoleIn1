"""Un mail lu dans Gmail, réduit à ce dont le tri a besoin."""
from __future__ import annotations

import email
import hashlib
from dataclasses import dataclass, field
from email import policy
from email.utils import parseaddr, parsedate_to_datetime

from holein1.offres.texte import html_vers_texte


@dataclass
class Mail:
    message_id: str
    expediteur: str  # adresse, en minuscules
    nom_expediteur: str
    sujet: str
    date: str  # ISO 8601
    texte: str
    html: str = ""
    fil_gmail: str | None = None  # X-GM-THRID, pour le lien direct vers Gmail
    en_masse: bool = False  # lettre d'information ou notification automatique
    # Rempli par le classement
    tri: dict = field(default_factory=dict)

    @property
    def cle(self) -> str:
        """Empreinte du Message-ID : permet de reconnaître un mail déjà traité sans en garder le contenu."""
        return hashlib.sha256(self.message_id.encode()).hexdigest()[:20]

    @property
    def domaine(self) -> str:
        return self.expediteur.rsplit("@", 1)[-1]

    @property
    def lien(self) -> str | None:
        if self.fil_gmail:
            return f"https://mail.google.com/mail/u/0/#all/{int(self.fil_gmail):x}"
        return None

    def vers_dict(self, avec_contenu: bool = False) -> dict:
        d = {"cle": self.cle, "expediteur": self.expediteur, "nom_expediteur": self.nom_expediteur,
             "sujet": self.sujet, "date": self.date, "lien": self.lien, "tri": self.tri}
        if avec_contenu:
            d["extrait"] = self.texte[:500]
        return d


def _corps(msg) -> tuple[str, str]:
    texte, html = "", ""
    for partie in msg.walk() if msg.is_multipart() else [msg]:
        if partie.get_content_disposition() == "attachment":
            continue
        type_ = partie.get_content_type()
        try:
            contenu = partie.get_content()
        except (LookupError, ValueError):
            charge = partie.get_payload(decode=True) or b""
            contenu = charge.decode("utf-8", errors="replace")
        if type_ == "text/plain" and not texte:
            texte = contenu
        elif type_ == "text/html" and not html:
            html = contenu
    if not texte and html:
        texte = html_vers_texte(html)
    return texte.strip(), html


def depuis_octets(brut: bytes, fil_gmail: str | None = None) -> Mail:
    msg = email.message_from_bytes(brut, policy=policy.default)
    nom, adresse = parseaddr(str(msg.get("From", "")))
    try:
        date = parsedate_to_datetime(str(msg.get("Date"))).isoformat()
    except (TypeError, ValueError):
        date = ""
    texte, html = _corps(msg)
    message_id = str(msg.get("Message-ID") or "").strip() or hashlib.sha256(brut[:2000]).hexdigest()
    en_masse = bool(msg.get("List-Unsubscribe") or msg.get("List-Id")) or str(msg.get("Precedence", "")).lower() in ("bulk", "list")
    return Mail(message_id=message_id, expediteur=adresse.lower(), nom_expediteur=nom, sujet=str(msg.get("Subject", "")).strip(),
                date=date, texte=texte, html=html, fil_gmail=fil_gmail, en_masse=en_masse)
