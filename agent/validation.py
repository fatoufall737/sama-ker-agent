"""Validation humaine : rien n'est écrit dans l'agenda (ni envoyé par e-mail) sans un « oui »."""

import json


def demander_validation(action: str, details: dict) -> bool:
    """Affiche l'action prévue et attend la réponse du conseiller dans le terminal."""
    print("\n" + "─" * 60)
    print(f"✋ VALIDATION DEMANDÉE : {action}")
    for cle, valeur in details.items():
        if valeur not in (None, ""):
            texte = valeur if isinstance(valeur, str) else json.dumps(valeur, ensure_ascii=False)
            print(f"   {cle} : {texte}")
    reponse = input("Valider ? (o = oui, n = non) : ").strip().lower()
    print("─" * 60)
    return reponse in ("o", "oui", "y", "yes")