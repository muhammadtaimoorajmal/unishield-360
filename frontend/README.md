# UniShield 360 — Web app

The UniShield 360 web application. Security officers use it to watch the cameras and review flagged events. Faculty use it to run attendance and track exam eligibility, students to check where they stand, and administrators to manage accounts. The platform owner decides who is an administrator.

The whole interface is available in **English and Urdu** (right to left, Nastaliq typeface); each user's choice is saved to their account. See [`docs/i18n.md`](../docs/i18n.md).

The app is designed for desktop browsers (control rooms, offices and staff workstations). Smaller screens remain usable, but phone layouts are not a design goal before v1.0.0.

## Stack

- [Next.js 16](https://nextjs.org) (App Router, Turbopack) and React 19, TypeScript in strict mode
- [Tailwind CSS 4](https://tailwindcss.com) through Next.js's native Turbopack loader (`@tailwindcss/turbopack`). There is no PostCSS or Tailwind config file; the theme lives in `src/app/globals.css`
- [Lucide](https://lucide.dev) icons, [Sonner](https://sonner.emilkowal.ski) toasts, `class-variance-authority` and `tailwind-merge` for component variants
- Geist and Geist Mono typefaces, and Noto Nastaliq Urdu for Urdu, through `next/font`
- A small typed message catalogue for English and Urdu (`src/i18n`), with no runtime dependency

## Pages

Every page is behind sign-in, and the navigation shows only what the signed-in role may open. The backend enforces the same rules on every request.

| Route | Page | Roles | Backend |
| --- | --- | --- | --- |
| `/login` | Sign in | Everyone | `/api/v1/auth/*` |
| `/` | Dashboard. Monitoring roles: today's gender-mixing and uniform alerts, events awaiting review, latest events, system health. Faculty: their courses. Students: attendance and eligibility per course | All | `/api/v1/violations/summary`, `/api/v1/violations`, `/health/ready`, attendance endpoints |
| `/cameras` | Live monitoring: every camera with its live state, the chosen camera's annotated feed with reconnect and full screen, its performance, the camera's rules and watched area; administrators add, edit, switch on and remove cameras, set each camera's rules and calibration, and draw watch and ignore zones on its picture | Owner, admin, security (editing: owner, admin) | `/api/v1/cameras`, `/api/v1/cameras/{id}/snapshot` |
| `/violations` | Review queue: filter by status and policy, view evidence (snapshot or clip) with a close-up of each person involved and how often the event was seen, confirm, dismiss or reopen (with undo); event descriptions in the interface language; events whose evidence was deleted under the retention policy say so | Owner, admin, security | `/api/v1/violations`, `/api/v1/media/*` |
| `/attendance` | Courses, weekly timetables, class registers, rosters and exam eligibility. `?course=ID` opens a course | Owner, admin, faculty | `/api/v1/attendance_module/*` |
| `/students` | Student directory with a per-course attendance summary | Owner, admin, faculty | `/api/v1/attendance_module/*` |
| `/policy` | Detection rules: gender mixing and uniform on or off for every camera, the time a man and a woman must stay close, the men's uniform in plain words (shirt and allowed trousers) and its strictness, with **Try it on a camera** to see how an unsaved wording judges the people a running camera sees; unsaved changes are kept in a sticky bar | Owner, admin | `/api/v1/policy`, `/api/v1/policy/preview`, `/api/v1/cameras` |
| `/admin` | Users & access. **Accounts:** create and edit accounts, roles, activation and password resets; administrator and owner accounts are locked unless you are the owner, and the role list offers only the roles you may give. **Access log:** every sign-in and account change, filterable by action and person | Owner, admin | `/api/v1/users`, `/api/v1/audit` |
| `/account` | Profile (display name), theme, language, password change, signed-in devices with remote sign-out, recent activity on the account | All | `/api/v1/auth/*` |

## Source layout

```text
src/
├── app/                    Routes (App Router). Each page is a server component that sets
│                           the page title and renders a client component for the UI.
│   └── attendance/_components/   The attendance workspace, split by tab
├── components/
│   ├── ui/                 Design system: Button, Card, Badge, form fields, Dialog and
│   │                       useConfirm, Segmented, Popover, StatCard, ProgressRing, Skeleton…
│   ├── layout/             App shell: sidebar, top bar, system status, user menu, navigation
│   ├── auth/               AuthProvider: session state, sign-in and sign-out, account language
│   ├── i18n/               Language switcher (English / اردو)
│   ├── events/             Evidence image
│   └── brand/              Logo
├── i18n/                   English and Urdu catalogues (messages/), useI18n, the pre-paint
│                           language script; see docs/i18n.md
└── lib/
    ├── api.ts              Fetch wrapper: cookies, CSRF header, one silent token refresh
    ├── use-api.ts          useApiQuery: loading and error state, polling while the tab is visible
    ├── access.ts           Roles allowed on each route, who may manage which role, safe redirects
    ├── audit.ts            Labels for audit actions and changed fields; browser and OS from a user agent
    ├── types.ts            API response types
    ├── labels.ts           Display names and colours for event types, statuses and eligibility
    ├── format.ts           Dates, relative times, numbers and percentages in the interface language
    └── theme.ts            Light, dark and system theme preference
```

## Design system

Colours are semantic tokens (`background`, `surface`, `foreground`, `muted-foreground`, `primary`, `success`, `warning`, `danger`, plus `mixing` and `uniform` for the two policies), defined in OKLCH for the light and dark themes in `globals.css` and exposed to Tailwind with `@theme`. Use the tokens (`bg-surface`, `text-muted-foreground`) rather than raw palette colours, so every component works in both themes.

The theme choice is stored in `localStorage` and applied by a small inline script before the first paint, so pages never flash the wrong theme. The language works the same way (`lang` and `dir` on `<html>`), and layouts use logical utilities (`ms-*`, `pe-*`, `start-*`, `text-end`) so they mirror in Urdu.

All visible text comes from the catalogue in `src/i18n/messages/`: ESLint rejects literal text in JSX, and the type checker rejects a key that is missing in either language.

## Development

Start the backend first (see the root [README](../README.md#-quick-start)), then:

```bash
npm install
npm run dev        # http://localhost:3000
```

Open the app on `localhost`, not `127.0.0.1`: the session cookies are tied to the API's host name, which defaults to the host the app was opened from on port 8000. To use another API address, copy [`.env.example`](.env.example) to `.env.local` and set `NEXT_PUBLIC_API_URL`.

| Command | Purpose |
| --- | --- |
| `npm run dev` | Development server with Turbopack |
| `npm run typecheck` | TypeScript, no output |
| `npm run lint` | ESLint; any warning fails |
| `npm run build` | Production build (standalone server) |
| `npm start` | Serve the production build |

CI runs the type check, lint and build on every push. The Docker image (`Dockerfile`) builds the standalone server; see the [deployment guide](../docs/deployment.md).

> **Note for AI coding agents:** this project uses Next.js 16, which has breaking changes compared with earlier versions. Read [`AGENTS.md`](AGENTS.md) before changing code.
