# Discord Voice Moderator (single server)

A small Discord bot with a password-protected Flask dashboard. It watches voice-state changes in the server(s) where it is installed and disconnects only user IDs that an administrator has explicitly added and enabled in the dashboard.

Use only in a server you own or are authorized to moderate. Do not use it to harass users or evade another server's moderation decisions.

## Requirements

- Python 3.10+
- A Discord application/bot
- The bot invited to your server with **Move Members** permission
- The bot's role positioned high enough to moderate the intended members

## Setup

1. In the Discord Developer Portal, create an application and add a Bot.
2. Copy the bot token. Keep it private; never share it or commit it to source control.
3. Under Bot settings, enable the **Server Members Intent** if required by your server/bot configuration.
4. Invite the bot to your server using OAuth2 URL Generator:
   - Scopes: `bot`
   - Bot permissions: `View Channels`, `Connect`, `Move Members`
5. Copy `.env.example` to `.env`.
6. Fill in `DISCORD_BOT_TOKEN`, `DASHBOARD_PASSWORD`, and `FLASK_SECRET_KEY`.
   - Generate a secret key with: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
7. Install and run:

   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS/Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   python app.py
   ```

8. Open `http://127.0.0.1:5000` and sign in with your dashboard password.

## Use

- Enter a Discord user ID and select Add user.
- New rules are enabled immediately.
- Use Disable to pause a rule without removing the ID.
- Use Enable to resume it.
- Use Remove to delete the rule.
- Recent attempts and failures appear in the activity log.

The bot acts on a user when they connect to voice or move between voice channels while their rule is enabled. It does not act on users who are not on the list or whose rules are disabled.

## Important Discord limitations

- The bot needs `Move Members` permission in the relevant voice channel.
- Discord role hierarchy and server ownership rules may prevent moving certain members.
- The bot cannot moderate users in servers where it is not installed.
- Discord may rate-limit or reject actions; failures are logged.
- This dashboard is intended for local/private use. Do not expose Flask's development server directly to the public internet. For remote access, put it behind a properly configured HTTPS reverse proxy and set `COOKIE_SECURE=1`.
- The dashboard password is supplied through `.env`; keep that file private. Rotate the bot token immediately if it is exposed.

## Troubleshooting

- **Bot does not come online:** check the token and terminal output.
- **Bot is online but cannot disconnect:** grant `Move Members` and move the bot's role above the target member's role.
- **Dashboard is inaccessible from another device:** by default it binds to `127.0.0.1` intentionally. Use a secure VPN or HTTPS reverse proxy rather than exposing the development server.
