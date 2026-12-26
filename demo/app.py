"""Démo publique de l'agent Sama Kër Immobilier (FastAPI).

    python demo/app.py          -> http://127.0.0.1:7860

Le visiteur écrit un e-mail comme un client, regarde l'agent travailler en direct
(appels au modèle et aux outils), puis joue le rôle du conseiller : il valide ou refuse.
La boîte et l'agenda sont simulés (demo/simulation.py) ; le catalogue MCP et Gemini sont réels.

Protections, parce que la page est publique :
- la clé Gemini reste sur le serveur (variable d'environnement), jamais dans la page ;
- chaque visiteur a sa propre session : personne ne voit les essais des autres ;
- quota d'e-mails par visiteur et par jour, pour protéger le quota gratuit de Gemini ;
- un seul traitement à la fois par visiteur, et un nombre limité de traitements simultanés ;
- e-mails limités en longueur.
"""

import asyncio
import os
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))
import moteur  # noqa: E402

DOSSIER = Path(__file__).resolve().parent
EMAILS_PAR_HEURE = int(os.environ.get("DEMO_EMAILS_PAR_HEURE", "15"))   # par visiteur
EMAILS_PAR_JOUR = int(os.environ.get("DEMO_EMAILS_PAR_JOUR", "300"))    # pour toute la démo
TRAITEMENTS_SIMULTANES = int(os.environ.get("DEMO_TRAITEMENTS_SIMULTANES", "3"))
LONGUEUR_MAX = 1500
ENTETE_SESSION = "x-session"  # l'identifiant de session, gardé par la page (localStorage)

app = FastAPI(title="Sama Kër Immobilier · démo de l'agent", docs_url=None, redoc_url=None)
_par_visiteur: dict[str, deque] = defaultdict(deque)
_aujourdhui = {"jour": time.strftime("%Y-%m-%d"), "nombre": 0}
_en_cours: set[str] = set()
_simultanes = asyncio.Semaphore(TRAITEMENTS_SIMULTANES)


class Email(BaseModel):
    prenom: str = Field(default="", max_length=40)
    sujet: str = Field(default="", max_length=120)
    texte: str = Field(min_length=1, max_length=LONGUEUR_MAX)
    fil_id: str | None = None


class Decision(BaseModel):
    message_id: str
    accord: bool


def _visiteur(requete: Request) -> str:
    transfere = requete.headers.get("x-forwarded-for", "")
    return transfere.split(",")[0].strip() or (requete.client.host if requete.client else "?")


def _quota(requete: Request) -> str | None:
    """Un message d'erreur si le visiteur ou la démo a atteint sa limite, sinon None."""
    jour = time.strftime("%Y-%m-%d")
    if _aujourdhui["jour"] != jour:
        _aujourdhui.update(jour=jour, nombre=0)
    if _aujourdhui["nombre"] >= EMAILS_PAR_JOUR:
        return "La démo a atteint sa limite d'e-mails pour aujourd'hui. Revenez demain !"
    historique = _par_visiteur[_visiteur(requete)]
    while historique and time.time() - historique[0] > 3600:
        historique.popleft()
    if len(historique) >= EMAILS_PAR_HEURE:
        return f"Vous avez envoyé {EMAILS_PAR_HEURE} e-mails en une heure : faites une pause, puis réessayez."
    return None


def _session(requete: Request) -> moteur.Session:
    # Pas de cookie : sur Hugging Face, la page est affichée dans un cadre (iframe), où les
    # navigateurs bloquent souvent les cookies. La page renvoie l'identifiant dans un en-tête.
    return moteur.session(requete.headers.get(ENTETE_SESSION))


def _avec_session(reponse, s: moteur.Session):
    reponse.headers[ENTETE_SESSION] = s.id
    return reponse


@app.get("/")
def page():
    return FileResponse(DOSSIER / "static" / "index.html")


@app.get("/api/etat")
def etat(requete: Request):
    s = _session(requete)
    return _avec_session(JSONResponse({**moteur.etat(s), "session": s.id}), s)


@app.get("/api/catalogue")
def catalogue():
    return moteur.catalogue()


@app.post("/api/emails")
async def envoyer_email(email: Email, requete: Request):
    s = _session(requete)
    refus = _quota(requete)
    if refus is None and s.id in _en_cours:
        refus = "L'agent traite déjà votre e-mail précédent : attendez la fin."
    if refus:
        return _avec_session(JSONResponse({"erreur": refus}, status_code=429), s)
    _par_visiteur[_visiteur(requete)].append(time.time())
    _aujourdhui["nombre"] += 1
    _en_cours.add(s.id)

    file: asyncio.Queue = asyncio.Queue()

    async def travailler():
        try:
            async with _simultanes:
                resultat = await moteur.traiter(s, email.prenom, email.sujet, email.texte, email.fil_id,
                                                file.put_nowait)
            file.put_nowait({"type": "resultat", "resultat": resultat})
        except Exception as exc:  # l'interface affiche l'erreur au lieu de rester bloquée
            file.put_nowait({"type": "erreur", "titre": "Le traitement a échoué", "detail": str(exc)[:300]})
        finally:
            _en_cours.discard(s.id)
            file.put_nowait(None)

    tache = asyncio.create_task(travailler())

    async def flux():
        """Server-Sent Events : une ligne « data: … » par étape de l'agent."""
        while True:
            etape = await file.get()
            if etape is None:
                break
            yield f"data: {moteur.en_json(etape)}\n\n"
        await tache

    reponse = StreamingResponse(flux(), media_type="text/event-stream",
                                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    return _avec_session(reponse, s)


@app.post("/api/valider")
async def valider(decision: Decision, requete: Request):
    s = _session(requete)
    resultat = await moteur.valider(s, decision.message_id, decision.accord)
    return _avec_session(JSONResponse({**resultat, "etat": moteur.etat(s)}), s)


@app.post("/api/recommencer")
def recommencer(requete: Request):
    """Une boîte et un agenda neufs pour le visiteur."""
    s = moteur.session(None)
    return _avec_session(JSONResponse({**moteur.etat(s), "session": s.id}), s)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.environ.get("HOTE", "127.0.0.1"), port=int(os.environ.get("PORT", "7860")))