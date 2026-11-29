// =========================================================
// ECO-SENTINELLE - Test minimal de syntaxe SenScript
// A attacher temporairement au noeud S1 pour verifier que
// les commandes de base sont reconnues par la version installee.
// =========================================================

atget id id
set nom S1

print [$nom] test de demarrage

data m $nom TEMP 26.5 degC
send $m
delay 2000

data m $nom TEMP 27.1 degC
send $m
delay 2000

print [$nom] test termine