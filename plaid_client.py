"""Plaid Link flow, token storage, and transaction fetching."""
import os
from datetime import date, timedelta, datetime

from plaid import Configuration, ApiClient, Environment
from plaid.api import plaid_api
from plaid.model.products import Products
from plaid.model.country_code import CountryCode
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.transactions_get_request import TransactionsGetRequest
from plaid.model.transactions_get_request_options import TransactionsGetRequestOptions
from plaid.model.accounts_get_request import AccountsGetRequest
from plaid.model.item_get_request import ItemGetRequest
from plaid.model.institutions_get_by_id_request import InstitutionsGetByIdRequest

from storage import save_access_token, get_all_access_tokens


def _env() -> str:
    env = os.environ.get("PLAID_ENV", "development").lower()
    return {
        "sandbox": Environment.Sandbox,
        "development": Environment.Development,
        "production": Environment.Production,
    }.get(env, Environment.Development)


def _client() -> plaid_api.PlaidApi:
    cfg = Configuration(
        host=_env(),
        api_key={
            "clientId": os.environ["PLAID_CLIENT_ID"],
            "secret": os.environ["PLAID_SECRET"],
        },
    )
    return plaid_api.PlaidApi(ApiClient(cfg))


def create_link_token() -> str:
    req = LinkTokenCreateRequest(
        products=[Products("transactions")],
        client_name="PersonalFinance Bot",
        country_codes=[CountryCode("US")],
        language="en",
        user=LinkTokenCreateRequestUser(client_user_id="local-user-1"),
    )
    resp = _client().link_token_create(req)
    return resp["link_token"]


def exchange_public_token(public_token: str) -> dict:
    client = _client()
    exch = client.item_public_token_exchange(
        ItemPublicTokenExchangeRequest(public_token=public_token)
    )
    access_token = exch["access_token"]
    item_id = exch["item_id"]

    institution = ""
    try:
        item = client.item_get(ItemGetRequest(access_token=access_token))
        inst_id = item["item"]["institution_id"]
        if inst_id:
            inst = client.institutions_get_by_id(
                InstitutionsGetByIdRequest(
                    institution_id=inst_id, country_codes=[CountryCode("US")]
                )
            )
            institution = inst["institution"]["name"]
    except Exception:
        pass

    save_access_token(item_id, access_token, institution)
    return {"item_id": item_id, "institution": institution}


def fetch_transactions(start: date, end: date) -> list[dict]:
    """Fetch transactions for all stored items in [start, end]."""
    client = _client()
    all_txns: list[dict] = []
    for item in get_all_access_tokens():
        token = item["access_token"]
        institution = item["institution"]
        offset = 0
        page = 500
        while True:
            opts = TransactionsGetRequestOptions(count=page, offset=offset)
            req = TransactionsGetRequest(
                access_token=token, start_date=start, end_date=end, options=opts
            )
            resp = client.transactions_get(req)
            txns = resp["transactions"]
            for t in txns:
                all_txns.append(
                    {
                        "transaction_id": t["transaction_id"],
                        "account_id": t["account_id"],
                        "date": t["date"].isoformat() if hasattr(t["date"], "isoformat") else str(t["date"]),
                        "amount": float(t["amount"]),
                        "name": t.get("name", ""),
                        "merchant_name": t.get("merchant_name") or t.get("name", ""),
                        "category": list(t.get("category") or []),
                        "pending": bool(t.get("pending", False)),
                        "institution": institution,
                        "iso_currency_code": t.get("iso_currency_code"),
                    }
                )
            if len(all_txns) >= resp["total_transactions"] or not txns:
                break
            offset += page
    return all_txns


def fetch_accounts() -> list[dict]:
    client = _client()
    out = []
    for item in get_all_access_tokens():
        resp = client.accounts_get(AccountsGetRequest(access_token=item["access_token"]))
        for acct in resp["accounts"]:
            out.append(
                {
                    "account_id": acct["account_id"],
                    "name": acct["name"],
                    "official_name": acct.get("official_name"),
                    "mask": acct.get("mask"),
                    "type": str(acct["type"]),
                    "subtype": str(acct.get("subtype") or ""),
                    "institution": item["institution"],
                }
            )
    return out


def print_recent_transactions(days: int = 30) -> None:
    end = date.today()
    start = end - timedelta(days=days)
    txns = fetch_transactions(start, end)
    print(f"\nFetched {len(txns)} transactions from {start} to {end}\n")
    for t in sorted(txns, key=lambda x: x["date"], reverse=True):
        print(
            f"  {t['date']}  ${t['amount']:>8.2f}  {t['institution']:<15} {t['merchant_name'][:40]:<40}  {','.join(t['category'][:2])}"
        )
