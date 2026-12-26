"""Le moteur de la démo : fait tourner le VRAI agent sur le monde simulé de chaque visiteur.

- Chaque visiteur a une Session : sa boîte, son agenda, ses brouillons en attente.
- Une variable de contexte (SESSION) indique aux outils de l'agent quelle boîte et quel agenda
  utiliser. asyncio.to_thread recopie ce contexte : les outils, qui tournent dans des fils
  d'exécution, voient donc toujours la bonne session, même avec plusieurs visiteurs à la fois.
- Chaque événement de la trace (appel au modèle, appel d'outil…) est aussi envoyé à l'interface,
  pour montrer l'agent au travail en direct.
- Les deux validations humaines (envoyer la réponse ; inscrire la visite et envoyer la
  confirmation) sont faites par le visiteur, qui joue le rôle du conseiller.
"""

import asyncio
import contextvars
import json
import sys
import time
import uuid
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "agent"))

import agent  # noqa: E402
import outils_agenda  # noqa: E402
import outils_gmail  # noqa: E402
from simulation import AgendaSimule, BoiteSimulee  # noqa: E402

SESSION: contextvars.ContextVar["Session"] = contextvars.ContextVar("session")
RAPPEL: contextvars.ContextVar = contextvars.ContextVar("rappel", default=None)

# Les outils de l'agent lisent la boîte et l'agenda de la session en cours.
outils_gmail.service = lambda: SESSION.get().boite
outils_agenda.service = lambda: SESSION.get().agenda
outils_agenda.FICHIER_CONSEILLERS = Path(__file__).resolve().parent / "conseillers_demo.json"

# Chaque ligne écrite dans la trace part aussi vers l'interface du visiteur.
_ecrire_trace = agent.Traces.ecrire


def _ecrire_et_diffuser(self, evenement: str, **donnees):
    _ecrire_trace(self, evenement, **donnees)
    rappel = RAPPEL.get()
    if rappel is not None and evenement != "demande":  # la demande est déjà affichée par la page
        rappel(resumer(evenement, donnees))


agent.Traces.ecrire = _ecrire_et_diffuser

ADRESSE_VISITEUR = "visiteur@demo.samaker"
DUREE_SESSION = 2 * 3600  # secondes sans activité avant d'oublier une session
SESSIONS_MAX = 500


class Session:
    def __init__(self):
        self.id = uuid.uuid4().hex
        self.boite = BoiteSimulee(outils_gmail.LIBELLES)
        self.agenda = AgendaSimule(outils_agenda.conseillers(), outils_agenda.FUSEAU, outils_agenda.maintenant())
        self.en_attente: dict[str, dict] = {}  # message_id -> brouillon à valider (et visite prévue)
        self.vu = time.time()


_sessions: dict[str, Session] = {}


def session(identifiant: str | None) -> Session:
    """La session du visiteur ; une nouvelle s'il n'en a pas (ou si elle a expiré)."""
    maintenant = time.time()
    for cle in [c for c, s in _sessions.items() if maintenant - s.vu > DUREE_SESSION]:
        del _sessions[cle]
    if identifiant in _sessions:
        _sessions[identifiant].vu = maintenant
        return _sessions[identifiant]
    if len(_sessions) >= SESSIONS_MAX:
        del _sessions[min(_sessions, key=lambda c: _sessions[c].vu)]
    nouvelle = Session()
    _sessions[nouvelle.id] = nouvelle
    return nouvelle


# ---------------------------------------------------------------- l'agent au travail, en direct

NOMS_OUTILS = {
    "rechercher_biens": "Recherche dans le catalogue",
    "detail_bien": "Fiche d'un bien",
    "creneaux_libres": "Créneaux libres des conseillers",
    "lister_visites": "Visites prévues",
    "preparer_visite": "Préparation de la visite",
    "creer_brouillon": "Rédaction du brouillon",
    "transmettre_conseiller": "Transmission à un conseiller",
}


def _arguments(arguments: dict) -> str:
    return ", ".join(f"{cle} = {valeur}" for cle, valeur in arguments.items()
                     if valeur not in (None, "") and cle not in ("texte_reponse", "message_id"))


