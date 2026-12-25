"""Outils d'agenda de Sama Kër Immobilier (exercice 3), sur Google Calendar.

Règles de l'agence, appliquées par le code et non laissées au modèle :
- une visite dure 45 minutes ;
- du lundi au samedi, de 9 h à 18 h, à l'heure de Dakar ;
- les visites commencent sur la grille 9 h 00, 9 h 45, 10 h 30… (dernière à 17 h 15) ;
- jamais de doublon : un conseiller n'a jamais deux visites en même temps.

Contre les doublons, deux protections :
1. avant d'écrire, on lit les visites déjà prévues dans l'agenda du conseiller ;
2. chaque visite reçoit un identifiant calculé à partir du conseiller et de l'heure.
   Si deux demandes visent le même créneau en même temps, Google accepte la première
   et refuse la seconde (erreur 409), même si elles viennent de deux programmes différents.

Ces fonctions n'écrivent jamais sans que l'agent ait obtenu la validation d'un humain :
c'est l'agent qui demande la validation avant d'appeler creer_visite, deplacer_visite
ou annuler_visite.
"""

import base64
import hashlib
import json
import threading
import unicodedata
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parent.parent
FICHIER_CONSEILLERS = RACINE / "conseillers.json"

FUSEAU = ZoneInfo("Africa/Dakar")
DUREE = timedelta(minutes=45)
OUVERTURE = time(9, 0)
FERMETURE = time(18, 0)
JOURS_OUVRES = {0, 1, 2, 3, 4, 5}  # lundi = 0 … samedi = 5 ; pas le dimanche
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

_service = None           # client imposé (pour les tests) ; sinon, un client par fil d'exécution
_par_fil = threading.local()


def service():
    """Le client Google Calendar du fil d'exécution en cours.

    Un client Google ne doit pas être partagé entre deux fils (threads) qui travaillent
    en même temps : chaque fil reçoit donc le sien, créé à sa première utilisation.
    """
    if _service is not None:
        return _service
    if not hasattr(_par_fil, "client"):
        from google_auth import service_agenda
        _par_fil.client = service_agenda()
    return _par_fil.client


def maintenant() -> datetime:
    return datetime.now(FUSEAU)


# ---------------------------------------------------------------- conseillers

def _normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFD", texte.lower())
    return " ".join("".join(c for c in texte if unicodedata.category(c) != "Mn").split())


def conseillers() -> list[dict]:
    """Les conseillers et leurs agendas, lus dans conseillers.json."""
    if not FICHIER_CONSEILLERS.exists():
        raise FileNotFoundError("conseillers.json est introuvable : lancez python agent/creer_agendas.py")
    return json.loads(FICHIER_CONSEILLERS.read_text(encoding="utf-8"))["conseillers"]


def _trouver_conseiller(nom: str) -> dict | None:
    cible = _normaliser(nom)
    for c in conseillers():
        if cible in _normaliser(c["nom"]):
            return c
    return None


# ---------------------------------------------------------------- créneaux

def creneaux_du_jour(jour: date) -> list[datetime]:
    """Les débuts de visite possibles un jour donné : 9 h 00, 9 h 45… 17 h 15."""
    if jour.weekday() not in JOURS_OUVRES:
        return []
    debut = datetime.combine(jour, OUVERTURE, FUSEAU)
    fin = datetime.combine(jour, FERMETURE, FUSEAU)
    creneaux = []
    while debut + DUREE <= fin:
        creneaux.append(debut)
        debut += DUREE
    return creneaux


def _lire_debut(debut: str) -> datetime | dict:
    """Vérifie qu'une heure de début respecte les règles ; renvoie l'heure ou une erreur."""
    try:
        moment = datetime.fromisoformat(debut)
    except ValueError:
        return {"erreur": f"Heure de début illisible : « {debut} ».",
                "conseil": "Utilisez le format AAAA-MM-JJTHH:MM, par exemple 2027-01-07T16:30."}
    moment = moment.replace(tzinfo=FUSEAU) if moment.tzinfo is None else moment.astimezone(FUSEAU)
    moment = moment.replace(second=0, microsecond=0)

    if moment.weekday() not in JOURS_OUVRES:
        return {"erreur": "Pas de visite le dimanche.",
                "conseil": "Proposez un créneau du lundi au samedi."}
    if moment not in creneaux_du_jour(moment.date()):
        grille = ", ".join(c.strftime("%H:%M") for c in creneaux_du_jour(moment.date()))
        return {"erreur": f"{moment:%H:%M} n'est pas un début de visite possible.",
                "conseil": f"Visites de 45 minutes, entre 9 h et 18 h. Débuts possibles : {grille}."}
    if moment <= maintenant():
        return {"erreur": "Ce créneau est déjà passé.", "conseil": "Proposez un créneau à venir."}
    return moment


