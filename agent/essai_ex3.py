"""Critère d'acceptation de l'exercice 3, sur le vrai Google Agenda du compte de test :

    python agent/essai_ex3.py

1. créer une visite de test (après validation) ;
2. vérifier qu'une deuxième demande sur le même créneau est refusée ;
3. lancer deux demandes SIMULTANÉES sur un autre créneau : une seule doit aboutir ;
4. déplacer la visite (après validation), puis tout annuler (après validation) ;
5. vérifier qu'il ne reste aucune visite de test dans l'agenda.
"""

import threading
from datetime import timedelta

import outils_agenda as agenda
from validation import demander_validation

CONSEILLER = "Awa Ndiaye"
bilan = []


def verifier(intitule: str, condition: bool):
    bilan.append(condition)
    print(f"{'✅' if condition else '❌'} {intitule}")


# Premier jour ouvré à partir de demain, avec au moins trois créneaux libres pour la conseillère.
jour = agenda.maintenant().date() + timedelta(days=1)
for _ in range(14):
    reponse = agenda.creneaux_libres(jour.isoformat(), 1, CONSEILLER)
    if "erreur" in reponse:
        raise SystemExit(f"Agenda inaccessible : {reponse['erreur']}")
    libres = reponse.get("creneaux", [])
    if len(libres) >= 3:
        break
    jour += timedelta(days=1)
else:
    raise SystemExit("Aucun jour avec trois créneaux libres dans les deux semaines à venir.")
c1, c2, c3 = libres[0]["debut"], libres[1]["debut"], libres[2]["debut"]
print(f"Jour de test : {libres[0]['jour']} · créneaux {c1[11:]}, {c2[11:]} et {c3[11:]}\n")

# 1. Création, après validation
details = {"bien": "SK-001", "client": "Client Test", "conseiller": CONSEILLER, "début": c1}
if not demander_validation("créer une visite", details):
    raise SystemExit("Création refusée par le conseiller : test arrêté.")
creation = agenda.creer_visite("SK-001", c1, "Client Test", CONSEILLER, adresse="Rue MZ-12, Mermoz Pyrotechnie")
verifier(f"visite créée à {c1[11:]}", creation.get("ok", False))
visite_id = creation["visite"]["visite_id"]

# 2. Même créneau, même conseillère : refus
doublon = agenda.creer_visite("SK-002", c1, "Autre Client", CONSEILLER)
verifier(f"deuxième demande à {c1[11:]} refusée : {doublon.get('erreur', 'ACCEPTÉE !')}", not doublon.get("ok"))

# 3. Deux demandes simultanées sur le même créneau
resultats = []
def demander(nom_client):
    resultats.append(agenda.creer_visite("SK-003", c2, nom_client, CONSEILLER))
fils = [threading.Thread(target=demander, args=(nom,)) for nom in ("Client A", "Client B")]
for f in fils:
    f.start()
for f in fils:
    f.join()
reussies = [r for r in resultats if r.get("ok")]
verifier(f"deux demandes simultanées à {c2[11:]} : {len(reussies)} rendez-vous créé", len(reussies) == 1)
for r in resultats:
    if not r.get("ok"):
        print(f"   demande refusée : {r.get('erreur')}")

# 4. Déplacement puis annulations, après validation
if demander_validation("déplacer la visite", {"visite": visite_id, "de": c1, "vers": c3}):
    deplacement = agenda.deplacer_visite(visite_id, c3)
    verifier(f"visite déplacée de {c1[11:]} à {c3[11:]}", deplacement.get("ok", False))
    visite_id = deplacement["visite"]["visite_id"] if deplacement.get("ok") else visite_id

a_annuler = [visite_id] + [r["visite"]["visite_id"] for r in reussies]
if demander_validation("annuler les visites de test", {"visites": a_annuler}):
    for identifiant in a_annuler:
        verifier(f"visite {identifiant[:8]}… annulée", agenda.annuler_visite(identifiant).get("ok", False))

# 5. Plus aucune visite de test
restantes = [v for v in agenda.lister_visites(jour.isoformat(), CONSEILLER).get("visites", [])
             if v["client"] in ("Client Test", "Client A", "Client B", "Autre Client")]
verifier("aucune visite de test ne reste dans l'agenda", not restantes)

print(f"\nRésultat : {sum(bilan)}/{len(bilan)} vérifications réussies.")