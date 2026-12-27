#!/bin/sh
# Makes a private certificate authority and one certificate per service, valid for a week.
set -eu
cd /certs
[ -f ca.crt ] && exit 0
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 7 \
  -subj "/CN=RattleDuck step 4" -addext "keyUsage=critical,keyCertSign" -keyout ca.key -out ca.pem
issue() { # name, subject alternative names
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$1" \
    -keyout "$1.key" -out "$1.csr"
  printf 'subjectAltName=%s\n' "$2" > "$1.ext"
  openssl x509 -req -in "$1.csr" -CA ca.pem -CAkey ca.key -CAcreateserial -days 7 \
    -extfile "$1.ext" -out "$1.crt"
}
issue proxy "DNS:proxy,DNS:localhost,IP:127.0.0.1,IP:$ADDRESS"
issue gateway DNS:gateway
issue api DNS:api
issue postgres DNS:postgres
chmod 600 ./*.key
chown 70:70 postgres.key # the postgres user in the alpine image
mv ca.pem ca.crt
