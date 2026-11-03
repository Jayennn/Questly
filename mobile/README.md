# Questly mobile client

The Questly mobile application is built with React Native and Expo (SDK 58), using TypeScript and Bun. It provides the interface for Quest Givers and Adventurers to discover quests, manage escrow-backed tasks, communicate, and track account reputation.

## Prerequisites

- **Bun**: v1.1+
- **Expo CLI**: bundled with dependencies (`bun run start`, `bunx expo`)
- **Backend API**: running on `http://127.0.0.1:8000` (or `http://10.0.2.2:8000` inside an Android emulator)
- One of the following to view the app:
  - **Physical Device**: Expo Go app installed from Google Play or the App Store (connected via Wi-Fi or USB Debugging)
  - **Android Emulator**: Android Studio with an AVD configured
  - **iOS Simulator**: Xcode on macOS

## Layout

```
mobile/
  src/
    api/          API transport client, platform URL resolution, token rotation
    auth/         token storage (SecureStore) and AuthContext / useAuth hook
    features/
      auth/       Login and registration screens
      home/       Authenticated dashboard with profile and statistics
    navigation/   Root navigator switching between Auth stack and Home screen
    types/        TypeScript data models mirroring the backend API contracts
  App.tsx         Application entry point wrapping providers and navigation
  app.json        Expo configuration and plugin definitions
  package.json    Scripts and dependencies
  tsconfig.json  TypeScript compiler configuration
```

## Running the application

From the `mobile/` directory:

### 1. Start the Expo development server

```bash
bun start
```

This launches the Expo CLI bundler and prints an interactive menu and a QR code in the terminal.

### 2. View on your device or emulator

- **Physical phone over USB (Android with USB Debugging enabled)**:
  1. Connect your phone via USB cable and enable USB Debugging.
  2. Forward the ports so your phone routes localhost directly to your PC:
     ```bash
     adb reverse tcp:8081 tcp:8081
     adb reverse tcp:8000 tcp:8000
     ```
  3. Launch Expo Go on your phone:
     ```bash
     adb shell am start -a android.intent.action.VIEW -d "exp://127.0.0.1:8081" host.exp.exponent
     ```

- **Physical phone over Wi-Fi (Android / iOS)**:
  1. Install the **Expo Go** app from Google Play or the iOS App Store.
  2. Ensure your phone and development computer are connected to the same Wi-Fi.
  3. Scan the QR code displayed in your terminal.
  4. Start Expo with your local machine's IP address:
     ```bash
     EXPO_PUBLIC_API_URL=http://<YOUR_LAN_IP>:8000 bun start
     ```

- **Android Emulator**:
  - Press `a` in the interactive terminal while Expo is running, or start directly:
    ```bash
    bun run android
    ```
  - The API client automatically resolves `http://10.0.2.2:8000` when running in an Android emulator to communicate with the host backend.

- **iOS Simulator (macOS only)**:
  - Press `i` in the interactive terminal, or start directly:
    ```bash
    bun run ios
    ```

## Application user flow & inputs

### High-level architecture

```mermaid
flowchart TD
    A[Launch App] --> B{Authenticated?}
    B -- No --> C[Auth Stack: Register or Login]
    B -- Yes --> D[Home / Guild Dashboard]

    C --> C1[Register: Name, Email, Phone, Password]
    C --> C2[Login: Email, Password]
    C1 --> D
    C2 --> D

    D --> E[KTP Verification]
    E --> F{Choose Role Action}

    F -- Quest Giver --> G[Publish Quest]
    G --> G1[Escrow Hold from Wallet]
    G1 --> G2[Review Applicants & Accept One]
    G2 --> G3[Review Evidence & Confirm]
    G3 --> G4[90% Released to Adventurer, 10% Platform Fee]

    F -- Adventurer --> H[Browse Guild within 2 km]
    H --> H1[Apply to Quest]
    H1 --> H2[Giver Accepts -> Start Work]
    H2 --> H3[Submit Photo Evidence]
    H3 --> H4[Receive Payout in Wallet]

    G4 --> I[Two-Way Rating & Trust Score Update]
    H4 --> I
```

### Screen & input specifications

#### 1. Registration (`/api/auth/register`)
- **Full Name**: 2–80 characters, trimmed, required.
- **Email**: RFC 5322 email address, unique, normalized to lowercase.
- **Phone Number**: E.164 format (e.g. `+628...`), 10–15 digits, unique.
- **Password**: 8–72 bytes, minimum 1 letter and 1 digit.
- *Outcome*: Creates account, empty wallet, gamification record, and auto-logs in with JWT tokens.

#### 2. Login (`/api/auth/login`)
- **Email**: Case-insensitive registered email.
- **Password**: Account password.
- *Outcome*: Returns user profile, available wallet balance, and session token pair. 5 failed attempts trigger rate-limiting.

#### 3. Home / Dashboard
- Displays user profile, account status (`active` / `suspended`), verification standing (`unverified` / `verified`), and adventurer metrics (Level, XP, Trust Score, Completion Rate).
- Pull-to-refresh to fetch updated profile stats.
- Logout button to revoke sessions.

#### 4. Quest Giver Workflow
- **Publish Quest**: Title (5–80 chars), Description (20–1000 chars), Category, Bounty amount (IDR, held in escrow), OpenStreetMap pin, Deadline.
- **Review Applicants**: List of applicants with Trust Score and completion rate. Approving one applicant automatically rejects all others atomically.
- **Confirm Completion**: Review adventurer's photo evidence and trigger 90% payout + 10% platform fee release.

#### 5. Adventurer Workflow
- **Guild Browsing**: Radius filter (default 2 km) using GPS. Locations are displayed as fuzzy 500 m circles to preserve giver privacy before assignment.
- **Apply**: Submit interest with optional application note.
- **Work & Evidence**: Unlocks precise GPS pin, starts location streaming, and uploads completion photos + notes upon finishing.

## Quality gates

All checks run from `mobile/` using Bun:

```bash
bun run lint        # ESLint check (zero warnings permitted)
bun run typecheck   # TypeScript check (tsc --noEmit)
bun run build       # Expo export bundle verification
bunx expo-doctor    # Expo dependency and config validator
```
