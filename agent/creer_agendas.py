"""Crée les agendas des trois conseillers sur le compte de test de l'agence.

    python agent/creer_agendas.py

Les identifiants des agendas sont enregistrés dans conseillers.json, à la racine.
Le script peut être relancé : il ne recrée pas un agenda qui existe déjà.
"""

import json
from pathlib import Path

from google_auth import service_agenda

RACINE = Path(__file__).resolve().parent.parent
FICHIER_CONSEILLERS = RACINE / "conseillers.json"
FUSEAU = "Africa/Dakar"

CONSEILLERS = ["Awa Ndiaye", "Moussa Diop", "Khady Sarr"]


def main():
    service = service_agenda()

    deja_crees = {}
    if FICHIER_CONSEILLERS.exists():
        donnees = json.loads(FICHIER_CONSEILLERS.read_text(encoding="utf-8"))
        deja_crees = {c["nom"]: c["agenda_id"] for c in donnees["conseillers"]}

    conseillers = []
    for nom in CONSEILLERS:
        agenda_id = deja_crees.get(nom)
        if agenda_id:
            agenda = service.calendars().get(calendarId=agenda_id).execute()
            print(f"Déjà créé : {agenda['summary']}")
        else:
            agenda = service.calendars().insert(body={
                "summary": f"Visites · {nom}",
                "description": f"Visites de biens assurées par {nom}, conseiller de Sama Kër Immobilier.",
                "timeZone": FUSEAU,
            }).execute()
            agenda_id = agenda["id"]
            print(f"Créé : {agenda['summary']} (fuseau {agenda['timeZone']})")
        conseillers.append({"nom": nom, "agenda_id": agenda_id})

    FICHIER_CONSEILLERS.write_text(
        json.dumps({"fuseau": FUSEAU, "conseillers": conseillers}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n{len(conseillers)} agendas enregistrés dans {FICHIER_CONSEILLERS.name}.")


if __name__ == "__main__":
    main()