# FPT Assist frontend

React/Vite frontend for the chat and administration screens.

## Development

```powershell
npm install
npm run dev
```

The development server listens on `http://127.0.0.1:5173` and proxies API,
health, and OpenAPI requests to `VITE_BACKEND_PROXY_TARGET` (default:
`http://127.0.0.1:8000`).

## Production build

```powershell
npm ci
npm run build
```

The Docker image builds the Vite bundle and serves it with Nginx. Nginx also
proxies backend routes so browser sessions remain same-origin.
