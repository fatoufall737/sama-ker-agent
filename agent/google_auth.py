"""Connexion OAuth aux services Google du compte de test de l'agence.

- credentials.json : identifiants du client OAuth (téléchargés sur Google Cloud), jamais sur GitHub ;
- token_agenda.json : jeton d'accès à l'agenda, créé à la première autorisation, jamais sur GitHub ;
- token_gmail.json : jeton d'accès à la boîte mail, créé à la première autorisation, jamais sur GitHub.

Portées minimales, une par service et un jeton par service :
- agenda : calendar.app.created. L'agent ne peut gérer QUE les agendas qu'il a créés
  lui-même (ceux des trois conseillers), et aucun autre agenda du compte ;
- Gmail : gmail.modify. C'est la plus petite portée qui permet à la fois de lire les e-mails,
  de poser des libellés, de créer des brouillons et de les envoyer ; elle interdit la
  suppression définitive. L'envoi reste soumis à la validation d'un humain dans le code.
"""

from pathlib import Path

import httplib2
from google.auth.transport.requests import Request
from google_auth_httplib2 import AuthorizedHttp
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

RACINE = Path(__file__).resolve().parent.parent
FICHIER_CLIENT = RACINE / "credentials.json"

PORTEES_AGENDA = ["https://www.googleapis.com/auth/calendar.app.created"]
JETON_AGENDA = RACINE / "token_agenda.json"

PORTEES_GMAIL = ["https://www.googleapis.com/auth/gmail.modify"]
JETON_GMAIL = RACINE / "token_gmail.json"


def identifiants(portees: list[str], fichier_jeton: Path) -> Credentials:
    """Renvoie des identifiants valides : jeton enregistré, rafraîchi, ou nouvelle autorisation."""
    jeton = None
    if fichier_jeton.exists():
        jeton = Credentials.from_authorized_user_file(str(fichier_jeton), portees)

    if jeton and jeton.valid:
        return jeton

    if jeton and jeton.expired and jeton.refresh_token:
        try:
            jeton.refresh(Request())
            fichier_jeton.write_text(jeton.to_json(), encoding="utf-8")
            return jeton
        except Exception:
            jeton = None  # jeton révoqué ou périmé : on redemande l'autorisation

    if not FICHIER_CLIENT.exists():
        raise FileNotFoundError(
            "credentials.json est introuvable à la racine du projet : "
            "téléchargez le JSON du client OAuth sur Google Cloud."
        )

    print("Une page Google va s'ouvrir : connectez-vous avec le compte de test de l'agence.")
    flux = InstalledAppFlow.from_client_secrets_file(str(FICHIER_CLIENT), portees)
    jeton = flux.run_local_server(port=0, prompt="consent")
    fichier_jeton.write_text(jeton.to_json(), encoding="utf-8")
    return jeton


DELAI_MAX = 30  # secondes : au-delà, une requête sans réponse échoue au lieu de bloquer


def service_agenda():
    """Client de l'API Google Calendar, avec la portée minimale et un délai maximal."""
    connexion = AuthorizedHttp(identifiants(PORTEES_AGENDA, JETON_AGENDA),
                               http=httplib2.Http(timeout=DELAI_MAX))
    return build("calendar", "v3", http=connexion, cache_discovery=False)


def service_gmail():
    """Client de l'API Gmail, avec la portée minimale et un délai maximal."""
    connexion = AuthorizedHttp(identifiants(PORTEES_GMAIL, JETON_GMAIL),
                               http=httplib2.Http(timeout=DELAI_MAX))
    return build("gmail", "v1", http=connexion, cache_discovery=False)