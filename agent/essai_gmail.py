"""Premier contact avec la boîte de l'agence : python agent/essai_gmail.py

1. demande l'autorisation Gmail (la première fois) ;
2. crée les quatre libellés de suivi s'ils n'existent pas ;
3. affiche les demandes non traitées, sans rien y répondre.
"""

import outils_gmail as gmail

print("Libellés de suivi :")
for cle, identifiant in gmail.ids_libelles().items():
    print(f"  - {gmail.LIBELLES[cle]}")

resultat = gmail.lire_demandes()
if "erreur" in resultat:
    raise SystemExit(f"\n{resultat['erreur']}")

print(f"\n{resultat['nombre']} demande(s) non traitée(s) :")
for demande in resultat.get("demandes", []):
    print(f"\n✉️  De : {demande['expediteur']} <{demande['email_expediteur']}>")
    print(f"   Objet : {demande['sujet']}")
    print("   " + demande["texte"].replace("\n", "\n   "))