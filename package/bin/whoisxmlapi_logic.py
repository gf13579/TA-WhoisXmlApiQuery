from urllib.parse import quote

import requests


ADDON_NAME = "TA-WhoisXmlApiQuery"
ACCOUNT_CONF_NAME = "ta-whoisxmlapiquery_account"
SETTINGS_CONF_NAME = "ta-whoisxmlapiquery_settings"
WHOIS_API_URL = "https://www.whoisxmlapi.com/whoisserver/WhoisService"
REQUEST_TIMEOUT = 30


def _get_accounts(session_key):
    from solnlib import conf_manager

    manager = conf_manager.ConfManager(
        session_key,
        ADDON_NAME,
        realm=(
            f"__REST_CREDENTIAL__#{ADDON_NAME}"
            f"#configs/conf-{ACCOUNT_CONF_NAME}"
        ),
    )
    return manager.get_conf(ACCOUNT_CONF_NAME).get_all()


def _get_proxy_config(session_key, logger):
    from solnlib import conf_manager

    return conf_manager.get_proxy_dict(
        logger=logger,
        session_key=session_key,
        app_name=ADDON_NAME,
        conf_name=SETTINGS_CONF_NAME,
    )


def _select_account(accounts, requested_account):
    if not accounts:
        raise ValueError(
            "No WhoisXML API account is configured. Add one in the add-on configuration."
        )

    if requested_account:
        account = accounts.get(requested_account)
        if account is None:
            raise ValueError(
                f"WhoisXML API account {requested_account!r} was not found."
            )
        return account

    if len(accounts) != 1:
        raise ValueError(
            "More than one WhoisXML API account is configured; specify account=<name>."
        )

    return next(iter(accounts.values()))


def _is_true(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _build_proxies(proxy_config):
    if not proxy_config or not _is_true(proxy_config.get("proxy_enabled")):
        return {}

    proxy_type = (proxy_config.get("proxy_type") or "http").lower()
    if proxy_type not in ("http", "socks4", "socks5"):
        raise ValueError(f"Unsupported proxy type: {proxy_type}")

    host = proxy_config.get("proxy_url")
    port = proxy_config.get("proxy_port")
    if not host or not port:
        raise ValueError("Enabled proxy configuration requires a host and port.")

    username = proxy_config.get("proxy_username")
    password = proxy_config.get("proxy_password")
    if bool(username) != bool(password):
        raise ValueError(
            "Proxy authentication requires both a username and a password."
        )

    if ":" in host and not host.startswith("["):
        host = f"[{host}]"

    if proxy_type.startswith("socks"):
        remote_dns = _is_true(proxy_config.get("proxy_rdns"))
        if proxy_type == "socks4" and remote_dns:
            proxy_type = "socks4a"
        elif proxy_type == "socks5" and remote_dns:
            proxy_type = "socks5h"

    authentication = ""
    if username:
        authentication = f"{quote(username, safe='')}:{quote(password, safe='')}@"

    proxy_url = f"{proxy_type}://{authentication}{host}:{port}"
    return {"http": proxy_url, "https": proxy_url}


def _value_at(record, *path):
    value = record
    for key in path:
        if not isinstance(value, dict):
            return ""
        value = value.get(key)
    return "" if value is None else value


def _query_domain(session, api_key, domain):
    try:
        response = session.get(
            WHOIS_API_URL,
            params={
                "domainName": domain,
                "apiKey": api_key,
                "outputFormat": "JSON",
            },
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise RuntimeError(
            f"WhoisXML API request failed ({type(exc).__name__})."
        ) from None

    if response.status_code >= 400:
        raise RuntimeError(
            f"WhoisXML API returned HTTP status {response.status_code}."
        )

    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError("WhoisXML API returned invalid JSON.") from None

    if not isinstance(payload, dict):
        raise RuntimeError("WhoisXML API returned an unexpected response.")

    whois_record = payload.get("WhoisRecord")
    if not isinstance(whois_record, dict):
        raise RuntimeError(
            "WhoisXML API response did not contain a WhoisRecord."
        )

    organization = _value_at(
        whois_record, "registryData", "registrant", "organization"
    )
    if not organization:
        organization = _value_at(whois_record, "registrant", "organization")

    result = {
        "domainName": domain,
        "contactEmail": _value_at(whois_record, "contactEmail"),
        "registrarName": _value_at(whois_record, "registrarName"),
        "organization": organization,
        "registrantName": _value_at(
            whois_record, "registryData", "registrant", "name"
        ),
        "techContactName": _value_at(
            whois_record, "registryData", "technicalContact", "name"
        ),
        "street1": _value_at(
            whois_record, "registryData", "registrant", "street1"
        ),
        "postalCode": _value_at(
            whois_record, "registryData", "registrant", "postalCode"
        ),
        "createdDate": _value_at(
            whois_record, "registryData", "createdDateNormalized"
        ),
    }
    return result


def stream(command, events):
    session_key = command.search_results_info.auth_token
    accounts = _get_accounts(session_key)
    account = _select_account(accounts, getattr(command, "account", None))
    api_key = account.get("api_key")
    if not api_key:
        raise ValueError("The selected WhoisXML API account has no API key.")

    proxy_config = _get_proxy_config(session_key, command.logger)
    proxies = _build_proxies(proxy_config)
    domain_field = getattr(command, "domain_field", "domain")
    result_cache = {}

    with requests.Session() as session:
        session.proxies.update(proxies)
        for event in events:
            domain = event.get(domain_field)
            if not isinstance(domain, str) or not domain.strip():
                raise ValueError(
                    f"Event is missing a non-empty {domain_field!r} field."
                )

            if domain not in result_cache:
                command.logger.info("Querying WhoisXML API for domain %s", domain)
                result_cache[domain] = _query_domain(session, api_key, domain)

            event.update(result_cache[domain])
            yield event
