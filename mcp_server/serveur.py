"""Serveur MCP du catalogue de Sama Kër Immobilier.

Il expose à n'importe quel client MCP :
- l'outil rechercher_biens : chercher les biens disponibles ;
- l'outil detail_bien : la fiche d'un bien à partir de sa référence ;
- l'outil verifier_etat : vérifier que le serveur et la base fonctionnent ;
- la ressource agence://informations : horaires de visite, zones couvertes, conditions.

Lancement, depuis la racine du projet :
    python mcp_server/serveur.py          -> transport local (stdio)
    python mcp_server/serveur.py --http   -> transport HTTP sur http://127.0.0.1:8000/mcp
"""

import sqlite3
import sys

from mcp.server.mcpserver import MCPServer

import catalogue

NOMBRE_BIENS_ATTENDU = 30

serveur = MCPServer(
    name="sama-ker-catalogue",
    title="Catalogue de Sama Kër Immobilier",
    version="1.0.0",
    instructions=(
        "Catalogue des biens à louer de l'agence Sama Kër Immobilier, à Dakar. "
        "Utilisez rechercher_biens pour trouver des biens disponibles, detail_bien pour la fiche "
        "d'un bien, et lisez la ressource agence://informations pour les horaires de visite, "
        "les quartiers couverts et les conditions de location. Ne proposez jamais un bien "
        "qui ne figure pas dans les résultats des outils."
    ),
)

# Les deux outils métier de l'exercice 1, servis tels quels : même code, même description.
serveur.tool(title="Rechercher des biens")(catalogue.rechercher_biens)
serveur.tool(title="Fiche d'un bien")(catalogue.detail_bien)


@serveur.tool(title="Vérifier l'état du catalogue")
def verifier_etat() -> dict:
    """Vérifie que le catalogue est utilisable avant de traiter une demande.

    Contrôle que le serveur répond, que la base s'ouvre et qu'elle contient bien
    les 30 biens attendus. Renvoie {"ok": true/false, "controles": {...}, "message": ...}.
    Si "ok" vaut false, ne proposez aucun bien et transmettez la demande à un conseiller.
    """
    controles = {"serveur_joignable": True, "base_ouverte": False, "nombre_biens": 0}
    try:
        with sqlite3.connect(f"file:{catalogue.CHEMIN_BASE}?mode=ro", uri=True) as connexion:
            controles["base_ouverte"] = True
            controles["nombre_biens"] = connexion.execute("SELECT COUNT(*) FROM biens").fetchone()[0]
    except sqlite3.Error as exc:
        return {"ok": False, "controles": controles,
                "message": f"Base inaccessible : {exc}. Lancez python mcp_server/creer_catalogue.py"}

    ok = controles["nombre_biens"] == NOMBRE_BIENS_ATTENDU
    message = ("Catalogue opérationnel." if ok else
               f"La base contient {controles['nombre_biens']} biens au lieu de {NOMBRE_BIENS_ATTENDU}.")
    return {"ok": ok, "controles": controles, "message": message}


@serveur.resource(
    "agence://informations",
    name="informations-agence",
    title="Informations sur l'agence",
    description="Horaires de visite, quartiers couverts et conditions de location de Sama Kër Immobilier.",
    mime_type="text/markdown",
)
def informations_agence() -> str:
    try:
        quartiers = ", ".join(catalogue.quartiers_couverts())
    except Exception:
        quartiers = "liste momentanément indisponible"
    return f"""# Sama Kër Immobilier

Agence de location à Dakar : appartements, studios, villas et chambres.

## Horaires de visite
- Du lundi au samedi, de 9 h à 18 h (heure de Dakar, fuseau Africa/Dakar).
- Une visite dure 45 minutes et se fait toujours avec un conseiller.
- Pas de visite le dimanche ni les jours fériés.

## Quartiers couverts
{quartiers}.

## Conditions de location
- Caution : deux mois de loyer, rendue en fin de bail après l'état des lieux.
- Avance : un mois de loyer payé à la signature.
- Frais d'agence : un mois de loyer, payés une seule fois.
- Bail d'un an, renouvelable.
- Pièces à fournir : carte d'identité, trois derniers bulletins de salaire
  ou attestation de revenus.
- Les loyers ne se négocient pas avec l'assistant : toute demande est transmise à un conseiller.

## Contact
Trois conseillers répondent aux e-mails du lundi au samedi.
"""


def lancer_http(port: int = 8000):
    """Transport HTTP. Le CORS autorise les pages ouvertes sur ce PC (l'inspecteur MCP,
    par exemple) à appeler le serveur directement depuis le navigateur."""
    import uvicorn
    from starlette.middleware.cors import CORSMiddleware

    application = serveur.streamable_http_app()
    application.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["mcp-session-id", "mcp-protocol-version"],
    )
    print(f"Serveur MCP en HTTP : http://127.0.0.1:{port}/mcp  (Ctrl+C pour arrêter)", file=sys.stderr)
    uvicorn.run(application, host="127.0.0.1", port=port)


if __name__ == "__main__":
    if "--http" in sys.argv:
        lancer_http()
    else:
        serveur.run()  # stdio : le client lance le serveur et lui parle par l'entrée/sortie standard