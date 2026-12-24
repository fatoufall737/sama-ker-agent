"""Vérifie que la clé Gemini fonctionne : python agent/essai_modele.py"""

import os

from dotenv import load_dotenv
from google import genai

load_dotenv()  # lit le fichier .env

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

print("Modèles Flash disponibles avec ta clé :")
for modele in client.models.list():
    nom = modele.name.removeprefix("models/")
    if "flash" in nom and "image" not in nom and "tts" not in nom:
        print("  -", nom)

modele_choisi = os.environ["MODEL"]
reponse = client.models.generate_content(
    model=modele_choisi,
    contents="Dis bonjour à Fatou en une phrase, en français.",
)
print(f"\nRéponse de {modele_choisi} :", reponse.text)