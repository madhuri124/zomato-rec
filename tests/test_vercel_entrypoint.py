"""Vercel packaging checks that stay offline."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI

from app import app
from zomato_rec.config import DATA_PATH, PROJECT_ROOT

ROOT = Path(__file__).resolve().parents[1]


def test_root_entrypoint_exports_fastapi_app() -> None:
    assert isinstance(app, FastAPI)
    assert app.title == "Zomato Rec"
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "\napp = " in source
    main_source = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "from app import app" in main_source


def test_processed_store_resolves_under_project_root() -> None:
    assert PROJECT_ROOT == ROOT
    assert DATA_PATH == PROJECT_ROOT / "data" / "processed" / "restaurants.parquet"
    assert DATA_PATH.exists()


def test_ui_bundle_files_exist() -> None:
    templates = ROOT / "src" / "zomato_rec" / "app" / "templates" / "index.html"
    static = ROOT / "src" / "zomato_rec" / "app" / "static"
    assert templates.is_file()
    assert (static / "styles.css").is_file()
    assert (static / "app.js").is_file()
    assert (static / "vendor" / "gsap.min.js").is_file()
    assert (static / "images" / "food-2.png").is_file()


def test_runtime_requirements_exclude_local_only_packages() -> None:
    runtime = (ROOT / "requirements.txt").read_text(encoding="utf-8").casefold()
    assert "fastapi" in runtime
    assert "jinja2" in runtime
    assert "python-multipart" in runtime
    assert "pandas" in runtime
    assert "pyarrow" in runtime
    assert "openai" in runtime
    assert "streamlit" not in runtime
    assert "datasets" not in runtime
    assert "uvicorn" not in runtime


def test_python_version_and_vercel_function_config() -> None:
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    function = config["functions"]["app.py"]
    assert function["maxDuration"] == 60
    include_files = function["includeFiles"]
    assert "data/processed/**" in include_files
    assert "src/zomato_rec/app/templates/**" in include_files
    assert "src/zomato_rec/app/static/**" in include_files
