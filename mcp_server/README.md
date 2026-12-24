# Serveur MCP du catalogue Sama Kër Immobilier

Ce serveur expose le catalogue de l'agence Sama Kër Immobilier (30 biens à louer à Dakar)
à **n'importe quel client MCP** : un agent LangGraph, un autre framework, Claude Desktop
ou l'inspecteur MCP. Le client n'a besoin d'aucun code de ce dépôt, seulement de ce document.

- **Nom du serveur** : `sama-ker-catalogue` (version 1.0.0)
- **SDK** : SDK MCP officiel pour Python, version 2 (`MCPServer`, le nouveau nom de FastMCP)
- **Données** : base SQLite `mcp_server/catalogue.db`, créée par `creer_catalogue.py`

## Démarrage

Depuis la racine du dépôt, avec Python 3.10 ou plus récent :

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (sous macOS ou Linux : source .venv/bin/activate)
pip install -r requirements.txt
python mcp_server/creer_catalogue.py
```

Le serveur se lance ensuite de deux façons :

| Transport | Commande | Adresse |
|---|---|---|
| Local (stdio) | `python mcp_server/serveur.py` | le client lance lui-même cette commande |
| HTTP (Streamable HTTP) | `python mcp_server/serveur.py --http` | `http://127.0.0.1:8000/mcp` |

En stdio, **ne lancez pas le serveur à la main** : c'est le client qui le démarre et lui parle
par l'entrée et la sortie standard. En HTTP, le serveur tourne seul et plusieurs clients
peuvent s'y connecter.

## Outils

### `rechercher_biens`

Cherche les biens **disponibles** du catalogue. Tous les critères sont facultatifs ;
ceux qui sont donnés doivent tous être respectés. Les biens déjà loués ne sont jamais renvoyés.

| Argument | Type | Description | Exemple |
|---|---|---|---|
| `quartier` | texte | quartier de Dakar ; majuscules, accents et tirets sans importance | `"Mermoz"`, `"sacre coeur"` |
| `type_bien` | texte | `studio`, `appartement`, `villa` ou `chambre` | `"appartement"` |
| `pieces_min` | entier | nombre minimal de pièces (un F3 a 3 pièces) | `3` |
| `loyer_max` | entier | loyer mensuel maximal en francs CFA | `400000` |
| `meuble` | booléen | `true` pour meublé, `false` pour vide | `true` |

Exemple d'appel :

```json
{"quartier": "Mermoz", "pieces_min": 3, "loyer_max": 400000}
```

Résultat :

```json
{
  "nombre": 2,
  "biens": [
    {"reference": "SK-001", "type": "appartement", "quartier": "Mermoz", "loyer": 350000,
     "pieces": 3, "adresse": "Rue MZ-12, Mermoz Pyrotechnie", "disponible": true, "meuble": false},
    {"reference": "SK-002", "type": "appartement", "quartier": "Mermoz", "loyer": 380000,
     "pieces": 3, "adresse": "Avenue Cheikh Anta Diop, Mermoz", "disponible": true, "meuble": true}
  ]
}
```

Si aucun bien ne correspond, `nombre` vaut 0 et `message` l'explique :

```json
{"nombre": 0, "biens": [], "message": "Aucun bien disponible ne correspond à ces critères. ..."}
```

### `detail_bien`

Donne la fiche complète d'un bien, disponible ou non, à partir de sa référence.

| Argument | Type | Description | Exemple |
|---|---|---|---|
| `reference` | texte, obligatoire | référence du bien, de `SK-001` à `SK-030` (casse sans importance) | `"SK-027"` |

```json
{"reference": "SK-027"}
```

```json
{"bien": {"reference": "SK-027", "type": "appartement", "quartier": "Ngor", "loyer": 400000,
          "pieces": 3, "adresse": "Village de Ngor, rue NG-10", "disponible": true, "meuble": true}}
```

### `verifier_etat`

Vérifie, sans argument, que le serveur répond, que la base s'ouvre et qu'elle contient les 30 biens.
À appeler avant de traiter une demande : si `ok` vaut `false`, ne proposez aucun bien.

