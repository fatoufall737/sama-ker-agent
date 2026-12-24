"""Teste le serveur MCP comme le ferait n'importe quel client MCP.

    python mcp_server/essai_client.py          -> lance le serveur en local (stdio) et le teste
    python mcp_server/essai_client.py --http   -> teste le serveur déjà lancé sur http://127.0.0.1:8000/mcp
"""

import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVEUR = Path(__file__).resolve().parent / "serveur.py"


def contenu(resultat) -> dict:
    """Le résultat d'un outil MCP, en dictionnaire Python."""
    if resultat.structured_content is not None:
        return resultat.structured_content
    return json.loads(resultat.content[0].text)


async def main():
    if "--http" in sys.argv:
        cible = "http://127.0.0.1:8000/mcp"
    else:
        cible = StdioServerParameters(command=sys.executable, args=[str(SERVEUR)])

    async with Client(cible) as client:
        print("Connecté à :", client.server_info.name, client.server_info.version)

        outils = await client.list_tools()
        print("\nOutils :", ", ".join(o.name for o in outils.tools))

        ressources = await client.list_resources()
        print("Ressources :", ", ".join(str(r.uri) for r in ressources.resources))

        print("\nverifier_etat →", contenu(await client.call_tool("verifier_etat", {})))

        r = contenu(await client.call_tool(
            "rechercher_biens", {"quartier": "Mermoz", "pieces_min": 3, "loyer_max": 400000}))
        print("rechercher_biens (F3, Mermoz, 400 000 F) →",
              [b["reference"] for b in r.get("biens", [])])

        print("detail_bien SK-999 →", contenu(await client.call_tool("detail_bien", {"reference": "SK-999"})))

        lecture = await client.read_resource("agence://informations")
        print("\nRessource agence://informations (début) :")
        print("\n".join(lecture.contents[0].text.splitlines()[:8]))


asyncio.run(main())