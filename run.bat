@echo off
rem 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
chcp 65001 >nul
cd /d "%~dp0"
python main.py
if errorlevel 1 pause
