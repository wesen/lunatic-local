#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
while ! test -e gb61-verify.rc;do sleep 2;done
test "$(cat gb61-verify.rc)" = 0
log=$(realpath gb61-verify.log)
(cd "$d";python3 09-check.py "$log")
revision=$1
sha=$2
bin=$(realpath cache61/target/release/lunatic-local)
echo "$sha  $bin" | sha256sum -c -
cd /home/manuel/data/lunatic-spark
old=$(cat revision)
test "$old" = c7f0b780403ebb36ecc27d2c6511b5119cceae0d
curl -qfs http://192.168.0.93:18672/v1/models | grep '"q4"'
test -z "$(ss -Htn state established '( sport = :18672 )')"
cp -p lunatic-local "lunatic-local.$old"
cp -p "$bin" lunatic-local.new
date -u
./switch.sh stop
rollback(){
    ./switch.sh stop
    cp -p "lunatic-local.$old" lunatic-local
    echo "$old" >revision
    ./switch.sh q4
}
trap rollback ERR
mv lunatic-local.new lunatic-local
echo "$revision" >revision
./switch.sh q4
trap - ERR
sha256sum lunatic-local
cat revision
date -u
