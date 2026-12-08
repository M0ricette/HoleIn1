"""Session HTTP polie : en-têtes de navigateur, nouvelles tentatives, pauses entre requêtes."""
from __future__ import annotations

import random
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
EN_TETES = {
    "user-agent": UA,
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "accept-language": "fr-FR,fr;q=0.9,en;q=0.6",
}
DELAI = 20  # secondes


def nouvelle_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(EN_TETES)
    retry = Retry(total=2, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset({"GET", "POST"}))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


def pause(min_s: float = 0.8, max_s: float = 1.6) -> None:
    time.sleep(random.uniform(min_s, max_s))


def get_texte(session: requests.Session, url: str, **kw) -> str:
    r = session.get(url, timeout=DELAI, **kw)
    r.raise_for_status()
    return r.text
