# UniShield 360 — Frontend

The Next.js web application for UniShield 360. It covers the campus overview dashboard, the live camera view, the policy-violation review queue and attendance management.

> A complete redesign (design system, authentication, typed API client) is planned for **Module 6**. See the [roadmap](../docs/roadmap.md).

## Stack

- [Next.js 16](https://nextjs.org) (App Router) and React 19
- TypeScript (strict mode)
- CSS Modules with a global theme (`src/app/globals.css`)

## Pages

| Route | Page | Backend connection |
| --- | --- | --- |
| `/` | Campus overview | Static (live statistics in Module 26) |
| `/cameras` | Live surveillance stream | `GET /api/v1/video_feed` (MJPEG) |
| `/violations` | Policy violation review | `GET /api/v1/violations`, `POST /api/v1/violations/{id}/review` |
| `/attendance` | Courses, rosters, attendance and eligibility | `/api/v1/attendance_module/*` |

## Development

The backend must be running at `http://127.0.0.1:8000` (see the root [README](../README.md#-quick-start)).

```bash
npm install
npm run dev      # http://localhost:3000
npm run lint     # ESLint
npm run build    # production build
```

> **Note for AI coding agents:** this project uses Next.js 16, which has breaking changes compared with earlier versions. Read [`AGENTS.md`](AGENTS.md) before changing code.
