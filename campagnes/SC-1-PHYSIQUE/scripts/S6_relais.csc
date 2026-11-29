//Noeud relais S6 - retransmission vers la passerelle
//Topologie a deux sauts : S1..S5 -> S6 -> SINK_9
//GENERE AUTOMATIQUEMENT
atget id id
loop
wait
read p
delay 10
send p 9
delay 10