import os
import uuid
from datetime import datetime, timezone, timedelta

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


# ==========================================
# FIREBASE INITIALIZATION
# ==========================================

try:
    if not firebase_admin._apps:
        cred = credentials.Certificate(FIREBASE_KEY_PATH)
        firebase_admin.initialize_app(cred)

    db = firestore.client()
    firebase_ready = True

except Exception as e:
    print("Firebase initialization failed:", str(e))


# ==========================================
# BASIC ROUTES
# ==========================================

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


# ==========================================
# CORS
# ==========================================

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = (
        "Authorization, Content-Type, Accept"
    )
    response.headers["Access-Control-Allow-Methods"] = (
        "GET, POST, OPTIONS"
    )
    return response


# ==========================================
# ADMIN: LIST PAYMENT REQUESTS
# ==========================================

@app.route("/admin/payment-requests", methods=["GET"])
def list_pending_payment_requests():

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

    try:
        docs = (
            db.collection("paymentRequests")
            .where("status", "==", "pending")
            .stream()
        )

        requests_list = []

        for doc in docs:
            payment = doc.to_dict() or {}

            requests_list.append({
                "payment_id": doc.id,
                "user_id": payment.get("user_id", ""),
                "plan": payment.get("plan", ""),
                "amount": payment.get("amount", 0),
                "transaction_id": payment.get("transaction_id", ""),
                "created_at": payment.get("created_at", ""),
                "status": payment.get("status", "pending")
            })

        requests_list.sort(
            key=lambda item: item.get("created_at", ""),
            reverse=True
        )

        return jsonify({"requests": requests_list}), 200

    except Exception as e:
        print("Admin list requests error:", str(e))

        return jsonify({
            "error": "Could not load payment requests"
        }), 500


# ==========================================
# CUSTOMER: CREATE PAYMENT REQUEST
# ==========================================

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

    transaction_id = str(
        data.get("transaction_id", "")
    ).strip()

    if plan not in PLANS:
        return jsonify({
            "error": "Invalid subscription plan"
        }), 400

    if len(transaction_id) < 4:
        return jsonify({
            "error": "Valid transaction ID required"
        }), 400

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
        db.collection("paymentRequests").document(
            payment_id
        ).set(payment)

        return jsonify({
            "status": "pending",
            "payment_id": payment_id,
            "message": "Request submitted for review."
        }), 201

    except Exception as e:
        print("Payment request error:", str(e))

        return jsonify({
            "error": "Could not save request"
        }), 500


# ==========================================
# ADMIN: APPROVE OR REJECT PAYMENT
# ==========================================

@app.route(
    "/admin/payment-requests/<payment_id>",
    methods=["POST"]
)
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
            return jsonify({
                "error": "Admin access denied"
            }), 403

        reviewer_uid = decoded["uid"]

    except Exception:
        return jsonify({
            "error": "Invalid login token"
        }), 401

    data = request.get_json(silent=True) or {}

    action = data.get("action")

    if action not in ["approve", "reject"]:
        return jsonify({
            "error": "Action must be approve or reject"
        }), 400

    payment_ref = (
        db.collection("paymentRequests")
        .document(payment_id)
    )

    try:
        transaction = db.transaction()

        @firestore.transactional
        def process_review(transaction):

            # FIX 1:
            # transaction.get() returns a generator.
            # Retrieve the actual document snapshot.

            payment_snapshot = next(
                iter(transaction.get(payment_ref)),
                None
            )

            if payment_snapshot is None:
                raise ValueError("Payment request not found")

            payment = payment_snapshot.to_dict() or {}

            if payment.get("status") != "pending":
                raise ValueError("Request is not pending")

            now = datetime.now(timezone.utc)

            # ----------------------------------
            # REJECT PAYMENT
            # ----------------------------------

            if action == "reject":

                transaction.update(payment_ref, {
                    "status": "rejected",
                    "reviewed_at": now,
                    "reviewed_by": reviewer_uid
                })

                return {
                    "status": "rejected"
                }

            # ----------------------------------
            # VALIDATE PAYMENT
            # ----------------------------------

            plan = payment.get("plan")

            if plan not in PLANS:
                raise ValueError("Invalid payment plan")

            if payment.get("amount") != PLANS[plan]["price"]:
                raise ValueError(
                    "Payment amount does not match plan"
                )

            user_id = payment.get("user_id")

            if not user_id:
                raise ValueError(
                    "Payment has no associated user"
                )

            # ----------------------------------
            # GET CUSTOMER DOCUMENT
            # ----------------------------------

            user_ref = (
                db.collection("users")
                .document(user_id)
            )

            # FIX 2:
            # Retrieve the actual customer snapshot.

            user_snapshot = next(
                iter(transaction.get(user_ref)),
                None
            )

            user_data = (
                user_snapshot.to_dict() or {}
                if user_snapshot is not None
                else {}
            )

            # ----------------------------------
            # SUBSCRIPTION EXPIRY CALCULATION
            # ----------------------------------

            existing_expiry = user_data.get(
                "subscriptionExpiresAt"
            )

            if isinstance(existing_expiry, datetime):

                if existing_expiry.tzinfo is None:
                    existing_expiry = existing_expiry.replace(
                        tzinfo=timezone.utc
                    )

                start_date = max(
                    now,
                    existing_expiry
                )

            else:
                start_date = now

            new_expiry = start_date + timedelta(
                days=PLANS[plan]["days"]
            )

            # ----------------------------------
            # ACTIVATE CUSTOMER SUBSCRIPTION
            # ----------------------------------

            transaction.set(user_ref, {
                "subscriptionStatus": "active",
                "subscriptionPlan": plan,
                "subscriptionExpiresAt": new_expiry,
                "subscriptionUpdatedAt": now
            }, merge=True)

            # ----------------------------------
            # MARK PAYMENT AS APPROVED
            # ----------------------------------

            transaction.update(payment_ref, {
                "status": "approved",
                "reviewed_at": now,
                "reviewed_by": reviewer_uid,
                "subscription_activated": True
            })

            return {
                "status": "approved",
                "plan": plan,
                "expires_at": new_expiry.isoformat()
            }

        result = process_review(transaction)

        return jsonify({
            "message": "Payment review completed.",
            "payment_id": payment_id,
            **result
        }), 200

    except ValueError as e:

        message = str(e)

        status_code = (
            404
            if message == "Payment request not found"
            else 400
        )

        if message == "Request is not pending":
            status_code = 409

        return jsonify({
            "error": message
        }), status_code

    except Exception as e:

        print("Admin review error:", str(e))

        return jsonify({
            "error": "Could not review payment request"
        }), 500


# ==========================================
# START SERVER
# ==========================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000
    )
