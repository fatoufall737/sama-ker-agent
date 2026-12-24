"""Connexion de l'agent au serveur MCP du catalogue (exercice 2).

L'agent ne connaît plus le code du catalogue : il découvre les outils du serveur,
les appelle par le protocole MCP et lit la ressource qui décrit l'agence.

Par défaut, le serveur est lancé en local (stdio). Pour passer par HTTP, ajouter
dans .env la ligne MCP_SERVEUR=http://127.0.0.1:8000/mcp (serveur lancé avec --http).
"""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import Client, StdioServerParameters

RACINE = Path(__file__).resolve().parent.parent
SCRIPT_SERVEUR = RACINE / "mcp_server" / "serveur.py"

# Outils que le modèle a le droit d'appeler ; verifier_etat est appelé par l'agent lui-même.
OUTILS_POUR_LE_MODELE = ("rechercher_biens", "detail_bien")


def cible_serveur():
    """L'adresse HTTP du serveur si MCP_SERVEUR est défini, sinon le lancement en local."""
    url = os.environ.get("MCP_SERVEUR", "").strip()
    if url:
        return url
    return StdioServerParameters(command=sys.executable, args=[str(SCRIPT_SERVEUR)])


@asynccontextmanager
async def connexion_catalogue():
    """Ouvre une session MCP avec le serveur du catalogue, le temps d'un bloc async with."""
    async with Client(cible_serveur()) as client:
        yield client


def contenu(resultat) -> dict:
    """Le résultat d'un appel d'outil MCP, en dictionnaire Python."""
    if resultat.is_error:
        texte = resultat.content[0].text if resultat.content else "erreur inconnue"
        return {"erreur": texte, "conseil": "Vérifiez les arguments de l'outil."}
    if resultat.structured_content is not None:
        return resultat.structured_content
    return json.loads(resultat.content[0].text)


def _schema_simple(schema: dict) -> dict:
    """Simplifie un schéma JSON pour le modèle : « texte ou rien » devient « texte facultatif »."""
    propre = {}
    for cle, valeur in schema.items():
        if cle in ("title", "default"):
            continue
        if cle == "anyOf":
            types = [v for v in valeur if v.get("type") != "null"]
            if len(types) == 1:
                propre.update(_schema_simple(types[0]))
                continue
        if isinstance(valeur, dict):
            valeur = _schema_simple(valeur) if cle != "properties" else {
                nom: _schema_simple(sous_schema) for nom, sous_schema in valeur.items()
            }
        propre[cle] = valeur
    return propre


async def outils_pour_le_modele(client) -> list[dict]:
    """Les outils du serveur, au format « function calling » que comprennent les modèles."""
    liste = await client.list_tools()
    return [
        {
            "type": "function",
            "function": {
                "name": outil.name,
                "description": outil.description or "",
                "parameters": _schema_simple(outil.input_schema),
            },
        }
        for outil in liste.tools
        if outil.name in OUTILS_POUR_LE_MODELE
    ]


async def appeler_outil(client, nom: str, arguments: dict) -> dict:
    """Appelle un outil du serveur ; une panne devient une erreur lisible, jamais un plantage."""
    if nom not in OUTILS_POUR_LE_MODELE:
        return {"erreur": f"Outil inconnu ou interdit : {nom}",
                "conseil": "Utilisez rechercher_biens ou detail_bien."}
    try:
        return contenu(await client.call_tool(nom, arguments))
    except Exception as exc:
        return {"erreur": f"Le serveur du catalogue ne répond pas : {exc}",
                "conseil": "Ne proposez aucun bien ; un conseiller va reprendre la demande."}


async def etat_du_catalogue(client) -> dict:
    """Appelle verifier_etat ; en cas de panne, renvoie ok=False."""
    try:
        return contenu(await client.call_tool("verifier_etat", {}))
    except Exception as exc:
        return {"ok": False, "message": f"Serveur injoignable : {exc}"}


async def informations_agence(client) -> str:
    """Le texte de la ressource agence://informations."""
    lecture = await client.read_resource("agence://informations")
    return lecture.contents[0].text