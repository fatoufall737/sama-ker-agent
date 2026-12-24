"""Les deux outils métier du catalogue : rechercher_biens et detail_bien.

Ces fonctions lisent la base mcp_server/catalogue.db. Elles ne lèvent jamais
d'exception vers l'agent : en cas de problème, elles renvoient un dictionnaire
avec une clé "erreur" et une clé "conseil", que le modèle peut lire et utiliser
pour corriger son appel.
"""

import sqlite3
import unicodedata
from pathlib import Path

CHEMIN_BASE = Path(__file__).parent / "catalogue.db"
TYPES_BIENS = ("studio", "appartement", "villa", "chambre")


def _normaliser(texte: str) -> str:
    """Simplifie un texte pour comparer : « Sacré-Cœur » et « sacre coeur » donnent « sacre coeur »."""
    texte = texte.lower().replace("œ", "oe").replace("-", " ")
    sans_accents = unicodedata.normalize("NFD", texte)
    sans_accents = "".join(c for c in sans_accents if unicodedata.category(c) != "Mn")
    return " ".join(sans_accents.split())  # un seul espace entre les mots


def _connexion() -> sqlite3.Connection:
    if not CHEMIN_BASE.exists():
        raise FileNotFoundError(
            "La base du catalogue est introuvable : lancez python mcp_server/creer_catalogue.py"
        )
    connexion = sqlite3.connect(CHEMIN_BASE)
    connexion.row_factory = sqlite3.Row  # chaque ligne se lit comme un dictionnaire
    connexion.create_function("normaliser", 1, _normaliser)
    return connexion


def _en_dictionnaire(ligne: sqlite3.Row) -> dict:
    bien = dict(ligne)
    bien["disponible"] = bool(bien["disponible"])
    bien["meuble"] = bool(bien["meuble"])
    return bien


def quartiers_couverts() -> list[str]:
    """Liste des quartiers présents dans le catalogue, par ordre alphabétique."""
    with _connexion() as connexion:
        lignes = connexion.execute("SELECT DISTINCT quartier FROM biens ORDER BY quartier")
        return [ligne["quartier"] for ligne in lignes]


def rechercher_biens(
    quartier: str | None = None,
    type_bien: str | None = None,
    pieces_min: int | None = None,
    loyer_max: int | None = None,
    meuble: bool | None = None,
) -> dict:
    """Cherche les biens DISPONIBLES du catalogue de Sama Kër Immobilier.

    Tous les critères sont facultatifs ; ceux qui sont donnés doivent tous être respectés.
    - quartier : nom du quartier de Dakar, par exemple « Mermoz » ou « Sacré-Cœur »
      (majuscules et accents sans importance).
    - type_bien : « studio », « appartement », « villa » ou « chambre ».
    - pieces_min : nombre minimal de pièces. Un F3 a 3 pièces, un F4 en a 4.
    - loyer_max : loyer mensuel maximal en francs CFA, sans espace ni « F » (400000).
    - meuble : True pour un logement meublé, False pour un logement vide.

    Renvoie {"nombre": ..., "biens": [...]} ; si aucun bien ne correspond,
    "nombre" vaut 0 et "message" l'explique. Les biens indisponibles ne sont jamais
    renvoyés. Ne proposez au client QUE les biens présents dans "biens".
    """
    try:
        conditions = ["disponible = 1"]
        valeurs: list = []

        if quartier:
            connus = quartiers_couverts()
            if _normaliser(quartier) not in {_normaliser(q) for q in connus}:
                return {
                    "erreur": f"Le quartier « {quartier} » n'est pas couvert par l'agence.",
                    "conseil": "Quartiers couverts : " + ", ".join(connus)
                    + ". Proposez au client un quartier proche, ou relancez sans quartier.",
                }
            conditions.append("normaliser(quartier) = ?")
            valeurs.append(_normaliser(quartier))

        if type_bien:
            if _normaliser(type_bien) not in TYPES_BIENS:
                return {
                    "erreur": f"Type de bien inconnu : « {type_bien} ».",
                    "conseil": "Utilisez l'un de ces types : " + ", ".join(TYPES_BIENS) + ".",
                }
            conditions.append("type = ?")
            valeurs.append(_normaliser(type_bien))

        if pieces_min is not None:
            if pieces_min < 1:
                return {"erreur": "pieces_min doit valoir au moins 1.",
                        "conseil": "Un F3 se cherche avec pieces_min=3."}
            conditions.append("pieces >= ?")
            valeurs.append(pieces_min)

        if loyer_max is not None:
            if loyer_max <= 0:
                return {"erreur": "loyer_max doit être un nombre positif de francs CFA.",
                        "conseil": "Pour « moins de 400 000 F », utilisez loyer_max=400000."}
            conditions.append("loyer <= ?")
            valeurs.append(loyer_max)

        if meuble is not None:
            conditions.append("meuble = ?")
            valeurs.append(1 if meuble else 0)

        requete = "SELECT * FROM biens WHERE " + " AND ".join(conditions) + " ORDER BY loyer"
        with _connexion() as connexion:
            biens = [_en_dictionnaire(l) for l in connexion.execute(requete, valeurs)]

        if not biens:
            return {
                "nombre": 0,
                "biens": [],
                "message": "Aucun bien disponible ne correspond à ces critères. "
                "Dites-le clairement au client et proposez d'élargir un critère "
                "(budget, quartier ou nombre de pièces).",
            }
        return {"nombre": len(biens), "biens": biens}

    except Exception as exc:  # la base manque, est verrouillée, etc.
        return {"erreur": f"Le catalogue est inaccessible : {exc}",
                "conseil": "Ne proposez aucun bien ; indiquez qu'un conseiller va répondre."}


def detail_bien(reference: str) -> dict:
    """Donne la fiche complète d'un bien à partir de sa référence, par exemple « SK-001 ».

    Renvoie {"bien": {...}} ; si la référence n'existe pas, renvoie une erreur.
    Le champ "disponible" indique si le bien peut être visité.
    """
    try:
        reference_propre = reference.strip().upper()
        with _connexion() as connexion:
            ligne = connexion.execute(
                "SELECT * FROM biens WHERE reference = ?", (reference_propre,)
            ).fetchone()
        if ligne is None:
            return {
                "erreur": f"Aucun bien ne porte la référence « {reference} ».",
                "conseil": "Les références ont la forme SK-001 à SK-030. "
                "Utilisez rechercher_biens pour trouver une référence valide.",
            }
        return {"bien": _en_dictionnaire(ligne)}

    except Exception as exc:
        return {"erreur": f"Le catalogue est inaccessible : {exc}",
                "conseil": "Ne donnez aucun détail ; indiquez qu'un conseiller va répondre."}