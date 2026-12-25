# Launch the Phase 3 Streamlit UI
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
& .\.venv\Scripts\python.exe -m streamlit run src\zomato_rec\app\ui.py
