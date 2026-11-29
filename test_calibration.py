import sys
sys.path.insert(0, '.')
from ajouter_terme_air_K1 import calculer_tendance
from datetime import datetime, timedelta
import math, random

rng = random.Random(2)
serie = []
d0 = datetime(2015, 1, 1)
for i in range(10*365):
    d = d0 + timedelta(days=i)
    annee_ecoulee = i/365.25
    T = 18.0 + 8.0*math.sin(2*math.pi*(i-105)/365.25) + 0.08*annee_ecoulee + rng.gauss(0,0.5)
    serie.append((d, T))

beta, moyennes = calculer_tendance(serie)
print("\nBeta injecte = 0.08 degC/an -> beta calcule =", round(beta,4))