```json
{"ok": true,
 "controles": {"serveur_joignable": true, "base_ouverte": true, "nombre_biens": 30},
 "message": "Catalogue opérationnel."}
```

Chaque outil renvoie **un objet JSON**, dans le premier élément texte du résultat MCP
(`content[0].text`).

### Erreurs

Les outils ne plantent pas : en cas de problème, ils renvoient une clé `erreur`,
qui décrit le problème, et une clé `conseil`, qui dit comment corriger l'appel.

```json
{"erreur": "Le quartier « Rufisque » n'est pas couvert par l'agence.",
 "conseil": "Quartiers couverts : Almadies, Fann, Grand Yoff, Keur Massar, Liberté 6, Mermoz, Ngor, Ouakam, Plateau, Point E, Sacré-Cœur, Yoff. ..."}
```

Un argument du mauvais type (par exemple `"pieces_min": "trois"`) est refusé par le serveur
avant même d'atteindre l'outil : le client reçoit un résultat marqué `isError`.

## Ressource

| URI | Format | Contenu |
|---|---|---|
| `agence://informations` | Markdown | horaires de visite (lundi au samedi, 9 h à 18 h, 45 minutes, fuseau Africa/Dakar), quartiers couverts, conditions de location (caution, avance, frais, pièces à fournir) |

Un agent peut l'ajouter à son prompt pour répondre aux questions pratiques à partir de la source.

## Se brancher sur le serveur

### Depuis Python (SDK MCP officiel, version 2)

```python
import asyncio
import json
import sys

from mcp import Client, StdioServerParameters


async def main():
    # En local : le client lance le serveur. En HTTP : Client("http://127.0.0.1:8000/mcp")
    serveur = StdioServerParameters(command=sys.executable, args=["mcp_server/serveur.py"])
    async with Client(serveur) as client:
        outils = await client.list_tools()
        print([o.name for o in outils.tools])

        resultat = await client.call_tool(
            "rechercher_biens", {"quartier": "Mermoz", "pieces_min": 3, "loyer_max": 400000}
        )
        print(json.loads(resultat.content[0].text))  # chaque outil renvoie un objet JSON

        fiche = await client.read_resource("agence://informations")
        print(fiche.contents[0].text)


asyncio.run(main())
```

Le script `mcp_server/essai_client.py` fait ce parcours complet :

```bash
python mcp_server/essai_client.py          # en local
python mcp_server/essai_client.py --http   # serveur lancé avec --http
```

### Depuis un client configuré par fichier JSON (Claude Desktop, Cursor…)

Remplacez les chemins par ceux de votre ordinateur :

```json
{
  "mcpServers": {
    "sama-ker-catalogue": {
      "command": "C:\\chemin\\vers\\sama-ker-agent\\.venv\\Scripts\\python.exe",
      "args": ["C:\\chemin\\vers\\sama-ker-agent\\mcp_server\\serveur.py"]
    }
  }
}
```

### Avec l'inspecteur MCP

Il faut Node.js. En local :

```bash
npx @modelcontextprotocol/inspector python mcp_server/serveur.py
```

En HTTP : lancez `python mcp_server/serveur.py --http`, puis `npx @modelcontextprotocol/inspector`,
et ajoutez un serveur de type **Streamable HTTP** à l'adresse `http://127.0.0.1:8000/mcp`.
Le serveur autorise les pages ouvertes sur la même machine (`localhost`, `127.0.0.1`) à l'appeler
depuis le navigateur.

## Vérification

Le serveur a été vérifié à l'inspecteur MCP en local (stdio) puis en HTTP : les trois outils
et la ressource sont listés, et `rechercher_biens` et `verifier_etat` renvoient les résultats ci-dessus.

## Fichiers

| Fichier | Rôle |
|---|---|
| `serveur.py` | le serveur MCP : outils, ressource, transports stdio et HTTP |
| `catalogue.py` | les fonctions métier `rechercher_biens` et `detail_bien` |
| `creer_catalogue.py` | crée la base SQLite des 30 biens |
| `essai_outils.py` | essaie les fonctions métier sans passer par MCP |
| `essai_client.py` | essaie le serveur comme un client MCP, en local ou en HTTP |