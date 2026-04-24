# Cwmbran Celtic Film Room

A tool for Cwmbran Celtic coaches to upload game film and automatically combine clips by type (goals, corners, etc.).

---

## Getting Started

You only need to do these steps once to set things up, then just repeat **Step 4** each time you want to run the app.

### 1. Install Prerequisites

- **Node.js** — Download from [https://nodejs.org](https://nodejs.org) (pick the **LTS** version)
- **Python 3** — Download from [https://python.org](https://python.org) if you don't have it
- **ffmpeg** — Install via Homebrew: `brew install ffmpeg`

### 2. Install Frontend Dependencies

Open a terminal, navigate to the project folder, and run:

```
cd frontend
npm install
```

### 3. Install Backend Dependencies

In another terminal tab:

```
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Run the App

You need **two terminals** running at the same time:

**Terminal 1 — Backend:**
```
cd backend
set -a
source .env
set +a
python3 app.py
```

**Terminal 2 — Frontend:**
```
cd frontend
npm run dev
```

Open the link shown in Terminal 2 (usually `http://localhost:5173/`) in your browser.

---

## How It Works

1. Name your .zip file with both team names (e.g. `CwmbranCeltic_vs_NewportCity.zip`)
2. Inside the zip, name each video clip with a keyword like `goal`, `corner`, `freekick`, `throwin`, `penalty`, or `offside`
3. Upload the zip on the website and click **Combine Clips**
4. The app sorts the clips by type, combines them with ffmpeg, and shows you one video per category

---

## Veo Importer Scaffold

The app now includes a backend Playwright scaffold for importing clip archives from Veo without hardcoding credentials in source code.

### How it is designed

- The frontend exposes an **Import from Veo** button.
- The backend runs a Playwright job at `POST /api/import/veo`.
- Any downloaded `.zip` files are processed through the same combine pipeline used by manual uploads.

### Required configuration

Use one of these approaches:

- Recommended: set `VEO_STORAGE_STATE_PATH` to a saved Playwright storage state JSON file for an authenticated Veo session
- Alternate: set `VEO_EMAIL` and `VEO_PASSWORD` as environment variables

You can start from:

```bash
cp backend/.env.example backend/.env
```

To generate a local storage state file, run:

```bash
cd backend
source .venv/bin/activate
python save_veo_session.py
```

By default this saves to `backend/.auth/storage-state.json`.

Optional environment variables:

- `VEO_APP_URL` — Veo app home used when navigating after login
- `VEO_RECORDINGS_URL` — preferred direct URL to your club recordings page
- `VEO_HEADLESS=false` — runs Chromium visibly for local debugging

### Important note

- Veo login or download flows may change over time.
