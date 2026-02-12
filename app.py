#!/usr/bin/env python3
"""
MavaPay Off-ramp Demo
=====================
Pay Lightning, receive ZAR in a bank account.

Run: python app.py
Open: http://127.0.0.1:5002
"""

import os
import io
import base64

import qrcode
from flask import Flask, render_template, jsonify, request
from dotenv import load_dotenv

from mavapay_client import MavaPayClient


# ===========================================
# CONFIGURATION
# ===========================================

load_dotenv()
app = Flask(__name__)

mavapay = MavaPayClient()


# ===========================================
# HELPER FUNCTIONS
# ===========================================

def generate_qr_base64(data):
    """Generate a QR code and return as base64-encoded PNG."""
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


# ===========================================
# PAGES
# ===========================================

@app.route("/")
def dashboard():
    """Display the dashboard with exchange rate info."""
    try:
        price = mavapay.get_price("ZAR")
        price_data = price.get("data", {})
        return render_template("index.html", price=price_data)
    except Exception:
        return render_template("index.html", price=None)


@app.route("/offramp")
def offramp():
    """Show the off-ramp form."""
    return render_template("offramp.html")


@app.route("/status/<tx_hash>")
def status_page(tx_hash):
    """Transaction status page."""
    try:
        result = mavapay.get_transaction(tx_hash, by="hash")
        order = result.get("data", {})
        return render_template("status.html", order=order)
    except Exception as e:
        return render_template("status.html", order=None, error=str(e))


# ===========================================
# API ROUTES
# ===========================================

@app.route("/api/get_quote", methods=["POST"])
def get_quote():
    """
    Get a BTC-to-fiat quote from MavaPay.
    Returns a Lightning invoice to pay, which triggers the bank payout.
    """
    try:
        data = request.get_json()
        amount = int(data.get("amount", 0))
        currency = data.get("currency", "ZAR")

        beneficiary = {
            "bankAccountNumber": data.get("account_number", ""),
            "bankAccountName": data.get("account_name", ""),
            "bankCode": data.get("bank_code", ""),
            "bankName": data.get("bank_name", ""),
        }

        result = mavapay.create_quote(amount, currency, beneficiary)
        quote_data = result.get("data", {})

        invoice = quote_data.get("invoice", "")
        qr_base64 = generate_qr_base64(invoice.upper()) if invoice else ""

        return jsonify({
            "invoice": invoice,
            "hash": quote_data.get("hash", ""),
            "qr_base64": qr_base64,
            "exchange_rate": str(quote_data.get("exchangeRate", "")),
            "fiat_amount": str(quote_data.get("amountInTargetCurrency", "")),
            "fee_sats": str(quote_data.get("transactionFeesInSourceCurrency", "0")),
            "amount_sats": str(quote_data.get("totalAmountInSourceCurrency", amount)),
            "expiry": quote_data.get("expiry", ""),
        })
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/check_payout/<tx_hash>")
def check_payout(tx_hash):
    """Check the status of a MavaPay payout transaction."""
    try:
        result = mavapay.get_transaction(tx_hash, by="hash")
        tx_data = result.get("data", {})
        status = str(tx_data.get("status", "pending")).lower()
        paid = status in ("complete", "success", "paid", "sent")
        return jsonify({
            "status": status,
            "paid": paid,
            "data": tx_data,
        })
    except Exception as e:
        return jsonify({"status": "pending", "paid": False, "error": str(e)})


@app.route("/api/price")
def get_price():
    """Get current exchange rates."""
    try:
        result = mavapay.get_price("ZAR")
        data = result.get("data", {})
        return jsonify({
            "btc_price": data.get("btcPriceInUnitCurrency", 0),
            "sat_price": data.get("unitPricePerSat", {}).get("amount", 0),
            "usd_rate": data.get("unitPricePerUsd", {}).get("amount", 0),
        })
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/banks/<country>")
def get_banks(country):
    """Get list of banks for a country (ZA, NG, KE)."""
    try:
        result = mavapay.get_banks(country)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/verify_account", methods=["POST"])
def verify_account():
    """Verify a bank account via name enquiry."""
    try:
        data = request.get_json()
        result = mavapay.verify_account(
            data["account_number"], data["bank_code"]
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/health")
def health():
    """Check MavaPay API connectivity."""
    mavapay_ok = False
    try:
        mavapay.get_price("ZAR")
        mavapay_ok = True
    except Exception:
        pass
    return jsonify({"mavapay": mavapay_ok})


# ===========================================
# MAIN
# ===========================================

if __name__ == "__main__":
    print("=" * 50)
    print("    MavaPay Off-ramp Demo")
    print("    Lightning -> ZAR Bank Payout")
    print("=" * 50)
    print()

    if not os.environ.get("MAVAPAY_API_KEY") or \
       os.environ.get("MAVAPAY_API_KEY") == "your_mavapay_staging_key_here":
        print("WARNING: MAVAPAY_API_KEY not set!")
        print("  Sign up: https://mavapay.co")
        print("  Copy your staging API key to .env")
        print()

    print("Starting at http://127.0.0.1:5002")
    print("Press Ctrl+C to stop")
    print()
    app.run(debug=True, host="127.0.0.1", port=5002)
