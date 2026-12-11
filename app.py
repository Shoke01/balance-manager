import os
import firebase_admin
from firebase_admin import credentials, auth, firestore
from flask import Flask, jsonify, request

from service.createOrderService import create_manual_payment

app = Flask(__name__)

FIREBASE_KEY_PATH = "/etc/secrets/firebase-service-account.json"

firebase_ready = False
db = None

try:
    if not firebase_admin._apps:
        cred = credentials.Certificate(FIREBASE_KEY_PATH)
        firebase_admin.initialize_app(cred)

    db = firestore.client()
    firebase_ready = True

except Exception as e:
    print("Firebase initialization failed:", str(e))


@app.route("/")
def home():
    return jsonify({
        "status": "online",
        "project": "Balance Manager",
        "payment": "Manual Telebirr"
    })


@app.route("/health")
def health():
    return jsonify({"status": "OK"})


@app.route("/firebase-health")
def firebase_health():
    return jsonify({
        "firebase": "configured" if firebase_ready else "not_configured"
    })


@app.route("/plans")
def plans():
    return jsonify({
        "weekly": {"price": 1500, "days": 7},
        "monthly": {"price": 3500, "days": 30},
        "six_months": {"price": 21000, "days": 180}
    })


@app.route("/payment-requests", methods=["POST"])
def create_payment_request():

    if not firebase_ready:
        return jsonify({"error": "Firebase unavailable"}), 503

    token_header = request.headers.get("Authorization", "")

    if not token_header.startswith("Bearer "):
        return jsonify({"error": "Login required"}), 401

    id_token = token_header.split(" ", 1)[1]

    try:
        decoded_token = auth.verify_id_token(id_token)
        user_id = decoded_token["uid"]

    except Exception:
        return jsonify({"error": "Invalid login token"}), 401

    data = request.get_json(silent=True) or {}

    try:
        payment = create_manual_payment(
            plan=data.get("plan"),
            transaction_id=data.get("transaction_id", ""),
            user_id=user_id
        )

        db.collection("paymentRequests").document(
            payment["payment_id"]
        ).set(payment)

        return jsonify({
            "status": "pending",
            "payment_id": payment["payment_id"],
            "message": "Payment request submitted for admin review."
        }), 201

    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    except Exception as e:
        print("Payment request error:", str(e))
        return jsonify({"error": "Could not submit payment request"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
