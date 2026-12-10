from flask import Flask, jsonify, request

app = Flask(__name__)

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

PLANS = {
    "weekly": {"amount": 1500, "days": 7},
    "monthly": {"amount": 3500, "days": 30},
    "six_months": {"amount": 21000, "days": 180}
}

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
    return jsonify({"firebase": "not_configured"})

@app.route("/create-order", methods=["POST"])
def create_order():
    data = request.get_json(silent=True) or {}
    plan_id = data.get("planId")

    if plan_id not in PLANS:
        return jsonify({"message": "Invalid subscription plan"}), 400

    plan = PLANS[plan_id]

    return jsonify({
        "status": "test_only",
        "message": "Payment integration is not active.",
        "planId": plan_id,
        "amount": plan["amount"],
        "durationDays": plan["days"],
        "checkoutUrl": None
    }), 200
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
    app.run()
