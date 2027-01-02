# The part of vpnb that runs on an OpenWrt router.
#
# vpnb sends this script through SSH and runs one function of it. The router also
# keeps a copy, which the "vpnb" service uses to connect again after a restart.
# The shell of OpenWrt is BusyBox ash: do not use bash syntax.
#
# Everything that vpnb adds has a name that starts with "vpnb". Thus, the script
# can remove it again and does not change the other settings of the router.

VPNB_DIR=/etc/vpnb
VPNB_RUN=/var/run/vpnb
VPNB_SERVICE=/etc/init.d/vpnb
SWANCTL=/etc/swanctl
STRONGSWAN_OPTIONS=/etc/strongswan.d/vpnb.conf

DEVICE=vpnb0
INTERFACE_ID=30317
TABLE=7667
MTU=1400
# For a node that does not give a DNS server. The queries go through the tunnel.
DEFAULT_DNS=1.1.1.1
PACKAGES="strongswan-full ip-full xfrm"
MIN_FREE_KB=10240

# Complete a change also if the computer of the user closes the SSH session. Without this,
# the router could stop between two nodes, and the LAN would have no internet connection.
trap "" HUP PIPE

say() { echo "$*" 2>/dev/null; return 0; }
# vpnb shows the text after "ERROR: " to the user.
fail() { echo "ERROR: $*"; exit 1; }

# --- Examine ---

package_manager() {
  if command -v apk >/dev/null 2>&1; then echo apk
  elif command -v opkg >/dev/null 2>&1; then echo opkg
  fi
}

is_installed() {
  case "$(package_manager)" in
    apk) apk info -e "$1" >/dev/null 2>&1 ;;
    *) opkg status "$1" 2>/dev/null | grep -q '^Status:.* installed' ;;
  esac
}

missing_packages() {
  for package in $PACKAGES; do
    is_installed "$package" || printf '%s ' "$package"
  done
}

free_kb() {
  df -k /overlay 2>/dev/null | awk 'NR > 1 { free = $(NF - 2) } END { if (free) print free }' \
    | grep . || df -k / | awk 'NR > 1 { free = $(NF - 2) } END { print free }'
}

# netifd reads the list of its protocols only when it starts.
has_xfrm_protocol() {
  ubus call network get_proto_handlers 2>/dev/null | grep -q '"xfrm"'
}

has_device() { ip link show "$DEVICE" >/dev/null 2>&1; }

is_set_up() { [ -d "$VPNB_DIR" ] && [ "$(uci -q get network.$DEVICE)" = interface ]; }

active_node() { cat "$VPNB_DIR/active" 2>/dev/null; }

is_up() {
  swanctl --list-sas --ike "$1" 2>/dev/null | grep -q INSTALLED
}

# Name a VPN that vpnb does not control and that can use the LAN traffic.
other_vpn() {
  ip route show table all 2>/dev/null | awk -v own="$DEVICE" '
    $1 == "default" || $1 == "0.0.0.0/1" {
      for (i = 2; i < NF; i++)
        if ($i == "dev" && $(i + 1) != own &&
            $(i + 1) ~ /^(wg|ovpn|tun|tap|xfrm|ipsec|vti)/) { print $(i + 1); exit }
    }'
  for file in "$SWANCTL"/conf.d/*.conf; do
    [ -f "$file" ] || continue
    case "${file##*/}" in
      vpnb-*) ;;
      *) echo "IPsec connection ${file##*/}"; return ;;
    esac
  done
}

require_no_other_vpn() {
  other=$(other_vpn | head -n 1)
  [ -z "$other" ] \
    || fail "The router has a different VPN ($other). Turn it off or remove it, and then try again."
}

