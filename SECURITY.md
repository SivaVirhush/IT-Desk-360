# Security policy

## Reporting a vulnerability

Contact a repository maintainer privately. If GitHub private vulnerability reporting is available to you, use **Security → Report a vulnerability**. Otherwise, use a private channel you already share with a maintainer. Avoid posting credentials, personal data, or exploitable details in an issue, pull request, or commit.

Include the affected commit, the feature or endpoint, the impact, and steps to reproduce the issue with synthetic data. Redact authorization headers, connection strings, and email contents. Work with the maintainer on remediation and disclosure timing.

## Handling credentials and data

Keep local `.env` files, database dumps, private keys, and credentials out of Git. Review staged changes before committing. If a credential is exposed, notify its owner. The owner can revoke or rotate it and coordinate any repository cleanup.

The supplied configuration is for local development. See the [deployment notes](README.md#security-and-deployment) for boundaries and operational considerations.
