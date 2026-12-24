"""Essai rapide des deux outils, sans IA : python mcp_server/essai_outils.py"""

from pprint import pprint

from catalogue import detail_bien, rechercher_biens

print("1. Un F3 à Mermoz à moins de 400 000 F :")
pprint(rechercher_biens(quartier="mermoz", pieces_min=3, loyer_max=400_000))

print("\n2. Une villa au Plateau (il n'y en a pas) :")
pprint(rechercher_biens(quartier="Plateau", type_bien="villa"))

print("\n3. Un quartier que l'agence ne couvre pas :")
pprint(rechercher_biens(quartier="Rufisque"))

print("\n4. La fiche du bien SK-004 (indisponible) :")
pprint(detail_bien("sk-004"))

print("\n5. Une référence qui n'existe pas :")
pprint(detail_bien("SK-999"))