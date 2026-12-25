"""Le pipeline complet de Sama Kër Immobilier (exercices 4 et 5).

    python agent/traiter_boite.py            traite la boîte une fois
    python agent/traiter_boite.py --continu  surveille la boîte toutes les 30 secondes (Ctrl+C pour arrêter)

Pour chaque e-mail non traité, l'agent lit le message avec l'historique de son fil Gmail, puis :
- nouvelle demande : il rédige un brouillon (biens et créneaux) → VALIDATION 1 → envoi ;
- le client confirme un créneau : il prépare la visite et rédige la confirmation
  → VALIDATION 2 → la visite est inscrite dans l'agenda, puis la confirmation est envoyée ;
- demande hors périmètre ou suspecte : il la transmet à un conseiller, sans répondre.

Seul ce programme écrit dans l'agenda et envoie des e-mails, et seulement après un « oui » :
l'agent n'a aucun outil d'envoi ni d'écriture dans l'agenda quand il traite un e-mail.

Sorties de route prévues :
- outil en erreur (catalogue, agenda, Gmail) : l'e-mail reste « À traiter » et sera repris ;
- créneau pris entre-temps : le brouillon est supprimé et l'agent propose d'autres créneaux ;
- demande incomplète : le brouillon pose les questions qui manquent ;
- demande hors périmètre : transmise à un conseiller.
"""

import sys
import time

import outils_agenda as agenda
import outils_gmail as gmail
from agent import traiter_email
from validation import demander_validation

PAUSE_ENTRE_EMAILS = 3    # secondes : reste sous la limite de requêtes du palier gratuit
PAUSE_SURVEILLANCE = 30   # secondes entre deux lectures de la boîte en mode --continu
ESSAIS_MAX = 2            # traitements d'un même e-mail si son créneau est pris entre-temps


def envoyer(brouillon: dict, message_id: str) -> bool:
    envoi = gmail.envoyer_brouillon(brouillon["resultat"]["brouillon_id"], message_id)
    if envoi.get("ok"):
        return True
    print(f"   ➜ Échec de l'envoi : {envoi['erreur']}")
    return False


def traiter(email: dict, bilan: dict):
    """Fait traiter un e-mail par l'agent, puis demande les validations humaines."""
    for essai in range(1, ESSAIS_MAX + 1):
        resultat = traiter_email(email)
        print(f"   Agent : {resultat['reponse']}")
        print(f"   ({resultat['appels_outils']} outil(s) · {resultat['tokens']} tokens · "
              f"{resultat['duree_s']} s · trace : {resultat['fichier_trace'].name})")

        actions = resultat["actions_gmail"]
        brouillons = [a for a in actions if a["outil"] == "creer_brouillon"]
        transmis = [a for a in actions if a["outil"] == "transmettre_conseiller"]
        visite = resultat["visite_prevue"]

        if transmis:
            bilan["transmis"] += 1
            print(f"   ➜ Transmis à un conseiller (motif : {transmis[-1]['arguments'].get('motif', '')})")
            return
        if not brouillons:
            bilan["sans_action"] += 1
            print("   ➜ L'agent n'a ni rédigé ni transmis : e-mail laissé « À traiter », il sera repris.")
            return

        brouillon = brouillons[-1]
        bilan["brouillons"] += 1
        details = {
            "à": brouillon["resultat"]["destinataire"],
            "objet": brouillon["resultat"]["sujet"],
            "texte": "\n" + brouillon["arguments"]["texte_reponse"],
        }

        if visite is None:
            # VALIDATION 1 : la réponse au client (biens, créneaux ou questions).
            if not demander_validation("envoyer la réponse", details):
                print("   ➜ Non envoyé : le brouillon reste dans Gmail, en attente de validation.")
                return
            if envoyer(brouillon, email["message_id"]):
                bilan["envoyes"] += 1
                print("   ➜ Réponse envoyée.")
            return

        # VALIDATION 2 : inscrire la visite ET envoyer la confirmation, en une seule décision.
        details = {"visite": visite, **details}
        if not demander_validation("inscrire la visite dans l'agenda et envoyer la confirmation", details):
            print("   ➜ Rien n'est inscrit ni envoyé : le brouillon reste dans Gmail, en attente de validation.")
            return

        creation = agenda.creer_visite(**visite)
        if creation.get("ok"):
            bilan["visites"] += 1
            v = creation["visite"]
            print(f"   ➜ Visite inscrite : {v['reference_bien']} le {v['debut']} avec {v['conseiller']} "
                  f"(id {v['visite_id']}).")
            if envoyer(brouillon, email["message_id"]):
                bilan["envoyes"] += 1
                print("   ➜ Confirmation envoyée.")
            return

        # Le créneau a été pris entre la préparation et la validation : on recommence.
        print(f"   ➜ La visite n'a pas pu être inscrite : {creation['erreur']}")
        gmail.supprimer_brouillon(brouillon["resultat"]["brouillon_id"])
        bilan["brouillons"] -= 1
        if essai < ESSAIS_MAX:
            print("   ➜ Brouillon supprimé ; l'agent reprend l'e-mail pour proposer d'autres créneaux.")
    gmail.transmettre_conseiller(email["message_id"], "créneau indisponible après plusieurs essais")
    bilan["transmis"] += 1
    print("   ➜ Transmis à un conseiller (créneau indisponible après plusieurs essais).")


def traiter_la_boite(bilan: dict, deja_vus: set[str]) -> int:
    """Traite une fois les demandes de la boîte ; renvoie le nombre d'e-mails traités."""
    lecture = gmail.lire_demandes()
    if "erreur" in lecture:
        print(f"⚠️  {lecture['erreur']}")
        return 0
    # En mode --continu, un e-mail resté « sans action » n'est pas repris en boucle.
    demandes = [d for d in lecture.get("demandes", []) if d["message_id"] not in deja_vus]
    for numero, email in enumerate(demandes, start=1):
        deja_vus.add(email["message_id"])
        print("\n" + "═" * 60)
        suite = " (suite d'une conversation)" if email.get("historique") else ""
        print(f"✉️  {numero}. De : {email['expediteur']} <{email['email_expediteur']}> · "
              f"{email['sujet']}{suite}")
        traiter(email, bilan)
        time.sleep(PAUSE_ENTRE_EMAILS)
    return len(demandes)


def afficher_bilan(bilan: dict):
    print("\n" + "═" * 60)
    print(f"Bilan : {bilan['brouillons']} brouillon(s), {bilan['envoyes']} envoi(s) validé(s), "
          f"{bilan['visites']} visite(s) inscrite(s), {bilan['transmis']} transmis à un conseiller, "
          f"{bilan['sans_action']} sans action.")


if __name__ == "__main__":
    bilan = {"brouillons": 0, "envoyes": 0, "visites": 0, "transmis": 0, "sans_action": 0}
    deja_vus: set[str] = set()
    if "--continu" not in sys.argv:
        print(f"{traiter_la_boite(bilan, deja_vus)} demande(s) traitée(s).")
        afficher_bilan(bilan)
    else:
        print(f"Surveillance de la boîte toutes les {PAUSE_SURVEILLANCE} s (Ctrl+C pour arrêter)…")
        try:
            while True:
                if traiter_la_boite(bilan, deja_vus):
                    afficher_bilan(bilan)
                    print(f"\nSurveillance de la boîte toutes les {PAUSE_SURVEILLANCE} s (Ctrl+C pour arrêter)…")
                time.sleep(PAUSE_SURVEILLANCE)
        except KeyboardInterrupt:
            afficher_bilan(bilan)