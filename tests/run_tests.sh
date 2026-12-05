#!/bin/sh
# x68k-modernize の検証: 変換 -> elf2x68k でビルド -> run68x で実行
set -e
cd "$(dirname "$0")/.."
export PATH="$HOME/workspace/tools/m68k-xelf/bin:$PATH"
TMP=$(mktemp -d)

echo "== sample1 (真里子版 1.42 風, SJIS/CRLF/^Z) =="
./modernize.py tests/sample1_mariko.c -o "$TMP/sample1.c"
m68k-xelf-gcc -O2 -std=c17 -Wall -Wextra -o "$TMP/sample1.x" "$TMP/sample1.c"
echo "build OK"
"$HOME/workspace/tools/run68/run68x" "$TMP/sample1.x" hello > "$TMP/out.bin"
# 文字列の Shift_JIS バイト列 (こんにちは = 82 b1 82 f1 ...) が保存されているか
python3 - "$TMP/out.bin" <<'EOF'
import sys
data = open(sys.argv[1], "rb").read()
assert "こんにちは".encode("cp932") in data, "SJIS bytes lost!"
assert b"add=5 origin=3,4 argc=2" in data
assert b"line=hello" in data
print("run OK, SJIS bytes preserved")
EOF
# 割り込み関数が rte で終わるか
m68k-xelf-objdump -d "$TMP/sample1.x.elf" | grep -A8 '<tick_handler>:' | grep -q rte
echo "interrupt rte OK"

echo "== sample2 (2.6.3 / 2.95.2 風) =="
./modernize.py tests/sample2_gcc295.c -o "$TMP/sample2.c"
m68k-xelf-gcc -O2 -std=c17 -Wall -Wextra -c -o "$TMP/sample2.o" "$TMP/sample2.c"
echo "build OK"

echo "== common symbol (-fno-common 対策) =="
cp tests/common_a.c tests/common_b.c "$TMP/"
./modernize.py "$TMP/common_a.c" "$TMP/common_b.c" --in-place --fix-common
m68k-xelf-gcc -std=c17 -Wall -Wextra -c "$TMP/common_a.c" -o "$TMP/ca.o"
m68k-xelf-gcc -std=c17 -Wall -Wextra -c "$TMP/common_b.c" -o "$TMP/cb.o"
echo "build OK"

echo "ALL TESTS PASSED"
