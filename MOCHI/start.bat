@echo off
cd /d "%~dp0"
if not exist tiny_llm.pt python tiny_llm.py https://raw.githubusercontent.com/sadracoon1776/Mochi-Collective/main/README.md
python server.py
pause
