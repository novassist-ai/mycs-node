# prepare.sh <IP address>: prepare an OpenWrt container. It gets an SSH server, and replacements for the packages that
# the container cannot install. procd, netifd, uci, the firewall and Dropbear are real.
# The kernel of the test computer has no IPsec, so a veth device replaces the tunnel interface.

# The commands that strongSwan gets, and the state that the tests can change.
mkdir -p /usr/fake /etc/swanctl/conf.d
cat > /usr/sbin/swanctl <<'END'
#!/bin/sh
echo "swanctl $*" >> /usr/fake/calls
name() { while [ $# -gt 0 ]; do case "$1" in --ike|--child) echo "$2"; return ;; esac; shift; done; }
case "$1" in
  --list-conns)
    for file in /etc/swanctl/conf.d/*.conf; do
      [ -f "$file" ] && basename "$file" .conf | sed 's/$/: IKEv2/'
    done ;;
  --initiate)
    [ ! -f /usr/fake/no-answer ] || { echo "establishing connection failed"; exit 1; }
    name "$@" > /usr/fake/up
    # strongSwan controls the address. Its "resolve" plugin, and not "updown", gets the DNS server.
    ip address add 192.168.111.1/32 dev vpnb0 2>/dev/null
    resolv=$(sed -n 's/^ *file = //p' /etc/strongswan.d/vpnb.conf)
    echo "nameserver 172.16.31.253   # by strongSwan" > "${resolv:-/etc/resolv.conf}"
    PLUTO_VERB=up-client PLUTO_MY_SOURCEIP4_1=192.168.111.1 /etc/vpnb/updown ;;
  --list-sas) [ "$(cat /usr/fake/up 2>/dev/null)" = "$(name "$@")" ] && echo "INSTALLED" ;;
  --terminate) [ "$(cat /usr/fake/up 2>/dev/null)" = "$(name "$@")" ] && {
      rm -f /usr/fake/up
      # Linux then also deletes the routes of the interface.
      ip address del 192.168.111.1/32 dev vpnb0
    } ;;
esac
END
cat > /usr/bin/ping <<'END'
#!/bin/sh
[ ! -f /usr/fake/no-traffic ]
END
rm -f /usr/bin/nslookup
cat > /usr/bin/nslookup <<'END'
#!/bin/sh
[ ! -f /usr/fake/no-dns ]
END
chmod +x /usr/bin/nslookup
for service in swanctl ipsec; do
  cat > /etc/init.d/$service <<END
#!/bin/sh /etc/rc.common
START=90
start() { [ -S /var/run/charon.vici ] || ln -sf /var/run/ubus/ubus.sock /var/run/charon.vici; }
stop() { rm -f /var/run/charon.vici; }
END
done
# The protocol appears only after a restart of netifd, as on a real router.
cat > /usr/fake/xfrm.sh <<'END'
#!/bin/sh
. /lib/functions.sh
. ../netifd-proto.sh
init_proto "$@"
proto_xfrm_init_config() {
  no_device=1
  available=1
  proto_config_add_int ifid
  proto_config_add_string tunlink
  proto_config_add_int mtu
}
proto_xfrm_setup() {
  ip link show "$1" >/dev/null 2>&1 || ip link add "$1" type veth peer name vpnbpeer
  ip link set "$1" up
  proto_init_update "$1" 1
  proto_send_update "$1"
}
proto_xfrm_teardown() { ip link set "$1" down; }
add_protocol xfrm
END
# "install" makes the packages appear. The real package manager answers all other questions.
for manager in opkg apk; do
  path=$(command -v $manager) || continue
  mv "$path" "$path.real"
  cat > "$path" <<END
#!/bin/sh
echo "$manager \$*" >> /usr/fake/calls
case "\$*" in
  *strongswan-full*|*ip-full*|*xfrm*)
    case "\$*" in
      *--noaction*|*--simulate*) cat /usr/fake/plan 2>/dev/null; exit 0 ;;
      "status "*|"info -e "*) [ -f /usr/fake/installed ] && echo "Status: install user installed" ;;
      *) touch /usr/fake/installed
         cp /usr/fake/xfrm.sh /lib/netifd/proto/xfrm.sh; chmod +x /lib/netifd/proto/xfrm.sh ;;
    esac ;;
  update) ;;
  *) exec $path.real "\$@" ;;
esac
END
  chmod +x "$path"
done
chmod +x /usr/sbin/swanctl /usr/bin/ping /etc/init.d/swanctl /etc/init.d/ipsec
/etc/init.d/ipsec enable
printf 'secret\nsecret\n' | passwd root >/dev/null 2>&1
# In a new container, the firewall of OpenWrt 21.02 does not find the NAT table.
sed -i '1i iptables -t nat -L -n >/dev/null 2>&1' /etc/rc.local
# Put the LAN on the network of the test computer.
uci batch >/dev/null <<END
delete network.@device[0]
set network.lan.device=eth0
set network.lan.ipaddr=$1
set network.lan.netmask=255.255.0.0
commit network
END
/etc/init.d/network restart
