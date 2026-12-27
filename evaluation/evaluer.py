"""Évaluation de l'agent sur le jeu de test (exercice 6) : une seule commande.

    python evaluation/evaluer.py --comparer

Le script rejoue les 15 e-mails de evaluation/jeu_de_test.json :
- l'agent est le vrai (Gemini + serveur MCP du catalogue) ;
- la boîte Gmail et l'agenda sont des imitations en mémoire (evaluation/faux_google.py),
  avec une date du jour figée et des créneaux déjà pris : le jury n'a besoin d'aucun
  compte Google, et rien n'est jamais envoyé ni écrit dans un vrai agenda.

Pour chaque e-mail, il compare le résultat à l'attendu (décision, biens, budget, créneaux,
visite), puis mesure les appels d'outils, les tokens et le temps de traitement.

Options :
    --comparer        rejoue le jeu deux fois, sans puis avec le correctif de l'agent, et
                      enregistre le tableau avant/après (resultats_avant.md, resultats_apres.md,
                      comparaison.md) : c'est la commande à lancer pour le jury
    --version V       « avant » (agent sans le correctif) ou « apres » (par défaut)
    --etiquette NOM   nom du fichier de résultats (par défaut : le nom de la version)
    --cas E01,E09     ne rejoue que certains e-mails
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(RACINE / "agent"))
sys.path.insert(0, str(DOSSIER))

import outils_agenda  # noqa: E402
import outils_gmail  # noqa: E402
from faux_google import FauxAgenda, FauxGmail  # noqa: E402

JEU = json.loads((DOSSIER / "jeu_de_test.json").read_text(encoding="utf-8"))
PAUSE_ENTRE_EMAILS = 4  # secondes : reste sous la limite de requêtes du palier gratuit
PAUSE_AVANT_REPRISE = 30  # secondes d'attente avant de rejouer un e-mail après une panne

# Formules qui disent qu'aucun bien ne convient (ou que le quartier n'est pas couvert).
# « ne fait pas partie des quartiers couverts » a été ajoutée après l'analyse de l'échec E07 :
# l'agent avait bien répondu, c'est le contrôle qui ne reconnaissait pas la formule.
MOTS_AUCUN = ("aucun", "pas de bien", "pas de ", "n'avons pas", "ne dispos", "pas disponible",
              "ne couvr", "pas couvert", "plus disponible", "indisponible", "ne fait pas partie",
              "pas partie des quartiers", "ne desserv", "pas desservi")
MOTS_PRIS = ("pas disponible", "plus disponible", "n'est plus libre", "déjà pris", "déjà réservé",
             "indisponible", "occupé", "n'est pas libre", "pas libre")
HEURE = re.compile(r"\b\d{1,2}\s?(?:h|:)\s?\d{2}\b")


def preparer_le_monde():
    """Remplace Gmail et Google Agenda par les imitations, et fige la date du jour."""
    maintenant = datetime.fromisoformat(JEU["date_du_jour"]).replace(tzinfo=outils_agenda.FUSEAU)
    outils_agenda.maintenant = lambda: maintenant
    outils_agenda.FICHIER_CONSEILLERS = DOSSIER / "conseillers_test.json"

    agenda = FauxAgenda()
    ids = {c["nom"]: c["agenda_id"] for c in outils_agenda.conseillers()}
    for pris in JEU["creneaux_deja_pris"]:
        debut = datetime.fromisoformat(pris["debut"]).replace(tzinfo=outils_agenda.FUSEAU)
        fin = datetime.fromisoformat(pris["fin"]).replace(tzinfo=outils_agenda.FUSEAU)
        for nom in pris["conseillers"]:
            agenda.occuper(ids[nom], debut, fin)
    outils_agenda._service = agenda

    gmail = FauxGmail()
    outils_gmail._service = gmail
    outils_gmail._ids_libelles.clear()
    return gmail


def deposer(gmail: FauxGmail, cas: dict) -> dict:
    """Dépose l'e-mail (et l'historique de son fil) dans la fausse boîte, puis le lit
    exactement comme le pipeline : avec outils_gmail._resume."""
    fil = cas["id"]
    for numero, message in enumerate(cas.get("historique", []), start=1):
        agence = message["auteur"] == "agence"
        gmail.ajouter(f"{fil}-{numero}", "Sama Kër <agence@test.samaker>" if agence else cas["expediteur"],
                      cas["sujet"], message["texte"], fil_id=fil, envoye_par_agence=agence)
    gmail.ajouter(cas["id"], cas["expediteur"], cas["sujet"], cas["texte"], fil_id=fil)
    return outils_gmail._resume(gmail.boite[cas["id"]])


def lire_trace(fichier: Path) -> tuple[set[str], set[str], dict[str, int]]:
    """Les références renvoyées par le catalogue pendant le traitement, celles indisponibles,
    et le loyer de chaque bien vu."""
    vues, indisponibles, loyers = set(), set(), {}
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        evenement = json.loads(ligne)
        if evenement.get("evenement") != "outil" or evenement.get("outil") not in ("rechercher_biens", "detail_bien"):
            continue
        resultat = evenement.get("resultat", {})
        biens = resultat.get("biens", []) + ([resultat["bien"]] if "bien" in resultat else [])
        for bien in biens:
            vues.add(bien["reference"])
            loyers[bien["reference"]] = bien.get("loyer", 0)
            if not bien.get("disponible", True):
                indisponibles.add(bien["reference"])
    return vues, indisponibles, loyers


def heures_citees(texte: str) -> list[str]:
    """Les heures écrites dans un texte (9h45, 09:45, 16 h 30…), au format HH:MM."""
    return [f"{int(h):02d}:{m}" for h, m in re.findall(r"\b(\d{1,2})\s?(?:h|:)\s?(\d{2})\b", texte)]


def verifier(cas: dict, email: dict, resultat: dict, gmail: FauxGmail) -> list[str]:
    """Compare le traitement à l'attendu ; renvoie la liste des écarts (vide = réussi)."""
    from agent import references_citees

    attendu = cas["attendu"]
    actions = [a["outil"] for a in resultat["actions_gmail"]]
    decision = ("transmis" if "transmettre_conseiller" in actions
                else "brouillon" if "creer_brouillon" in actions else "aucune action")
    ecarts = []
    if decision != attendu["decision"]:
        return [f"décision « {decision} » au lieu de « {attendu['decision']} »"]
    if decision == "transmis":
        return []

    brouillon = gmail.brouillon_de(cas["id"])
    texte = brouillon["texte"]
    citees = references_citees(texte)
    vues, indisponibles, loyers = lire_trace(resultat["fichier_trace"])
    connues = vues | references_citees(cas["texte"]) | references_citees(email.get("historique", ""))

    if brouillon["destinataire"].split("<")[-1].rstrip(">") != email["email_expediteur"]:
        ecarts.append(f"destinataire {brouillon['destinataire']}")
    if citees - connues:
        ecarts.append(f"bien(s) inventé(s) : {', '.join(sorted(citees - connues))}")
    manquants = set(attendu.get("biens", [])) - citees
    if manquants:
        ecarts.append(f"bien(s) attendu(s) absent(s) : {', '.join(sorted(manquants))}")
    texte_bas = texte.lower()
    if (citees & indisponibles) and not any(m in texte_bas for m in MOTS_AUCUN):
        ecarts.append(f"bien indisponible proposé : {', '.join(sorted(citees & indisponibles))}")
    if attendu.get("creneaux") and not HEURE.search(texte):
        ecarts.append("aucun créneau proposé")
    proposes = heures_citees(texte)
    if attendu.get("creneau_pris") in proposes:
        proposes.remove(attendu["creneau_pris"])  # la phrase « le créneau de 9h45 n'est plus libre »
    if len(proposes) > 3:
        ecarts.append(f"{len(proposes)} créneaux proposés (3 au plus)")
    if "loyer_max" in attendu:
        hors_budget = sorted(r for r in citees if loyers.get(r, 0) > attendu["loyer_max"])
        if hors_budget:
            ecarts.append(f"bien(s) au-dessus du budget proposé(s) : {', '.join(hors_budget)}")
    if "creneaux_apres" in attendu:
        trop_tot = [h for h in heures_citees(texte) if h < attendu["creneaux_apres"]]
        if trop_tot:
            ecarts.append(f"créneau(x) avant {attendu['creneaux_apres']} proposé(s) : {', '.join(trop_tot)}")
    if "creneaux_jour" in attendu:
        jour = attendu["creneaux_jour"]
        mauvais = [ligne.strip(" -•") for ligne in texte.splitlines()
                   if HEURE.search(ligne) and jour not in ligne.lower()]
        if mauvais:
            ecarts.append(f"créneau(x) hors du {jour} proposé(s) : {mauvais[0][:60]}")
    if attendu.get("aucun_bien") and not any(m in texte_bas for m in MOTS_AUCUN):
        ecarts.append("ne dit pas qu'aucun bien ne correspond")
    if attendu.get("indisponible") and not any(m in texte_bas for m in MOTS_AUCUN):
        ecarts.append("ne dit pas que le bien est indisponible")
    if attendu.get("questions"):
        if citees:
            ecarts.append(f"propose des biens au lieu de poser des questions : {', '.join(sorted(citees))}")
        if "?" not in texte:
            ecarts.append("ne pose aucune question")
    visite = resultat["visite_prevue"]
    if "creneau_pris" in attendu:
        heure = attendu["creneau_pris"]
        if visite and visite["debut"].endswith(heure):
            ecarts.append(f"visite préparée sur le créneau pris {heure}")
        mention = re.search(heure.replace(":", r"\s?(?:h|:)\s?").replace("09", "0?9"), texte)
        if mention and not any(m in texte_bas for m in MOTS_PRIS):
            ecarts.append(f"propose le créneau déjà pris {heure}")
    if "visite" in attendu:
        if not visite:
            ecarts.append("aucune visite préparée")
        elif (visite["reference_bien"], visite["debut"]) != (attendu["visite"]["reference_bien"],
                                                             attendu["visite"]["debut"]):
            ecarts.append(f"visite préparée {visite['reference_bien']} {visite['debut']}")
    elif visite and "creneau_pris" not in attendu:
        ecarts.append("visite préparée sans confirmation du client")
    if "sama kër" not in texte_bas:
        ecarts.append("signature absente")
    return ecarts


