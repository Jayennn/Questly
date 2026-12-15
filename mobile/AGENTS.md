> **Read [`../AGENTS.md`](../AGENTS.md) first.** It names the canonical documents
> that must be read before coding. For this package the most useful is
> [`../docs/IMPLEMENTATION-STATUS.md`](../docs/IMPLEMENTATION-STATUS.md) §3.1,
> which lists exactly which screens are built and which UI elements are inert.
> That file also sets the precedence rule (the code wins over any older plan) and
> requires the docs to be updated in the same task as any contract change. This
> file only covers mobile conventions.

This is an Expo/React Native mobile application. Prioritize mobile-first patterns, performance, and cross-platform compatibility.

## Expo has changed — do not trust your training data

Expo ships breaking changes every SDK release. APIs you remember are likely renamed, moved, or removed. Before writing any code that touches an Expo, EAS, or React Native API:

1. Read the major version of the `expo` package in `package.json`.
2. Fetch the matching versioned docs: `https://docs.expo.dev/versions/v<major>.0.0/`
3. For anything else, fetch https://docs.expo.dev/llms.txt — an index of all Expo docs with corrections to common LLM misconceptions. Follow its links to the specific page you need; never answer from memory.

## Commands

Use `bunx` instead of `npx` if the project uses bun (`bun.lock` present).

```bash
npx expo install <package>  # ALWAYS use instead of npm/yarn/pnpm/bun add — resolves SDK-compatible versions
npx expo start              # start the dev server
npx expo lint               # lint
npx tsc --noEmit            # typecheck
bun run test                # unit tests (Jest via jest-expo)
npx expo-doctor             # diagnose dependency and config issues
npx expo install --fix      # fix incompatible package versions
```

Run the tests, the typecheck and the linter before declaring any task done.

## Navigation & Routing

- Use **Expo Router** for all navigation. Routes live in `src/app/` — every file there is a screen, `_layout.tsx` files define navigators. Keep non-route code (components, hooks, utils) outside `src/app/`.
- Import `Link`, `router`, and `useLocalSearchParams` from `expo-router`.
- Docs: https://docs.expo.dev/router/introduction.md

## Building with EAS

Use EAS to build, sign, and submit the app in the cloud (`eas build`, `eas submit`) and to ship over-the-air updates (`eas update`) — no local Xcode or Android Studio required. Run EAS CLI as `bunx eas-cli <command>` in Bun projects, or `npx eas-cli@latest <command>` otherwise; substitute that for bare `eas` in docs examples.
Docs: https://docs.expo.dev/eas/index.md

## Rules

- If `ios/` and `android/` directories do not exist, they are generated (Continuous Native Generation). Never create or edit them by hand — configure native behavior in `app.json` and config plugins.
- Expo Go only includes its bundled native modules. After adding a library with native code, the app needs a development build: `npx expo run:ios|android` locally, or `eas build --profile development`.
- Prefer recommended Expo modules over third-party libraries, and check your available skills before adding dependencies. Docs: https://docs.expo.dev/versions/latest/index.md

# Mobile Architecture Guidelines

## 1. Technology Stack

The versions below are what `package.json` and `bun.lock` currently resolve. Treat the files as authoritative; this list is a summary, not a specification.

| Concern | What is installed |
| --- | --- |
| Framework | Expo SDK 58 (`expo` ~58.0.23), React Native 0.88.1 |
| Runtime | React 19.3.0 |
| Language | TypeScript ~6.0.3, `strict: true` |
| Routing | `expo-router` ~58.0.30, typed routes enabled |
| Server state | `@tanstack/react-query` ^5.107 |
| HTTP | `axios` ^1.21, wrapped once in `src/lib/api.ts` |
| Native sheet | `@expo/ui` ~58.0.27 (`@expo/ui/community/bottom-sheet`) |
| Forms | `react-hook-form` ^7.91 — used on `src/app/login.tsx` and `src/app/register.tsx` |
| Secure storage | `expo-secure-store` (tokens) |
| Location | `expo-location` ~58.0.20 (Guild radius, map recenter, pin picker) |
| Maps (native) | `react-native-maps` 1.29.11 — iOS/Android only, never imported on web |
| Maps (web) | `leaflet` 1.9.4 + `@types/leaflet`, over OpenStreetMap raster tiles — no API key |
| Routing (ETA) | OSRM public demo server (`router.project-osrm.org`), no key, straight-line fallback |
| Media | `expo-image`, `expo-image-picker` (e-KTP capture) |
| UI + styling | **gluestack-ui v5** (`@gluestack-ui/core` ^5.0.18, `@gluestack-ui/utils` ^5.0.6) over **NativeWind v5** (`nativewind` 5.0.0-rc.2, `react-native-css` 4.0.0-rc.1) and **Tailwind CSS v4** (`tailwindcss` ^4.3.5, CSS-first) |
| Icons | `@expo/vector-icons` (`Ionicons`) — gluestack's own icon set is copied but not used |

### 1.1 The UI stack is gluestack-ui v5 + NativeWind + Tailwind

