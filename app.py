import os
import uuid
from datetime import datetime, timezone

import firebase_admin
from firebase_admin import credentials, auth, firestore
from flask import Flask, jsonify, request

app = Flask(__name__)

FIREBASE_KEY_PATH = "/etc/secrets/firebase-service-account.json"

firebase_ready = False
db = None

PLANS = {
    "weekly": {"price": 1500, "days": 7},
    "monthly": {"price": 3500, "days": 30},
    "six_months": {"price": 21000, "days": 180}
}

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
    return jsonify(PLANS)


@app.route("/payment-requests", methods=["POST"])
def create_payment_request():

    if not firebase_ready:
        return jsonify({"error": "Firebase unavailable"}), 503

    header = request.headers.get("Authorization", "")

    if not header.startswith("Bearer "):
        return jsonify({"error": "Login required"}), 401

    try:
        decoded = auth.verify_id_token(header.split(" ", 1)[1])
        user_id = decoded["uid"]
    except Exception:
        return jsonify({"error": "Invalid login token"}), 401

    data = request.get_json(silent=True) or {}

    plan = data.get("plan")
    transaction_id = str(data.get("transaction_id", "")).strip()

    if plan not in PLANS:
        return jsonify({"error": "Invalid subscription plan"}), 400

    if len(transaction_id) < 4:
        return jsonify({"error": "Valid transaction ID required"}), 400

    payment_id = str(uuid.uuid4())

    payment = {
        "payment_id": payment_id,
        "user_id": user_id,
        "plan": plan,
        "amount": PLANS[plan]["price"],
        "days": PLANS[plan]["days"],
        "transaction_id": transaction_id,
        "payment_method": "telebirr_manual",
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    try:
        db.collection("paymentRequests").document(payment_id).set(payment)

        return jsonify({
            "status": "pending",
            "payment_id": payment_id,
            "message": "Request submitted for review."
        }), 201

    except Exception as e:
        print("Payment request error:", str(e))
        return jsonify({"error": "Could not save request"}), 500

@app.route("/admin/payment-requests/<payment_id>", methods=["POST"])
def review_payment_request(payment_id):

    if not firebase_ready:
        return jsonify({"error": "Firebase unavailable"}), 503

    admin_uid = os.getenv("BALANCE_MANAGER_ADMIN_UID")

    if not admin_uid:
        return jsonify({"error": "Admin not configured"}), 503

    header = request.headers.get("Authorization", "")

    if not header.startswith("Bearer "):
        return jsonify({"error": "Login required"}), 401

    try:
        decoded = auth.verify_id_token(header.split(" ", 1)[1])

        if decoded.get("uid") != admin_uid:
            return jsonify({"error": "Admin access denied"}), 403

    except Exception:
        return jsonify({"error": "Invalid login token"}), 401

    data = request.get_json(silent=True) or {}
    action = data.get("action")

    if action not in ["approve", "reject"]:
        return jsonify({"error": "Action must be approve or reject"}), 400

    try:
        doc_ref = db.collection("paymentRequests").document(payment_id)
        doc = doc_ref.get()

        if not doc.exists:
            return jsonify({"error": "Payment request not found"}), 404

        payment = doc.to_dict()

        if payment.get("status") != "pending":
            return jsonify({"error": "Request is not pending"}), 409

        doc_ref.update({
            "status": "approved" if action == "approve" else "rejected",
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "reviewed_by": admin_uid
        })

        return jsonify({
            "status": action + "d" if action == "approve" else "rejected",
            "payment_id": payment_id
        }), 200

    except Exception as e:
        print("Admin review error:", str(e))
        return jsonify({"error": "Could not review request"}), 500
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
