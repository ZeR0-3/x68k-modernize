# x68k-modernize

X68000 用 gcc（真里子版 gcc 1.42 / Charlie版 gcc 2.6.3 / gcc 2.95.2 移植）で
書かれた C ソースを、今時の C（C17）へ変換するスクリプト。

*Convert legacy X68000 GCC C sources (Mariko gcc 1.42, Charlie gcc 2.6.3,
gcc 2.95.2 port) to modern C17 for elf2x68k or vbcc.*

受け皿は2つ選べます。

- **elf2x68k**（既定）: m68k-xelf-gcc 13 系 + libx68k。`<x68k/dos.h>` 形式
- **vbcc**（`--target vbcc`）: 実機 Human68k 上でも動く C99 コンパイラ。`<dos.h>` 形式

方針は「機械的に安全なものだけ自動変換し、全てレポートに残す。
意味が変わりうるものは TODO として明示して黙って壊さない」。

## 使い方

```sh
./modernize.py old.c                  # 変換結果を標準出力へ (レポートは stderr)
./modernize.py old.c -o new.c
./modernize.py src/ --in-place        # .orig バックアップ付きで上書き
./modernize.py old.c --diff           # 差分表示
./modernize.py old.c --check          # 変換後に m68k-xelf-gcc で構文検査
./modernize.py a.c b.c --fix-common --report report.json
./modernize.py old.c --target vbcc   # vbcc 受け皿 (<dos.h>, __interrupt)
```

Python 3 のみで動作し、外部依存はありません。

## 変換内容

### 言語そのもの（C89 以前〜GNU 拡張）

- K&R 形式の関数定義 → プロトタイプ形式（型省略は K&R 仕様どおり int）
- 暗黙 int、空引数リスト `foo()` → `foo(void)`、`void main` → `int main`
- 旧式指示子 `{ x: 1, [3] 4 }` → C99 形式 `{ .x = 1, [3] = 4 }`
- 長さ 0 の配列 → フレキシブル配列メンバ
- `gets(buf)` → `fgets(buf, sizeof buf, stdin)`
- `typeof` → `__typeof__`、不足している標準ヘッダの自動追加
- ファイル間の仮定義の重複検出（`--fix-common` で extern 化）
- for 専用で直前に宣言された変数を `for (int i = ...)` に畳む

### 文字コード

- Shift_JIS / CRLF / 末尾 ^Z を検出して変換
- コメントは UTF-8 化するが、**文字列リテラル中の日本語は
  Shift_JIS バイトの `\xNN` エスケープで保存**し、表示バイト列を変えない

### X68000 固有

- `doslib.h` / `iocslib.h` / LIBC の `dos.h` / `iocs.h` を現代のヘッダへ
- `DOS_PRINT` → `_dos_print`、`IOCS_B_PRINT` → `_iocs_b_print` など
  DOS 187 + IOCS 246 = 433 名を変換（XC 流の裸の `B_PRINT` にも対応）
- `__builtin_saveregs()` / `interrupt` 予約語 / LIBC の `IRTE()` →
  `__attribute__((interrupt))`（vbcc では `__interrupt`）
- `pcr`、SX-Window 予約語（`__common` 等）、`far` / `near` 等は
  除去したうえで manual として報告
- HAS 形式のアセンブラ、XC ライブラリ固有ヘッダ等は変換せず manual 報告

## デモ: ひつじ百裂拳

`demo/hitsuji_old.c` は真里子版風の昔の書き方（SJIS+CRLF+^Z、
DOSLIB.H、K&R 定義、暗黙 int、gets、far、__builtin_saveregs、
旧式指示子、長さ0配列）で書いた数当てゲームです。
変換結果（`demo/hitsuji_new.c` / `demo/hitsuji_vbcc.c`）は
elf2x68k でも vbcc でもビルドでき、run68x で遊べることを確認済みです。

昔風に書いて、変換して、現代のコンパイラで動かす。これがひつじ百裂拳。

## 実物での検証

作者が公開している当時のソースで鍛えてあります。

| 対象 | 規模 | 結果 |
|---|---|---|
| LIBC 1.1.32A | .c 454 + .h 95 | クラッシュなし。代表ファイルが `-std=c17 -fsyntax-only` 通過 |
| Ko-Window（WSRV.X v2.24+14+2 ほか） | .c 329 + .h 51 | K&R 定義 1024 件変換。代表ファイルが構文検査通過 |
| PRJ_SP（シューティング実験、旧 gcc 版） | 20 ファイル | doslib/iocslib/conio.h 対応、asm は manual 報告 |

## 制限

- プリプロセッサで生成される宣言・定義は追跡できません
- マクロ定義の中の K&R 定義や拡張予約語は変換せず報告のみ
- XC ライブラリ固有関数の置き換えは手作業です
- HAS アセンブラ本文は変換しません
- 構文の変換であり、意味の等価性は保証しません。
  warn / manual の項目は目視確認してください

## ライセンス

MIT License（LICENSE ファイル参照）。

調査の経緯と詳細は INVESTIGATION.md にあります。