def _resultat(outil: str, resultat: dict) -> tuple[str, bool]:
    """Une phrase qui résume le résultat d'un outil, et s'il a réussi."""
    if "erreur" in resultat:
        return resultat["erreur"], False
    if outil == "rechercher_biens":
        biens = resultat.get("biens", [])
        if not biens:
            return "Aucun bien ne correspond.", True
        return f"{len(biens)} bien(s) : " + ", ".join(
            f"{b['reference']} ({b['quartier']}, {b['loyer']:,} F)".replace(",", " ").replace("  ", ", ")
            for b in biens[:5]), True
    if outil == "detail_bien":
        b = resultat.get("bien", {})
        etat = "disponible" if b.get("disponible") else "indisponible"
        return f"{b.get('reference')} : {b.get('adresse', '')}, {etat}.", True
    if outil == "creneaux_libres":
        creneaux = resultat.get("creneaux", [])
        if not creneaux:
            return "Aucun créneau libre sur cette période.", True
        apercu = ", ".join(f"{c['jour']} {c['heure']}" for c in creneaux[:3])
        return f"{len(creneaux)} créneau(x) libre(s), dont {apercu}.", True
    if outil == "preparer_visite":
        return f"Créneau encore libre : {resultat['jour']} à {resultat['heure']} avec {resultat['conseiller']}.", True
    if outil == "creer_brouillon":
        return "Brouillon prêt, en attente de votre validation.", True
    if outil == "transmettre_conseiller":
        return f"Motif : {resultat.get('motif', '')}.", True
    return "Terminé.", True


def resumer(evenement: str, donnees: dict) -> dict:
    """Traduit un événement de la trace en une étape lisible pour l'interface."""
    if evenement == "verification":
        r = donnees.get("resultat", {})
        nombre = r.get("controles", {}).get("nombre_biens", "?")
        return {"type": "verification", "titre": "Catalogue MCP vérifié",
                "detail": f"Serveur joignable, {nombre} biens dans la base." if r.get("ok") else r.get("message", ""),
                "ok": bool(r.get("ok")), "brut": r}
    if evenement == "modele":
        demandes = donnees.get("outils_demandes", [])
        tokens = donnees.get("tokens", {}).get("total_tokens", 0)
        if demandes:
            detail = " ; ".join(f"{NOMS_OUTILS.get(d['outil'], d['outil'])} ({_arguments(d['arguments'])})"
                                for d in demandes)
            titre = f"Gemini décide, étape {donnees.get('etape')}"
        else:
            detail = donnees.get("texte", "")
            titre = "Gemini conclut"
        return {"type": "modele", "titre": titre, "detail": detail, "tokens": tokens, "ok": True,
                "brut": {"outils_demandes": demandes}}
    if evenement == "outil":
        outil = donnees.get("outil", "")
        phrase, ok = _resultat(outil, donnees.get("resultat", {}))
        return {"type": "outil", "outil": outil, "titre": NOMS_OUTILS.get(outil, outil), "detail": phrase,
                "ok": ok, "brut": {"arguments": donnees.get("arguments"), "resultat": donnees.get("resultat")}}
    if evenement == "limite_etapes":
        return {"type": "limite", "titre": "Limite d'étapes atteinte",
                "detail": "L'agent s'arrête et passe la main à un conseiller.", "ok": False}
    if evenement == "reponse":
        return {"type": "fin", "titre": "Traitement terminé",
                "detail": f"{donnees.get('appels_outils')} appel(s) d'outils, {donnees.get('tokens')} tokens, "
                          f"{donnees.get('duree_s')} s.", "ok": True}
    return {"type": evenement, "titre": evenement, "detail": "", "ok": True}


# ---------------------------------------------------------------- traiter un e-mail

