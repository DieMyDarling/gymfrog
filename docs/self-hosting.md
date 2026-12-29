# Run the bot and Mini App

The browser preview and Telegram deployment use separate Compose project names and PostgreSQL volumes. Start commands from the repository root. Use Docker Compose v2. The build installs Python and npm dependencies, compiles TypeScript, bundles the exercise media and verifies its hashes. The API and worker run from the same image.

## Try the Mini App in a browser

```sh
docker compose -f compose.app.yaml build api
docker compose -f compose.app.yaml up -d --wait
```

Open [the local Mini App](http://127.0.0.1:8128/fitness/app/). The preview uses one shared test profile. Enter fictional measurements, choose a workout, then start a set. For dumbbell exercises, enter the weight **per dumbbell**. Settings include profile editing, language, custom workouts, history and progress charts.

Keep preview on loopback. Stop it before using the Telegram deployment on the same port. The database survives this command.

```sh
docker compose -f compose.app.yaml down
```

## Run your own Telegram bot

1. Create a separate bot with [BotFather](https://t.me/BotFather). Record its token and your numeric Telegram user ID privately.
2. Copy [the empty configuration](../deploy/telegram.env.example) to `.env.telegram` in the repository root. Restrict access to the operator. On Linux use `chmod 600 .env.telegram`.
3. Fill in the five settings below. Use a fresh database password before the first start. The PostgreSQL container only initializes credentials on an empty volume.
4. Build and start the Telegram stack. It binds to 127.0.0.1 on the host. Only the Telegram stack should be upstream of the public HTTPS site.

| Setting | Value |
| --- | --- |
| FITNESS_BOT_TOKEN | Token issued for your own bot |
| FITNESS_ALLOWED_USERS | Comma-separated numeric Telegram user IDs, including your own |
| FITNESS_APP_URL | Public URL such as `https://example.org/fitness/app/`, with the trailing slash |
| FITNESS_WEBHOOK_SECRET | A fresh random hex string, 32–256 characters |
| POSTGRES_PASSWORD | A different random hex string for PostgreSQL |

Run `python -c "import secrets; print(secrets.token_hex(32))"` twice privately to generate independent values.

```sh
docker compose --env-file .env.telegram -f compose.telegram.yaml build api
docker compose --env-file .env.telegram -f compose.telegram.yaml up -d --wait
docker compose --env-file .env.telegram -f compose.telegram.yaml ps
```

### HTTPS and registration

Set up DNS and a valid HTTPS certificate. The [Nginx example](../deploy/nginx.conf.example) assumes a host-based reverse proxy. Forward only `/fitness/app/`, `/fitness/api/v1/` and `/telegram/fitness`. Keep internal health and metrics endpoints private. Verify the public `/fitness/api/v1/config` returns `{"preview":false}`.

Run this explicit registration command once the public site is reachable. Repeat it after a webhook secret change.

```sh
docker compose --env-file .env.telegram -f compose.telegram.yaml exec -T api python -m app.register
```

[Registration](../app/register.py) checks the HTTPS site, refuses to replace another webhook, sets English and Russian commands, keeps pending updates and checks the registered URL. Open your bot in a private chat, send `/start`, complete the questionnaire and use `/app` to open the signed Mini App. The worker handles messages and callback queries. Run one worker per database.

### Verify a deployment

- `/start` displays the profile questionnaire or available workouts. The language menu should follow a manual change across both interfaces.
- Set a dumbbell weight in chat and open the same session from the Mini App. Update it before the next set and check the next chat card.
- Complete a set and check history. Reopening the app should recover the profile and session from PostgreSQL.
- Locally, use `curl -fsS http://127.0.0.1:8128/ready`. For logs use `docker compose --env-file .env.telegram -f compose.telegram.yaml logs --tail 50 api worker`. Keep logs private.

The database contains personal workout records. Back up the PostgreSQL database before upgrades. Compose runs Alembic before the API starts. Keep the same Compose project name and volume when upgrading. Stopping with `down` preserves named volumes. The demo and Telegram deployments have different databases.

## Tests

The integration tests truncate their dedicated database. Create an empty PostgreSQL database named **fitness_test** for this purpose. Set `FITNESS_DATABASE_URL` and `FITNESS_TEST_DATABASE_URL` to its SQLAlchemy URL using the `postgresql+psycopg` driver. Use Python 3.11, Node 22 and a virtual environment.

```sh
python -m pip install -r requirements.lock
npm ci --prefix frontend
npm run build --prefix frontend
python -m app.animation_assets
alembic upgrade head
python -m pytest -q tests
```

The [app workflow](../.github/workflows/app.yml) also starts a fresh preview and runs [the mobile browser check](../frontend/e2e/workout.spec.ts) in Chromium. The Telegram tests simulate signed login, inbox delivery and chat buttons without sending live messages. The standalone report tool has its own [instructions](engineering.md).
