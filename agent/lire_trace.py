"""Affiche une trace de façon lisible.

    python agent/lire_trace.py              -> la trace la plus récente
    python agent/lire_trace.py <fichier>    -> une trace précise
"""

import json
import sys
from pathlib import Path

DOSSIER_TRACES = Path(__file__).resolve().parent.parent / "traces"


def en_ligne(donnees) -> str:
    return json.dumps(donnees, ensure_ascii=False)


def afficher(fichier: Path):
    print(f"Trace : {fichier.name}\n")
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        e = json.loads(ligne)
        heure = e["heure"][11:]
        if e["evenement"] == "demande":
            print(f"[{heure}] 📩 DEMANDE : {e['texte']}")
        elif e["evenement"] == "verification":
            r = e["resultat"]
            print(f"[{heure}] 🩺 VÉRIFICATION {e['brique']} : {'OK' if r.get('ok') else 'PANNE'} · {r.get('message', '')}")
        elif e["evenement"] == "modele":
            tokens = e["tokens"].get("total_tokens", 0)
            print(f"[{heure}] 🧠 MODÈLE, étape {e['etape']} ({tokens} tokens)")
            for appel in e["outils_demandes"]:
                print(f"           décide d'appeler {appel['outil']} avec {en_ligne(appel['arguments'])}")
            if not e["outils_demandes"]:
                print("           n'appelle plus d'outil : il rédige la réponse")
        elif e["evenement"] == "outil":
            r = e["resultat"]
            if "erreur" in r:
                resume = f"ERREUR : {r['erreur']}"
            elif "biens" in r:
                resume = f"{r['nombre']} bien(s) : {', '.join(b['reference'] for b in r['biens']) or 'aucun'}"
            else:
                resume = en_ligne(r)
            print(f"[{heure}] 🔧 OUTIL {e['outil']}{en_ligne(e['arguments'])}")
            print(f"           résultat : {resume}")
        elif e["evenement"] == "validation":
            print(f"[{heure}] ✋ VALIDATION « {e['action']} » : {'ACCEPTÉE' if e['accord'] else 'REFUSÉE'} par le conseiller")
        elif e["evenement"] == "limite_etapes":
            print(f"[{heure}] ⛔ LIMITE de {e['max_etapes']} étapes atteinte")
        elif e["evenement"] == "reponse":
            print(f"[{heure}] ✉️  RÉPONSE ({e['duree_s']} s, {e['appels_outils']} outil(s), {e['tokens']} tokens) :")
            print("           " + e["texte"].replace("\n", "\n           "))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        fichier = Path(sys.argv[1])
    else:
        fichier = max(DOSSIER_TRACES.glob("*.jsonl"), key=lambda f: f.stat().st_mtime)
    afficher(fichier)