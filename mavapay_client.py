#!/usr/bin/env python3
"""
MavaPay API Client - Off-ramp Demo
Connects to MavaPay staging for off-ramping BTC to bank accounts.

Docs: https://docs.mavapay.co
ZAR payouts: https://docs.mavapay.co/payouts/zar-payout
"""

import os
import requests


# ===========================================
# CONFIGURATION
# ===========================================

STAGING_BASE_URL = "https://staging.api.mavapay.co/api/v1"
PRODUCTION_BASE_URL = "https://api.mavapay.co/api/v1"

# Currency codes used by MavaPay
CURRENCY_MAP = {
    "ZAR": "ZARCENT",    # South African Rand (in cents)
    "NGN": "NGNKOBO",    # Nigerian Naira (in kobo)
    "KES": "KESSUBUNIT", # Kenyan Shilling (in subunits)
}


# ===========================================
# MAVAPAY CLIENT
# ===========================================

class MavaPayClient:
    """Wrapper around the MavaPay REST API for BTC off-ramping."""

    def __init__(self, api_key=None, base_url=None):
        self.api_key = api_key or os.environ.get("MAVAPAY_API_KEY", "")
        if base_url:
            self.base_url = base_url
        elif os.environ.get("MAVAPAY_ENV", "staging").lower() == "production":
            self.base_url = PRODUCTION_BASE_URL
        else:
            self.base_url = STAGING_BASE_URL

    def _request(self, method, endpoint, data=None, params=None):
        """Make an authenticated request to MavaPay API."""
        url = f"{self.base_url}{endpoint}"
        headers = {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        }

        response = requests.request(
            method, url, json=data, params=params, headers=headers, timeout=30
        )
        if not response.ok:
            # Include the API error message, not just the status code
            try:
                error_body = response.json()
            except Exception:
                error_body = response.text
            raise Exception(f"{response.status_code}: {error_body}")
        return response.json()

    # -------------------------------------------
    # Price & Exchange Rates
    # -------------------------------------------

    def get_price(self, currency="ZAR"):
        """
        Get current BTC exchange rate for a currency.

        Args:
            currency: Currency code (ZAR, NGN, KES)

        Returns:
            dict with 'data' containing:
                - btcPriceInUnitCurrency: BTC price in local currency
                - unitPricePerSat: {amount, currencyUnit}
                - unitPricePerUsd: {amount, currencyUnit}
        """
        return self._request("GET", "/price", params={"currency": currency})

    # -------------------------------------------
    # Bank Operations
    # -------------------------------------------

    def get_banks(self, country="ZA"):
        """
        Get list of supported banks for a country.

        Args:
            country: Country code (ZA, NG, KE)

        Returns:
            dict with 'data' list of {bankName, nipBankCode}
        """
        return self._request("GET", "/bank/bankcode", params={"country": country})

    def verify_account(self, account_number, bank_code):
        """
        Verify a bank account via name enquiry.

        Args:
            account_number: Bank account number
            bank_code: Bank code from get_banks()

        Returns:
            dict with 'data' containing:
                - accountName: Name on the account
                - accountNumber: Confirmed account number
        """
        return self._request("GET", "/bank/name-enquiry", params={
            "accountNumber": account_number,
            "bankCode": bank_code,
        })

    # -------------------------------------------
    # Quotes & Payouts
    # -------------------------------------------

    def create_quote(self, amount_cents, currency="ZAR", beneficiary=None):
        """
        Create a quote for BTC-to-fiat conversion.
        Returns a Lightning invoice to pay, which triggers the payout.

        Args:
            amount_cents: Amount in target currency subunits
                          (ZAR cents, NGN kobo, KES subunits)
            currency: Target currency (ZAR, NGN, KES)
            beneficiary: dict with bank details:
                - name: Account holder name
                - bankName: Bank name from get_banks()
                - bankAccountNumber: Account number

        Returns:
            dict with 'data' containing:
                - invoice: Lightning invoice
                - hash: Transaction hash for tracking
                - exchangeRate: BTC to fiat rate
                - amountInTargetCurrency: Fiat amount
                - transactionFeesInSourceCurrency: Fee in sats
                - expiry: Quote expiration time
        """
        target_currency = CURRENCY_MAP.get(currency, "ZARCENT")
        payload = {
            "amount": str(int(amount_cents)),
            "sourceCurrency": "BTCSAT",
            "targetCurrency": target_currency,
            "paymentMethod": "LIGHTNING",
            "paymentCurrency": target_currency,
            "autopayout": True,
        }
        if beneficiary:
            payload["beneficiary"] = beneficiary

        return self._request("POST", "/quote", data=payload)

    def get_transaction(self, identifier, by="hash"):
        """
        Check the status of a transaction.

        Args:
            identifier: Transaction hash or ID
            by: "hash" or "id"

        Returns:
            dict with transaction details and status
        """
        params = {by: identifier}
        return self._request("GET", "/transaction", params=params)


# ===========================================
# TEST
# ===========================================

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    client = MavaPayClient()

    if not client.api_key or client.api_key == "your_mavapay_staging_key_here":
        print("Set MAVAPAY_API_KEY in .env first!")
        print("Sign up: https://mavapay.co")
        exit(1)

    print("Testing MavaPay connection...")
    try:
        price = client.get_price("ZAR")
        data = price.get("data", {})
        sat_price = data.get("unitPricePerSat", {}).get("amount", "N/A")
        print(f"  BTC/ZAR sat price: {sat_price} ZAR per sat")

        banks = client.get_banks("ZA")
        bank_list = banks.get("data", [])
        print(f"  South African banks: {len(bank_list)} found")
        if bank_list:
            print(f"  First bank: {bank_list[0].get('bankName', 'N/A')}")

        print("MavaPay connection OK!")
    except Exception as e:
        print(f"Error: {e}")
