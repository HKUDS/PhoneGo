# Security policy

## Reporting a vulnerability

Please do not report a security problem in a public issue.

Use GitHub's private vulnerability reporting: open the repository's **Security**
tab and choose **Report a vulnerability**. That form sends the report privately
to the maintainers. If the form is not available, open an issue that asks for a
private channel, without technical details.

Useful details:

- the PhoneGo version and the phone/Android version;
- what an attacker can do, and the steps to reproduce it;
- logs or screenshots with personal data removed.

## Supported versions

Security fixes go into the latest release on the `main` branch. Older releases
are not maintained.

## Scope

- the on-device agent, its loopback API on `127.0.0.1:8765`, and its token;
- the adb pairing identity and the pairing flow;
- the accessibility service, screenshots, and what is sent to the configured
  model provider;
- the Android app, including backup export and diagnostics.

Out of scope: vulnerabilities in third-party apps or model providers, and the
security of a phone that the user has already rooted or modified.

This is a volunteer project, so there is no fixed response time; reports are
acknowledged as soon as possible.
