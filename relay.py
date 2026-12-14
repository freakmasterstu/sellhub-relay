from flask import Flask, request, jsonify
import requests, os, hmac, hashlib

app = Flask(__name__)

DISCORD_WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
SIGNING_SECRET = os.environ.get("SIGNING_SECRET", "")
COLOR_HELL_RED = 0xB30000
COLOR_GREEN = 0x00B300

def verify_signature(raw: bytes, sig: str) -> bool:
    if not sig or not SIGNING_SECRET:
        return True
    expected = hmac.new(SIGNING_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)

def send_to_discord(title: str, color: int, fields: list, footer: str = "Hell Scripts • SellAuth"):
    payload = {
        "embeds": [{
            "title": title,
            "color": color,
            "fields": fields,
            "footer": {"text": footer}
        }]
    }
    requests.post(DISCORD_WEBHOOK_URL, json=payload)

@app.route("/", methods=["GET"])
def health():
    return "ok", 200

@app.route("/sellhub", methods=["GET", "POST"])
def sellhub():
    # Handle SellAuth GET test / health check
    if request.method == "GET":
        return jsonify({"ok": True, "message": "SellAuth relay is live"}), 200

    raw = request.get_data()
    sig = request.headers.get("X-SellAuth-Signature") or request.headers.get("X-Signature", "")
    if not verify_signature(raw, sig):
        return jsonify({"error": "invalid signature"}), 401

    data = request.json or {}
    event = data.get("event") or data.get("type") or "event"

    # Only forward invoice started / completed events
    if event not in (
        "invoice.created", "invoice.pending",
        "invoice.completed", "invoice.paid",
        "order.created", "order.completed"
    ):
        return jsonify({"ok": True, "ignored": event}), 200

    root = data.get("data") or data.get("invoice") or data.get("order") or data

    product_obj = root.get("product") or root.get("products") or {}
    customer_obj = root.get("customer") or root.get("buyer") or {}

    if isinstance(product_obj, dict):
        product = product_obj.get("name", "N/A")
    elif isinstance(product_obj, list) and product_obj:
        product = product_obj[0].get("name", "N/A")
    else:
        product = root.get("product_name", "N/A")

    if isinstance(customer_obj, dict):
        customer = customer_obj.get("email") or customer_obj.get("username") or customer_obj.get("name") or "N/A"
    else:
        customer = root.get("email", "N/A")

    amount = root.get("amount") or root.get("total") or root.get("price") or root.get("total_price") or "N/A"
    currency = root.get("currency", "USD")
    order_id = root.get("id") or root.get("invoice_id") or root.get("order_id") or "N/A"

    is_complete = ("completed" in event) or ("paid" in event)
    title = "✅ New Completed Order" if is_complete else "🛒 New Invoice Started"
    color = COLOR_GREEN if is_complete else COLOR_HELL_RED

    fields = [
        {"name": "Order / Invoice", "value": f"`{order_id}`", "inline": True},
        {"name": "Product", "value": str(product), "inline": True},
        {"name": "Amount", "value": f"{amount} {currency}", "inline": True},
        {"name": "Customer", "value": str(customer), "inline": False},
    ]

    send_to_discord(title, color, fields)

    # Return 200 OK to SellAuth (not Discord's response)
    return jsonify({"ok": True}), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
