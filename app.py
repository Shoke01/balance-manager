import os
import json
from flask import Flask, jsonify
import firebase_admin
from firebase_admin import credentials, firestore

app = Flask(__name__)

firebase_ready = False

# Initialize Firebase securely from a server-side environment variable
service_account_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON")

if service_account_json:
    try:
        credential_data = json.loads(service_account_json)
        credential = credentials.Certificate(credential_data)
        firebase_admin.initialize_app(credential)
        firebase_ready = True
    except Exception:
        firebase_ready = False


@app.route("/")
def home():
    return jsonify({
        "status": "online",
        "project": "Balance Manager"
    })


@app.route("/health")
def health():
    return jsonify({"status": "OK"})


@app.route("/firebase-health")
def firebase_health():
    if not firebase_ready:
        return jsonify({
            "firebase": "not_configured"
        }), 503

    try:
        db = firestore.client()
        db.collection("_health_checks").limit(1).get()

        return jsonify({
            "firebase": "connected"
        })

    except Exception:
        return jsonify({
            "firebase": "connection_failed"
        }), 503


if __name__ == "__main__":
    app.run()
