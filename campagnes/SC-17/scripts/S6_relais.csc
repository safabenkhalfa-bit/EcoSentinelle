//Noeud relais S6 - retransmission vers la passerelle
//Topologie a deux sauts
atget id id
loop
wait
read p
delay 10
send p 9
delay 10
