import firebase_admin
from firebase_admin import credentials
from flask import Flask, jsonify, request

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


@app.route("/test-order", methods=["POST"])
def test_order():
    data = request.get_json(silent=True) or {}
    plan = data.get("plan")

    plans = {
        "weekly": {"price": 1500, "days": 7},
        "monthly": {"price": 3500, "days": 30},
        "six_months": {"price": 21000, "days": 180}
    }

    if plan not in plans:
        return jsonify({"error": "Invalid subscription plan"}), 400

    return jsonify({
        "status": "test_only",
        "plan": plan,
        "price": plans[plan]["price"],
        "days": plans[plan]["days"],
        "message": "No real payment was made"
    })

@app.route("/plans")
def plans():
    return jsonify({
        "weekly": {
            "price": 1500,
            "days": 7
        },
        "monthly": {
            "price": 3500,
            "days": 30
        },
        "six_months": {
            "price": 21000,
            "days": 180
        }
    })
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
