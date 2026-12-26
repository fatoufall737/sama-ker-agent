"""Le « monde » de chaque visiteur de la démo : sa boîte Gmail et son agenda, simulés en mémoire.

Pourquoi simuler ? La démo est publique. Si elle utilisait la vraie boîte et le vrai agenda
de l'agence, n'importe quel visiteur pourrait faire envoyer des e-mails ou remplir l'agenda.
Ici :
- chaque visiteur reçoit SA boîte et SON agenda, que personne d'autre ne voit ;
- ils imitent exactement les appels de l'API Google utilisés par agent/outils_gmail.py et
  agent/outils_agenda.py : c'est donc le vrai code de l'agent qui tourne dessus ;
- seuls le catalogue (serveur MCP) et le modèle (Gemini) sont réels.
"""

import base64
import email
import uuid
from datetime import datetime, timedelta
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


def _encoder(texte: str) -> str:
    return base64.urlsafe_b64encode(texte.encode("utf-8")).decode()


def _decoder(donnees: str) -> str:
    return base64.urlsafe_b64decode(donnees + "=" * (-len(donnees) % 4)).decode("utf-8", errors="replace")


# ---------------------------------------------------------------- Gmail

class BoiteSimulee:
    """Une boîte Gmail en mémoire : messages, fils, libellés et brouillons."""

    ADRESSE_AGENCE = "Sama Kër Immobilier <agence@demo.samaker>"

    def __init__(self, libelles_de_suivi: dict[str, str] | None = None):
        # Les libellés « Sama Kër/… » ont les mêmes identifiants dans toutes les boîtes simulées.
        self.libelles = [{"id": "INBOX", "name": "INBOX"}] + [
            {"id": f"Label_{cle}", "name": nom} for cle, nom in (libelles_de_suivi or {}).items()]
        self.boite: dict[str, dict] = {}       # identifiant -> message
        self.brouillons: dict[str, dict] = {}  # identifiant -> brouillon
        self.ordre = 0

    def _id(self, prefixe: str) -> str:
        return f"{prefixe}{uuid.uuid4().hex[:10]}"

    def _message(self, identifiant: str, fil_id: str, expediteur: str, destinataire: str, sujet: str,
                 texte: str, envoye: bool, en_reponse_a: str = "") -> dict:
        self.ordre += 1
        entetes = [
            {"name": "From", "value": expediteur},
            {"name": "To", "value": destinataire},
            {"name": "Subject", "value": sujet},
            {"name": "Message-ID", "value": f"<{identifiant}@demo.samaker>"},
            {"name": "Date", "value": datetime.now().strftime("%a, %d %b %Y %H:%M:%S +0000")},
        ]
        if en_reponse_a:
            entetes.append({"name": "In-Reply-To", "value": en_reponse_a})
        message = {
            "id": identifiant, "threadId": fil_id, "ordre": self.ordre,
            "labelIds": ["SENT"] if envoye else ["INBOX", "UNREAD"],
            "payload": {"mimeType": "text/plain", "headers": entetes, "body": {"data": _encoder(texte)}},
        }
        self.boite[identifiant] = message
        return message

    def recevoir(self, expediteur: str, sujet: str, texte: str, fil_id: str | None = None) -> dict:
        """Un e-mail de client arrive dans la boîte (nouveau fil, ou réponse dans un fil)."""
        identifiant = self._id("m")
        return self._message(identifiant, fil_id or identifiant, expediteur, self.ADRESSE_AGENCE,
                             sujet, texte, envoye=False)

    def fils(self) -> list[dict]:
        """Les conversations, les plus récentes d'abord, pour l'interface."""
        par_fil: dict[str, list[dict]] = {}
        for message in sorted(self.boite.values(), key=lambda m: m["ordre"]):
            par_fil.setdefault(message["threadId"], []).append(message)
        resultat = []
        for fil_id, messages in par_fil.items():
            resultat.append({
                "fil_id": fil_id,
                "sujet": _entete(messages[0], "subject"),
                "messages": [{
                    "id": m["id"],
                    "auteur": "agence" if "SENT" in m["labelIds"] else "client",
                    "de": _entete(m, "from"),
                    "texte": _decoder(m["payload"]["body"]["data"]),
                    "etat": self.etat(m),
                } for m in messages],
            })
        return sorted(resultat, key=lambda f: -max(self.boite[m["id"]]["ordre"] for m in f["messages"]))

    def etat(self, message: dict) -> str:
        noms = {l["id"]: l["name"] for l in self.libelles}
        for identifiant in message["labelIds"]:
            nom = noms.get(identifiant, "")
            if nom.startswith("Sama Kër/"):
                return nom.removeprefix("Sama Kër/")
        return ""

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


def _entete(message: dict, nom: str) -> str:
    for entete in message["payload"]["headers"]:
        if entete["name"].lower() == nom:
            return entete["value"]
    return ""


class _Libelles:
    def __init__(self, b):
        self.b = b

    def list(self, userId):
        return Requete(lambda: {"labels": list(self.b.libelles)})

    def create(self, userId, body):
        def creer():
            libelle = {"id": self.b._id("Label_"), "name": body["name"]}
            self.b.libelles.append(libelle)
            return libelle
        return Requete(creer)


