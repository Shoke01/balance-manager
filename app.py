import os
import firebase_admin
from firebase_admin import credentials
from flask import Flask, jsonify

app = Flask(__name__)

FIREBASE_KEY_PATH = "/etc/secrets/firebase-service-account.json"

firebase_ready = False

try:
    if not firebase_admin._apps:
        cred = credentials.Certificate(FIREBASE_KEY_PATH)
        firebase_admin.initialize_app(cred)

    firebase_ready = True

except Exception as e:
    print("Firebase initialization failed:", str(e))
    firebase_ready = False


@app.route("/")
def home():
    return jsonify({
        "status": "online",
        "project": "Balance Manager",
        "payment": "Telebirr"
    })


@app.route("/health")
def health():
    return jsonify({"status": "OK"})


@app.route("/firebase-health")
def firebase_health():
    return jsonify({
        "firebase": "configured" if firebase_ready else "not_configured"
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
