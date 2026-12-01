# Ozon Seller Cloud Starter (Phase 2)

This is a backend integration scaffold for a 3-shop Ozon Seller dashboard. It is **not yet a production-complete data warehouse**.

## Security
- Never put Client-Id / Api-Key in browser JavaScript, GitHub, or chat.
- Store each shop's API key in Railway Variables (server-side).
- Store only the environment-variable *name* in the database.
- Add authentication (admin login, session/JWT, MFA if available) before exposing this service publicly.
- Rotate any key that has ever been committed or shared.

## Configure
1. Deploy this repository to Railway using the included Dockerfile / railway.toml.
2. Add a Railway PostgreSQL service and attach its `DATABASE_URL` reference to the app service.
3. Add `OZON_SHOP1_API_KEY`, `OZON_SHOP2_API_KEY`, `OZON_SHOP3_API_KEY` as Railway Variables.
4. Set `CORS_ORIGINS` to the exact public frontend origin.
5. Deploy, then check `/health` and `/docs`.

## Register three shops
Call `POST /api/shops` for each shop, using the correct environment variable name:
```json
{"name":"KuKirin 官方店","client_id":"YOUR_CLIENT_ID","api_key_env":"OZON_SHOP1_API_KEY"}
{"name":"Laptomo 数码店","client_id":"YOUR_CLIENT_ID","api_key_env":"OZON_SHOP2_API_KEY"}
{"name":"圣诞树家居店","client_id":"YOUR_CLIENT_ID","api_key_env":"OZON_SHOP3_API_KEY"}
```
Then call `POST /api/shops/{id}/test`.

## Current endpoints
- `GET /health`
- `GET /api/shops`
- `POST /api/shops`
- `POST /api/shops/{id}/test`
- `POST /api/shops/{id}/sync-orders`
- `GET /api/dashboard`

## Important integration work remaining
- Confirm the exact API permissions enabled for each seller account.
- Add FBO/FBS cursor/offset pagination as specified by the current Ozon API schema.
- Persist normalized postings/products/stocks/financials and deduplicate by Ozon IDs.
- Use incremental time windows, retries with backoff, per-shop rate limiting, and sync checkpoints.
- Implement scheduled sync as a Railway Cron service or persistent worker; do not blindly poll every endpoint every minute.
- Add auth, CSRF protections where applicable, audit logs, encrypted secrets management, backups, monitoring, and tests.
- Reconcile financial reports carefully: order revenue is not net profit.

## Ozon endpoints used as a starting point
- `POST /v3/posting/fbo/list`
- `POST /v4/posting/fbs/list`

Ozon has announced retirement of older posting-list methods; always verify the current official Seller API OpenAPI schema before production use.