def _occupations(agendas: list[str], debut: datetime, fin: datetime) -> dict[str, list[tuple]]:
    """Plages occupées de chaque agenda entre debut et fin.

    On lit les événements des agendas des conseillers (events.list). La requête freebusy
    demanderait une permission plus large sur TOUS les agendas du compte : on s'en passe,
    pour rester sur la portée minimale calendar.app.created.
    """
    occupations = {}
    for agenda in agendas:
        plages, page = [], None
        while True:
            reponse = service().events().list(
                calendarId=agenda, timeMin=debut.isoformat(), timeMax=fin.isoformat(),
                singleEvents=True, orderBy="startTime", pageToken=page,
            ).execute()
            for evenement in reponse.get("items", []):
                if evenement.get("status") == "cancelled" or "dateTime" not in evenement.get("start", {}):
                    continue
                plages.append((datetime.fromisoformat(evenement["start"]["dateTime"]),
                               datetime.fromisoformat(evenement["end"]["dateTime"])))
            page = reponse.get("nextPageToken")
            if not page:
                break
        occupations[agenda] = plages
    return occupations


def _libre(plages: list[tuple], debut: datetime) -> bool:
    fin = debut + DUREE
    return all(fin <= p_debut or debut >= p_fin for p_debut, p_fin in plages)


def creneaux_libres(date_debut: str, nombre_jours: int = 1, conseiller: str | None = None) -> dict:
    """Donne les créneaux de visite LIBRES à partir d'une date.

    - date_debut : premier jour cherché, au format AAAA-MM-JJ (par exemple 2027-01-07).
    - nombre_jours : nombre de jours à parcourir, de 1 à 7.
    - conseiller : nom d'un conseiller (Awa Ndiaye, Moussa Diop ou Khady Sarr) ; vide pour tous.

    Une visite dure 45 minutes, du lundi au samedi, de 9 h à 18 h (heure de Dakar).
    Renvoie {"creneaux": [{"debut": "2027-01-07T16:30", "jour": "jeudi 7 janvier",
    "conseillers_libres": [...]}, ...]}. Ne proposez au client QUE ces créneaux.
    """
    try:
        premier_jour = date.fromisoformat(date_debut)
    except ValueError:
        return {"erreur": f"Date illisible : « {date_debut} ».",
                "conseil": "Utilisez le format AAAA-MM-JJ, par exemple 2027-01-07."}
    nombre_jours = max(1, min(int(nombre_jours), 7))

    if conseiller:
        choisi = _trouver_conseiller(conseiller)
        if choisi is None:
            return {"erreur": f"Conseiller inconnu : « {conseiller} ».",
                    "conseil": "Conseillers : " + ", ".join(c["nom"] for c in conseillers()) + "."}
        equipe = [choisi]
    else:
        equipe = conseillers()

    try:
        debut = datetime.combine(premier_jour, OUVERTURE, FUSEAU)
        fin = datetime.combine(premier_jour + timedelta(days=nombre_jours - 1), FERMETURE, FUSEAU)
        occupations = _occupations([c["agenda_id"] for c in equipe], debut, fin)
    except Exception as exc:
        return {"erreur": f"L'agenda est inaccessible : {exc}",
                "conseil": "Ne proposez aucun créneau ; un conseiller va reprendre la demande."}

    creneaux = []
    for decalage in range(nombre_jours):
        jour = premier_jour + timedelta(days=decalage)
        for moment in creneaux_du_jour(jour):
            if moment <= maintenant():
                continue
            libres = [c["nom"] for c in equipe if _libre(occupations[c["agenda_id"]], moment)]
            if libres:
                creneaux.append({
                    "debut": moment.strftime("%Y-%m-%dT%H:%M"),
                    "jour": f"{JOURS[moment.weekday()]} {moment.day} {MOIS[moment.month - 1]}",
                    "heure": moment.strftime("%H:%M"),
                    "conseillers_libres": libres,
                })

    if not creneaux:
        return {"nombre": 0, "creneaux": [],
                "message": "Aucun créneau libre sur cette période. Proposez d'autres dates."}
    return {"nombre": len(creneaux), "creneaux": creneaux}


# ---------------------------------------------------------------- visites

def _identifiant(agenda_id: str, debut: datetime) -> str:
    """Identifiant d'événement unique pour un conseiller et une heure (alphabet base32hex)."""
    empreinte = hashlib.sha1(f"{agenda_id}|{debut.isoformat()}".encode()).digest()
    return base64.b32hexencode(empreinte).decode().lower().rstrip("=")


