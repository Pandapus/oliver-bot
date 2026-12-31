# Oliver

A desktop app for Ubuntu that connects a local language model to a Discord account. See the [product requirements](docs/PRD.md).

## Current state: connection test

A small app that checks whether Oliver's Discord account can log in, receive messages and reply. It does not use a model.

**Install (Ubuntu PC):** download the `.deb` from the latest release, double-click it and choose Install.

**Use:**

1. Open *Oliver connection test* and log in to Oliver's account.
2. Send the account a direct message from another account, then mention it in a server.
3. Tick the person's name and send both again. A fixed reply should arrive.
4. If possible, have someone who is not a friend of the account send it a direct message.
5. Choose *Show report* and copy the result.

## Development

Oliver's account is only ever used on the Ubuntu PC. Tests use stand-ins and never contact Discord.

```
uv sync
uv run pytest
```

Changing the version in `pyproject.toml` on `main` publishes a new installer.
