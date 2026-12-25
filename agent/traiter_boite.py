"""Traite les demandes de la boîte de l'agence (exercice 4) :

    python agent/traiter_boite.py

Pour chaque e-mail non traité :
1. l'agent le lit et, soit rédige un BROUILLON de réponse, soit le transmet à un conseiller ;
2. le brouillon est affiché au conseiller, qui décide de l'envoyer ou non ;
3. seul ce programme envoie, et seulement après un « oui » : l'agent n'a aucun outil d'envoi.
"""

import time

import outils_gmail as gmail
from agent import traiter_email
from validation import demander_validation

lecture = gmail.lire_demandes()
if "erreur" in lecture:
    raise SystemExit(lecture["erreur"])
print(f"{lecture['nombre']} demande(s) à traiter.")

bilan = {"brouillons": 0, "envoyes": 0, "transmis": 0, "sans_action": 0}
for numero, email in enumerate(lecture.get("demandes", []), start=1):
    print("\n" + "═" * 60)
    print(f"✉️  {numero}. De : {email['expediteur']} <{email['email_expediteur']}> · {email['sujet']}")
    resultat = traiter_email(email)
    print(f"   Agent : {resultat['reponse']}")
    print(f"   ({resultat['appels_outils']} outil(s) · {resultat['tokens']} tokens · "
          f"{resultat['duree_s']} s · trace : {resultat['fichier_trace'].name})")

    actions = resultat["actions_gmail"]
    brouillons = [a for a in actions if a["outil"] == "creer_brouillon"]
    transmis = [a for a in actions if a["outil"] == "transmettre_conseiller"]

    if transmis:
        bilan["transmis"] += 1
        print(f"   ➜ Transmis à un conseiller (motif : {transmis[-1]['arguments'].get('motif', '')})")
    elif brouillons:
        bilan["brouillons"] += 1
        brouillon = brouillons[-1]
        accord = demander_validation("envoyer la réponse", {
            "à": brouillon["resultat"]["destinataire"],
            "objet": brouillon["resultat"]["sujet"],
            "texte": "\n" + brouillon["arguments"]["texte_reponse"],
        })
        if accord:
            envoi = gmail.envoyer_brouillon(brouillon["resultat"]["brouillon_id"], email["message_id"])
            if envoi.get("ok"):
                bilan["envoyes"] += 1
                print("   ➜ Réponse envoyée.")
            else:
                print(f"   ➜ Échec de l'envoi : {envoi['erreur']}")
        else:
            print("   ➜ Non envoyé : le brouillon reste dans Gmail, en attente de validation.")
    else:
        bilan["sans_action"] += 1
        print("   ➜ L'agent n'a ni rédigé ni transmis : e-mail laissé « À traiter ».")

    time.sleep(3)  # reste sous la limite de requêtes par minute du palier gratuit

print("\n" + "═" * 60)
print(f"Bilan : {bilan['brouillons']} brouillon(s), {bilan['envoyes']} envoi(s) validé(s), "
      f"{bilan['transmis']} transmis à un conseiller, {bilan['sans_action']} sans action.")