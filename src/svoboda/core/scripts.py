"""Фрагменты root-скриптов (shell), которые собирает GUI."""


# Выполняется внутри root-скрипта перед blockcheck2 (служба zapret2 к этому моменту остановлена)
PREFLIGHT_FULL = r"""
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
modprobe -q nfnetlink_queue 2>/dev/null; modprobe -q nft_queue 2>/dev/null; modprobe -q xt_NFQUEUE 2>/dev/null
pkill -x nfqws2 2>/dev/null
if ! systemctl is-active --quiet zapret 2>/dev/null; then
  nft list tables 2>/dev/null | grep -Ei 'zapret|blockcheck' | while read -r _ fam name; do
    echo "preflight: удаляю остаточную таблицу nftables $fam $name"; nft delete table $fam $name 2>/dev/null
  done
fi
LIB_OLD=$(sysctl -n net.netfilter.nf_conntrack_tcp_be_liberal 2>/dev/null); LIB_CHANGED=0
if { nft list ruleset 2>/dev/null | grep -Eq 'ct state[^;]*invalid[^;]*drop'; } || \
   { iptables-save 2>/dev/null | grep -Eq -- '--ctstate INVALID.*-j DROP'; }; then
  if [ -n "$LIB_OLD" ] && sysctl -qw net.netfilter.nf_conntrack_tcp_be_liberal=1; then
    LIB_CHANGED=1; echo "preflight: файрвол дропает INVALID — временно включён nf_conntrack_tcp_be_liberal"
  fi
fi
"""


PREFLIGHT_LIGHT = r"""
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
modprobe -q nfnetlink_queue 2>/dev/null; modprobe -q nft_queue 2>/dev/null
LIB_CHANGED=0
"""


POST_BASE = '[ "${LIB_CHANGED:-0}" = 1 ] && sysctl -qw net.netfilter.nf_conntrack_tcp_be_liberal="$LIB_OLD"\n'