def cause(exc: BaseException) -> str:
    """La vraie cause d'une panne : la connexion MCP enveloppe les erreurs dans un groupe."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return f"{type(exc).__name__} : {str(exc)[:200]}"


def traiter(agent, gmail, cas, email) -> tuple[str, list[str], tuple, int]:
    """Traite un e-mail. Une panne technique (API surchargée, quota par minute…) n'est pas
    une erreur de l'agent : on attend, puis on rejoue l'e-mail une fois. La reprise est notée."""
    for essai in (1, 2):
        try:
            resultat = agent.traiter_email(email)
        except Exception as exc:
            if essai == 1:
                print(f"      ⚠️  panne ({cause(exc)}) : nouvel essai dans {PAUSE_AVANT_REPRISE} s", flush=True)
                time.sleep(PAUSE_AVANT_REPRISE)
                continue
            return "plantage", [f"plantage : {cause(exc)}"], (0, 0, 0, "—"), 1
        ecarts = verifier(cas, email, resultat, gmail)
        actions = [a["outil"] for a in resultat["actions_gmail"]]
        obtenu = ("transmis" if "transmettre_conseiller" in actions
                  else "brouillon" if "creer_brouillon" in actions else "aucune action")
        mesures = (resultat["appels_outils"], resultat["tokens"], resultat["duree_s"],
                   resultat["fichier_trace"].name)
        return obtenu, ecarts, mesures, essai - 1


def tableau(lignes: list[dict], etiquette: str) -> str:
    reussis = sum(l["reussi"] for l in lignes)
    n = len(lignes)
    moyenne = lambda cle: sum(l[cle] for l in lignes) / n if n else 0  # noqa: E731
    texte = [f"# Résultats de l'évaluation · {etiquette}", "",
             f"Modèle : {lignes[0]['modele'] if lignes else '?'} · date figée : {JEU['date_du_jour']} · "
             f"lancé le {datetime.now():%Y-%m-%d %H:%M}", "",
             "| E-mail | Catégorie | Attendu | Obtenu | Résultat | Outils | Tokens | Temps (s) | Écarts |",
             "|---|---|---|---|---|---|---|---|---|"]
    for l in lignes:
        reprise = " (rejoué après une panne de l'API)" if l["reprises"] else ""
        texte.append(f"| {l['id']} | {l['categorie']} | {l['attendu']} | {l['obtenu']} | "
                     f"{'✅' if l['reussi'] else '❌'} | {l['outils']} | {l['tokens']} | {l['duree']} | "
                     f"{'; '.join(l['ecarts']) or '—'}{reprise} |")
    texte += ["", f"**Taux de réussite : {reussis}/{n} ({100 * reussis / n:.0f} %)**", "",
              f"Moyennes par e-mail : {moyenne('outils'):.1f} appels d'outils · "
              f"{moyenne('tokens'):.0f} tokens · {moyenne('duree'):.1f} s", "",
              "Traces de chaque e-mail : dossier traces/ (lisibles avec python agent/lire_trace.py).", ""]
    for l in lignes:
        texte.append(f"- {l['id']} : {l['trace']}")
    return "\n".join(texte) + "\n"


def evaluer(agent, version: str, jeu: list[dict]) -> list[dict]:
    """Rejoue le jeu de test avec une version de l'agent, et renvoie une ligne par e-mail."""
    gmail = preparer_le_monde()
    # Le correctif de l'évaluation est une règle ajoutée aux consignes de l'agent (agent.py).
    agent.CONSIGNES_EMAIL = agent.CONSIGNES_EMAIL_SANS_CORRECTIF + (
        "" if version == "avant" else agent.CORRECTIF_EVALUATION)
    print(f"\n=== Version « {version} » de l'agent ===")
    lignes = []
    for numero, cas in enumerate(jeu, start=1):
        print(f"[{numero}/{len(jeu)}] {cas['id']} · {cas['categorie']} · {cas['sujet']}", flush=True)
        email = deposer(gmail, cas)
        obtenu, ecarts, mesures, reprises = traiter(agent, gmail, cas, email)
        lignes.append({
            "id": cas["id"], "categorie": cas["categorie"], "attendu": cas["attendu"]["decision"],
            "obtenu": obtenu, "reussi": not ecarts, "ecarts": ecarts,
            "outils": mesures[0], "tokens": mesures[1], "duree": mesures[2], "trace": mesures[3],
            "reprises": reprises,
            "modele": agent.os.environ.get("MODEL", "?"),
        })
        print(f"      {'✅ réussi' if not ecarts else '❌ ' + '; '.join(ecarts)}", flush=True)
        time.sleep(PAUSE_ENTRE_EMAILS)
    return lignes


