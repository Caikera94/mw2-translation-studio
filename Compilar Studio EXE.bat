@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Compilando MW2 Translation Studio (.exe)

rem =====================================================================
rem  Compila o MW2 Translation Studio em um unico .exe (PyInstaller)
rem  - Icone: mw2.ico (da pasta do projeto)
rem  - O .exe final fica NA PASTA DO PROJETO, ao lado de translation\,
rem    config e legendas (o Studio procura os dados ao lado do .exe)
rem =====================================================================

cd /d "%~dp0"

set "APP_NAME=MW2 Translation Studio"
set "ENTRY=MW2 TRANSLATION STUDIO.py"
set "ICON=mw2.ico"
set "WORK=%~dp0build_studio"

echo.
echo ==============================================================
echo   MW2 Translation Studio - Compilacao em .exe unico
echo ==============================================================
echo.

rem ---------- 1. Python ----------
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo [ERRO] Python nao encontrado. Instale o Python e marque "Add to PATH".
    goto :fim_erro
)
echo [OK] Python:
%PY% --version

rem ---------- 2. Arquivos necessarios ----------
if not exist "%ENTRY%" (
    echo [ERRO] Arquivo "%ENTRY%" nao encontrado nesta pasta.
    goto :fim_erro
)
rem Todos os modulos do Studio: faltando um, o PyInstaller gerava o .exe mesmo assim e o Studio so quebrava ao abrir
for %%F in (installer_template.py mw2_dicionario.py studio_common.py studio_meta.py studio_persistence.py studio_ui.py studio_lqa.py studio_installer.py studio_json_org.py studio_csv.py studio_strings.py studio_build.py studio_translate.py studio_tools.py studio_port.py) do (
    if not exist "%%F" (
        echo [ERRO] Arquivo "%%F" nao encontrado nesta pasta.
        goto :fim_erro
    )
)
echo [OK] Modulos do Studio encontrados.
set "ICON_ARGS="
if exist "%ICON%" (
    echo [OK] Icone encontrado: %ICON%
    set ICON_ARGS=--icon "%~dp0%ICON%" --add-data "%~dp0%ICON%;."
) else (
    echo [AVISO] "%ICON%" nao encontrado: o .exe sera gerado com o icone padrao.
)

rem ---------- 3. PyInstaller, Pillow e deep-translator (cada um conferido separadamente) ----------
%PY% -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo.
    echo [..] PyInstaller nao encontrado. Instalando via pip...
    %PY% -m pip install --upgrade pyinstaller
    if errorlevel 1 (
        echo [ERRO] Nao foi possivel instalar o PyInstaller.
        goto :fim_erro
    )
)
echo [OK] PyInstaller:
%PY% -m PyInstaller --version

rem Pillow: imagem lateral e icone do instalador
%PY% -c "import PIL" >nul 2>nul
if errorlevel 1 (
    echo [..] Pillow nao encontrado. Instalando via pip...
    %PY% -m pip install pillow
    %PY% -c "import PIL" >nul 2>nul
    if errorlevel 1 echo [AVISO] Pillow nao instalado: o Studio funciona, mas sem a imagem lateral do instalador.
)
%PY% -c "import PIL" >nul 2>nul
if not errorlevel 1 echo [OK] Pillow encontrado.

rem deep-translator: sem ele o .exe sai sem o motor "Google Tradutor" (antes sem nenhum aviso)
%PY% -c "import deep_translator" >nul 2>nul
if errorlevel 1 (
    echo [..] deep-translator nao encontrado. Instalando via pip...
    %PY% -m pip install deep-translator
    %PY% -c "import deep_translator" >nul 2>nul
    if errorlevel 1 echo [AVISO] deep-translator nao instalado: o Google Tradutor do .exe vai usar so os servidores reserva.
)
%PY% -c "import deep_translator" >nul 2>nul
if not errorlevel 1 echo [OK] deep-translator encontrado.

rem ---------- 4. O .exe antigo nao pode estar aberto ----------
if exist "%APP_NAME%.exe" (
    del /f /q "%APP_NAME%.exe" >nul 2>nul
    if exist "%APP_NAME%.exe" (
        echo.
        echo [ERRO] "%APP_NAME%.exe" esta aberto. Feche o Studio e rode este .bat de novo.
        goto :fim_erro
    )
)

rem ---------- 5. Compilacao ----------
rem (caminhos completos: o PyInstaller resolve caminhos relativos a partir da pasta do .spec)
echo.
echo [..] Compilando (pode levar de 1 a 3 minutos)...
echo.
if exist "%WORK%" rmdir /s /q "%WORK%"

%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "%APP_NAME%" ^
    %ICON_ARGS% ^
    --add-data "%~dp0installer_template.py;." ^
    --hidden-import PIL._tkinter_finder ^
    --distpath "%WORK%\dist" ^
    --workpath "%WORK%\build" ^
    --specpath "%WORK%" ^
    "%~dp0%ENTRY%"
if errorlevel 1 (
    echo.
    echo [ERRO] O PyInstaller falhou. Veja as mensagens acima.
    goto :fim_erro
)
if not exist "%WORK%\dist\%APP_NAME%.exe" (
    echo.
    echo [ERRO] O .exe nao foi gerado.
    goto :fim_erro
)

rem ---------- 6. Move o .exe para a pasta do projeto e limpa ----------
move /y "%WORK%\dist\%APP_NAME%.exe" "%~dp0%APP_NAME%.exe" >nul
if errorlevel 1 (
    echo [ERRO] Nao foi possivel mover o .exe para a pasta do projeto.
    goto :fim_erro
)
rmdir /s /q "%WORK%" >nul 2>nul
if exist "__pycache__" rmdir /s /q "__pycache__" >nul 2>nul

echo.
echo ==============================================================
echo   SUCESSO! "%APP_NAME%.exe" criado nesta pasta:
echo   %~dp0
echo.
echo   Mantenha o .exe nesta pasta: ele usa translation\, o config
echo   e as legendas que estao ao lado dele.
echo   Se editar o mw2_dicionario.py, rode este .bat de novo.
echo ==============================================================
echo.
pause
exit /b 0

:fim_erro
echo.
echo A compilacao NAO foi concluida.
echo.
pause
exit /b 1
