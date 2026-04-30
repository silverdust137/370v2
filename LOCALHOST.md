# MediaHive Localhost Guide

This guide is for running the project on a different Windows machine from a fresh clone.

## Recommended Setup

Use the project-local MySQL flow:
- It does not depend on that machine's existing MySQL users or passwords.
- It keeps database files inside `370v2/.local/`.
- It configures the backend to use `127.0.0.1:3307`.

## Requirements

Install these first:

| Tool | Version |
|------|---------|
| Python | 3.11+ |
| Node.js | 18+ |
| MySQL Server | 8.0+ |

Notes:
- The helper script looks for `mysqld.exe` and `mysql.exe` on `PATH`.
- If MySQL is installed but not on `PATH`, set `MYSQL_BIN` to the MySQL `bin` folder before running the script.
- Example: `set MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.0\bin`

## One-Time Setup On Another System

### 1. Clone the repo

```bat
git clone <your-repo-url>
cd 370v2
```

### 2. Create the backend env file

Copy the example file:

```bat
copy backend\.env.example backend\.env
```

The default example already matches the project-local MySQL setup:

```env
DB_HOST=127.0.0.1
DB_PORT=3307
DB_NAME=mediahive
DB_USER=mediahive_app
DB_PASSWORD=MediaHiveApp!2026
```

### 3. Install backend dependencies

```bat
cd backend
python -m pip install -r requirements.txt
cd ..
```

### 4. Install frontend dependencies

```bat
cd frontend
npm install
cd ..
```

If PowerShell blocks `npm`, use:

```bat
npm.cmd install
```

## Start The App

Open three terminals in `370v2/`.

### Terminal 1: Start local MySQL

```bat
./start_local_mysql.bat
```

What this script does on first run:
- Finds `mysqld.exe` and `mysql.exe`.
- Creates `370v2/.local/mysql-data`.
- Starts MySQL on `127.0.0.1:3307`.
- Creates the `mediahive` database.
- Creates the `mediahive_app` user.
- Imports `database/schema.sql` if the schema is still empty.

What it does on later runs:
- Reuses the existing data directory.
- Restarts the same local database on `127.0.0.1:3307`.

### Optional: seed sample data

Once the local database is running, you can import content data:

```bat
python database\seed_tmdb.py
```

Seed behavior:
- If `TMDB_API_KEY` is set in `backend/.env`, the script imports movies, TV series, and anime.
- If `TMDB_API_KEY` is blank, the script still imports anime from Jikan.
- The script reads DB settings from `backend/.env`, so it works with the local MySQL setup on `127.0.0.1:3307`.

### Terminal 2: Start the backend

```bat
cd backend
python -m uvicorn main:app --port 8000 --reload
```

Backend URLs:
- API: `http://127.0.0.1:8000`
- Swagger docs: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### Terminal 3: Start the frontend

```bat
cd frontend
npm run dev
```

If PowerShell blocks `npm`, use:

```bat
npm.cmd run dev
```

Frontend URL:
- App: `http://localhost:5173`

## Normal Daily Startup

After the first setup, the usual order is:

```bat
./start_local_mysql.bat
cd backend && python -m uvicorn main:app --port 8000 --reload
cd frontend && npm run dev
```

## Alternative: Use Your Own System MySQL

If another machine already has a MySQL server you want to use:

1. Create a database named `mediahive`.
2. Import `database/schema.sql`.
3. Create a user with access to that database.
4. Update `backend/.env` with that machine's host, port, username, and password.

Example:

```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=mediahive
DB_USER=root
DB_PASSWORD=your_mysql_password
```

## Troubleshooting

### MySQL binary not found

- Confirm MySQL Server 8.x is installed.
- Add the MySQL `bin` folder to `PATH`.
- Or set `MYSQL_BIN` before running `start_local_mysql.bat`.

### Backend cannot connect to the database

- Make sure `start_local_mysql.bat` is still running successfully.
- Check that `backend/.env` matches the values from `backend/.env.example`.
- Confirm port `3307` is not already being used by another app.

### `npm` is blocked in PowerShell

Use:

```bat
npm.cmd install
npm.cmd run dev
```

### Port already in use

Check the port owner:

```bat
netstat -ano | findstr :3307
netstat -ano | findstr :8000
netstat -ano | findstr :5173
```

## Local Files Created By This Setup

These are local-only and should not be committed:
- `backend/.env`
- `.local/`
