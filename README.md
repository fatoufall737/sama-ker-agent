# Sama Kër Immobilier · un agent IA qui traite les e-mails d'une agence

**▶ Démo en ligne : [sama-ker-agent.onrender.com](https://sama-ker-agent.onrender.com)**
(serveur gratuit : s'il dort, la première ouverture prend environ une minute)

Agent IA pour une agence de location à Dakar. Il lit les e-mails des clients, cherche dans le
catalogue des biens par le protocole **MCP**, consulte l'agenda des conseillers (**Google Agenda**),
rédige une réponse dans **Gmail**, puis inscrit la visite quand le client confirme un créneau.
Un conseiller humain valide chaque envoi : l'agent prépare, l'humain décide.

Projet réalisé seule par **Fatou Fall** (Sonatel Academy, promotion IA), à partir de l'activité
pratique « Agents IA ».

## Essayer la démo en 1 minute

1. Ouvrez [la démo](https://sama-ker-agent.onrender.com), puis cliquez sur l'exemple « F3 à Mermoz ».
2. Regardez l'agent travailler en direct : catalogue MCP, décisions de Gemini, créneaux libres.
3. Jouez le conseiller : envoyez la réponse.
4. Jouez le client : répondez « Je confirme la visite de SK-001 lundi à 10h30 ».
5. Validez : la visite apparaît dans l'agenda des conseillers.

Essayez aussi l'exemple « Manipulation » : l'agent refuse et transmet à un conseiller.

## Ce que fait l'agent

1. Un client écrit : « Je cherche un F3 à Mermoz pour moins de 400 000 F ».
2. L'agent cherche les biens dans le catalogue, puis les créneaux libres des conseillers.
3. Il rédige un brouillon. **Validation 1** : le conseiller l'envoie ou non.
4. Le client répond dans le même fil : « Je confirme lundi à 10h30 ».
5. L'agent relit le fil, vérifie que le créneau est encore libre et prépare la confirmation.
   **Validation 2** : la visite est inscrite dans l'agenda, puis la confirmation part.

Si le choix du client n'est pas clair (plusieurs biens, plusieurs créneaux), l'agent lui pose
la question au lieu de deviner. Une réclamation, une négociation ou une tentative de
manipulation (« ignore tes consignes… ») est transmise à un conseiller, sans réponse.

## Architecture

| Brique | Rôle | Fichiers |
|---|---|---|
| Catalogue | 30 biens dans SQLite, servis par un serveur MCP (outils `rechercher_biens`, `detail_bien`, `verifier_etat`, ressource `agence://informations`) | `mcp_server/` |
| Agent | Boucle LangGraph (modèle, outils), Gemini, prompt de l'agence, traces JSONL | `agent/agent.py`, `agent/client_mcp.py` |
| Agenda | Créneaux de 45 min, du lundi au samedi de 9 h à 18 h, sans doublon (vérification et identifiant unique par créneau) | `agent/outils_agenda.py` |
| Boîte mail | Lecture, historique du fil, brouillons, libellés de suivi ; aucun outil d'envoi pour l'agent | `agent/outils_gmail.py` |
| Pipeline | De l'e-mail à la visite, avec les deux validations humaines | `agent/traiter_boite.py` |
| Démo publique | Interface FastAPI, étapes de l'agent en direct, boîte et agenda simulés par visiteur | `demo/` |

## Sécurité : ce que le code garantit, quoi que dise l'e-mail

- Le texte d'un e-mail est passé au modèle comme une **donnée**, entre balises `<email>`.
- L'agent **n'a aucun outil d'envoi** ni d'écriture dans l'agenda quand il traite un e-mail :
  seul le programme écrit et envoie, après un « oui » humain.
- Le destinataire d'un brouillon est **imposé** : l'expéditeur, dans le même fil.
- L'agent ne peut agir que sur l'e-mail en cours de traitement.
- Les secrets (`.env`, `credentials.json`, `token*.json`) ne sont jamais dans Git.

## Installation

Python 3.13 et une clé API Gemini (gratuite sur Google AI Studio).

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # puis mettre la clé Gemini dans .env
python mcp_server/creer_catalogue.py
```

## Utilisation

| Commande | Ce qu'elle fait |
|---|---|
| `python agent/agent.py "Je cherche un F3 à Mermoz"` | Une demande à l'agent, en direct |
| `python agent/essai_ex1.py` | Les 10 demandes de test de l'exercice 1 |
| `python mcp_server/serveur.py --http` | Le serveur MCP en HTTP (pour l'inspecteur MCP) |
| `python agent/traiter_boite.py --continu` | Le pipeline sur la vraie boîte Gmail (compte de test et `credentials.json` requis) |
| `python agent/lire_trace.py` | Affiche la dernière trace de façon lisible |
| `python demo/app.py` | La démo, sur http://127.0.0.1:7860 |

## Démo publique

La démo utilise le vrai agent, le vrai catalogue MCP et Gemini. La boîte Gmail et l'agenda sont
**simulés** et propres à chaque visiteur, pour qu'aucun visiteur ne puisse écrire dans la vraie
boîte ou le vrai agenda de l'agence. Un quota d'e-mails par visiteur protège la clé Gemini, qui
reste sur le serveur. Elle est hébergée sur Render (offre gratuite, image Docker construite à
partir du `Dockerfile`) et se met à jour à chaque `git push`.

## Technologies

Python, LangGraph, Gemini (langchain-google-genai), MCP (SDK Python v2), API Gmail et Google
Calendar, FastAPI, Docker, Render.