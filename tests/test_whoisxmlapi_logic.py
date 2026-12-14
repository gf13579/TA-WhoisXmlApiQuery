import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


PACKAGE_BIN = Path(__file__).resolve().parents[1] / "package" / "bin"
sys.path.insert(0, str(PACKAGE_BIN))

import whoisxmlapi_logic


class WhoisXmlApiLogicTests(unittest.TestCase):
    def test_stream_enriches_events_and_caches_duplicate_domains(self):
        command = SimpleNamespace(
            search_results_info=SimpleNamespace(auth_token="session-key"),
            account=None,
            domain_field="domain",
            logger=Mock(),
        )
        events = [
            {"domain": "example.com", "existing": "preserved"},
            {"domain": "example.com"},
            {"domain": "example.org"},
        ]
        result = {
            "domainName": "example.com",
            "registrarName": "Example Registrar",
        }

        with (
            patch.object(
                whoisxmlapi_logic,
                "_get_accounts",
                return_value={"default": {"api_key": "test-key"}},
            ),
            patch.object(whoisxmlapi_logic, "_get_proxy_config", return_value=None),
            patch.object(
                whoisxmlapi_logic,
                "_query_domain",
                side_effect=[
                    result,
                    {"domainName": "example.org", "registrarName": "Other"},
                ],
            ) as query,
        ):
            output = list(whoisxmlapi_logic.stream(command, events))

        self.assertEqual(len(output), 3)
        self.assertEqual(output[0]["existing"], "preserved")
        self.assertEqual(output[0]["registrarName"], "Example Registrar")
        self.assertEqual(output[1]["registrarName"], "Example Registrar")
        self.assertEqual(query.call_count, 2)

    def test_stream_requires_domain_field(self):
        command = SimpleNamespace(
            search_results_info=SimpleNamespace(auth_token="session-key"),
            account=None,
            domain_field="domain",
            logger=Mock(),
        )
        with (
            patch.object(
                whoisxmlapi_logic,
                "_get_accounts",
                return_value={"default": {"api_key": "test-key"}},
            ),
            patch.object(whoisxmlapi_logic, "_get_proxy_config", return_value=None),
        ):
            with self.assertRaisesRegex(ValueError, "domain"):
                list(whoisxmlapi_logic.stream(command, [{"other": "example.com"}]))

    def test_query_domain_maps_whois_fields_and_falls_back_organization(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "WhoisRecord": {
                "contactEmail": "admin@example.com",
                "registrarName": "Example Registrar",
                "registrant": {"organization": "Example Org"},
                "registryData": {
                    "registrant": {
                        "name": "Example Person",
                        "street1": "1 Main Street",
                        "postalCode": "12345",
                    },
                    "technicalContact": {"name": "Tech Contact"},
                    "createdDateNormalized": "2020-01-02 03:04:05 UTC",
                },
            }
        }
        session = SimpleNamespace(get=Mock(return_value=response))

        result = whoisxmlapi_logic._query_domain(
            session, "test-key", "example.com"
        )

        self.assertEqual(result["domainName"], "example.com")
        self.assertEqual(result["organization"], "Example Org")
        self.assertEqual(result["contactEmail"], "admin@example.com")
        self.assertEqual(result["registrantName"], "Example Person")
        self.assertEqual(result["createdDate"], "2020-01-02 03:04:05 UTC")
        self.assertEqual(
            session.get.call_args.kwargs["params"],
            {
                "domainName": "example.com",
                "apiKey": "test-key",
                "outputFormat": "JSON",
            },
        )

    def test_request_failure_does_not_expose_api_key(self):
        import requests

        session = SimpleNamespace(
            get=Mock(
                side_effect=requests.ConnectionError(
                    "failed https://example.test/?apiKey=secret"
                )
            )
        )

        with self.assertRaises(RuntimeError) as context:
            whoisxmlapi_logic._query_domain(session, "secret", "example.com")

        self.assertNotIn("secret", str(context.exception))

    def test_proxy_settings_support_socks_remote_dns_and_escaped_credentials(self):
        proxies = whoisxmlapi_logic._build_proxies(
            {
                "proxy_enabled": "1",
                "proxy_type": "SOCKS5",
                "proxy_url": "proxy.example.com",
                "proxy_port": "1080",
                "proxy_username": "user@corp",
                "proxy_password": "p:ss",
                "proxy_rdns": "1",
            }
        )

        self.assertEqual(
            proxies,
            {
                "http": "socks5h://user%40corp:p%3Ass@proxy.example.com:1080",
                "https": "socks5h://user%40corp:p%3Ass@proxy.example.com:1080",
            },
        )


if __name__ == "__main__":
    unittest.main()
