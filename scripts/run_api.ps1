# Launch the optional Phase 4 FastAPI server
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
& .\.venv\Scripts\python.exe -m uvicorn zomato_rec.app.api:app --reload --app-dir src --host 127.0.0.1 --port 8000
