FROM python:3.12-slim

WORKDIR /app

# Installer les dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copier le code et les fichiers JSON
COPY . .

# Exposer le port par défaut de FastAPI
EXPOSE 8000

# Démarrer le serveur FastAPI accessible depuis l'extérieur du conteneur
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