# blockcheck2 по одному домену за запуск. Файлы STOP/SKIP создаёт GUI: STOP — прекратить весь поиск,
# SKIP — перейти к следующему домену. Найденное к этому моменту уже разобрано приложением.
BCW_LOOP = r"""
SD=@SD@
STOP="$SD/stop"
SKIP="$SD/skip"
EMB=""; SFL=""; PRG=""; STO=""; DL=""; KP="scan"
HLP=$("$BCW" --help 2>&1)
if printf '%s' "$HLP" | grep -q -e '--embedded' && printf '%s' "$HLP" | grep -q -e '--stream'; then
  EMB="--embedded"; SFL="--embedded --stream"; KP="(scan|check)"
  echo "BCW_STREAM"
else
  echo "BCW_NOSTREAM"
fi
if printf '%s' "$HLP" | grep -q -e '--progress'; then
  PRG="--progress"
fi
if [ @DEADLINE@ -gt 0 ]; then
  # --deadline/--timeout — флаги подкоманд, в общем --help их нет.
  printf '%s' "$("$BCW" check --help 2>&1)" | grep -q -e '--deadline' && DL="--deadline @DEADLINE@"
  if printf '%s' "$("$BCW" scan --help 2>&1)" | grep -q -e '--timeout'; then
    # Скану отдаём половину бюджета: остаток (если скан закончился раньше) достанется check.
    STO="--timeout $(( (@DEADLINE@ + 1) / 2 ))"
  fi
fi
DNSM=@DNS@
[ -n "$EMB" ] && [ "$DNSM" = system ] && DNSM=auto
bcw_cleanup() {
  pkill -x nfqws2 2>/dev/null
  if ! systemctl is-active --quiet zapret 2>/dev/null; then
    nft list tables 2>/dev/null | grep -Ei 'zapret|blockcheck' | while read -r _ fam name; do
      nft delete table $fam $name 2>/dev/null
    done
  fi
}
bcw_dom() {
  [ -e "$STOP" ] && return 0
  [ -e "$SD/lock_$1" ] && return 0
  rm -f "$SKIP"
  echo "BCW_JOB|$1|$2"
  : > "$TD/e$3"; tail -n +1 -f "$TD/e$3" 2>/dev/null & TP=$!
  T0=$(date +%s)
  ( "$BCW" $EMB $PRG -w @W@ --auto scan -d "$2" -p @PROTOS@ --dns "$DNSM" $STO >"$TD/s$3.json" 2>>"$TD/e$3"
    if [ -s "$TD/s$3.json" ] && grep -Eq '"(args|strategy_args|cmd)"' "$TD/s$3.json"; then
      DLC=""
      if [ -n "$DL" ]; then
        REM=$(( @DEADLINE@ - ( $(date +%s) - T0 ) ))
        [ "$REM" -lt 1 ] && REM=1
        DLC="--deadline $REM"
      fi
      "$BCW" $SFL $PRG --auto check --from-file "$TD/s$3.json" -d "$2" --take @TAKE@ --passes @PASSES@ --dns "$DNSM" $DLC -o "$TD/o$3.json" 2>>"$TD/e$3"
    fi ) &
  PP=$!; KILLED=0; KT=0
  while kill -0 "$PP" 2>/dev/null; do
    if [ "$KILLED" = 0 ] && { [ -e "$STOP" ] || [ -e "$SKIP" ] || [ -e "$SD/lock_$1" ]; }; then
      KILLED=1; KT=0
      if [ -e "$STOP" ] || [ -e "$SD/lock_$1" ]; then echo "BCW_STOPPING"; else echo "BCW_SKIPPING"; fi
      pkill -TERM -f "[b]lockcheckw.* --auto $KP " 2>/dev/null
      kill -TERM "$PP" 2>/dev/null
    elif [ "$KILLED" = 1 ]; then
      KT=$((KT + 1))
      pkill -TERM -f "[b]lockcheckw.* --auto $KP " 2>/dev/null
      kill -TERM "$PP" 2>/dev/null
      if [ "$KT" -ge 10 ]; then
        pkill -KILL -f "[b]lockcheckw.* --auto $KP " 2>/dev/null
        kill -KILL "$PP" 2>/dev/null
      fi
    fi
    sleep 1
  done
  wait "$PP" 2>/dev/null
  [ "$KILLED" = 1 ] && pkill -KILL -f "[b]lockcheckw.* --auto $KP " 2>/dev/null
  sleep 1
  if [ -n "${TP:-}" ]; then kill "$TP" 2>/dev/null; TP=; fi
  [ "$KILLED" = 1 ] && bcw_cleanup
  rm -f "$SKIP"
  echo "BCW_JSON_BEGIN|$1|$2"; cat "$TD/o$3.json" 2>/dev/null; echo; echo "BCW_JSON_END"
}
"""


BC_LOOP = r"""
STOP=@STOP@
SKIP=@SKIP@
bc_cleanup() {
  pkill -x nfqws2 2>/dev/null
  if ! systemctl is-active --quiet zapret 2>/dev/null; then
    nft list tables 2>/dev/null | grep -Ei 'zapret|blockcheck' | while read -r _ fam name; do
      nft delete table $fam $name 2>/dev/null
    done
  fi
}
run_dom() {
  [ -e "$STOP" ] && return 0
  rm -f "$SKIP"
  echo "BC_DOMAIN|$1|$2"
  env BATCH=1 DOMAINS="$2" @BCENV@ sh "$ZDIR/blockcheck2.sh" 2>&1 &
  BP=$!
  while kill -0 "$BP" 2>/dev/null; do
    if [ -e "$STOP" ] || [ -e "$SKIP" ]; then
      if [ -e "$STOP" ]; then echo "BC_STOPPING"; else echo "BC_SKIPPING"; fi
      pkill -TERM -f '[b]lockcheck2.sh' 2>/dev/null
      kill -TERM "$BP" 2>/dev/null
      sleep 2
      pkill -KILL -f '[b]lockcheck2.sh' 2>/dev/null
      bc_cleanup
      break
    fi
    sleep 1
  done
  wait "$BP" 2>/dev/null
  rm -f "$SKIP"
  return 0
}
"""
