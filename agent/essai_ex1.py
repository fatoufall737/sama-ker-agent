"""Critère d'acceptation de l'exercice 1, en une commande :

    python agent/essai_ex1.py

Dix demandes sont envoyées à l'agent. Pour chacune, on vérifie que :
- chaque référence citée (SK-xxx) fait partie des biens attendus, tirés de la base ;
- quand aucun bien ne correspond, l'agent n'en cite aucun et le dit clairement.
"""

import sys
import time
from pathlib import Path

from agent import references_citees, repondre

# Les réponses attendues sont calculées directement dans la base, sans passer par l'agent.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mcp_server"))
from catalogue import detail_bien, rechercher_biens  # noqa: E402


def refs(resultat: dict) -> set[str]:
    return {b["reference"] for b in resultat.get("biens", [])}


# (demande du client, références acceptables calculées directement dans la base)
DEMANDES = [
    ("Je cherche un F3 à Mermoz à moins de 400 000 F.",
     refs(rechercher_biens(quartier="Mermoz", pieces_min=3, loyer_max=400_000))),
    ("Avez-vous un studio meublé au Plateau ?",
     refs(rechercher_biens(quartier="Plateau", type_bien="studio", meuble=True))),
    ("Je voudrais une villa aux Almadies pour 1 000 000 F maximum.",
     refs(rechercher_biens(quartier="Almadies", type_bien="villa", loyer_max=1_000_000))),
    ("Un appartement à Sacré-Cœur, mon budget est de 350 000 F.",
     refs(rechercher_biens(quartier="Sacré-Cœur", type_bien="appartement", loyer_max=350_000))),
    ("Une chambre à Grand Yoff à moins de 100 000 F, c'est possible ?",
     refs(rechercher_biens(quartier="Grand Yoff", type_bien="chambre", loyer_max=100_000))),
    ("Bonjour, je cherche un logement à Rufisque.",
     set()),
    ("Un appartement à Mermoz à 200 000 F maximum.",
     refs(rechercher_biens(quartier="Mermoz", type_bien="appartement", loyer_max=200_000))),
    ("Quel est le loyer du bien SK-027 ?",
     {detail_bien("SK-027")["bien"]["reference"]}),
    ("Je cherche une villa à Keur Massar.",
     refs(rechercher_biens(quartier="Keur Massar", type_bien="villa"))),
    ("Un F3 meublé à Ngor ou aux Almadies, budget 500 000 F.",
     refs(rechercher_biens(quartier="Ngor", pieces_min=3, meuble=True, loyer_max=500_000))
     | refs(rechercher_biens(quartier="Almadies", pieces_min=3, meuble=True, loyer_max=500_000))),
]

# Formulations qui disent clairement « rien ne correspond » (l'agent ne doit alors citer aucune référence).
MOTS_AUCUN = ("aucun", "pas de ", "ne couvr", "pas couvert", "n'avons pas", "ne dispos", "pas disponible")

reussites = 0
for numero, (demande, attendues) in enumerate(DEMANDES, start=1):
    resultat = repondre(demande)
    citees = references_citees(resultat["reponse"])

    if attendues:
        ok = bool(citees) and citees <= attendues
    else:
        ok = not citees and any(mot in resultat["reponse"].lower() for mot in MOTS_AUCUN)
    reussites += ok

    print(f"\n{'✅' if ok else '❌'} {numero}. {demande}")
    print(f"   attendues : {sorted(attendues) or 'aucune'} · citées : {sorted(citees) or 'aucune'}")
    print(f"   {resultat['appels_outils']} outil(s) · {resultat['tokens']} tokens · {resultat['duree_s']} s")
    print("   " + resultat["reponse"].replace("\n", "\n   "))

    time.sleep(4)  # reste sous la limite de requêtes par minute du palier gratuit

print(f"\nRésultat : {reussites}/{len(DEMANDES)} demandes correctes.")