# Print what vpnb must know about the router, one value on each line.
cmd_status() {
  [ "$(id -u)" = 0 ] && say "root=yes"
  if [ -f /etc/openwrt_release ]; then
    ( . /etc/openwrt_release
      say "system=OpenWrt"
      say "version=$DISTRIB_RELEASE"
      say "arch=$DISTRIB_ARCH" )
  else
    say "system=$(uname -s)"
  fi
  model=$(cat /tmp/sysinfo/model 2>/dev/null)
  say "model=$model"
  is_set_up && say "set_up=yes"
  missing=$(missing_packages)
  say "missing=${missing% }"
  has_xfrm_protocol && say "protocol=yes"
  has_device && say "device=yes"
  active=$(active_node)
  say "active=$active"
  [ -n "$active" ] && is_up "$active" && say "up=yes"
  for file in "$VPNB_DIR"/nodes/*; do
    [ -f "$file" ] && say "node=${file##*/} $(cat "$file")"
  done
  return 0
}

# The DNS server that the LAN uses while the router is connected.
lan_dns() { uci -q get firewall.vpnb_dns.dest_ip; }

# The address of a device in the LAN.
lan_client() { awk 'NR == 1 { print $3 }' /tmp/dhcp.leases 2>/dev/null; }

# Print one line for each part of the connection that can have a problem.
cmd_check() {
  active=$(active_node)
  [ -n "$active" ] || { say "The router is not connected to a node."; return 0; }
  lan=$(cat "$VPNB_DIR/lan")
  swanctl --list-sas --ike "$active" 2>/dev/null | grep -E 'ESTABLISHED|established|INSTALLED| in | out '
  if has_route; then result=ok; else result=MISSING; fi
  say "Route into the tunnel: $result"
  say "Tunnel address: $(ip -4 address show dev $DEVICE 2>/dev/null | awk '$1 == "inet" { printf "%s ", $2 }')"
  for size in 56 1300; do
    if ping -c 2 -W 4 -s $size -I "$DEVICE" 1.1.1.1 >/dev/null 2>&1; then result=ok; else result=FAILED; fi
    say "Internet through the tunnel, $size bytes: $result"
  done

  client=$(lan_client)
  if [ -n "$client" ]; then
    say "Route of the LAN device $client: $(ip route get 1.1.1.1 from "$client" iif "$(lan_device)" 2>&1 | head -n 1)"
  fi
  dns=$(lan_dns)
  say "DNS server of the node: $(node_dns | grep . || echo "(none, the LAN uses $DEFAULT_DNS)")"
  if [ -n "$dns" ] && has_route && dns_answers "$dns"; then result=ok; else result=FAILED; fi
  say "DNS through the tunnel, ${dns:-(none)}: $result"

  rules=$(iptables-save 2>/dev/null; nft list ruleset 2>/dev/null)
  echo "$rules" | grep -iE "masquerade" | grep -qE "vpnb" && result=ok || result=MISSING
  say "Firewall, address of the tunnel: $result"
  [ -n "$dns" ] && echo "$rules" | grep -qiE "dnat.*$dns" && result=ok || result=MISSING
  say "Firewall, DNS of the LAN: $result"
  say "Network acceleration: software=$(uci -q get firewall.@defaults[0].flow_offloading || echo 0)" \
    "hardware=$(uci -q get firewall.@defaults[0].flow_offloading_hw || echo 0)"
  logread -e vpnb 2>/dev/null | tail -n 5
  return 0
}

lan_device() {
  ubus call "network.interface.$lan" status 2>/dev/null \
    | sed -n 's/.*"l3_device": "\([^"]*\)".*/\1/p' | head -n 1
}

# --- Set up ---

# Print a backup of the configuration of the router.
cmd_backup() {
  file=/tmp/vpnb-backup.tar.gz
  ( umask 077; sysupgrade -b "$file" >/dev/null 2>&1 ) || { rm -f "$file"; exit 1; }
  cat "$file"
  rm -f "$file"
}

