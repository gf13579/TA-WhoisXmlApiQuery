# TA-WhoisXmlApiQuery 1.7.6

This UCC-generated Splunk add-on provides the `whoisxmlapi` streaming search
command. It enriches each event with Whois data for the event's domain field.

## Configuration

In the add-on's Configuration page, create an account and enter the WhoisXML API
key. UCC stores this credential using Splunk's encrypted credential storage.
Keys saved using the previous custom setup page are not migrated; enter the key
again in the new Account tab. Configure outbound proxy settings in the Proxy
tab if required.

## Search command

The command defaults to the `domain` field and can be used without arguments:

```spl
| eval domain=source_dom
| whoisxmlapi
```

For another domain field, use `domain_field`; if more than one account is
configured, select one with `account`:

```spl
| whoisxmlapi domain_field=domain_name account=production
```

The command preserves the input event and adds `domainName`, `contactEmail`,
`registrarName`, `organization`, `registrantName`, `techContactName`,
`street1`, `postalCode`, and `createdDate`. Results are cached per distinct
domain for each search job.

The WhoisXML API requires the API key as a GET parameter. Requests use HTTPS;
the key is stored encrypted by Splunk and is not written to add-on logs.

## Compatibility

This release targets Python 3.9 on Splunk Enterprise or Splunk Cloud Platform
10.2 or later.