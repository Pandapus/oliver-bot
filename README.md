# Oliver

A desktop app for Ubuntu that connects a local language model to a Discord bot. See the [product requirements](docs/PRD.md).

## Current state: connection test

A small app that checks whether Oliver's Discord bot can connect, receive messages and reply. It does not use a model.

**Install (Ubuntu PC):** download the `.deb` from the latest release, double-click it and choose Install.

**Create the bot (once):**

1. In the [Discord Developer Portal](https://discord.com/developers/applications), choose *New Application* and give it the name people should see.
2. Under *Installation*, set the install link to *None*. Under *Bot*, turn off *Public Bot*. Now only you can add it to servers.
3. Under *Bot*, choose *Reset Token* and copy the token. Leave the privileged intents off.

**Use:**

1. Open *Oliver connection test*, choose *Add bot token* and paste it.
2. Choose *Add to a server* and pick your server.
3. Send the bot a direct message, then mention it in the server. Pick the bot itself, not a role with the same name.
4. Tick your name and send both again, at least 10 seconds apart. A fixed reply should arrive.
5. Choose *Show report* and copy the result.

## Development

Oliver only ever connects from the Ubuntu PC. Tests use stand-ins and never contact Discord.

```
uv sync
uv run pytest
```

Changing the version in `pyproject.toml` on `main` publishes a new installer.