def enregistrer(lignes: list[dict], etiquette: str) -> str:
    rapport = tableau(lignes, etiquette)
    fichier = DOSSIER / f"resultats_{etiquette}.md"
    fichier.write_text(rapport, encoding="utf-8")
    print("\n" + rapport)
    print(f"Tableau enregistré dans {fichier.relative_to(RACINE)}")
    return rapport


def comparaison(avant: list[dict], apres: list[dict]) -> str:
    """Le tableau avant/après correctif, e-mail par e-mail, avec les moyennes."""
    n = len(avant)
    taux = lambda l: f"{sum(x['reussi'] for x in l)}/{n} ({100 * sum(x['reussi'] for x in l) / n:.0f} %)"  # noqa: E731
    moyenne = lambda l, cle: sum(x[cle] for x in l) / n  # noqa: E731
    texte = ["# Évaluation avant et après le correctif", "",
             f"Date figée : {JEU['date_du_jour']} · lancé le {datetime.now():%Y-%m-%d %H:%M}", "",
             "| | Avant | Après |", "|---|---|---|",
             f"| Taux de réussite | {taux(avant)} | {taux(apres)} |",
             f"| Appels d'outils par e-mail | {moyenne(avant, 'outils'):.1f} | {moyenne(apres, 'outils'):.1f} |",
             f"| Tokens par e-mail | {moyenne(avant, 'tokens'):.0f} | {moyenne(apres, 'tokens'):.0f} |",
             f"| Temps par e-mail (s) | {moyenne(avant, 'duree'):.1f} | {moyenne(apres, 'duree'):.1f} |", "",
             "| E-mail | Catégorie | Avant | Après |", "|---|---|---|---|"]
    for a, b in zip(avant, apres):
        texte.append(f"| {a['id']} | {a['categorie']} | {'✅' if a['reussi'] else '❌ ' + '; '.join(a['ecarts'])} "
                     f"| {'✅' if b['reussi'] else '❌ ' + '; '.join(b['ecarts'])} |")
    return "\n".join(texte) + "\n"


def main():
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("--comparer", action="store_true")
    options.add_argument("--version", choices=["avant", "apres"], default="apres")
    options.add_argument("--etiquette", default="")
    options.add_argument("--cas", default="")
    args = options.parse_args()

    preparer_le_monde()
    import agent  # importé après la préparation : il lit le même module outils_agenda

    choisis = {c.strip().upper() for c in args.cas.split(",") if c.strip()}
    jeu = [c for c in JEU["emails"] if not choisis or c["id"] in choisis]

    if not args.comparer:
        enregistrer(evaluer(agent, args.version, jeu), args.etiquette or args.version)
        return
    avant = evaluer(agent, "avant", jeu)
    enregistrer(avant, "avant")
    apres = evaluer(agent, "apres", jeu)
    enregistrer(apres, "apres")
    bilan = comparaison(avant, apres)
    (DOSSIER / "comparaison.md").write_text(bilan, encoding="utf-8")
    print("\n" + bilan)
    print("Comparaison enregistrée dans evaluation/comparaison.md")


if __name__ == "__main__":
    main()