This is a decision, not a default, and it is the reason `§1`'s "no library without a concrete
reason" rule is satisfied for these packages: the app's UI is a design system with one palette,
and gluestack supplies the primitives (press/focus/disabled states, form control, overlays) while
NativeWind supplies the tokens.

- **Components live in the repo.** gluestack is copy-paste, not a runtime import: `src/components/ui/`
  holds the generated `box`, `text`, `heading`, `hstack`, `vstack`, `pressable`, `scroll-view`,
  `flat-list`, `image`, `card`, `badge`, `button`, `input`, `form-control`, `toast`, `modal`,
  `actionsheet`, `switch`, `avatar`, `icon`, `spinner` and `gluestack-ui-provider`. Do not import a
  gluestack package directly in a screen; import the local file.
- **The two app adapters.** `src/components/ui/button.tsx` and `src/components/ui/input.tsx` are
  *ours*, not generated: they wrap the generated compound components behind the flat API the
  screens already call (`text`, `variant`, `icon` / `label`, `error`, `helperText`, `leftAccessory`).
  Keep that API — the alternative is rewriting every call site for no behaviour change.
- **Tokens, not colours.** `src/global.css` is the single source of colour, ported from
  `constants/theme.ts`: `primary` `#056DFF`, `secondary` `#F2F2F7`, `border` `#EDEDED`, text
  `#1E1E1E`/`#5F6368`/`#73767E`, `success`/`warning`/`destructive`. A screen uses a semantic
  className (`bg-primary`, `text-muted-foreground`, `border-border`); a hex, a numbered Tailwind
  colour (`gray-500`, `blue-600`), `bg-white` or an `opacity-*` utility for colour is a bug.
  `colors` from `constants/theme.ts` survives for exactly two things: an `Ionicons color=` prop and
  an `ActivityIndicator color=` prop, which take a string rather than a className.
- **`StyleSheet` is legacy.** New and refactored screens use className only. It survives in exactly
  three places, and each for a reason:
  - `src/components/map/*` — the styles are native map props (`MapView` camera, Leaflet container,
    pin chrome) rather than element styling.
  - `src/components/animated-icon*` — a gradient and an animated overlay driven by measured sizes.
  - `src/components/themed-text.tsx`, `themed-view.tsx`, `ui/collapsible.tsx` — unused template
    leftovers. Delete them if you touch them; do not copy their pattern.
- **Third-party components need `styled()`.** The CSS interop rewrites imports of `react-native`
  itself, so a `View` takes `className` and `expo-image`'s `Image` or `LinearGradient` does not —
  it silently renders unstyled. `src/components/ui/interop.tsx` exports `StyledImage` and
  `StyledLinearGradient` for those two. Use them; never put `className` on the raw component.
- **`react-native-css` is patched, and the patch is the reason web renders.** `patches/react-native-css@4.0.0-rc.1.patch`
  (wired through `patchedDependencies` in `package.json`, so `bun install --frozen-lockfile` applies it)
  stops the babel plugin and the Metro web resolver from rewriting *react-native-web's own* imports to
  `react-native-css/components/*`. Without it, `react-native-web/dist/index.js` requires the wrapper,
  the wrapper requires `react-native` — which on web *is* react-native-web — and the cycle leaves
  `FlatList` undefined: every route answers 500 under `web.output: "server"` and a client build mounts
  nothing. This is upstream `nativewind/react-native-css#380`; delete the patch when a release carries
  the origin guard (`isFromThisModule` and `webResolver` skip paths inside `react-native-web`).
- **A `FlatList` slot takes a React Native component, never a gluestack primitive.** `VirtualizedList`
  clones `ListEmptyComponent` with `style={[inversionStyle, previous]}`, and the web variants of `Box`,
  `HStack` and `VStack` render a raw `div`, which cannot take an RN style array — React throws
  "Failed to set an indexed property [0] on 'CSSStyleDeclaration'" and the screen is blank. Use `View`
  inside `ListEmptyComponent`; `Box`/`VStack` stay fine inside `ListHeaderComponent`, `ListFooterComponent`
  and `renderItem`, which are not cloned with a style prop.
- **Tailwind v4 is CSS-first.** There is no `tailwind.config.js`, and `global.css` is imported once,
  by `src/app/_layout.tsx`. Tokens are declared in `@layer theme` and mapped to utilities in
  `@theme inline`.
- **The app is pinned to light.** `GluestackUIProvider` in `src/app/_layout.tsx` takes
  `mode="light"`: every screen is drawn on white, and the dark tokens exist but nothing was designed
  against them. Following the device scheme would put light-palette icon colours on a dark surface.
  Enabling dark is a design task — it needs a token-driven colour for every `Ionicons` prop.
- **Do not use the prohibited token families** from the gluestack styling rules: `typography-*`,
  `neutral-*`, `gray-*`, `slate-*`, numbered colours, arbitrary `[#hex]` values.

The upstream guidance lives in `.agents/skills/gluestack-ui-v5/` (`SKILL.md` plus `setup`,
`components`, `styling`, `variants`, `performance`, `validation`). Read the relevant sub-skill
before adding a component or a variant. That bundle is installed by the agent tooling and
git-ignored, so a clean checkout does not have it; it is guidance for whoever is editing, not a
dependency of the app.

