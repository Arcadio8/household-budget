"""Small Supabase Auth/PostgREST client using only urllib and in-memory tokens."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID

# These are public client-application values. Environment variables still take
# precedence for development and testing. Never place a service-role key here.
DEFAULT_SUPABASE_URL = "https://jnvdbnxpbpghogqrxanb.supabase.co"
DEFAULT_SUPABASE_ANON_KEY = "sb_publishable_pxEOorGxc80XNFyHcCcL9w_1gwLovg4"


class SupabaseError(Exception):
    """A safe, user-displayable API error."""


class SupabaseClient:
    def __init__(self, base_url=None, anon_key=None, opener=None):
        configured_url = (os.environ.get("SUPABASE_URL", DEFAULT_SUPABASE_URL)
                          if base_url is None else base_url)
        configured_key = (os.environ.get("SUPABASE_ANON_KEY", DEFAULT_SUPABASE_ANON_KEY)
                          if anon_key is None else anon_key)
        self.base_url = configured_url.strip().rstrip("/")
        self.anon_key = configured_key.strip()
        if not self.base_url or not self.anon_key:
            raise SupabaseError(
                "Set SUPABASE_URL and SUPABASE_ANON_KEY in the app environment."
            )
        parsed_url = urlsplit(self.base_url)
        local_http = parsed_url.scheme == "http" and parsed_url.hostname in ("localhost", "127.0.0.1")
        if (
            parsed_url.scheme != "https" and not local_http
        ) or not parsed_url.hostname or parsed_url.path not in ("", "/") or parsed_url.query or parsed_url.fragment:
            raise SupabaseError("Supabase URL must use HTTPS (HTTP is allowed for localhost).")
        self._opener = opener or urlopen
        self._access_token = None
        self._household_id = None

    @property
    def authenticated(self):
        return bool(self._access_token and self._household_id)

    def _request(self, method, path, payload=None, query=None, auth=True, prefer=None, bearer=None):
        url = self.base_url + path
        if query:
            url += "?" + urlencode(query)
        headers = {"apikey": self.anon_key, "Accept": "application/json"}
        if auth:
            if not self._access_token:
                raise SupabaseError("Please sign in first.")
            headers["Authorization"] = "Bearer " + self._access_token
        else:
            headers["Authorization"] = "Bearer " + (bearer or self.anon_key)
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if prefer:
            headers["Prefer"] = prefer
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener(request, timeout=20) as response:
                raw = response.read()
        except HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8"))
                message = detail.get("msg") or detail.get("message") or detail.get("error_description")
            except (ValueError, AttributeError):
                message = None
            raise SupabaseError(message or "The server rejected the request.") from None
        except (URLError, TimeoutError, OSError):
            raise SupabaseError("Could not reach Supabase. Check your connection and configuration.") from None
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise SupabaseError("Supabase returned an invalid response.") from None

    def sign_up(self, email, password):
        if not email.strip() or len(password) < 8:
            raise SupabaseError("Enter a valid email and a password of at least 8 characters.")
        result = self._request(
            "POST", "/auth/v1/signup",
            {"email": email.strip(), "password": password}, auth=False
        )
        session = result if result and result.get("access_token") else None
        if session:
            self._set_session(session)
        return bool(session)

    def sign_in(self, email, password):
        result = self._request(
            "POST", "/auth/v1/token?grant_type=password",
            {"email": email.strip(), "password": password}, auth=False
        )
        self._set_session(result or {})

    def _set_session(self, session):
        token = session.get("access_token")
        if not token:
            raise SupabaseError("Sign-in did not return an access token.")
        self._access_token = token
        self._household_id = None
        try:
            household = self._request(
                "POST", "/rest/v1/rpc/ensure_my_household", {}, prefer="return=representation"
            )
            if isinstance(household, list):
                household = household[0] if household else None
            if isinstance(household, dict):
                household = household.get("ensure_my_household") or household.get("id")
            self._household_id = str(UUID(str(household)))
        except (SupabaseError, ValueError, TypeError):
            self.sign_out()
            raise SupabaseError(
                "Could not load your household. Check that the database schema is installed."
            ) from None

    def sign_out(self):
        token = self._access_token
        self._access_token = None
        self._household_id = None
        if token:
            try:
                self._request("POST", "/auth/v1/logout", auth=False, bearer=token)
            except SupabaseError:
                pass

    def _scoped_query(self, query=None):
        if not self.authenticated:
            raise SupabaseError("Please sign in first.")
        scoped = list(query or [])
        scoped.append(("household_id", "eq." + self._household_id))
        return scoped

    def list_accounts(self):
        return self._request(
            "GET", "/rest/v1/accounts",
            query=self._scoped_query([
                ("select", "id,name,account_type,opening_balance,created_at"),
                ("order", "name.asc"),
            ])
        ) or []

    def save_account(self, account, account_id=None):
        payload = dict(account, household_id=self._household_id)
        if account_id:
            self._request(
                "PATCH", "/rest/v1/accounts",
                payload, self._scoped_query([("id", "eq." + str(UUID(account_id)))]),
                prefer="return=minimal"
            )
        else:
            self._request("POST", "/rest/v1/accounts", payload, prefer="return=minimal")

    def delete_account(self, account_id):
        self._request(
            "DELETE", "/rest/v1/accounts", query=self._scoped_query([
                ("id", "eq." + str(UUID(account_id)))
            ])
        )

    def list_categories(self, kind=None):
        query = [("select", "id,name,kind"), ("order", "kind,name")]
        if kind: query.append(("kind", "eq." + kind))
        return self._request("GET", "/rest/v1/categories", query=self._scoped_query(query)) or []

    def save_category(self, category, category_id=None):
        payload = dict(category, household_id=self._household_id)
        if category_id:
            self._request("PATCH", "/rest/v1/categories", payload, self._scoped_query([("id", "eq." + str(UUID(category_id)))]), prefer="return=minimal")
        else: self._request("POST", "/rest/v1/categories", payload, prefer="return=minimal")

    def delete_category(self, category_id):
        self._request("DELETE", "/rest/v1/categories", query=self._scoped_query([("id", "eq." + str(UUID(category_id)))]))

    def list_subcategories(self, category_id=None):
        query = [("select", "id,name,category_id"), ("order", "name")]
        if category_id: query.append(("category_id", "eq." + str(UUID(category_id))))
        return self._request("GET", "/rest/v1/subcategories", query=self._scoped_query(query)) or []

    def save_subcategory(self, subcategory, subcategory_id=None):
        payload = dict(subcategory, household_id=self._household_id)
        if subcategory_id:
            self._request("PATCH", "/rest/v1/subcategories", payload, self._scoped_query([("id", "eq." + str(UUID(subcategory_id)))]), prefer="return=minimal")
        else: self._request("POST", "/rest/v1/subcategories", payload, prefer="return=minimal")

    def delete_subcategory(self, subcategory_id):
        self._request("DELETE", "/rest/v1/subcategories", query=self._scoped_query([("id", "eq." + str(UUID(subcategory_id)))]))

    def list_transactions(self, kind=None):
        filters = [("select", "id,kind,amount,description,occurred_on,from_account_id,to_account_id,category_id,subcategory_id,created_at"),
                   ("order", "occurred_on.desc,created_at.desc")]
        if kind:
            if kind not in ("expense", "income", "transfer"):
                raise SupabaseError("Invalid transaction type.")
            filters.append(("kind", "eq." + kind))
        return self._request(
            "GET", "/rest/v1/transactions", query=self._scoped_query(filters)
        ) or []

    def save_transaction(self, transaction, transaction_id=None):
        payload = dict(transaction, household_id=self._household_id)
        if transaction_id:
            self._request(
                "PATCH", "/rest/v1/transactions", payload,
                self._scoped_query([("id", "eq." + str(UUID(transaction_id)))]),
                prefer="return=minimal"
            )
        else:
            self._request("POST", "/rest/v1/transactions", payload, prefer="return=minimal")

    def delete_transaction(self, transaction_id):
        self._request(
            "DELETE", "/rest/v1/transactions",
            query=self._scoped_query([("id", "eq." + str(UUID(transaction_id)))])
        )
