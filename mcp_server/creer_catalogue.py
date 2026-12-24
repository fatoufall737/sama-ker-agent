"""Crée la base SQLite du catalogue de Sama Kër Immobilier : 30 biens fictifs.

Lancement, depuis la racine du projet :
    python mcp_server/creer_catalogue.py

Le script peut être relancé autant de fois que l'on veut : il recrée la base
à neuf, avec toujours les mêmes 30 biens.
"""

import sqlite3
from pathlib import Path

# La base est créée à côté de ce script : mcp_server/catalogue.db
CHEMIN_BASE = Path(__file__).parent / "catalogue.db"

# (référence, type, quartier, loyer en F CFA par mois, pièces, adresse, disponible, meublé)
# Pièces à la façon de Dakar : un F3 compte 3 pièces (un salon et deux chambres).
BIENS = [
    ("SK-001", "appartement", "Mermoz",       350_000, 3, "Rue MZ-12, Mermoz Pyrotechnie",          1, 0),
    ("SK-002", "appartement", "Mermoz",       380_000, 3, "Avenue Cheikh Anta Diop, Mermoz",         1, 1),
    ("SK-003", "appartement", "Mermoz",       450_000, 3, "Rue MZ-27, Mermoz",                       1, 0),
    ("SK-004", "appartement", "Mermoz",       550_000, 4, "Rue MZ-5, Mermoz Sotrac",                 0, 0),
    ("SK-005", "studio",      "Mermoz",       175_000, 1, "Rue MZ-40, Mermoz",                       1, 1),
    ("SK-006", "appartement", "Sacré-Cœur",   300_000, 3, "Sacré-Cœur 3, villa 8812",                1, 0),
    ("SK-007", "appartement", "Sacré-Cœur",   420_000, 4, "Sacré-Cœur 2, villa 8540",                1, 0),
    ("SK-008", "studio",      "Sacré-Cœur",   150_000, 1, "Sacré-Cœur 1, villa 8065",                1, 1),
    ("SK-009", "villa",       "Almadies",   1_500_000, 6, "Route des Almadies, lot 14",              1, 0),
    ("SK-010", "appartement", "Almadies",     800_000, 4, "Rue NG-95, Ngor Almadies",                1, 1),
    ("SK-011", "studio",      "Almadies",     250_000, 1, "Pointe des Almadies, immeuble Océan",     0, 1),
    ("SK-012", "appartement", "Ouakam",       280_000, 3, "Cité Avion, Ouakam",                      1, 0),
    ("SK-013", "appartement", "Ouakam",       220_000, 2, "Route de Ouakam, près du rond-point",     1, 0),
    ("SK-014", "villa",       "Ouakam",       700_000, 5, "Cité Assemblée, Ouakam",                  1, 0),
    ("SK-015", "appartement", "Point E",      500_000, 3, "Rue de Kaolack, Point E",                 1, 1),
    ("SK-016", "studio",      "Point E",      200_000, 1, "Rue de Diourbel, Point E",                1, 1),
    ("SK-017", "appartement", "Plateau",      650_000, 3, "Avenue Pompidou, Plateau",                1, 1),
    ("SK-018", "appartement", "Plateau",      450_000, 2, "Rue Carnot, Plateau",                     0, 0),
    ("SK-019", "studio",      "Plateau",      230_000, 1, "Rue Mohamed V, Plateau",                  1, 1),
    ("SK-020", "appartement", "Liberté 6",    250_000, 3, "Liberté 6 extension, villa 112",          1, 0),
    ("SK-021", "appartement", "Liberté 6",    200_000, 2, "Liberté 6, près de la VDN",               1, 0),
    ("SK-022", "chambre",     "Liberté 6",     75_000, 1, "Liberté 6, villa 340",                    1, 1),
    ("SK-023", "appartement", "Yoff",         230_000, 3, "Yoff Tonghor, rue YF-48",                 1, 0),
    ("SK-024", "villa",       "Yoff",         600_000, 5, "Cité Biagui, Yoff",                       1, 0),
    ("SK-025", "appartement", "Grand Yoff",   180_000, 3, "Grand Yoff, près du marché",              1, 0),
    ("SK-026", "chambre",     "Grand Yoff",    60_000, 1, "Grand Yoff, cité Millionnaire",           1, 0),
    ("SK-027", "appartement", "Ngor",         400_000, 3, "Village de Ngor, rue NG-10",              1, 1),
    ("SK-028", "appartement", "Fann",         550_000, 4, "Fann Résidence, rue F",                   1, 0),
    ("SK-029", "appartement", "Keur Massar",  120_000, 3, "Keur Massar, unité 4",                    1, 0),
    ("SK-030", "villa",       "Keur Massar",  250_000, 4, "Keur Massar, cité Aldiana",               1, 0),
]


def creer_catalogue() -> int:
    """Recrée la table des biens et y insère les 30 biens. Renvoie leur nombre."""
    with sqlite3.connect(CHEMIN_BASE) as connexion:
        connexion.execute("DROP TABLE IF EXISTS biens")
        connexion.execute(
            """
            CREATE TABLE biens (
                reference   TEXT PRIMARY KEY,
                type        TEXT    NOT NULL CHECK (type IN ('studio', 'appartement', 'villa', 'chambre')),
                quartier    TEXT    NOT NULL,
                loyer       INTEGER NOT NULL CHECK (loyer > 0),
                pieces      INTEGER NOT NULL CHECK (pieces >= 1),
                adresse     TEXT    NOT NULL,
                disponible  INTEGER NOT NULL CHECK (disponible IN (0, 1)),
                meuble      INTEGER NOT NULL CHECK (meuble IN (0, 1))
            )
            """
        )
        connexion.executemany("INSERT INTO biens VALUES (?, ?, ?, ?, ?, ?, ?, ?)", BIENS)
        return connexion.execute("SELECT COUNT(*) FROM biens").fetchone()[0]


if __name__ == "__main__":
    nombre = creer_catalogue()
    print(f"Catalogue créé : {nombre} biens dans {CHEMIN_BASE}")