# Install only new packages. A change of an existing package can damage the
# software of the router manufacturer.
install_packages() {
  missing=$(missing_packages)
  [ -n "$missing" ] || { say "The VPN packages are installed."; return; }
  free=$(free_kb)
  [ "${free:-0}" -ge "$MIN_FREE_KB" ] \
    || fail "The router has only ${free:-0} KB of free space. $MIN_FREE_KB KB are necessary."
  manager=$(package_manager)
  say "Installing: $missing"
  if [ "$manager" = apk ]; then
    apk update >/dev/null 2>&1 || fail "The router could not read the package list. Does it have an internet connection?"
    plan=$(apk add --simulate $missing 2>&1) || fail "These packages are not available: $plan"
  else
    opkg update >/dev/null 2>&1 || say "Some package lists are not available."
    plan=$(opkg install --noaction $missing 2>&1) || fail "These packages are not available: $plan"
  fi
  changed=$(echo "$plan" | grep -iE '(upgrading|downgrading|replacing|removing|purging|reinstalling) ')
  [ -z "$changed" ] \
    || fail "The installation would change packages that the router already has. vpnb changed nothing: $changed"
  if [ "$manager" = apk ]; then
    apk add $missing 2>&1
  else
    opkg install $missing 2>&1
  fi
  missing=$(missing_packages)
  [ -z "$missing" ] || fail "The router could not install these packages: $missing"
}

# Print the firewall zone of the network $1.
zone_of() {
  index=0
  while zone=$(uci -q get "firewall.@zone[$index].name"); do
    for network in $(uci -q get "firewall.@zone[$index].network"); do
      [ "$network" = "$1" ] && { echo "$zone"; return; }
    done
    index=$((index + 1))
  done
}

reload_network() {
  ubus call network reload >/dev/null 2>&1 || /etc/init.d/network reload >/dev/null 2>&1
}

reload_firewall() { /etc/init.d/firewall reload >/dev/null 2>&1; }

# Wait $1 seconds for the command that follows.
wait_for() {
  seconds=$1
  shift
  while ! "$@"; do
    seconds=$((seconds - 1))
    [ "$seconds" -gt 0 ] || return 1
    sleep 1
  done
}

# cmd_install_script <text>: keep a copy of this script for the service.
cmd_install_script() {
  printf '%s\n' "$1" > "$VPNB_DIR/router.sh.new" && mv "$VPNB_DIR/router.sh.new" "$VPNB_DIR/router.sh"
}

# cmd_packages: the first part of the setup. The second part can need a restart.
cmd_packages() {
  [ -f /etc/openwrt_release ] || fail "The router does not use OpenWrt."
  is_set_up || require_no_other_vpn
  install_packages
}

# An earlier vpnb let strongSwan change the DNS settings of the router itself.
repair_resolv_conf() {
  file=/etc/resolv.conf
  [ -f "$file" ] && [ ! -L "$file" ] || return 0
  sed -i '/# by strongSwan/d' "$file"
  # This is a link in OpenWrt, but strongSwan replaced it with a file.
  ! cmp -s "$file" /tmp/resolv.conf || ln -sf /tmp/resolv.conf "$file"
}

# Write the files that strongSwan needs. Restart it if its options changed.
write_strongswan_options() {
  mkdir -p /etc/strongswan.d "$VPNB_RUN"
  # The "resolve" plugin gets the DNS server of the node. By default, it puts the server in
  # /etc/resolv.conf. The "updown" plugin gets it only if there is no "resolve" plugin.
  cat > "$STRONGSWAN_OPTIONS.new" <<END
charon {
  install_virtual_ip_on = $DEVICE
  plugins {
    resolve {
      file = $VPNB_RUN/resolv.conf
      resolvconf {
        path = /nonexistent
      }
    }
    updown {
      dns_handler = yes
    }
  }
}
END
  # Linux deletes the routes of an interface together with its last address. Thus, each start
  # of the tunnel must add the route again.
  cat > "$VPNB_DIR/updown" <<END
#!/bin/sh
# strongSwan runs this when the tunnel starts and stops.
case "\$PLUTO_VERB" in
  up-client)
    mkdir -p $VPNB_RUN
    [ -z "\$PLUTO_DNS4_1" ] || echo "\$PLUTO_DNS4_1" > $VPNB_RUN/dns
    if [ -n "\$PLUTO_MY_SOURCEIP4_1" ]; then
      ip address replace "\$PLUTO_MY_SOURCEIP4_1/32" dev $DEVICE
      # The firewall must not use the address of a previous tunnel.
      for old in \$(ip -4 address show dev $DEVICE | awk '\$1 == "inet" { print \$2 }'); do
        [ "\$old" = "\$PLUTO_MY_SOURCEIP4_1/32" ] || ip address del "\$old" dev $DEVICE
      done
    fi
    ip route replace default dev $DEVICE table $TABLE
    ;;
