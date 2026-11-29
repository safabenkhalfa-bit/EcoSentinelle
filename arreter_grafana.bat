@echo off
rem ===========================================================================
rem  ECO-SENTINELLE - Arret de la supervision InfluxDB + Grafana
rem  docker compose down SANS -v : les donnees (supervision_grafana\donnees)
rem  sont conservees pour le prochain demarrage.
rem  Les autres conteneurs Docker (autres projets) ne sont pas concernes.
rem ===========================================================================
cd /d "%~dp0supervision_grafana" || exit /b 1
echo  Arret des conteneurs ecosentinelle-influxdb et ecosentinelle-grafana...
docker compose down
if errorlevel 1 (
    echo  [ERREUR] docker compose down a echoue.
    pause
    exit /b 1
)
echo  Supervision arretee (donnees conservees).
