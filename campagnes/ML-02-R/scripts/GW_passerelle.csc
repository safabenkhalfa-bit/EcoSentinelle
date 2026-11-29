//Passerelle SINK_9 - noeud Fog
//Station K1, lagune de Korba
//Reception des mesures (directe ou via relais S6)
//Detection locale : marque le noeud si l'oxygene passe sous 3 mg/L
loop
wait
read rp
rdata rp rid par val
if(par=="OD")
if(val<3)
mark 1
else
mark 0
end
end