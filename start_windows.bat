@echo off
title SkyWatch Flight Intelligence
cd /d "%~dp0"
if not exist ".venv" (
  echo Creating Python virtual environment...
  py -m venv .venv
)
call .venv\Scripts\activate.bat
echo Installing backend dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist ".env" copy .env.example .env
echo.
echo Starting SkyWatch. Open http://127.0.0.1:8000
echo Keep this terminal running for continuous local collection.
python backend\run.py
pause
