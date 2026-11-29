# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

datas = [('detecteur_ml_cupcarbon.py', 'projet'), ('pont_cloud.py', 'projet'), ('archiver_campagne.py', 'projet'), ('entrainement_detection_anomalies.py', 'projet'), ('contexte_v2.py', 'projet'), ('cloud_config.json', 'projet'), ('config_K1_v3.json', 'projet'), ('resultats_ml/modele_detection_pannes.joblib', 'projet/resultats_ml'), ('resultats_ml/modele_detection_pannes_v2.joblib', 'projet/resultats_ml'), ('series_config_K1_v3/K1_complet.csv', 'projet/series_config_K1_v3'), ('series_v3/evenements_pluie_K1.json', 'projet/series_v3'), ('dashboard_cloud/index.html', 'projet/dashboard_cloud'), ('traductions.json', 'projet'), ('catalogue_campagnes.json', 'projet'), ('theme_ecosentinelle.py', 'projet'), ('logo_ecosentinelle.png', 'projet'), ('logo_ecosentinelle.ico', 'projet'), ('sites/K1.json', 'projet/sites'), ('sites/K7.json', 'projet/sites'), ('sites/MODELE_nouvelle_lagune.json', 'projet/sites'), ('dashboard_cloud/lib/chart.umd.min.js', 'projet/dashboard_cloud/lib'), ('dashboard_cloud/lib/images/layers-2x.png', 'projet/dashboard_cloud/lib/images'), ('dashboard_cloud/lib/images/layers.png', 'projet/dashboard_cloud/lib/images'), ('dashboard_cloud/lib/images/marker-icon-2x.png', 'projet/dashboard_cloud/lib/images'), ('dashboard_cloud/lib/images/marker-icon.png', 'projet/dashboard_cloud/lib/images'), ('dashboard_cloud/lib/images/marker-shadow.png', 'projet/dashboard_cloud/lib/images'), ('dashboard_cloud/lib/leaflet.min.css', 'projet/dashboard_cloud/lib'), ('dashboard_cloud/lib/leaflet.min.js', 'projet/dashboard_cloud/lib'), ('scenarios/ML-01-R/verite_terrain.json', 'projet/scenarios/ML-01-R'), ('scenarios/ML-01/verite_terrain.json', 'projet/scenarios/ML-01'), ('scenarios/ML-02-R/verite_terrain.json', 'projet/scenarios/ML-02-R'), ('scenarios/ML-02/verite_terrain.json', 'projet/scenarios/ML-02'), ('scenarios/ML-03-R/verite_terrain.json', 'projet/scenarios/ML-03-R'), ('scenarios/ML-03/verite_terrain.json', 'projet/scenarios/ML-03'), ('scenarios/ML-04-R/verite_terrain.json', 'projet/scenarios/ML-04-R'), ('scenarios/ML-04/verite_terrain.json', 'projet/scenarios/ML-04'), ('scenarios/ML-05-R/verite_terrain.json', 'projet/scenarios/ML-05-R'), ('scenarios/ML-05/verite_terrain.json', 'projet/scenarios/ML-05'), ('scenarios/ML-06-R/verite_terrain.json', 'projet/scenarios/ML-06-R'), ('scenarios/ML-06/verite_terrain.json', 'projet/scenarios/ML-06'), ('scenarios/ML-07-R/verite_terrain.json', 'projet/scenarios/ML-07-R'), ('scenarios/ML-07/verite_terrain.json', 'projet/scenarios/ML-07'), ('scenarios/ML-08-R/verite_terrain.json', 'projet/scenarios/ML-08-R'), ('scenarios/ML-08/verite_terrain.json', 'projet/scenarios/ML-08'), ('scenarios/ML-09-R/verite_terrain.json', 'projet/scenarios/ML-09-R'), ('scenarios/ML-09/verite_terrain.json', 'projet/scenarios/ML-09'), ('scenarios/ML-10-R/verite_terrain.json', 'projet/scenarios/ML-10-R'), ('scenarios/ML-10/verite_terrain.json', 'projet/scenarios/ML-10'), ('scenarios/ML-11-R/verite_terrain.json', 'projet/scenarios/ML-11-R'), ('scenarios/ML-11/verite_terrain.json', 'projet/scenarios/ML-11'), ('scenarios/ML-12-R/verite_terrain.json', 'projet/scenarios/ML-12-R'), ('scenarios/ML-12/verite_terrain.json', 'projet/scenarios/ML-12'), ('scenarios/ML-13-R/verite_terrain.json', 'projet/scenarios/ML-13-R'), ('scenarios/ML-13/verite_terrain.json', 'projet/scenarios/ML-13'), ('campagnes/ML-01-R/logs/log.txt', 'projet/campagnes/ML-01-R/logs'), ('campagnes/ML-01/logs/log.txt', 'projet/campagnes/ML-01/logs'), ('campagnes/ML-02-R/logs/log.txt', 'projet/campagnes/ML-02-R/logs'), ('campagnes/ML-02/logs/log.txt', 'projet/campagnes/ML-02/logs'), ('campagnes/ML-03-R/logs/log.txt', 'projet/campagnes/ML-03-R/logs'), ('campagnes/ML-03/logs/log.txt', 'projet/campagnes/ML-03/logs'), ('campagnes/ML-04-R/logs/log.txt', 'projet/campagnes/ML-04-R/logs'), ('campagnes/ML-04/logs/log.txt', 'projet/campagnes/ML-04/logs'), ('campagnes/ML-05-R/logs/log.txt', 'projet/campagnes/ML-05-R/logs'), ('campagnes/ML-05/logs/log.txt', 'projet/campagnes/ML-05/logs'), ('campagnes/ML-06-R/logs/log.txt', 'projet/campagnes/ML-06-R/logs'), ('campagnes/ML-06/logs/log.txt', 'projet/campagnes/ML-06/logs'), ('campagnes/ML-07-R/logs/log.txt', 'projet/campagnes/ML-07-R/logs'), ('campagnes/ML-07/logs/log.txt', 'projet/campagnes/ML-07/logs'), ('campagnes/ML-08-R/logs/log.txt', 'projet/campagnes/ML-08-R/logs'), ('campagnes/ML-08/logs/log.txt', 'projet/campagnes/ML-08/logs'), ('campagnes/ML-09-R/logs/log.txt', 'projet/campagnes/ML-09-R/logs'), ('campagnes/ML-09/logs/log.txt', 'projet/campagnes/ML-09/logs'), ('campagnes/ML-10-R/logs/log.txt', 'projet/campagnes/ML-10-R/logs'), ('campagnes/ML-10/logs/log.txt', 'projet/campagnes/ML-10/logs'), ('campagnes/ML-11-R/logs/log.txt', 'projet/campagnes/ML-11-R/logs'), ('campagnes/ML-11/logs/log.txt', 'projet/campagnes/ML-11/logs'), ('campagnes/ML-12-R/logs/log.txt', 'projet/campagnes/ML-12-R/logs'), ('campagnes/ML-12/logs/log.txt', 'projet/campagnes/ML-12/logs'), ('campagnes/ML-13-R/logs/log.txt', 'projet/campagnes/ML-13-R/logs'), ('campagnes/ML-13/logs/log.txt', 'projet/campagnes/ML-13/logs')]
binaries = []
hiddenimports = ['theme_ecosentinelle', 'site_config', 'sites_lagunes', 'paho.mqtt.client', 'paho.mqtt.enums', 'clr']
hiddenimports += collect_submodules('sklearn')
tmp_ret = collect_all('shap')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('webview')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['EcoSentinelle.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'torchvision', 'tensorflow', 'tensorboard'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EcoSentinelle',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['logo_ecosentinelle.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EcoSentinelle',
)