def _statut_http(exc: Exception) -> int | None:
    reponse = getattr(exc, "resp", None)
    return getattr(reponse, "status", None)


def _visite(evenement: dict, conseiller: dict) -> dict:
    prive = evenement.get("extendedProperties", {}).get("private", {})
    debut = datetime.fromisoformat(evenement["start"]["dateTime"]).astimezone(FUSEAU)
    return {
        "visite_id": evenement["id"],
        "conseiller": conseiller["nom"],
        "debut": debut.strftime("%Y-%m-%dT%H:%M"),
        "fin": (debut + DUREE).strftime("%Y-%m-%dT%H:%M"),
        "reference_bien": prive.get("reference_bien", ""),
        "client": prive.get("client", ""),
        "adresse": evenement.get("location", ""),
    }


def _reserver(conseiller: dict, debut: datetime, reference_bien: str, nom_client: str,
              email_client: str, adresse: str) -> dict:
    """Écrit la visite dans l'agenda, avec les deux protections contre les doublons."""
    agenda = conseiller["agenda_id"]
    occupe = _occupations([agenda], debut, debut + DUREE)[agenda]
    if not _libre(occupe, debut):
        return {"erreur": f"{conseiller['nom']} a déjà une visite à {debut:%H:%M} ce jour-là.",
                "conseil": "Appelez creneaux_libres et proposez un autre créneau."}

    identifiant = _identifiant(agenda, debut)
    corps = {
        "id": identifiant,
        "summary": f"Visite {reference_bien} · {nom_client}",
        "location": adresse,
        "description": f"Visite du bien {reference_bien} avec {nom_client} ({email_client or 'e-mail non fourni'}).",
        "start": {"dateTime": debut.isoformat(), "timeZone": "Africa/Dakar"},
        "end": {"dateTime": (debut + DUREE).isoformat(), "timeZone": "Africa/Dakar"},
        "extendedProperties": {"private": {
            "reference_bien": reference_bien, "client": nom_client, "email_client": email_client,
        }},
    }
    try:
        evenement = service().events().insert(calendarId=agenda, body=corps).execute()
    except Exception as exc:
        if _statut_http(exc) != 409:
            raise
        # L'identifiant existe déjà : soit une visite active (doublon refusé),
        # soit une ancienne visite annulée sur ce créneau, que l'on réactive.
        existant = service().events().get(calendarId=agenda, eventId=identifiant).execute()
        if existant.get("status") != "cancelled":
            return {"erreur": f"Ce créneau vient d'être réservé pour {conseiller['nom']}.",
                    "conseil": "Appelez creneaux_libres et proposez un autre créneau."}
        corps["status"] = "confirmed"
        evenement = service().events().update(calendarId=agenda, eventId=identifiant, body=corps).execute()
    return {"ok": True, "visite": _visite(evenement, conseiller)}


def creer_visite(reference_bien: str, debut: str, nom_client: str, conseiller: str | None = None,
                 email_client: str = "", adresse: str = "") -> dict:
    """Inscrit une visite dans l'agenda d'un conseiller. À n'appeler qu'après validation humaine.

    - reference_bien : référence du bien visité, par exemple SK-001.
    - debut : début de la visite, au format AAAA-MM-JJTHH:MM, pris dans creneaux_libres.
    - nom_client : nom du client.
    - conseiller : nom du conseiller ; vide pour le premier conseiller libre.
    - email_client : adresse e-mail du client, si elle est connue.
    - adresse : adresse du bien (donnée par detail_bien), pour le lieu du rendez-vous.

    Renvoie {"ok": true, "visite": {...}} ou une erreur si le créneau n'est pas libre.
    """
    moment = _lire_debut(debut)
    if isinstance(moment, dict):
        return moment

    try:
        if conseiller:
            choisi = _trouver_conseiller(conseiller)
            if choisi is None:
                return {"erreur": f"Conseiller inconnu : « {conseiller} ».",
                        "conseil": "Conseillers : " + ", ".join(c["nom"] for c in conseillers()) + "."}
            candidats = [choisi]
        else:
            candidats = conseillers()

        derniere_erreur = None
        for candidat in candidats:
            resultat = _reserver(candidat, moment, reference_bien.strip().upper(), nom_client,
                                 email_client, adresse)
            if resultat.get("ok"):
                return resultat
            derniere_erreur = resultat
        if not conseiller:
            return {"erreur": f"Aucun conseiller n'est libre le {moment:%d/%m à %H:%M}.",
                    "conseil": "Appelez creneaux_libres et proposez un autre créneau."}
        return derniere_erreur
    except Exception as exc:
        return {"erreur": f"L'agenda est inaccessible : {exc}",
                "conseil": "N'annoncez aucun rendez-vous ; un conseiller va reprendre la demande."}


