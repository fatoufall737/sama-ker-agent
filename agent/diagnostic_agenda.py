"""Diagnostic de la connexion à Google Agenda : python agent/diagnostic_agenda.py"""

import json
import time
from datetime import datetime, timedelta

import outils_agenda as agenda


def etape(intitule, fonction):
    debut = time.perf_counter()
    print(f"→ {intitule}…", flush=True)
    try:
        resultat = fonction()
        print(f"  OK en {time.perf_counter() - debut:.1f} s", flush=True)
        return resultat
    except Exception as exc:
        print(f"  ÉCHEC en {time.perf_counter() - debut:.1f} s : {type(exc).__name__} : {exc}", flush=True)
        return None


service = etape("connexion OAuth (jeton)", agenda.service)
if service:
    premier = agenda.conseillers()[0]
    etape(f"lecture de l'agenda de {premier['nom']}",
          lambda: service.calendars().get(calendarId=premier["agenda_id"]).execute()["summary"])
    demain = agenda.maintenant() + timedelta(days=1)
    reponse = etape("requête des disponibilités (freebusy)", lambda: service.freebusy().query(body={
        "timeMin": demain.replace(hour=9, minute=0).isoformat(),
        "timeMax": demain.replace(hour=18, minute=0).isoformat(),
        "items": [{"id": premier["agenda_id"]}],
    }).execute())
    if reponse:
        print(json.dumps(reponse.get("calendars", {}), ensure_ascii=False, indent=2)[:600])