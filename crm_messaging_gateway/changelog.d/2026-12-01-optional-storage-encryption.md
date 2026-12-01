# Shared transport 1.1.2 — optional storage encryption

The operator approved unencrypted per-channel SQLite queues. Remove the mandatory
encryption-confirmation rejection; retain the existing field as optional metadata
with a false default. Do not claim encryption or change filesystem permissions,
API authentication, TLS checks, queue ownership or activation behavior.

Adapters 1.0.2 pin transport 1.1.2. Guided installation no longer prompts for disk
encryption. Regression coverage verifies unencrypted configuration is accepted
without changing its encryption flag or enabling reception/sending.

The installer also makes the credential-free shared release traversable/readable
by dedicated service users under a private operator umask. Configuration/state
permissions remain 0700/0600. The installer regression reproduces this deployment
condition and checks executable/file/directory modes.
