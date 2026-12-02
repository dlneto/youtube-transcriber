@echo off
chcp 65001 >nul
title YAH Transcriber
color 0A

cd /d "%~dp0"

echo ============================================
echo              YAH TRANSCRIBER
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo ERRO: Ambiente Python nao encontrado.
    echo Execute instalar.bat primeiro.
    echo.
    pause
    exit /b 1
)

if not exist "transcriber.py" (
    echo ERRO: Arquivo transcriber.py nao encontrado.
    echo.
    pause
    exit /b 1
)

if not exist ".env" (
    echo ERRO: Arquivo .env nao encontrado.
    echo Crie o .env com a linha GROQ_API_KEY=sua_chave
    echo.
    pause
    exit /b 1
)

echo Iniciando o programa...
echo.

".venv\Scripts\python.exe" "transcriber.py"

if errorlevel 1 (
    echo.
    echo ERRO: O programa terminou com falha.
) else (
    echo.
    echo Programa encerrado.
)

echo.
pause
