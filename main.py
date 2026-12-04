import json
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
MEASURE_FILE = BASE / "measure.json"
DATA_FILE = BASE / "data.json"
ALERT_FILE = BASE / "alerts.json"

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
TOPIC_MESURES = "usine/capteurs/+/mesures"
TOPIC_STATUT = "usine/capteurs/+/statut"

# Seuils d'exemple, à adapter à votre usine après calibration.
# "gas" = valeur brute de l'ADC de l'ESP32 (0-4095), PAS des ppm.
SEUILS = {
    "temperature": {"warning": 25, "danger": 27},
    "gas": {"warning": 1500, "danger": 2000},
}
MAX_MESURES = 5000
MAX_ALERTES = 500
HORS_LIGNE_APRES = 15  # secondes sans message

lock = threading.RLock()  # MQTT et HTTP écrivent depuis des threads différents
mqtt_connecte = False


class SensorMeasure(BaseModel):
    name: str
    timestamp: str
    value: str
    type: str
    serialnumber: str


class SensorData(BaseModel):
    name: str
    serialnumber: str
    connection: str


class SensorUpdate(BaseModel):
    name: str
    connection: str


def load(path: Path) -> list:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def dump(path: Path, content: list):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False)
    os.replace(tmp, path)  # évite un fichier à moitié écrit


def maintenant() -> str:
    return datetime.now(timezone.utc).isoformat()


def niveau(type_: str, value: float) -> str:
    seuil = SEUILS.get(type_)
    if not seuil:
        return "normal"
    if value >= seuil["danger"]:
        return "danger"
    if value >= seuil["warning"]:
        return "warning"
    return "normal"


def enregistrer_mesures(nouvelles: list):
    """Stocke les mesures et crée une alerte à chaque changement de niveau."""
    with lock:
        mesures = load(MEASURE_FILE)
        alertes = load(ALERT_FILE)
        for m in nouvelles:
            precedent = next(
                (x for x in reversed(mesures)
                 if x.get("serialnumber") == m["serialnumber"] and x.get("type") == m["type"]),
                None,
            )
            try:
                actuel = niveau(m["type"], float(m["value"]))
            except ValueError:
                actuel = "normal"
            avant = precedent.get("level", "normal") if precedent else "normal"
            m["level"] = actuel
            mesures.append(m)
            if actuel != avant and actuel != "normal":
                alertes.append({**m, "id": f'{m["serialnumber"]}-{m["type"]}-{maintenant()}',
                                "acknowledged": False})
        dump(MEASURE_FILE, mesures[-MAX_MESURES:])
        dump(ALERT_FILE, alertes[-MAX_ALERTES:])


def maj_capteur(serial: str, connection: str, name: str | None = None):
    with lock:
        data = load(DATA_FILE)
        capteur = next((d for d in data if d.get("serialnumber") == serial), None)
        if capteur is None:
            capteur = {"serialnumber": serial, "name": name or serial}
            data.append(capteur)
        capteur["connection"] = connection
        if connection == "online":
            capteur["last_seen"] = maintenant()
        dump(DATA_FILE, data)


# ---------- MQTT ----------
def on_connect(client, userdata, flags, reason_code, properties):
    global mqtt_connecte
    mqtt_connecte = not reason_code.is_failure
    if mqtt_connecte:
        client.subscribe([(TOPIC_MESURES, 1), (TOPIC_STATUT, 1)])
    print("MQTT :", reason_code)


def on_disconnect(client, userdata, flags, reason_code, properties):
    global mqtt_connecte
    mqtt_connecte = False


def on_message(client, userdata, msg):
    try:
        _, _, serial, sujet = msg.topic.split("/")
        texte = msg.payload.decode()
        if sujet == "statut":
            maj_capteur(serial, "online" if texte == "online" else "offline")
            return
        p = json.loads(texte)
        name = str(p.get("name", serial))
        mesures = [
            {"name": name, "serialnumber": serial, "type": t,
             "value": str(float(p[t])), "timestamp": maintenant()}
            for t in SEUILS if p.get(t) is not None
        ]
        maj_capteur(serial, "online", name)
        enregistrer_mesures(mesures)
    except Exception as e:  # un message invalide ne doit pas arrêter la réception
        print(f"Message ignoré sur {msg.topic} : {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.connect_async(MQTT_HOST, MQTT_PORT)
    client.loop_start()
    yield
    client.disconnect()
    client.loop_stop()


app = FastAPI(title="Supervision sécurité usine", lifespan=lifespan)


# ---------- API ----------
@app.get("/")
def dashboard():
    return FileResponse(BASE / "dashboard.html")


@app.post("/sensorsmeasure/")
def save_sensor_measure(measure: SensorMeasure):
    enregistrer_mesures([measure.model_dump()])
    return {"ok": True}


@app.post("/sensorsdata/")
def save_sensor_data(data: SensorData):
    with lock:
        capteurs = load(DATA_FILE)
        if any(c.get("serialnumber") == data.serialnumber for c in capteurs):
            raise HTTPException(409, "Capteur déjà enregistré")
        capteurs.append(data.model_dump())
        dump(DATA_FILE, capteurs)
    return data


@app.get("/sensormeasure/")
def get_sensor_data():
    with lock:
        return load(MEASURE_FILE)


@app.get("/sensor/{serialnumber}/")
def get_data(serialnumber: str):
    with lock:
        return [m for m in load(MEASURE_FILE) if m.get("serialnumber") == serialnumber]


@app.get("/sensorname/")
def get_existingsensors():
    with lock:
        return load(DATA_FILE)


@app.put("/sensorupdate/{serialnumber}")
def update_data(serialnumber: str, update: SensorUpdate):
    with lock:
        data = load(DATA_FILE)
        for d in data:
            if d.get("serialnumber") == serialnumber:
                d.update(update.model_dump())
                dump(DATA_FILE, data)
                return d
    raise HTTPException(404, "Capteur introuvable")


@app.get("/api/dashboard")
def etat_dashboard():
    with lock:
        capteurs, mesures, alertes = load(DATA_FILE), load(MEASURE_FILE), load(ALERT_FILE)
    now = datetime.now(timezone.utc)
    for c in capteurs:
        vu = c.get("last_seen")
        c["online"] = bool(
            c.get("connection") == "online" and vu
            and (now - datetime.fromisoformat(vu)).total_seconds() < HORS_LIGNE_APRES
        )
        propres = [m for m in mesures if m.get("serialnumber") == c["serialnumber"]]
        c["history"] = {t: [m for m in propres if m.get("type") == t][-60:] for t in SEUILS}
    return {"mqtt": mqtt_connecte, "thresholds": SEUILS, "sensors": capteurs,
            "alerts": alertes[-50:][::-1]}


@app.put("/api/alerts/{alert_id}/ack")
def acquitter(alert_id: str):
    with lock:
        alertes = load(ALERT_FILE)
        for a in alertes:
            if a["id"] == alert_id:
                a["acknowledged"] = True
                dump(ALERT_FILE, alertes)
                return a
    raise HTTPException(404, "Alerte introuvable")


if __name__ == "__main__":
    uvicorn.run("main:app", host="localhost", port=8000)
            

  



if __name__ == "__main__":
    uvicorn.run("main:app", host="localhost", port=8000, reload=True)