async def traiter(s: Session, prenom: str, sujet: str, texte: str, fil_id: str | None, rappel) -> dict:
    """Dépose l'e-mail du visiteur dans sa boîte et le fait traiter par l'agent."""
    SESSION.set(s)
    RAPPEL.set(rappel)
    prenom = " ".join(prenom.split())[:40] or "Visiteur"
    if fil_id:
        if not any(m["threadId"] == fil_id for m in s.boite.boite.values()):
            raise ValueError("Conversation introuvable.")
        premier = min((m for m in s.boite.boite.values() if m["threadId"] == fil_id), key=lambda m: m["ordre"])
        sujet_initial = next(e["value"] for e in premier["payload"]["headers"] if e["name"] == "Subject")
        sujet = sujet_initial if sujet_initial.lower().startswith("re:") else f"Re: {sujet_initial}"
    message = s.boite.recevoir(f"{prenom} <{ADRESSE_VISITEUR}>", sujet.strip()[:120] or "(sans objet)",
                               texte.strip(), fil_id)
    email = outils_gmail._resume(message)
    rappel({"type": "reception", "titre": "E-mail reçu" + (" (suite d'une conversation)" if fil_id else ""),
            "detail": f"De {prenom} : {email['sujet']}", "ok": True})

    resultat = await agent.repondre_async("", email=email)

    actions = resultat["actions_gmail"]
    brouillons = [a for a in actions if a["outil"] == "creer_brouillon"]
    transmis = [a for a in actions if a["outil"] == "transmettre_conseiller"]
    retour = {"message_id": message["id"], "fil_id": message["threadId"], "reponse": resultat["reponse"],
              "mesures": {"outils": resultat["appels_outils"], "tokens": resultat["tokens"],
                          "duree_s": resultat["duree_s"]}}
    if transmis:
        retour.update(decision="transmis", motif=transmis[-1]["arguments"].get("motif", ""))
    elif brouillons:
        brouillon_id = brouillons[-1]["resultat"]["brouillon_id"]
        brouillon = s.boite.brouillons[brouillon_id]
        s.en_attente[message["id"]] = {"brouillon_id": brouillon_id, "visite": resultat["visite_prevue"]}
        retour.update(decision="brouillon", visite=resultat["visite_prevue"], brouillon={
            "destinataire": brouillon["destinataire"], "sujet": brouillon["sujet"], "texte": brouillon["texte"]})
    else:
        retour.update(decision="aucune")
    return retour


async def valider(s: Session, message_id: str, accord: bool) -> dict:
    """La décision du visiteur, dans le rôle du conseiller : c'est le code qui écrit et envoie."""
    SESSION.set(s)
    RAPPEL.set(None)
    attente = s.en_attente.pop(message_id, None)
    if attente is None:
        return {"statut": "inconnu", "message": "Ce brouillon a déjà été traité."}
    if not accord:
        return {"statut": "refuse", "message": "Rien n'est envoyé : le brouillon reste en attente dans la boîte."}

    visite = attente["visite"]
    creee = None
    if visite:
        creation = await asyncio.to_thread(outils_agenda.creer_visite, **visite)
        if not creation.get("ok"):
            await asyncio.to_thread(outils_gmail.supprimer_brouillon, attente["brouillon_id"])
            await asyncio.to_thread(outils_gmail.transmettre_conseiller, message_id, "créneau pris entre-temps")
            return {"statut": "creneau_pris", "message": creation["erreur"]}
        creee = creation["visite"]
    envoi = await asyncio.to_thread(outils_gmail.envoyer_brouillon, attente["brouillon_id"], message_id)
    if not envoi.get("ok"):
        return {"statut": "erreur", "message": envoi["erreur"], "visite": creee}
    return {"statut": "envoye", "visite": creee,
            "message": "Visite inscrite et confirmation envoyée." if creee else "Réponse envoyée."}


def etat(s: Session) -> dict:
    """Ce que l'interface affiche : les conversations et l'agenda du visiteur."""
    return {"fils": s.boite.fils(), "visites": s.agenda.visites(),
            "conseillers": [c["nom"] for c in outils_agenda.conseillers()]}


def catalogue() -> list[dict]:
    """Le catalogue complet, en lecture seule, pour aider le visiteur à écrire ses tests."""
    sys.path.insert(0, str(RACINE / "mcp_server"))
    import catalogue as base
    return base.rechercher_biens().get("biens", []) + [
        base.detail_bien(r)["bien"] for r in ("SK-004", "SK-011", "SK-018")]


def en_json(donnees) -> str:
    return json.dumps(donnees, ensure_ascii=False)