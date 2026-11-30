# Mosaic Frontend

The Mosaic frontend is the React 19 and TypeScript analyst workspace. It is built with Vite and served in production by the FastAPI application from `frontend/dist`, so the browser uses the same origin for the interface and the `/api/v1` endpoints.

## Prerequisites

- Node.js 22 or a compatible supported release.
- npm.
- The Mosaic Python environment and local API for end-to-end development.

## Install dependencies

From the repository root:

```bash
npm ci --prefix frontend
```

## Run the development frontend

Start the API from the repository root in one terminal:

```bash
APP_ENV=development APP_AUTH_REQUIRED=false uv run uvicorn multi_agent_ai_data_analyst.api:app --host 127.0.0.1 --port 51368
```

Start Vite in a second terminal:

```bash
cd frontend
npm run dev
```

Open **http://127.0.0.1:5173**. The Vite development server binds to loopback and proxies `/api` requests to the API at `http://127.0.0.1:51368`. The example development command disables authentication only for local development; do not expose the development server to an untrusted network.

The frontend uses relative API paths by default. `VITE_API_BASE_URL` is optional and should only be set when intentionally connecting to a separate API origin.

## Quality checks

Run from the `frontend/` directory:

```bash
npm run lint
npm test
npm run build
```

- `npm run lint` runs ESLint.
- `npm test` runs the Vitest and Testing Library suite in jsdom.
- `npm run build` runs TypeScript project compilation and creates the production bundle in `dist/`.

The GitHub Actions workflow runs these checks on pushes to `main` and pull requests. See the root [README](../README.md) for the complete backend, database, setup and deployment instructions.
