
# Shree Milk Bank frontend

Use Node.js 24 LTS and npm. The frontend runs at [https://127.0.0.1:5173](https://127.0.0.1:5173). Vite uses a local development certificate and proxies the API to Flask at `http://127.0.0.1:5000`. Set `ERP_BACKEND_ORIGIN` before starting Vite to use another local Flask port.

From `backend`, keep the development database and keys in your local configuration. For synthetic workflows, enable `AUTH_ENABLED=1`, `AUTH_DEV_SIMULATOR=1`, `MILK_DEV_ENABLED=1` and `FINANCE_DEV_ENABLED=1` in that local configuration. Use the existing `seed-local-directory`, `seed-local-milk` and `seed-local-finance` commands as appropriate. The finance seed requires two separate Dairy Managers.

**Backend terminal**

    .\.venv\Scripts\python.exe -m flask --app wsgi run --host 127.0.0.1 --port 5000

**Frontend terminal**

    npm.cmd ci
    npm.cmd run dev

Run `npm.cmd test`, `npm.cmd run lint` and `npm.cmd run build` from `frontend`.

**Browser tests**

Set `TEST_DATABASE_URL` securely in the backend terminal to an already-migrated PostgreSQL test database whose name ends in `_test`. Set `ERP_E2E_FIXTURE` to a private path outside the checkout in both terminals. From `backend`, run:

    .\.venv\Scripts\python.exe ..\frontend\e2e\serve_fixture.py

Restart Vite with `ERP_BACKEND_ORIGIN=http://127.0.0.1:55017` and run `npm.cmd run e2e` from `frontend`. Edge is required. Restart the isolated fixture server before rerunning the browser suite to create fresh accounts and avoid reusing one-time MFA codes. Delete the private fixture file when done.