def _trouver_visite(visite_id: str) -> tuple[dict, dict] | None:
    """Retrouve une visite active par son identifiant, dans les agendas des conseillers."""
    for conseiller in conseillers():
        try:
            evenement = service().events().get(calendarId=conseiller["agenda_id"],
                                               eventId=visite_id).execute()
        except Exception as exc:
            if _statut_http(exc) in (404, 410):
                continue
            raise
        if evenement.get("status") != "cancelled":
            return evenement, conseiller
    return None


def annuler_visite(visite_id: str) -> dict:
    """Annule une visite. À n'appeler qu'après validation humaine.

    - visite_id : identifiant de la visite, donné par creer_visite ou lister_visites.
    """
    try:
        trouve = _trouver_visite(visite_id)
        if trouve is None:
            return {"erreur": f"Aucune visite active ne porte l'identifiant « {visite_id} ».",
                    "conseil": "Utilisez lister_visites pour retrouver la visite."}
        evenement, conseiller = trouve
        service().events().delete(calendarId=conseiller["agenda_id"], eventId=visite_id).execute()
        return {"ok": True, "visite_annulee": _visite(evenement, conseiller)}
    except Exception as exc:
        return {"erreur": f"L'agenda est inaccessible : {exc}",
                "conseil": "Un conseiller va annuler la visite à la main."}


def deplacer_visite(visite_id: str, nouveau_debut: str, conseiller: str | None = None) -> dict:
    """Déplace une visite vers un autre créneau. À n'appeler qu'après validation humaine.

    - visite_id : identifiant de la visite à déplacer.
    - nouveau_debut : nouveau début, au format AAAA-MM-JJTHH:MM, pris dans creneaux_libres.
    - conseiller : nouveau conseiller ; vide pour garder le même.

    La nouvelle visite est réservée AVANT d'annuler l'ancienne : si le nouveau créneau
    est pris, l'ancienne visite est conservée.
    """
    moment = _lire_debut(nouveau_debut)
    if isinstance(moment, dict):
        return moment
    try:
        trouve = _trouver_visite(visite_id)
        if trouve is None:
            return {"erreur": f"Aucune visite active ne porte l'identifiant « {visite_id} ».",
                    "conseil": "Utilisez lister_visites pour retrouver la visite."}
        evenement, ancien = trouve
        nouveau = _trouver_conseiller(conseiller) if conseiller else ancien
        if nouveau is None:
            return {"erreur": f"Conseiller inconnu : « {conseiller} ».",
                    "conseil": "Conseillers : " + ", ".join(c["nom"] for c in conseillers()) + "."}

        prive = evenement.get("extendedProperties", {}).get("private", {})
        resultat = _reserver(nouveau, moment, prive.get("reference_bien", ""), prive.get("client", ""),
                             prive.get("email_client", ""), evenement.get("location", ""))
        if not resultat.get("ok"):
            return resultat
        service().events().delete(calendarId=ancien["agenda_id"], eventId=visite_id).execute()
        return {"ok": True, "ancienne_visite": _visite(evenement, ancien), "visite": resultat["visite"]}
    except Exception as exc:
        return {"erreur": f"L'agenda est inaccessible : {exc}",
                "conseil": "Un conseiller va déplacer la visite à la main."}


def lister_visites(date_jour: str, conseiller: str | None = None) -> dict:
    """Liste les visites prévues un jour donné (format AAAA-MM-JJ), pour un conseiller ou tous."""
    try:
        jour = date.fromisoformat(date_jour)
    except ValueError:
        return {"erreur": f"Date illisible : « {date_jour} ».", "conseil": "Format AAAA-MM-JJ."}
    try:
        equipe = [_trouver_conseiller(conseiller)] if conseiller else conseillers()
        if equipe == [None]:
            return {"erreur": f"Conseiller inconnu : « {conseiller} ».",
                    "conseil": "Conseillers : " + ", ".join(c["nom"] for c in conseillers()) + "."}
        debut = datetime.combine(jour, time(0, 0), FUSEAU)
        visites = []
        for c in equipe:
            reponse = service().events().list(
                calendarId=c["agenda_id"], timeMin=debut.isoformat(),
                timeMax=(debut + timedelta(days=1)).isoformat(),
                singleEvents=True, orderBy="startTime",
            ).execute()
            visites += [_visite(e, c) for e in reponse.get("items", []) if e.get("status") != "cancelled"]
        visites.sort(key=lambda v: v["debut"])
        return {"nombre": len(visites), "visites": visites}
    except Exception as exc:
        return {"erreur": f"L'agenda est inaccessible : {exc}", "conseil": "Réessayez plus tard."}