class _Messages:
    def __init__(self, b):
        self.b = b

    def list(self, userId, q="", maxResults=50):
        return Requete(lambda: {"messages": [{"id": i} for i, m in self.b.boite.items() if "INBOX" in m["labelIds"]]})

    def get(self, userId, id, format="full"):
        def lire():
            if id not in self.b.boite:
                raise ErreurHttp(404)
            return self.b.boite[id]
        return Requete(lire)

    def modify(self, userId, id, body):
        def modifier():
            message = self.b.boite[id]
            garde = [l for l in message["labelIds"] if l not in body.get("removeLabelIds", [])]
            message["labelIds"] = garde + [l for l in body.get("addLabelIds", []) if l not in garde]
            return message
        return Requete(modifier)


class _Fils:
    def __init__(self, b):
        self.b = b

    def get(self, userId, id, format="full"):
        def lire():
            messages = [m for m in self.b.boite.values() if m["threadId"] == id]
            return {"id": id, "messages": sorted(messages, key=lambda m: m["ordre"])}
        return Requete(lire)


class _Brouillons:
    def __init__(self, b):
        self.b = b

    def create(self, userId, body):
        def creer():
            lu = email.message_from_bytes(base64.urlsafe_b64decode(body["message"]["raw"]), policy=policy.default)
            identifiant = self.b._id("brouillon")
            self.b.brouillons[identifiant] = {
                "fil_id": body["message"]["threadId"],
                "destinataire": str(lu["To"]),
                "sujet": str(lu["Subject"]),
                "en_reponse_a": str(lu["In-Reply-To"] or ""),
                "texte": lu.get_content().rstrip("\n"),
            }
            return {"id": identifiant}
        return Requete(creer)

    def send(self, userId, body):
        def envoyer():
            brouillon = self.b.brouillons.pop(body["id"])
            identifiant = self.b._id("envoi")
            self.b._message(identifiant, brouillon["fil_id"], self.b.ADRESSE_AGENCE, brouillon["destinataire"],
                            brouillon["sujet"], brouillon["texte"], envoye=True,
                            en_reponse_a=brouillon["en_reponse_a"])
            return {"id": identifiant}
        return Requete(envoyer)

    def delete(self, userId, id):
        return Requete(lambda: self.b.brouillons.pop(id, None) and "")


# ---------------------------------------------------------------- Google Agenda

class AgendaSimule:
    """Les agendas des trois conseillers, en mémoire, avec quelques visites déjà prévues."""

    def __init__(self, conseillers: list[dict], fuseau, maintenant: datetime):
        self.conseillers = conseillers
        self.evenements: dict[tuple[str, str], dict] = {}
        self._visites_de_depart(fuseau, maintenant)

    def _visites_de_depart(self, fuseau, maintenant: datetime):
        """Un agenda vide ne montrerait rien : on y met trois visites le prochain jour ouvré."""
        jour = maintenant.date() + timedelta(days=1)
        while jour.weekday() == 6:  # pas le dimanche
            jour += timedelta(days=1)
        exemples = [(0, "09:45", "SK-012", "Ousmane Sy"), (1, "11:15", "SK-021", "Coumba Ndiaye"),
                    (2, "15:00", "SK-027", "Babacar Fall")]
        for rang, heure, bien, client in exemples:
            conseiller = self.conseillers[rang % len(self.conseillers)]
            debut = datetime.combine(jour, datetime.strptime(heure, "%H:%M").time(), fuseau)
            identifiant = f"depart{rang}"
            self.evenements[(conseiller["agenda_id"], identifiant)] = {
                "id": identifiant, "status": "confirmed", "summary": f"Visite {bien} · {client}",
                "location": "", "start": {"dateTime": debut.isoformat()},
                "end": {"dateTime": (debut + timedelta(minutes=45)).isoformat()},
                "extendedProperties": {"private": {"reference_bien": bien, "client": client}},
            }

    def visites(self) -> list[dict]:
        """Toutes les visites à venir, triées, pour l'interface."""
        noms = {c["agenda_id"]: c["nom"] for c in self.conseillers}
        resultat = []
        for (agenda, _), e in self.evenements.items():
            if e.get("status") == "cancelled":
                continue
            prive = e.get("extendedProperties", {}).get("private", {})
            resultat.append({
                "id": e["id"], "conseiller": noms.get(agenda, "?"), "debut": e["start"]["dateTime"][:16],
                "reference_bien": prive.get("reference_bien", ""), "client": prive.get("client", ""),
                "adresse": e.get("location", ""), "nouvelle": not e["id"].startswith("depart"),
            })
        return sorted(resultat, key=lambda v: v["debut"])

    # --- imitation de l'API : service.events()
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
        def inserer():
            cle = (calendarId, body["id"])
            if cle in self.evenements:
                raise ErreurHttp(409)  # même identifiant : Google refuse le doublon
            evenement = {**body, "status": "confirmed"}
            self.evenements[cle] = evenement
            return evenement
        return Requete(inserer)

    def update(self, calendarId, eventId, body):
        def modifier():
            self.evenements[(calendarId, eventId)] = {**body, "id": eventId}
            return self.evenements[(calendarId, eventId)]
        return Requete(modifier)

    def delete(self, calendarId, eventId):
        def supprimer():
            evenement = self.evenements.get((calendarId, eventId))
            if not evenement or evenement.get("status") == "cancelled":
                raise ErreurHttp(410)
            evenement["status"] = "cancelled"
            return ""
        return Requete(supprimer)