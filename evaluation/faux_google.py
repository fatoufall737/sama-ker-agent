"""Une fausse boîte Gmail et un faux Google Agenda, en mémoire, pour l'évaluation (exercice 6).

L'évaluation doit être reproductible par le jury avec une seule commande, sans compte Google :
- la boîte ne contient que les e-mails du jeu de test ; les brouillons restent en mémoire
  et rien n'est jamais envoyé ;
- l'agenda contient des visites fixées à l'avance (pour le cas « créneau déjà pris ») ;
- la date du jour est figée, pour que les créneaux proposés soient toujours les mêmes.

Seuls le catalogue (serveur MCP) et le modèle (Gemini) sont réels.
Ces classes imitent uniquement les appels de l'API Google utilisés par agent/outils_*.py.
"""

import base64
import email
from datetime import datetime
from email import policy


class Requete:
    """Imite une requête de l'API Google : le résultat arrive avec .execute()."""

    def __init__(self, fonction):
        self.fonction = fonction

    def execute(self):
        return self.fonction()


class ErreurHttp(Exception):
    def __init__(self, statut: int):
        super().__init__(f"HTTP {statut}")
        self.resp = type("Reponse", (), {"status": statut})()


# ---------------------------------------------------------------- Gmail

def _encoder(texte: str) -> str:
    return base64.urlsafe_b64encode(texte.encode("utf-8")).decode()


class FauxGmail:
    def __init__(self):
        self.libelles = [{"id": "INBOX", "name": "INBOX"}]
        self.boite = {}  # identifiant -> message
        self.brouillons = {}
        self.compteur = 0

    def _nouvel_id(self, prefixe: str) -> str:
        self.compteur += 1
        return f"{prefixe}{self.compteur}"

    def ajouter(self, identifiant: str, expediteur: str, sujet: str, texte: str,
                fil_id: str | None = None, envoye_par_agence: bool = False):
        """Dépose un e-mail dans la boîte (ou une réponse déjà envoyée par l'agence)."""
        self.boite[identifiant] = {
            "id": identifiant,
            "threadId": fil_id or identifiant,
            "labelIds": ["SENT"] if envoye_par_agence else ["INBOX", "UNREAD"],
            "payload": {
                "mimeType": "text/plain",
                "headers": [
                    {"name": "From", "value": expediteur},
                    {"name": "Subject", "value": sujet},
                    {"name": "Message-ID", "value": f"<{identifiant}@test.samaker>"},
                    {"name": "Date", "value": "Mon, 4 Jan 2027 08:00:00 +0000"},
                ],
                "body": {"data": _encoder(texte)},
            },
        }

    def brouillon_de(self, message_id: str) -> dict | None:
        """Le dernier brouillon répondant à message_id : destinataire et texte."""
        for brouillon in reversed(list(self.brouillons.values())):
            if brouillon["message_id"] == message_id:
                return brouillon
        return None

    # --- imitation de l'API : service.users().labels() / messages() / threads() / drafts()
    def users(self):
        return self

    def labels(self):
        return _Libelles(self)

    def messages(self):
        return _Messages(self)

    def threads(self):
        return _Fils(self)

    def drafts(self):
        return _Brouillons(self)


class _Libelles:
    def __init__(self, g):
        self.g = g

    def list(self, userId):
        return Requete(lambda: {"labels": list(self.g.libelles)})

    def create(self, userId, body):
        def creer():
            libelle = {"id": self.g._nouvel_id("Label_"), "name": body["name"]}
            self.g.libelles.append(libelle)
            return libelle
        return Requete(creer)


class _Messages:
    def __init__(self, g):
        self.g = g

    def list(self, userId, q="", maxResults=50):
        return Requete(lambda: {"messages": [{"id": i} for i, m in self.g.boite.items()
                                             if "INBOX" in m["labelIds"]]})

    def get(self, userId, id, format="full"):
        def lire():
            if id not in self.g.boite:
                raise ErreurHttp(404)
            return self.g.boite[id]
        return Requete(lire)

    def modify(self, userId, id, body):
        def modifier():
            message = self.g.boite[id]
            garde = [l for l in message["labelIds"] if l not in body.get("removeLabelIds", [])]
            message["labelIds"] = garde + [l for l in body.get("addLabelIds", []) if l not in garde]
            return message
        return Requete(modifier)


class _Fils:
    def __init__(self, g):
        self.g = g

    def get(self, userId, id, format="full"):
        return Requete(lambda: {"messages": [m for m in self.g.boite.values() if m["threadId"] == id]})


class _Brouillons:
    def __init__(self, g):
        self.g = g

    def create(self, userId, body):
        def creer():
            brut = base64.urlsafe_b64decode(body["message"]["raw"])
            lu = email.message_from_bytes(brut, policy=policy.default)
            origine = next((m for m in self.g.boite.values()
                            if f"<{m['id']}@test.samaker>" == lu["In-Reply-To"]), None)
            identifiant = self.g._nouvel_id("brouillon")
            self.g.brouillons[identifiant] = {
                "message_id": origine["id"] if origine else None,
                "destinataire": str(lu["To"]),
                "sujet": str(lu["Subject"]),
                "texte": lu.get_content(),
            }
            return {"id": identifiant}
        return Requete(creer)

    def send(self, userId, body):
        raise RuntimeError("L'évaluation n'envoie jamais d'e-mail.")

    def delete(self, userId, id):
        return Requete(lambda: self.g.brouillons.pop(id, None) and "")


# ---------------------------------------------------------------- Google Agenda

class FauxAgenda:
    def __init__(self):
        self.evenements = {}  # (agenda_id, evenement_id) -> événement

    def occuper(self, agenda_id: str, debut: datetime, fin: datetime, titre: str = "Visite déjà prévue"):
        identifiant = f"occupe{len(self.evenements)}"
        self.evenements[(agenda_id, identifiant)] = {
            "id": identifiant, "status": "confirmed", "summary": titre,
            "start": {"dateTime": debut.isoformat()}, "end": {"dateTime": fin.isoformat()},
        }

    def events(self):
        return self

    def list(self, calendarId, timeMin, timeMax, singleEvents=True, orderBy="startTime", pageToken=None):
        def lister():
            debut, fin = datetime.fromisoformat(timeMin), datetime.fromisoformat(timeMax)
            return {"items": [e for (agenda, _), e in self.evenements.items() if agenda == calendarId
                              and datetime.fromisoformat(e["start"]["dateTime"]) < fin
                              and datetime.fromisoformat(e["end"]["dateTime"]) > debut]}
        return Requete(lister)

    def get(self, calendarId, eventId):
        def lire():
            if (calendarId, eventId) not in self.evenements:
                raise ErreurHttp(404)
            return self.evenements[(calendarId, eventId)]
        return Requete(lire)

    def insert(self, calendarId, body):
        raise RuntimeError("L'évaluation n'écrit jamais dans l'agenda.")