esac 2>/dev/null
exit 0
END
  chmod 755 "$VPNB_DIR/updown"
  if cmp -s "$STRONGSWAN_OPTIONS.new" "$STRONGSWAN_OPTIONS"; then
    rm -f "$STRONGSWAN_OPTIONS.new"
    return
  fi
  mv "$STRONGSWAN_OPTIONS.new" "$STRONGSWAN_OPTIONS"
  /etc/init.d/swanctl restart >/dev/null 2>&1
  sleep 2
  repair_resolv_conf
}

# cmd_setup <LAN network>
cmd_setup() {
  lan=$1
  zone=$(zone_of "$lan")
  [ -n "$zone" ] || fail "The router has no firewall zone for the network \"$lan\"."
  has_xfrm_protocol || fail "Restart the router to complete the installation."

  mkdir -p "$VPNB_DIR/nodes" /etc/strongswan.d
  chmod 700 "$VPNB_DIR"
  # A firmware update keeps the rules that block the LAN, but not the active node.
  if [ -z "$(active_node)" ] && [ -n "$(uci -q get network.vpnb_tunnel)" ]; then unroute_lan; fi
  if [ ! -f "$VPNB_DIR/services" ]; then
    # To restore the services when the user removes vpnb from the router.
    for service in ipsec swanctl; do
      "/etc/init.d/$service" enabled 2>/dev/null && echo "$service"
    done > "$VPNB_DIR/services"
  fi
  printf '%s\n' "$lan" > "$VPNB_DIR/lan"

  write_strongswan_options
  cat > "$VPNB_SERVICE" <<END
#!/bin/sh /etc/rc.common
# Keeps the router connected to the VPN node that the user selected in vpnb.
START=95
USE_PROCD=1
start_service() {
  procd_open_instance
  procd_set_param command /bin/sh $VPNB_DIR/router.sh watch
  procd_set_param respawn
  procd_close_instance
}
END
  chmod 755 "$VPNB_SERVICE"

  uci batch >/dev/null <<END || fail "Could not change the network settings."
set network.$DEVICE=interface
set network.$DEVICE.proto=xfrm
set network.$DEVICE.ifid=$INTERFACE_ID
set network.$DEVICE.tunlink=loopback
set network.$DEVICE.mtu=$MTU
set network.vpnb_route=route
set network.vpnb_route.interface=$DEVICE
set network.vpnb_route.target=0.0.0.0/0
set network.vpnb_route.table=$TABLE
set network.vpnb_test=rule
set network.vpnb_test.out=$DEVICE
set network.vpnb_test.lookup=$TABLE
set network.vpnb_test.priority=499
commit network
set firewall.vpnb=zone
set firewall.vpnb.name=vpnb
set firewall.vpnb.network=$DEVICE
set firewall.vpnb.input=REJECT
set firewall.vpnb.output=ACCEPT
set firewall.vpnb.forward=REJECT
set firewall.vpnb.masq=1
set firewall.vpnb.mtu_fix=1
set firewall.vpnb_lan=forwarding
set firewall.vpnb_lan.src=$zone
set firewall.vpnb_lan.dest=vpnb
commit firewall
END
  reload_network
  reload_firewall
  wait_for 20 has_device || fail "The router could not make the tunnel interface $DEVICE."

  # Two services can start strongSwan. vpnb uses "swanctl".
  if [ -x /etc/init.d/ipsec ]; then
    /etc/init.d/ipsec stop >/dev/null 2>&1
    /etc/init.d/ipsec disable >/dev/null 2>&1
  fi
  /etc/init.d/swanctl enable >/dev/null 2>&1
  /etc/init.d/swanctl restart >/dev/null 2>&1
  start_strongswan || fail "strongSwan did not start on the router."
  say "The router is ready."
}

cmd_restart() {
  # Close the SSH session first.
  ( trap "" HUP; sleep 2; reboot ) >/dev/null 2>&1 &
}

