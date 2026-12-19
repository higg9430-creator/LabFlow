import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE_URL = os.getenv("LABFLOW_DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'labflow.db'}")
APP_SECRET = os.getenv("LABFLOW_SECRET", "change-this-secret-before-deployment")
APP_TITLE = "LabFlow 实验室管理系统"
SESSION_HTTPS_ONLY = os.getenv("LABFLOW_HTTPS_ONLY", "0") == "1"
