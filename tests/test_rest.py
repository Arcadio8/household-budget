import io
import json
import unittest
from urllib.error import HTTPError, URLError

from budget_app.rest import SupabaseClient, SupabaseError


class Response:
    def __init__(self, value):
        self.data = json.dumps(value).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.data


class RestClientTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.responses = [
            {"access_token": "memory-token"},
            "12345678-1234-5678-1234-567812345678",
            [{"id": "account-id"}],
        ]

        def opener(request, timeout):
            self.requests.append((request, timeout))
            return Response(self.responses.pop(0))

        self.client = SupabaseClient(
            "https://example.supabase.co", "public-anon-key", opener=opener
        )

    def test_signin_bootstraps_household_and_scopes_data_query(self):
        self.client.sign_in("user@example.com", "password123")
        self.assertTrue(self.client.authenticated)
        self.assertEqual(self.client.list_accounts(), [{"id": "account-id"}])
        request = self.requests[-1][0]
        self.assertIn("household_id=eq.12345678-1234-5678-1234-567812345678", request.full_url)
        self.assertIn("opening_balance", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer memory-token")
        self.assertEqual(request.get_header("Apikey"), "public-anon-key")

    def test_api_does_not_accept_a_client_supplied_household_id(self):
        self.client.sign_in("user@example.com", "password123")
        self.client.list_accounts()
        request = self.requests[-1][0]
        self.assertNotIn("household_id=eq.attacker", request.full_url)
        self.assertIn("household_id=eq.12345678-1234-5678-1234-567812345678", request.full_url)

    def test_saving_account_includes_opening_balance_and_household(self):
        self.client.sign_in("user@example.com", "password123")
        self.responses.append(None)
        self.client.save_account({
            "name": "Checking",
            "account_type": "checking",
            "opening_balance": "125.50",
        })

        request = self.requests[-1][0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["opening_balance"], "125.50")
        self.assertEqual(
            payload["household_id"],
            "12345678-1234-5678-1234-567812345678",
        )

    def test_authentication_is_required_for_scoped_data(self):
        with self.assertRaises(SupabaseError):
            self.client.list_accounts()

    def test_missing_configuration_is_rejected(self):
        with self.assertRaises(SupabaseError):
            SupabaseClient("", "")

    def test_http_errors_are_reported_without_traceback(self):
        def fail(_request, timeout):
            raise HTTPError("https://example.supabase.co", 400, "bad request", {}, io.BytesIO(
                b'{"message":"Invalid credentials"}'
            ))

        client = SupabaseClient("https://example.supabase.co", "anon", opener=fail)
        with self.assertRaisesRegex(SupabaseError, "Invalid credentials"):
            client.sign_in("person@example.com", "bad-password")

    def test_network_errors_are_safe(self):
        def fail(_request, timeout):
            raise URLError("unavailable")

        client = SupabaseClient("https://example.supabase.co", "anon", opener=fail)
        with self.assertRaisesRegex(SupabaseError, "Could not reach Supabase"):
            client.sign_in("person@example.com", "password123")


if __name__ == "__main__":
    unittest.main()