# --- Nodes ---

start_strongswan() {
  [ -S /var/run/charon.vici ] || /etc/init.d/swanctl start >/dev/null 2>&1
  wait_for 20 test -S /var/run/charon.vici
}

node_files() {
  echo "$SWANCTL/conf.d/$1.conf $SWANCTL/x509/$1.pem $SWANCTL/x509ca/$1.pem" \
    "$SWANCTL/private/$1.pem $VPNB_DIR/nodes/$1"
}

# cmd_configure <node> <description> <connection> <certificate> <CA> <private key>
cmd_configure() {
  node=$1
  mkdir -p "$SWANCTL/conf.d" "$SWANCTL/x509" "$SWANCTL/x509ca" "$SWANCTL/private"
  (
    umask 077
    printf '%s\n' "$6" > "$SWANCTL/private/$node.pem" \
      && printf '%s\n' "$4" > "$SWANCTL/x509/$node.pem" \
      && printf '%s\n' "$5" > "$SWANCTL/x509ca/$node.pem" \
      && printf '%s\n' "$3" > "$SWANCTL/conf.d/$node.conf" \
      && printf '%s\n' "$2" > "$VPNB_DIR/nodes/$node"
  ) || {
    [ "$(active_node)" != "$node" ] || cmd_disconnect
    rm -f $(node_files "$node")
    fail "The router could not save the files."
  }
  say "The VPN of the node is configured on the router."
  if [ "$(active_node)" = "$node" ]; then
    say "The router uses this node. Connecting again..."
    cmd_connect "$node"
  fi
}

# cmd_forget <node>...: disconnect the nodes and remove their configuration.
cmd_forget() {
  for node in "$@"; do
    [ "$(active_node)" != "$node" ] || cmd_disconnect
    rm -f $(node_files "$node")
  done
  # strongSwan can also report an error for a different file. The files are gone in all cases.
  [ ! -S /var/run/charon.vici ] || load_nodes
  return 0
}

load_nodes() { swanctl --load-all --noprompt >/dev/null 2>&1; }

initiate() {
  start_strongswan || { say "strongSwan did not start."; return 1; }
  load_nodes
  swanctl --list-conns 2>/dev/null | grep -q "^$1:" \
    || { say "strongSwan did not load the connection."; return 1; }
  swanctl --initiate --child "$1" --timeout 40 2>&1 | tail -n 15
  is_up "$1" || return 1
  add_route
  return 0
}

terminate() { swanctl --terminate --ike "$1" --force --timeout 5 >/dev/null 2>&1; }

has_route() { [ -n "$(ip route show table $TABLE 2>/dev/null | grep "^default dev $DEVICE")" ]; }

# The LAN traffic needs this route. See write_strongswan_options.
add_route() { has_route || ip route replace default dev "$DEVICE" table $TABLE 2>/dev/null; }

# Print the DNS server that the node gave.
node_dns() {
  cat "$VPNB_RUN/dns" 2>/dev/null && return
  sed -n 's/^nameserver \([0-9.]*\) .*/\1/p' "$VPNB_RUN/resolv.conf" 2>/dev/null | head -n 1
}

# True if the DNS server $1 answers through the tunnel.
dns_answers() {
  # The router itself does not use the tunnel. Thus, it needs a rule for this test.
  ip rule add to "$1" lookup $TABLE priority 498 2>/dev/null
  nslookup example.com "$1" >/dev/null 2>&1
  code=$?
  ip rule del to "$1" lookup $TABLE priority 498 2>/dev/null
  return $code
}

has_traffic() {
  for address in 1.1.1.1 8.8.8.8; do
    ping -c 2 -W 4 -I "$DEVICE" "$address" >/dev/null 2>&1 && return
  done
  return 1
}

