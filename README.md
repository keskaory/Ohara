# Ohara

Every time I try to learn a new DS topic, I end up with dozens of papers and no idea which one to read first. That's why I'm building Ohara.

The idea is to search for something like retrieval-augmented generation and get a map of the papers, how they fit together and where to start.

Right now the home page checks that Next.js can reach FastAPI and that the local SQLite library is ready. Search comes next. You don't need an API key yet.

## Run locally on Windows

I tested this with Python 3.13 and Node.js 24 with npm. From the repo root, run setup once and start both servers.

```powershell
.\setup.ps1
.\start.ps1
```

Open [Ohara](http://127.0.0.1:3000). You should see “Local library connected”. The [API docs](http://127.0.0.1:8000/docs) list the available endpoints.

Press Ctrl+C to stop both servers. Next time, run `.\start.ps1` on its own. It applies pending migrations before starting the API.

The database lives in `data/ohara.sqlite3`. To change that, copy `.env.example` to `.env` and set `OHARA_DB` to an absolute path.

## Check a change

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
```

[What I want to build and how I'll test it](docs/plan.md)
