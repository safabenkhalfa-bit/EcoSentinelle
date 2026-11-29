//TEST recepteur - a attacher au noeud SINK_9
loop
wait
read rp
rdata rp rid v
if(v=="A")
mark 1
else
mark 0
end