# Send the LAN traffic only through the tunnel. Without a tunnel, rule 502 stops it.
route_lan() {
  lan=$(cat "$VPNB_DIR/lan")
  zone=$(zone_of "$lan")
  dns=$(node_dns)
  if [ -n "$dns" ] && ! dns_answers "$dns"; then
    say "The DNS server of the node ($dns) does not answer. The LAN uses $DEFAULT_DNS through the tunnel."
    dns=
  fi
  [ -n "$dns" ] || dns=$DEFAULT_DNS
  for type in rule rule6; do
    uci batch >/dev/null <<END
set network.vpnb_local_$type=$type
set network.vpnb_local_$type.in=$lan
set network.vpnb_local_$type.lookup=main
set network.vpnb_local_$type.suppress_prefixlength=0
set network.vpnb_local_$type.priority=500
set network.vpnb_block_$type=$type
set network.vpnb_block_$type.in=$lan
set network.vpnb_block_$type.action=unreachable
set network.vpnb_block_$type.priority=502
END
  done
  # The redirect sends the DNS queries to the node. It is only for IPv4. Thus, reject the IPv6
  # queries, because the router would answer them without the tunnel.
  uci batch >/dev/null <<END || fail "Could not change the network settings."
set network.vpnb_tunnel=rule
set network.vpnb_tunnel.in=$lan
set network.vpnb_tunnel.lookup=$TABLE
set network.vpnb_tunnel.priority=501
commit network
set firewall.vpnb_dns=redirect
set firewall.vpnb_dns.name=vpnb-dns
set firewall.vpnb_dns.src=$zone
set firewall.vpnb_dns.family=ipv4
set firewall.vpnb_dns.proto='tcp udp'
set firewall.vpnb_dns.src_dport=53
set firewall.vpnb_dns.dest_ip=$dns
set firewall.vpnb_dns.dest_port=53
set firewall.vpnb_dns.target=DNAT
set firewall.vpnb_dns.reflection=0
set firewall.vpnb_dns6=rule
set firewall.vpnb_dns6.name=vpnb-dns6
set firewall.vpnb_dns6.src=$zone
set firewall.vpnb_dns6.family=ipv6
set firewall.vpnb_dns6.proto='tcp udp'
set firewall.vpnb_dns6.dest_port=53
set firewall.vpnb_dns6.target=REJECT
commit firewall
END
  reload_network
  reload_firewall
  wait_for 10 has_lan_rules || {
    /etc/init.d/network reload >/dev/null 2>&1
    wait_for 20 has_lan_rules
  } || return 1
  add_route
  has_route || return 1
  forget_connections
  say "DNS server: $dns"
}

has_lan_rules() {
  ip rule show | grep -q '^501:' && ip rule show | grep -q '^502:.*unreachable'
}

has_no_lan_rules() { ! ip rule show | grep -qE "^50[12]:.*(lookup $TABLE|unreachable)"; }

# Connections from before the change have the wrong address. Without this, they wait for a
# long time, and some can go around the tunnel.
forget_connections() { echo f 2>/dev/null > /proc/net/nf_conntrack; } 2>/dev/null

unroute_lan() {
  for name in vpnb_local_rule vpnb_local_rule6 vpnb_block_rule vpnb_block_rule6 vpnb_tunnel; do
    uci -q delete "network.$name"
  done
  uci commit network
  for name in vpnb_dns vpnb_dns6; do uci -q delete "firewall.$name"; done
  uci commit firewall
  reload_network
  reload_firewall
  # The LAN has no internet connection while these rules exist.
  wait_for 10 has_no_lan_rules || {
    for family in -4 -6; do
      for priority in 500 501 502; do ip $family rule del priority $priority 2>/dev/null; done
    done
  }
  forget_connections
}

# cmd_connect <node>: also disconnect from the previous node.
cmd_connect() {
  node=$1
  [ -f "$VPNB_DIR/nodes/$node" ] || fail "The VPN of this node is not configured on the router."
  has_device || fail "The router has no tunnel interface. Set up the router again."
  require_no_other_vpn
  "$VPNB_SERVICE" stop >/dev/null 2>&1
  previous=$(active_node)
  if [ -n "$previous" ]; then
    # The LAN rules stay. Thus, no traffic goes out while the router changes the node.
    say "Disconnecting from the previous node..."
    terminate "$previous"
  fi
  # A router that an earlier vpnb set up has old files.
  write_strongswan_options
  rm -f "$VPNB_RUN/dns"
  say "Starting the tunnel..."
  if ! initiate "$node"; then
    connect_failed "The router could not connect to the node."
  fi
  has_traffic || connect_failed "The tunnel started, but no traffic goes through it."
  echo "$node" > "$VPNB_DIR/active"
  route_lan || connect_failed "The router could not send the LAN traffic through the tunnel."
  "$VPNB_SERVICE" enable >/dev/null 2>&1
  "$VPNB_SERVICE" start >/dev/null 2>&1
  say "The LAN now uses the VPN."
}

