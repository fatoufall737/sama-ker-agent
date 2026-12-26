# Image de la démo publique de Sama Kër Immobilier (Hugging Face Spaces).
FROM python:3.13-slim

# Hugging Face lance le conteneur avec un utilisateur non-root (identifiant 1000).
RUN useradd -m -u 1000 utilisateur
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# La base du catalogue n'est pas dans Git : on la crée pendant la construction.
RUN python mcp_server/creer_catalogue.py && chown -R utilisateur /app

USER utilisateur
ENV HOTE=0.0.0.0 PORT=7860 PYTHONUNBUFFERED=1
EXPOSE 7860
CMD ["python", "demo/app.py"]