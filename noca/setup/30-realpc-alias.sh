#!/bin/bash
# Run as root inside noca-operator.   30-realpc-alias.sh on | off | status
# "My real PC" mode needs one address for the Windows host that never changes, because NOCA records the address
# and issues the controllers' certificate for it. WSL's own address for Windows changes when the PC restarts.
# This maps the fixed address 10.213.2.1 (ports 2022 and 8000-8002 only) to wherever Windows is right now.
# Nothing here is reachable from outside the WSL virtual machine.
ALIAS=10.213.2.1
PORTS=2022,8000,8001,8002
CHAIN=NOCA_REALPC
gw="$(ip route show default | awk '{print $3; exit}')"
case "${1:-status}" in
  on)
    iptables -t nat -N $CHAIN 2>/dev/null || iptables -t nat -F $CHAIN
    iptables -t nat -A $CHAIN -p tcp -d $ALIAS -m multiport --dports $PORTS -j DNAT --to-destination "$gw"
    for hook in OUTPUT PREROUTING; do
      iptables -t nat -C $hook -d $ALIAS -j $CHAIN 2>/dev/null || iptables -t nat -I $hook 1 -d $ALIAS -j $CHAIN
    done
    iptables -t nat -C POSTROUTING -d "$gw" -p tcp -m multiport --dports $PORTS -j MASQUERADE 2>/dev/null \
      || iptables -t nat -A POSTROUTING -d "$gw" -p tcp -m multiport --dports $PORTS -j MASQUERADE
    echo "alias on: $ALIAS -> $gw (ports $PORTS)"
    ;;
  off)
    for hook in OUTPUT PREROUTING; do iptables -t nat -D $hook -d $ALIAS -j $CHAIN 2>/dev/null; done
    iptables -t nat -F $CHAIN 2>/dev/null; iptables -t nat -X $CHAIN 2>/dev/null
    while iptables -t nat -D POSTROUTING -d "$gw" -p tcp -m multiport --dports $PORTS -j MASQUERADE 2>/dev/null; do :; done
    echo "alias off"
    ;;
  status)
    if iptables -t nat -S $CHAIN 2>/dev/null | grep -q DNAT; then iptables -t nat -S $CHAIN | grep DNAT; else echo "alias off"; fi
    ;;
esac
