#!/bin/sh
# Заглушка blockcheck2.sh для интеграционных тестов BC_LOOP.
echo "ENV|BATCH=$BATCH|DOMAINS=$DOMAINS|IPVS=$IPVS|SCANLEVEL=$SCANLEVEL"
echo "!!!!! curl_test_https_tls12: working strategy found for ipv4 $DOMAINS : nfqws2 --payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld !!!!!"
if [ -n "$TEST_LOG" ]; then echo "blockcheck2 $DOMAINS" >> "$TEST_LOG"; fi
if [ "$DOMAINS" = "$TEST_TRIGGER_DOMAIN" ]; then
  if [ "$TEST_TRIGGER_KIND" = skip ]; then : > "$TEST_SD/skip"; else : > "$TEST_SD/stop"; fi
  i=0
  while [ "$i" -lt 100 ]; do sleep 0.05 2>/dev/null || sleep 1; i=$((i + 1)); done
fi
exit 0
