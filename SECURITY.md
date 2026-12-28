# Security Policy

## Scope

This integration is intended for local use inside a trusted Home Assistant network. It talks directly to the local DHE web interface via HTTP and Socket.IO/Engine.IO transport (long-polling with WebSocket upgrade).

The heater connection is **not encrypted**. Port 8443 does not imply TLS.
The pairing credential can appear in request URLs and network logs.
See [your data in DHE Connect](PRIVACY.md).

## Recommendations

- Do not expose the DHE web interface or port `8443` to the internet.
- Keep Home Assistant and the integration updated through the Marketplace.
  If the installation is still HACS-managed, keep HACS updated too.
- Treat debug logs as sensitive if they contain raw protocol frames.
- Use the integration's `Repair pairing` button or the Home Assistant Repairs flow to replace a rejected token. Do not edit Home Assistant storage by hand.
- Restrict access to Home Assistant configuration and backups because they contain the stored pairing token.
- Never post raw browser captures, HAR files or pairing requests publicly.

## Token handling

The integration stores the DHE pairing token in the data of its Home Assistant
config entry. Home Assistant manages persistence in `.storage/core.config_entries`;
the integration does not create a separate token file for normal operation.
Treat that storage and all backups containing it as credentials. Never share raw
config-entry storage, and do not edit it manually.

Only legacy per-target files for a particular host and port are imported
automatically. Keep the existing entry and let Home Assistant finish a full
restart. An integration reload alone does not remove a migrated file.
Entry-ID-based or shared files from older test installations are not
automatically imported. Do not edit or delete files to reset pairing.

Use `Repair pairing` or the fixable pairing/token issue in Repairs to request a
fresh pairing. The pairing procedure may require confirmation on the DHE.
Removing a stored token or the integration's config entry removes the local
credential; it must not be treated as proof that the DHE has revoked it. If a
token may have been disclosed, invalidate its authorization on the device using
the device's supported controls, then pair again. See the
[pairing troubleshooting guide](docs/troubleshooting.md#pairing-required--token-invalid--repairs).

## Diagnostic redaction

Review downloaded diagnostics and logs before sharing them. Remove network
addresses, personal details, product identifiers and credentials. Redaction
cannot guarantee that a log is safe to post.

## Reporting vulnerabilities

Report suspected vulnerabilities privately using
[GitHub private vulnerability reporting](https://github.com/memphi2/ha-dhe-connect/security/advisories/new).
Do not disclose an unfixed vulnerability in a public issue or pull request.
Include affected versions, reproducible steps and the impact. Use synthetic
credentials and redact tokens, private addresses and personal information from
any attachments; never upload raw Home Assistant storage or backups.

Ordinary bugs and feature requests belong in
[GitHub issues](https://github.com/memphi2/ha-dhe-connect/issues).
