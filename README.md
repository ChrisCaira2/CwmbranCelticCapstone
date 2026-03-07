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
pip install -r requirements.txt
```

### 4. Run the App

You need **two terminals** running at the same time:

**Terminal 1 — Backend:**
```
cd backend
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