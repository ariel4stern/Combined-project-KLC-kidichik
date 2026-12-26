# Combined-project-KLC-kidichik
delivery distribution and KLC combined app

## Run on Windows

From PowerShell in this project folder, create a virtual environment, install the declared
dependencies, and start the combined app:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main_app.py
```

The first run prints the initial KLC admin code in the server output. Set `KLC_ADMIN_CODE` in
the optional `.env` file before first startup to choose that code yourself. Without an ngrok
token, the app runs locally at `http://localhost:8000`.

To continue using existing records on another computer, copy the real `klc.db`,
`deliveries_distribution.db` (if present), and the `backup` folder into this project folder
before starting the app. A `.initialized` marker is not a database backup; if a marked KLC
database is missing, startup stops rather than creating a replacement database.