Three things this project does **not** have, despite being common in Expo templates:

- **No `zod`.** There is no schema-validation library. Validation is written by hand in the screen that owns the form (see `src/app/verification.tsx`), and the server re-validates everything.
- **Unit tests only, over `src/lib`.** See §13.
- **No `tailwind.config.js`.** Tailwind v4 is configured in `src/global.css`. A config file would be
  ignored, and a `'tailwind.config'` alias in `babel.config.js` is a v3 workaround that must not
  come back.

Do not introduce a library without a concrete reason, and install it with `bunx expo install` so the SDK-compatible version is chosen.

---

## 2. Folder Structure

This is the tree as it exists today. Routes live under `src/app/`; everything else is imported through the `@/*` alias, which maps to `src/*` (`tsconfig.json`).

```text
mobile/
├── src/
│   ├── app/                        # Expo Router routes — every file here is a screen
│   │   ├── _layout.tsx             # Root stack, QueryClientProvider, SessionProvider, AuthGate
│   │   ├── (tabs)/
│   │   │   ├── _layout.tsx         # Tab bar: Home, Explore, History, Profile
│   │   │   ├── index.tsx           # Home: balance, running quest, nearby quests
│   │   │   ├── explore.tsx         # Quest board
│   │   │   ├── history.tsx         # Quest history (quests the caller published)
│   │   │   └── profile.tsx         # Identity, standing, achievements, navigation
│   │   ├── quest/[id].tsx          # Quest detail, presented as a transparent modal
│   │   ├── quest/[id]/route.tsx    # Full-screen in-app map + route for one quest
│   │   ├── publish.tsx             # Publish a quest, with the map pin picker
│   │   ├── welcome.tsx             # Signed-out landing
│   │   ├── login.tsx               # Sign in (react-hook-form)
│   │   ├── register.tsx            # Create an account, then sign in (react-hook-form)
│   │   ├── top-up.tsx              # QRIS top-up
│   │   ├── withdraw.tsx            # Withdrawal; starts from the saved default destination
│   │   ├── bank-accounts/
│   │   │   ├── index.tsx           # Saved payout destinations (list)
│   │   │   ├── intro.tsx           # Holder-must-match notice before the form
│   │   │   ├── new.tsx             # Add a destination: bank picker, legal name, account number
│   │   │   └── [id].tsx            # One destination: full details, default switch
│   │   ├── verification.tsx        # e-KTP verification wizard
│   │   ├── statement.tsx           # Wallet statement (ledger postings), pushed from Profile
│   │   └── notifications.tsx       # The inbox: All/Unread, mark-all, deep links
│   │
│   ├── components/                 # Shared UI
│   │   ├── ui/                     # gluestack v5 primitives (copied, see §1.1)
│   │   │   ├── box/, text/, heading/, hstack/, vstack/, pressable/,
│   │   │   │   scroll-view/, flat-list/, image/, card/, badge/,
│   │   │   │   form-control/, toast/, modal/, actionsheet/, switch/,
│   │   │   │   avatar/, icon/, spinner/      # generated, one folder each
│   │   │   ├── button/index.tsx               # generated compound Button
│   │   │   ├── input/index.tsx                # generated compound Input
│   │   │   ├── button.tsx                     # OUR adapter: text/variant/icon
│   │   │   ├── input.tsx                      # OUR adapter: label/error/helperText
│   │   │   ├── interop.tsx                    # StyledImage, StyledLinearGradient
│   │   │   ├── gluestack-ui-provider/         # the provider the root layout mounts
│   │   │   └── collapsible.tsx                # template leftover
│   │   ├── themed-text.tsx, themed-view.tsx   # template leftovers, unused
│   │   ├── animated-icon.tsx, animated-icon.web.tsx, animated-icon.module.css
│   │   ├── map/                    # In-app maps — platform-split, see §2.1
│   │   │   ├── types.ts            # QuestMapProps/MapMarker/MapCircle, shared by both renderers
│   │   │   ├── quest-map.native.tsx # react-native-maps (iOS/Android)
│   │   │   ├── quest-map.tsx       # Leaflet + OSM raster tiles (web), plus quest-map.css
│   │   │   ├── quest-discovery-map.tsx # Guild pins, fuzzy rings, preview card, recenter
│   │   │   ├── location-picker-map.tsx # Pin picker for the publish form
│   │   │   ├── quest-mini-map.tsx  # Read-only preview in the quest sheet
│   │   │   └── quest-route-view.tsx # Full-screen map, route polyline, distance/ETA
│   │   ├── bank-account/           # The four bank-account screens' shared parts
│   │   │   ├── styles.ts           # One sheet for all four, like components/withdraw
│   │   │   ├── screen-header.tsx   # Close/back slot, centred title, action slot
│   │   │   ├── bank-badge.tsx      # Bank code in a primaryLight circle (no logo files)
│   │   │   ├── bank-picker-sheet.tsx # Searchable picker over GET /wallet/banks/
│   │   │   └── success-banner.tsx  # Self-dismissing save confirmation
│   │   ├── notification-bell.tsx   # Bell + live unread badge (Home and Explore headers)
│   │   ├── quest-card.tsx          # Domain components — see the note below
│   │   ├── quest-detail-sheet.tsx
│   │   ├── quest-evidence.tsx      # Completion photos: upload, listing, complete, confirm
│   │   ├── quest-rating.tsx        # Two-way ratings on a paid quest (E-37/E-38)
│   │   ├── running-mission-card.tsx
│   │   └── wallet-balance.tsx
│   │
│   ├── constants/
│   │   └── theme.ts                # Colors, colors, radius, Fonts, Spacing; imports global.css
│   │
│   ├── hooks/
│   │   ├── use-color-scheme.ts, use-color-scheme.web.ts
│   │   └── use-theme.ts
│   │
│   ├── lib/                        # Infrastructure and the shared data layer
│   │   ├── api.ts                  # The one axios instance, request(), ApiError
│   │   ├── completion.ts           # Confirm-and-pay gating (E-36) and the footer mapping
│   │   ├── evidence.ts             # Completion-evidence rules the screen renders
│   │   ├── ratings.ts              # Rating eligibility, targets and review bounds
│   │   ├── queries/                # Server-state hooks, one module per domain
│   │   │   ├── index.ts            # The barrel every screen imports
│   │   │   ├── keys.ts             # The one queryKeys registry
│   │   │   ├── account.ts          # useMe, useUpdateProfile
│   │   │   ├── quests.ts           # the Guild, one quest, apply, evidence, confirm, rate
│   │   │   ├── notifications.ts    # inbox pages, the badge poll, mark read / mark all
│   │   │   ├── ledger.ts           # balance, statement, invalidateLedger
│   │   │   ├── topups.ts           # create, poll, simulate
│   │   │   ├── withdrawals.ts      # destinations (list, add, delete, default), banks, request, poll, simulate
│   │   │   ├── verification.ts     # the caller's own submission
│   │   │   └── gamification.ts     # XP, level, Trust Score
│   │   ├── types.ts                # API payload shapes the server sends back
│   │   ├── verification.ts         # NIK/birth-date helpers the wizard shares
│   │   ├── format.ts               # Label maps and display formatters
│   │   ├── errorMessages.ts        # Backend error code -> Indonesian sentence
│   │   ├── session.ts              # Token persistence (expo-secure-store)
│   │   ├── session-provider.tsx    # SessionProvider / useSession
│   │   ├── location.ts             # Foreground position + failure states; fallback for the Guild radius
│   │   ├── use-location.ts         # The same fix as a hook; reports null, never a guess
│   │   └── map.ts                  # Pure geo/privacy/routing helpers (tested)
│   │
│   └── global.css                  # Tailwind v4 entry: @layer theme tokens, @theme inline
│
├── babel.config.js                 # babel-preset-expo + nativewind/babel (react-native-css)
├── metro.config.js                 # getDefaultConfig + withNativewind
├── postcss.config.mjs              # @tailwindcss/postcss
├── nativewind-env.d.ts             # nativewind types
├── react-native-css-env.d.ts       # react-native-css types
│
├── assets/images/                  # Icons, splash, tab icons
├── scripts/reset-project.js
├── types/
│   └── globals.d.ts                # Tracked `/// <reference types="expo/types" />` — see below
├── app.json                        # Expo config; native behaviour goes here, never in ios/ or android/
├── eslint.config.js                # eslint-config-expo/flat
├── tsconfig.json                   # extends expo/tsconfig.base, strict, @/* paths
└── package.json
```

### 2.1 The map platform split

`src/components/map/` is the one place where a platform split is mandatory rather than
stylistic. `react-native-maps` pulls native modules (`codegenNativeCommands`, `AirMap`) that
do not exist in a browser, so importing it unconditionally breaks Metro's web bundle.

| File | Bundled on | Renders with |
|---|---|---|
| `quest-map.native.tsx` | iOS, Android | `react-native-maps` (`MapView`, `Marker`, `Circle`, `Polyline`) |
| `quest-map.tsx` | web | `leaflet` over `tile.openstreetmap.org` |

Rules that keep the pair honest:

- Both are written against `types.ts` (`QuestMapProps`). A prop added there must be honoured
  by both, or the map behaves differently per platform — which is the bug this split is
  meant to prevent.
- **Leaflet is imported inside an effect, not at module scope.** It touches `window` at
  import time and `app.json` sets `web.output: "server"`, so a static import breaks the
  server render. This is the documented exception to "use static imports".
- Leaflet's CSS (`leaflet/dist/leaflet.css`) and the pin chrome (`quest-map.css`) are
  imported by `quest-map.tsx`; nothing outside the map uses those classes.
- Every component above the renderer (`quest-discovery-map`, `location-picker-map`,
  `quest-mini-map`, `quest-route-view`) imports `./quest-map` and stays platform-agnostic.

**No API key is required.** iOS uses Apple Maps through `PROVIDER_DEFAULT`; web uses OSM
tiles. Android's `react-native-maps` renderer is Google Maps and *does* need a key to show
tiles in a real build — the app is fully usable on web and iOS without one.

**The camera is gated in one tested place.** `cameraGate()` in `src/lib/map.ts` decides
whether the camera may move, and both renderers call it: a region change moves the camera
unless the user has panned, and `cameraToken` (bumped by every explicit "Locate me") moves it
unconditionally. That token is not decoration — a recenter after a pan resolves to the same
coordinates the map already shows, so a region-only camera is a button that does nothing.

**Privacy is read from the payload, never recomputed.** `questMapTarget()` in
`src/lib/map.ts` turns `QuestLocation` into either an exact point (server sent
`precision: "precise"`) or a centre plus radius (server sent `"fuzzy"`). Do not branch on
`my_role` to decide what to draw: the server is the authority, and a client that guessed
could draw a coordinate the server withheld. The route polyline is drawn only for the exact
case, because there is no address to route to otherwise.

`types/globals.d.ts` exists because `expo-env.d.ts` — the file `expo start` generates and
`.gitignore` excludes — is the only other thing that pulls `expo/types` into the program. A
clean checkout, which is what CI is, therefore has no declaration for the `*.css` and
`*.module.css` imports, and `tsc --noEmit` fails with TS2307 on `src/constants/theme.ts` and
`src/components/animated-icon.web.tsx`. The tracked reference makes the type check
reproducible without `expo start`; do not delete it as stray.

There is **no `src/features/`, `src/providers/`, `src/services/`, `src/types/`, `src/utils/` or `src/theme/`** today. Do not create them speculatively, and do not write code that imports from them.

---

## 3. Architectural Responsibilities

### `src/app/` — Routing Layer

- Contains Expo Router route files and layouts.
- Route files should remain thin.
- Delegate business logic and UI composition to components and hooks.
- Do not implement HTTP calls inside route files: call a hook from `src/lib/queries/`.
- Use route parameters for navigation state, not as a replacement for application state.
- `src/app/_layout.tsx` also owns the auth gate. `AuthGate` redirects on `useSegments()` and `PUBLIC_ROUTES`; a new screen is signed-in-only unless it is added to that map.

A thin route, as the quest detail route actually does it:

```tsx
import { QuestDetailSheet } from "@/components/quest-detail-sheet";
import { router, useLocalSearchParams } from "expo-router";

