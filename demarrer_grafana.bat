@echo off
rem ===========================================================================
rem  ECO-SENTINELLE - Demarrage de la supervision InfluxDB + Grafana (Docker)
rem  1. demarre Docker Desktop si besoin
rem  2. docker compose up -d   (dossier supervision_grafana)
rem  3. attend qu'InfluxDB (8086) et Grafana (3000) soient prets
rem  4. exporte les campagnes si la base est vide (premier lancement)
rem  5. ouvre http://localhost:3000
rem ===========================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0supervision_grafana" || goto :erreur
echo.
echo  ECO-SENTINELLE - Supervision InfluxDB + Grafana
echo  ------------------------------------------------

rem --- 1. moteur Docker ------------------------------------------------------
docker info >nul 2>&1
if not errorlevel 1 goto :docker_ok
echo  Docker Desktop ne repond pas : demarrage...
set "DD=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
if not exist "%DD%" set "DD=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
if not exist "%DD%" (
    echo  [ERREUR] Docker Desktop introuvable.
    goto :erreur
)
start "" "%DD%"
set /a n=0
:attente_docker
ping -n 4 127.0.0.1 >nul
docker info >nul 2>&1
if not errorlevel 1 goto :docker_ok
set /a n+=1
if !n! geq 60 (
    echo  [ERREUR] Docker ne demarre pas apres 3 minutes.
    goto :erreur
)
goto :attente_docker
:docker_ok

rem --- 2. conteneurs ---------------------------------------------------------
echo  Demarrage des conteneurs ecosentinelle-influxdb et ecosentinelle-grafana...
docker compose up -d
if errorlevel 1 goto :erreur

rem --- 3. attente des deux services ------------------------------------------
echo  Attente d'InfluxDB (http://localhost:8086)...
set /a n=0
:attente_influx
curl -s http://localhost:8086/health 2>nul | findstr /c:"\"pass\"" >nul
if not errorlevel 1 goto :influx_ok
set /a n+=1
if !n! geq 60 (
    echo  [ERREUR] InfluxDB ne repond pas apres 2 minutes : docker compose logs influxdb
    goto :erreur
)
ping -n 3 127.0.0.1 >nul
goto :attente_influx
:influx_ok
echo  InfluxDB pret.

echo  Attente de Grafana (http://localhost:3000)...
set /a n=0
:attente_grafana
curl -s http://localhost:3000/api/health 2>nul | findstr /c:"\"ok\"" >nul
if not errorlevel 1 goto :grafana_ok
set /a n+=1
if !n! geq 60 (
    echo  [ERREUR] Grafana ne repond pas apres 2 minutes : docker compose logs grafana
    goto :erreur
)
ping -n 3 127.0.0.1 >nul
goto :attente_grafana
:grafana_ok
echo  Grafana pret.

rem --- 4. donnees (seulement si la base est vide) -----------------------------
cd /d "%~dp0"
py exporter_influxdb.py --toutes --si-vide
if errorlevel 1 echo  [!] Export incomplet : voir les messages ci-dessus.

rem --- 5. tableau de bord -----------------------------------------------------
echo  Ouverture de http://localhost:3000
start "" "http://localhost:3000/d/ecosentinelle-k1/"
echo.
echo  Pour arreter : arreter_grafana.bat
endlocal
exit /b 0

:erreur
echo.
echo  Demarrage interrompu.
pause
endlocal
exit /b 1
