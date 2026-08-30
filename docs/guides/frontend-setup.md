# Frontend setup

This project uses a Vite + React SPA because the frontend is an internal tool that mainly needs fast iteration, authenticated app flows, and a clean connection to the FastAPI backend. We do not need the extra server-rendering, SEO, or full-stack routing features that Next.js is optimized for.

## Init (from empty `frontend/`)

```bash
cd frontend
pnpm create vite . --template react-ts
pnpm install
pnpm add react-router-dom @supabase/supabase-js
pnpm add -D tailwindcss @tailwindcss/vite
pnpm dlx shadcn@latest init --template vite --base base --preset nova --no-monorepo
```

Before running `shadcn init`, make sure `vite.config.ts` includes `@tailwindcss/vite` and the `@` alias, `tsconfig.json` / `tsconfig.app.json` include the `@/*` path mapping, and `src/index.css` starts with `@import "tailwindcss";`.

## Run

```bash
cd frontend
pnpm install
pnpm dev
```

## Check

```bash
pnpm tsc --noEmit
pnpm lint
```