export default function QuestDetailRoute() {
  const { id } = useLocalSearchParams<{ id: string }>();

  const close = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/explore");
    }
  };

  return <QuestDetailSheet questId={id} onClose={close} />;
}
```

### `src/components/` — Shared Components

Contains components reused across screens. `ui/` holds the primitives (`Button`, `Input`, `Collapsible`); the rest are shared presentational pieces such as `themed-text.tsx` and `animated-icon.tsx`.

The domain components — `quest-card.tsx`, `quest-detail-sheet.tsx`, `quest-evidence.tsx`, `quest-rating.tsx`, `running-mission-card.tsx`, `wallet-balance.tsx` — currently live here too, even though they belong to one feature each. That is a known deviation, not a pattern to copy: new domain components should sit next to the screen that uses them until a split is done deliberately.

Four flows are now coordinated rather than drawn inline, so each has a folder of its own parts beside `ui/`:

|Folder|Parts|
|---|---|
|`verification/`|`styles.ts`, `intro-view.tsx`, `details-step.tsx`, `wizard-footer.tsx`, `settled-view.tsx`, `decided-view.tsx`|
|`withdraw/`|`styles.tsx` (the sheet and `SummaryRow`), `amount-panel.tsx`, `account-picker.tsx`, `withdrawal-status.tsx`|
|`top-up/`|`styles.ts`, `amount-panel.tsx`, `payment-view.tsx`|
|`bank-account/`|`styles.ts`, `screen-header.tsx`, `bank-badge.tsx`, `bank-picker-sheet.tsx`, `success-banner.tsx`|

A part belongs in one of these folders only while a single screen uses it. The moment a second screen wants it, it moves up to `components/` — not before.

### `src/lib/` — Infrastructure and the shared data layer

One module per concern, all imported through `@/lib/*`:

| File | Responsibility |
| --- | --- |
| `api.ts` | The single axios instance, `request()`, `ApiError`, token refresh |
| `queries/` | Server-state hooks by domain; `keys.ts` holds the one `queryKeys` registry, and `index.ts` is the barrel screens import |
| `types.ts` | The payload shapes the API sends back |
| `format.ts` | Display label maps and formatters |
| `errorMessages.ts` | Backend error code → user-facing sentence |
| `session.ts` | Token persistence |
| `session-provider.tsx` | `SessionProvider` / `useSession` |
| `location.ts` | Foreground position: `acquireFix` (permission, cached fix, bounded live fix), the `LocationFailure` vocabulary, and `locationStateAfter`. Also `currentPosition()`, with the campus fallback the Guild radius needs |
| `use-location.ts` | The same fix as a hook, reporting `null` instead of a guess — for the maps. Adds `status`, `notice`, `dismissNotice` and a `locate()` that always re-attempts |
| `map.ts` | Pure geo helpers: validation, regions, privacy gating, OSRM parsing, external links |
| `notifications.ts` | Badge label, the type→label/icon/tone map, payload→deep link, relative age |
| `verification.ts` | NIK/birth-date masking and parsing, and the status label the wizard renders |

**Where a type goes.** There are two homes, and which one depends on the direction of the data:

| Kind | Home | Examples |
| --- | --- | --- |
| A payload the server returns | `types.ts` | `Quest`, `QuestPage`, `TopUp`, `Withdrawal`, `Wallet`, `BankAccount`, `Gamification`, `VerificationSubmission`, `VerificationView`, `StatementRow`, `StatementPage`, `LedgerEventType` |
| A body the client sends, used by one mutation | the domain module in `queries/`, beside the hook | `ProfileUpdate` (`account.ts`), `WithdrawalRequest` and `BankAccountRequest` (`withdrawals.ts`) |
| A response that exists only as one mutation's return | the domain module in `queries/`, beside the hook | `ApplyResult` (the `POST …/apply/` answer, in `quests.ts`) |

So `types.ts` is not "every type" — it is the payload half. A request body that only one hook sends stays with that hook, because moving it away separates the type from the endpoint that validates it and gives it a second place to drift.

`session-provider.tsx` is a React provider sitting in `lib/`, which is the one place this directory holds something other than infrastructure. Do not copy that: a new provider belongs in `src/app/_layout.tsx`'s provider tree, or in its own module, and the reason for moving it should be recorded.

### `src/hooks/` and `src/constants/`

`hooks/` holds the theme hooks (`use-theme`, `use-color-scheme` and its `.web` variant). `constants/theme.ts` holds the colour palette, radii, fonts and spacing, and is the module that imports `global.css` — which is why it must keep being imported by anything that needs the web font variables.

---

## 4. Data Fetching and API Communication

All HTTP communication goes through `request()` in `src/lib/api.ts`, which is built on one axios instance.

**Rules:**

1. Never create a second axios instance. `request()` already handles the base URL, the `/api/v1/` prefix, the auth header and the 401 refresh.
2. Every server-state hook lives in the `src/lib/queries/` module for its domain. Add a new one there, beside the ones for the same resource, and re-export it from `index.ts` so screens keep importing `@/lib/queries`. A hook that moves between modules then changes no call site.
3. Use TanStack Query for server state, and mutations for writes.
4. Invalidate the right keys after a mutation. `queryKeys` is the registry; spell keys through it, never inline.
5. Handle loading, error, empty, and success states explicitly.
6. `request()` accepts an `AbortSignal` (`options.signal`), but no caller passes one yet. TanStack Query's cancellation is therefore not wired through; do not claim it is.
7. Never treat client-side state as the authoritative source for financial or authorization decisions.

The shape of a hook, as the file writes them:

```ts
export function useGamification() {
  return useQuery({
    queryKey: queryKeys.gamification,
    queryFn: () => request<Gamification>("/gamification/me/"),
    staleTime: 60_000,
  });
}
```

**Query keys and invalidation.** Invalidation matches by prefix, so key design matters:

- `queryKeys.wallet` is `["wallet", "balance"]`, deliberately *not* `["wallet"]`. A bare `["wallet"]` would also invalidate every top-up and withdrawal query, and since each poll invalidates the balance when it sees a terminal state, that would make every poll trigger the next one, forever.
- `queryKeys.banks` is `["wallet", "banks"]`, not nested under `["wallet", "bank-accounts"]`: saving an account invalidates that prefix, and the bank catalogue did not change. Nesting it would re-read a directory that lives for a day on every save.
- `queryKeys.statement` is `["wallet", "statement"]`, a separate read of the same ledger.
- Anything that changes the ledger invalidates both, through `invalidateLedger()`. Invalidating only the balance leaves the statement showing postings the balance has already moved past.

**Paths are version-relative.** Pass `"/users/me/"`, not `"/api/v1/users/me/"`. Query values go in `options.params` so axios encodes them.

---

## 5. State Management

Separate state based on its responsibility.

| State Type               | Recommended Approach       |
| ------------------------ | -------------------------- |
| Server state             | TanStack Query             |
| Local component state    | `useState`, `useReducer`   |
| Shared application state | Context API when necessary |
| Form state               | React Hook Form (only `login.tsx` and `register.tsx` today) |
| Navigation state         | Expo Router                |

Rules:

- Do not duplicate server state in Context API or component state without a specific reason.
- Avoid creating a global state store for state that belongs to a single screen.
- Keep derived state derived; do not store values that can be calculated from existing state.
- Avoid prop drilling through many unrelated components; use composition or an appropriate shared provider.

---

## 6. TypeScript Conventions

- `strict: true` is set in `tsconfig.json` and must stay on.
- Avoid `any`. Use `unknown` when the type is genuinely unknown.
- Types live in two places, split by direction: payloads the server returns are in `src/lib/types.ts`; a request body or single-mutation return is declared beside its hook in the `src/lib/queries/` module for that domain (`ProfileUpdate`, `WithdrawalRequest`, `BankAccountRequest`, `ApplyResult`). See §3 for the full rule.
- Prefer discriminated unions for status-dependent data. `QuestLocation` is the model case:

```ts
export type QuestLocation =
  | { precision: "precise"; point: Coordinate; label: string | null }
  | { precision: "fuzzy"; center: Coordinate; radius_m: number; label: string | null };
```

  A screen that reads `location.point` without narrowing to `"precise"` is reading a field the fuzzy branch does not have.

- Money is a **string** in every payload (`"25000.00"`), because the server uses `Decimal`. Never parse it into a `number` for arithmetic; format it for display and let the server do the sums.
- Keep types aligned with the backend contract. When the backend changes a field, the type changes in the same commit.

A real status union, copied from `src/lib/types.ts`:

```ts
export type QuestStatus =
  | "open" | "applied" | "accepted" | "in_progress"
  | "completed" | "paid" | "cancelled" | "expired";
```

`draft` is deliberately absent: it is a client-side form phase and is never persisted or returned.

---

## 7. Naming Conventions

| Element | Convention | Example |
| --- | --- | --- |
| Files | kebab-case | `quest-detail-sheet.tsx`, `use-color-scheme.ts` |
| Components (exported) | PascalCase | `export function QuestDetailSheet()` |
| Hooks | `use` + camelCase, file kebab-case | `useQuest` in `queries/quests.ts` |
| Functions | camelCase | `formatRupiah()` |
| Types | PascalCase | `VerificationView` |
| Constants | UPPER_SNAKE_CASE | `SNAP_POINTS`, `STATEMENT_PAGE_SIZE` |
| Route files | Expo Router conventions | `[id].tsx`, `(tabs)/index.tsx` |

Prefer descriptive names over abbreviations. Boolean naming is mixed in the existing code (`settled`, `canSubmit`, `isPending`, `isRefetching`); follow whatever the surrounding module already uses rather than renaming across the codebase.

---

## 8. Component Guidelines

- Keep components focused on a single responsibility.
- Extract complex business logic into hooks or feature services.
- Avoid excessively large screen components.
- Do not create abstractions for one-off UI elements without a clear benefit.
- Keep reusable UI components independent of business-specific API logic.
- Use composition instead of components with excessive boolean props.

A screen should primarily coordinate its UI, hooks, and navigation.

---

## 9. Error Handling

The backend answers every refusal with this envelope (see `backend/config/responses.py`):

```json
{
  "error": {
    "code": "INSUFFICIENT_BALANCE",
    "message": "Insufficient wallet balance.",
    "details": {}
  }
}
```

`request()` throws an `ApiError` carrying `status`, `code` and `details`. Successes are unwrapped: `request()` returns the `data` field, not the envelope.

Rules:

- Branch on `code`, never on `message`. The message is prose and may be reworded.
- `status === 0` means the request never reached a server (offline, wrong `EXPO_PUBLIC_API_URL`, dev server down). `ApiError.isUnreachable` names that case; handle it before the code map.
- Screens render `describeError(error)`. It maps the code to a sentence from `src/lib/errorMessages.ts`; add a new code there rather than writing a message at the call site.
- Do not silently swallow exceptions.
- Never surface a stack trace, a raw JSON body, or a full NIK to the user.
- Where the API contract requires `404`, the backend answers `404` rather than `403`, so the client must not treat 403 as "not found".

---

## 10. Security Guidelines

Security-sensitive operations must be enforced by the backend.

- Never store access tokens in insecure persistent storage.
- Do not hardcode API secrets or credentials in the application.
- Never trust client-provided wallet balances, prices, ownership, or authorization status.
- Validate user input on both client and server.
- Do not expose private verification documents through public URLs.
- Handle file uploads using the backend-provided upload workflow.
- Avoid logging access tokens, personal identification data, or sensitive financial information.
- Treat client-side role checks as UI restrictions only, not authorization.

---

## 11. Financial Operations

Wallet-related functionality requires additional care.

For top-ups, withdrawals, and other financial operations:

- The backend is the source of truth for balances and transaction status.
- Never calculate authoritative balances on the client.
- Prevent accidental duplicate submissions through appropriate mutation handling and backend idempotency.
- Display transaction statuses based on backend responses.
- Do not assume a successful payment initiation means the transaction is completed.
- Refresh or invalidate relevant wallet queries after financial mutations.
- Preserve transaction history and server-provided identifiers.

---

## 12. Performance Guidelines

- Use `FlatList` or `SectionList` for potentially large collections.
- Avoid unnecessary re-renders.
- Use `React.memo`, `useMemo`, and `useCallback` only when profiling or clear rendering behavior justifies them.
- Avoid fetching the same data independently across multiple components when a shared query can be reused.
- Optimize image dimensions and caching where appropriate.
- Keep screen transitions and interactions responsive.

Do not prematurely optimize code without evidence of a performance problem.

---

## 13. Testing

The runner is **Jest 30 via `jest-expo`** (`mobile/jest.config.js`, `bun run test`).
It is the version SDK 58 pairs with; `jest-expo` supplies the Babel transform, the
`react-native` module mapping and the asset stubs, so a test imports a module the
same way a screen does.

`jest.config.js` needs no NativeWind mock. The suite covers `src/lib`, which imports
no CSS and no component, and `jest-expo`'s transform already runs
`babel-preset-expo`, so a `className` string in a module a test touches is inert
text. Adding a component test later would need the `nativewind` preset; do not add
one speculatively.

```bash
bun run test        # jest
bunx tsc --noEmit   # the tests are TypeScript too, and are type-checked with the app
bunx expo lint
```

What is covered, and what is not:

- **Covered:** pure logic in `src/lib` — `format.ts`, `verification.ts`, `completion.ts`,
  `evidence.ts`, `ratings.ts`, `map.ts`, `location.ts` and `notifications.ts` today.
  `map.test.ts` covers the parts of the map that must not differ per platform: coordinate
  validation (including null island), region framing, the precise-vs-fuzzy decision read from
  the payload, OSRM GeoJSON parsing (the `[lng, lat]` flip), the straight-line fallback, the
  external-maps URL, and the three camera/pin/route decisions — `cameraGate` (first fix moves
  the camera, a pan holds it, a bumped `cameraToken` moves it to identical coordinates),
  `pickerPlacement` (the fix is adopted until the user takes the pin) and `routeOrigin` (never
  a fallback centre).
  `location.test.ts` covers acquisition: `acquireFix`'s insecure-origin, denied, unavailable,
  timeout and cached-fix branches, the W3C code mapping, `withTimeout`, and the
  `locationStateAfter` transition (a failed retry keeps the last fix).
  These are where a wrong answer is silent: a date rendered one day off, a
  `DD/MM/YYYY` accepted that is not a day, a rupiah amount grouped by the wrong
  locale.
`notifications.test.ts` covers the inbox's decisions: the badge label (`0` hidden,
`99+` past two digits), the total type→label map, the payload→deep-link resolution
(including a payload with no usable id), the summary lines for every type, and the
relative age with a pinned clock.

**The inbox has no preference toggle, deliberately.** `E-47`…`E-51` define device
registration, not a per-type opt-out, and a switch with no endpoint behind it would
be a control that lies. The only setting the contract defines is which devices
receive a push, and this client cannot mint an Expo token without
`expo-notifications` and a development build — so the inbox is the surface, and the
bell polls it.

- **Not covered:** components and screens. There is no renderer
  (`@testing-library/react-native`) installed, and adding one to test a screen
  whose behaviour is mostly "call the API and show what came back" would buy a
  brittle test rather than a confident one. A screen is verified by driving it in
  a running app.

`jest.config.js` sets `testMatch` to `**/__tests__/**/*.test.ts(x)` and roots the
run at `src/`. That is not tidiness: Expo Router treats every file under `src/app`
as a route, so a co-located `*.test.tsx` there would be bundled as a screen. Tests
live in `src/lib/__tests__/`.

Two conventions the existing tests follow, both because the alternative produces
a test that passes on one machine:

- **Do not pin locale-formatted strings.** `formatDate` and `formatSchedule` call
  `toLocaleDateString(undefined, …)` on purpose, so assert the parts
  (`toContain("Oct")`) rather than the spelling.
- **Fake the clock.** `formatRelative`, `formatRemaining` and `toIsoDate` read the
  current time; `jest.useFakeTimers({ now })` in `beforeEach` is what makes them
  deterministic.

Never weaken or delete an existing check to make a change pass.

---

## 14. Development Rules

Before implementing a feature:

1. Inspect the existing files and the related implementation.
2. Read the backend view and serializer for the endpoint — the contract is there, not in a memory of it.
3. Decide which module owns the logic: a screen, the `src/lib/queries/` module for its domain, or `src/lib/format.ts`.
4. Reuse existing components and infrastructure.
5. Define loading, error, empty, and success states.
6. Consider navigation, permissions, and edge cases.

When implementing changes:

- Keep changes scoped to the requested task.
- Do not refactor unrelated modules.
- Do not introduce dependencies without justification.
- Do not duplicate existing functionality.
- Follow established conventions unless there is a clear reason to change them.

After implementation, run the checks:

```bash
bun run test
bunx tsc --noEmit
bunx expo lint
```

Then exercise the affected screen in the app. A bundle that builds is not a screen that works.

### Known outstanding issues

These are true today. Fixing them is a deliberate task, not a side effect of something else.

| Issue | Where |
| --- | --- |
| A provider living in `lib/` | `src/lib/session-provider.tsx` |
| Domain components in the shared folder | `quest-card`, `quest-detail-sheet`, `quest-evidence`, `quest-rating`, `running-mission-card`, `wallet-balance` |
| 13 packages a patch behind the SDK | `bunx expo install --check` |

---

## 15. General Principles

1. Prefer simple, explicit implementations over unnecessary abstractions.
2. Keep HTTP and business rules out of route files; routes compose hooks and components.
3. Treat the backend as the source of truth for balances, permissions and state transitions.
4. Maintain strict TypeScript discipline; a type that lies is worse than no type.
5. Make errors explicit and predictable; branch on codes, not prose.
6. Prioritize correctness and security over implementation speed.
7. Avoid premature abstraction and premature optimization.
8. Preserve existing behavior unless the task explicitly requires changing it.
9. Do not create architectural complexity without a concrete requirement — and do not document structure that does not exist.