connect_failed() {
  terminate "$node"
  cmd_disconnect >/dev/null
  fail "$1 The LAN uses the normal connection."
}

cmd_disconnect() {
  "$VPNB_SERVICE" stop >/dev/null 2>&1
  "$VPNB_SERVICE" disable >/dev/null 2>&1
  active=$(active_node)
  unroute_lan
  [ -z "$active" ] || terminate "$active"
  rm -f "$VPNB_DIR/active"
  say "The LAN uses the normal connection."
}

# The service runs this. It starts the tunnel again after a restart of the router or the node.
cmd_watch() {
  mkdir -p "$VPNB_RUN"
  while true; do
    active=$(active_node)
    if [ -n "$active" ] && ! is_up "$active"; then
      logger -t vpnb "starting the tunnel $active"
      initiate "$active" 2>&1 | logger -t vpnb
    fi
    [ -z "$active" ] || ! is_up "$active" || add_route
    sleep 20
  done
}

# --- Remove ---

restore_services() {
  /etc/init.d/swanctl stop >/dev/null 2>&1
  if grep -qx swanctl "$VPNB_DIR/services"; then
    /etc/init.d/swanctl start >/dev/null 2>&1
  else
    /etc/init.d/swanctl disable >/dev/null 2>&1
  fi
  if grep -qx ipsec "$VPNB_DIR/services"; then
    /etc/init.d/ipsec enable >/dev/null 2>&1
    /etc/init.d/ipsec start >/dev/null 2>&1
  fi
}

# cmd_remove <SSH public key>: remove all that vpnb added. Keep the packages.
cmd_remove() {
  # A firmware update can delete the directory and keep the network settings.
  if [ -d "$VPNB_DIR" ] || [ -n "$(uci -q get network.$DEVICE 2>/dev/null)" ]; then
    cmd_disconnect >/dev/null
    for file in "$VPNB_DIR"/nodes/*; do
      [ ! -f "$file" ] || rm -f $(node_files "${file##*/}")
    done
    for name in $DEVICE vpnb_route vpnb_test; do uci -q delete "network.$name"; done
    uci commit network
    for name in vpnb vpnb_lan; do uci -q delete "firewall.$name"; done
    uci commit firewall
    reload_network
    reload_firewall
    rm -f "$STRONGSWAN_OPTIONS" "$VPNB_SERVICE"
    [ ! -f "$VPNB_DIR/services" ] || restore_services
    rm -rf "$VPNB_DIR" "$VPNB_RUN"
  fi
  [ -z "$1" ] || remove_key "$1"
  say "vpnb removed its settings from the router. The installed packages stay."
}

authorized_keys() {
  # OpenWrt uses Dropbear. A router can also have OpenSSH.
  if [ -d /etc/dropbear ]; then echo /etc/dropbear/authorized_keys
  else echo /root/.ssh/authorized_keys
  fi
}

cmd_add_key() {
  file=$(authorized_keys)
  mkdir -p "${file%/*}"
  grep -qxF "$1" "$file" 2>/dev/null || {
    # Do not join the key to a last line that has no line end.
    [ ! -s "$file" ] || [ -z "$(tail -c 1 "$file")" ] || echo >> "$file"
    echo "$1" >> "$file"
  }
  chmod 600 "$file"
}

remove_key() {
  file=$(authorized_keys)
  [ -f "$file" ] || return 0
  grep -vxF "$1" "$file" > "$file.vpnb"
  cat "$file.vpnb" > "$file"
  rm -f "$file.vpnb"
}

# The service gives the command as an argument. vpnb adds the command to the end.
[ "$1" != watch ] || cmd_watch
