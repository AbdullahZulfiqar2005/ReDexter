#!/usr/bin/env bash
# Run from a clean full Git clone in a fresh private Colab CPU runtime.
set -eu
test -d /content && test ! -d /content/drive/MyDrive
test "$#" = 3 || { echo 'Usage: bash benchmarks/phase8/run.sh MANIFEST PIN OUTPUT' >&2; exit 2; }
manifest=$(realpath "$1")
out=$(realpath -m "$3")
[[ "$manifest" == /content/* && "$out" == /content/* && ! -e "$out" ]]
export REDEXTER_REVISION=f2aaaa9fd81381bb4b4b1db385c34111e6bf54a4
python3 -m benchmarks.phase8.trial "$manifest"
test "$(sha256sum "$manifest" | cut -d' ' -f1)" = "$2"
work=$(mktemp -d /content/phase8.XXXXXXXX)
git archive "$REDEXTER_REVISION" redexter benchmarks/__init__.py benchmarks/colab > "$work/frozen.tar"
tar -xf "$work/frozen.tar" -C "$work"
status=0
(cd "$work" && env -u PYTHONPATH python3 -u -m benchmarks.colab "$manifest" --setup --no-device --out "$out") || status=$?
python3 -m benchmarks.phase8.trial "$manifest" --report "$out/report.json" --pin "$2"
exit "$status"
