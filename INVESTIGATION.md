# x68k-modernize

X68000 用 gcc で書かれた C ソースを、今時の C
(C17 + elf2x68k の gcc 13 系で `-Wall -Wextra` が通る形) へ変換するスクリプト。

```sh
./modernize.py old.c                  # 変換結果を標準出力へ (レポートは stderr)
./modernize.py old.c -o new.c
./modernize.py src/ --in-place        # .orig バックアップ付きで上書き
./modernize.py old.c --diff           # 差分表示
./modernize.py old.c --check          # 変換後に m68k-xelf-gcc で構文検査
./modernize.py a.c b.c --fix-common --report report.json
./modernize.py old.c --target vbcc   # vbcc 受け皿 (<dos.h>, __interrupt)
```

方針は「機械的に安全なものだけ自動変換し、全てレポートに残す。
意味が変わりうるものは TODO として明示して黙って壊さない」。

## 調査結果: X68000 の gcc はどれが主流だったか

司令官の記憶どおり、大きく2系統+中間が1つ。

| 系統 | ベース | 備考 |
|---|---|---|
| 真里子版 | gcc 1.42 | 吉野智興氏ら。HAS/HLK と組み合わせ、XC のライブラリか LIBC 1.1.32A を使う。バイナリの表示は "gcc version 1.30 Tool#2" だが中身は 1.42 系 |
| Charlie版 | gcc 2.6.3 | 68030 対応 (X680x0 GCC)。interrupt / pcr 予約語はこの世代で入った |
| gcc 2.95.2 移植 | gcc 2.95.2 | 2000年頃、KQ氏。G++/Objective-C も動いた。x68 拡張予約語を attribute へ移す作業が進んでいた |

つまり「gcc1.? と gcc2.9?」という記憶は正しく、実態は
**1.42 (真里子版) と 2.95.2、その間に 2.6.3 (Charlie版)**。

現代側の受け皿は elf2x68k (m68k-xelf-gcc 13.5 + libx68k)。
DOS/IOCS 呼び出しは `<x68k/dos.h>` `<x68k/iocs.h>` の
`_dos_print` / `_iocs_b_print` 形式になっている。

## 当時のソースの「方言」と変換内容

### 言語そのもの (C89 以前〜GNU 拡張)

- K&R 形式の関数定義、暗黙 int、空引数リスト `foo()`
  → プロトタイプ形式 / `int` 明記 / `(void)` に変換。
  (暗黙宣言・暗黙 int は C99 で廃止、gcc 14 以降はエラー)
- 暗黙宣言のまま使われる標準関数 → 対応ヘッダを自動追加。
  逆に `char *malloc();` のような旧式宣言は除去。
- 旧式指示子 `{ x: 1, [3] 4 }` → C99 形式 `{ .x = 1, [3] = 4 }`
- 長さ0の配列 `char buf[0];` → フレキシブル配列 `char buf[];`
- `gets()` → `fgets(buf, sizeof buf, stdin)` (ポインタ渡しの場合は要確認)
- `typeof` → `__typeof__` (`-std=c17` でも通る形)。
  文式 `({ ... })`、入れ子関数、case 範囲は GNU 拡張のまま残しレポート。
- 複数ファイルに重複する仮定義 (common symbol) →
  現代 gcc は `-fno-common` が既定でリンクエラーになるため検出し、
  `--fix-common` で2つ目以降を `extern` 化。

### X68000 gcc 独自の拡張 (ここが本丸)

- `__builtin_saveregs()` (真里子版〜)
  - 引数なし = 割り込み関数 → `__attribute__((interrupt))` に変換。
    現代 m68k gcc の interrupt 属性は使用レジスタ退避 + `rte` を生成する
    ことを実測確認済み。
  - 引数あり (フック/ジャンプ形式)、`NULL` (全退避・rts) は
    現代 gcc に等価物が無いので TODO 化して手作業に回す。
- `interrupt` / `__interrupt` / `__interrupt__` 予約語 (2.6.3〜)
  → `__attribute__((interrupt))` に変換。
- `pcr` / `__pcr` / `__pcr__` (PC 相対アクセス強制)
  → 除去するが、常駐・再配置コードでは意味が変わるため要確認として報告。
- `far` `near` `huge` `cdecl` `pascal` (+ `__` 付き)
  → `-fmsdos` で無視されていた予約語なので除去。
- `asm("...")` → `__asm__ volatile (...)` にするが、中身が HAS 構文
  (レジスタ名に `%` が無い、DOSCALL マクロ等) なら GAS 構文への
  書き換えが別途必要なので手作業として報告。

### ライブラリ・ヘッダの名前空間

旧名は3系統あり、全部 `_dos_*` / `_iocs_*` に寄せる
(対応表は libx68k のヘッダから生成した DOS 187件 + IOCS 246件):

- XC: `#include <DOSLIB.H>` `<IOCSLIB.H>`、`DOS_PRINT()`、`B_PRINT()`
- LIBC: `#include <dos.h>` `<iocs.h>`、`DOS_PRINT()`、`IOCS_B_PRINT()`
- LIBC 流の `__P((int, char *))` プロトタイプ → 通常形式に展開
- XC 固有ヘッダ (`graph.h` `mouse.h` `sprite.h` `music.h` `basic.h` 等) は
  現代側に等価物が無いので、そのまま残して手作業として報告。

### 文字コード

- Shift_JIS + CRLF + 末尾 ^Z を検出して UTF-8 / LF に変換。
- **文字列リテラル中の日本語は Shift_JIS バイト列を `\xNN` エスケープで保存する。**
  素直に UTF-8 化すると X68000 上の表示バイト列が変わって壊れるため。
  コメントだけ UTF-8 化する。`--strings keep` で無効化可能。
- 多バイト文字定数 `'あ'` は SJIS バイト値の整数定数に変換して報告。

## 検証

`tests/run_tests.sh` で以下を確認済み (2026-12-05):

- sample1 (真里子版風: SJIS/CRLF/^Z、K&R、far、saveregs、DOSLIB/IOCSLIB)
  → 変換 → elf2x68k で `-std=c17 -Wall -Wextra` ビルド成功 →
  run68x で実行し、出力の SJIS バイト列が保存されていること、
  割り込み関数が `rte` で終わることを確認。
- sample2 (2.95 風: pcr、interrupt 予約語、gets、asm、文式、旧式指示子)
  → 変換 → 同条件でコンパイル成功。
- common symbol の重複 → `--fix-common` で extern 化してビルド成功。

## 実物コーパスでの検証 (2026-12-05)

ネット上の実物として LIBC 1.1.32A のソースセット (libc32s.tgz,
1994-11-27, retropc.net X68000 LIBRARY) とヘッダ (libc32b.tgz) を取得し、
.c 454 + .h 95 ファイルに変換を通した。クラッシュなし。
レポート 1290 件 (info 1037 / warn 165 / manual 88)。

判明したこと・直したこと:

- LIBC 本体は既に ANSI プロトタイプ中心で K&R 定義はほぼ無い。
  DOS/IOCS ラッパは .s (HAS) 側にある。アプリ側ソースとは性格が違う。
- interrupt.h に実物の拡張マクロがあった:
  IJUMP(addr)=__builtin_saveregs(addr), IJUMP_RTE, IRTE, IRTS,
  PRAMREG/RETREG (register asm "extern"), SET_FRAME。
  マクロ定義内の拡張はマスクで見えなかったので、#define 行を
  別途走査して manual 報告するようにした。
- cdecl.h 経由で SX-Window 拡張予約語 __common / __remote /
  __relocate / __SXCALL と、判定マクロ __MARIKO_CC__ / __SX_GCC__ /
  __MSHORT__ (int 16bit) / int_ 型 / _ZEROARRAY / _EXTERN が
  実在することを確認。SX 予約語は除去+manual、判定マクロは warn 報告。
- バグ修正: assert.h 自身に #include <assert.h> を足して自己再帰に
  なっていた (同名ヘッダは追加しない)。sys/dos.h 等、既に DOS/IOCS
  ヘッダを引いているファイルへ <x68k/dos.h> を重ねて足さない。
- バグ修正: レジスタ変数宣言 `register int r asm ("d0");` を
  `__asm__ volatile` にしていた (volatile は付けられない)。
- 半角カナ文字定数 '､' 等は単バイト値 0xA4 に正しく変換された。
- 変換後の LIBC から ctype / string / stdlib / mbstring 等の
  代表ファイルを m68k-xelf-gcc -std=c17 -fsyntax-only
  (変換後ヘッダ使用) で確認、通った。

アプリ側の実物として Ko-Window ソースセット (WSRV.X v2.24+14+2,
Vector の kow142s.lzh) も通した (.c 329 + .h 51)。
こちらは純 K&R スタイルで、レポート 2143 件
(info 2051 / warn 64 / manual 28)。manual は HAS 構文 asm 26 件と
process.h 2 件、warn の大半は common symbol 重複 55 件。

- K&R 定義 1024 件を変換。型宣言を省略した引数は K&R の定義通り
  int として info 報告に格下げした (実物で 166 件あった)。
- バグ修正: ファイル先頭の #include 群が最初の関数の戻り値型に
  吸い込まれて改行が消えていた (clip.c で発見)。マスク済み
  トークンを型判定の境界にし、置換範囲内のコメントも失わない。
- バグ修正: K&R 宣言の直前のコメントで型解析が落ち、
  char 引数が int になっていた (readrc.c OpenRC)。
- バグ修正: "MgButton.h" のような自前ヘッダを小文字化していた。
  既知システムヘッダの <STDIO.H> 形式だけ正規化する。
- DOSLIB/IOCSLIB 経由の呼び出し 78 件を _dos_/_iocs_ に変換。
  変換後の clip.c / MgButtonSet.c / common.c は
  m68k-xelf-gcc -std=c17 -fsyntax-only 通過。
- register 変数 asm の初期化子付き形
  `register T *_A0 asm("a0") = &tbl[i];` も正しく変換された。

割り込み・ゲーム系も探した。結論として、当時のゲームは
ほぼアセンブラで、C の割り込みハンドラ実物は LIBC 内部と
常駐ツール系に集中している。

- LIBC 内の実使用: _iscopro.c の IRTE() (特権違反ベクタ)、
  _fncprof.c の IRTS()、_harderr.c の RETREG(value, d0)。
  マクロ呼び出し側も変換するようにした: IRTE() は
  __attribute__((interrupt)) 化、IRTS/IJUMP/IJUMP_RTE は
  manual、RETREG/PRAMREG はレジスタ変数宣言化+manual
  ('extern reg' セマンティクス喪失)、SET_FRAME は manual。
  interrupt.h / cdecl.h の include 自体も manual 報告。
- ゲーム実物: PRJ_SP (縦スクロールシューティング製作実験,
  mazone-ma3) の X68K/GCC68K/OLDVER を通した。
  doslib/iocslib + conio.h、サウンド再生部 PLAY.c は
  register asm + trap #15/#4 の asm 文だらけ (34 件) で、
  中身は GAS 互換寄りだが manual 報告のまま。
- Charlie 版の予約語一覧から DOSCALL も追加で除去+manual。

ついでに、頭にまとめた変数宣言のうち for 専用のものは
for (int i = ...) に畳むようにした (宣言が for の直前・単独宣言・アドレス取得なし・
ループ前後で未使用の場合だけ)。Ko-Window で 12 件、
LIBC で 4 件畳めた。

vbcc にも使える (--target vbcc)。差分はヘッダ名
(<x68k/dos.h> -> <dos.h>, <x68k/iocs.h> -> <iocs.h>) と
割り込み属性 (__attribute__((interrupt)) は vbcc が解さないので
__interrupt 予約語) の2点で、_dos_/_iocs_ 呼び出し名は共通。
sample1 を --target vbcc で変換し vc +x68kpdos でビルド、
run68x で実行確認済み (argc/標準入力まわりは PDClib 側の差異あり)。

未検証: ITA TOOLBOX (fish 等) のソースは作者が GitHub で
公開しているのを確認したが、取得物が実行リスク検査に
引っかかったため未処理。

## 限界 (正直な範囲)

- プリプロセッサで生成される宣言・定義は追えない。
- マクロの中の K&R 定義や拡張予約語は変換対象外。
- XC ライブラリ固有関数 (グラフィック・サウンド系) の置換は手作業。
- HAS 構文 asm の中身は変換しない。
- 変換は構文レベルのみで、意味の等価性は保証しない。
  レポートの warn / manual を必ず目視すること。

## 出典

- X68000の開発環境について (Qiita, yunkya2):
  https://qiita.com/yunkya2/items/a02d04e9157b1e797983
  (gcc 1.42〜2.95 の移植であること)
- X68k Programming Series #0 X680x0 Develop. & Libc II (1994):
  https://ia801207.us.archive.org/1/items/X68kProgrammingSeries0X680x0Develop.LibcII1994/X68kProgrammingSeries0X680x0Develop.LibcIi1994_text.pdf
  (interrupt / pcr / far 等の拡張予約語の仕様)
- X68k Programming Series #1 Programmer's Guide:
  https://archive.org/stream/X68kProgrammingSeries1X680x0Develop.ManualBooksVol.1ProgrammersGuide1994/X68kProgrammingSeries1X680x0Develop.ManualBooksVol.1ProgrammersGuide1994_djvu.txt
  (__builtin_saveregs の仕様)
- STUDIO KAMADA 掲示板過去ログ (Charlie版 2.6.3 / 2.95.2 の話):
  https://www.stdkmd.net/bbs/page4.htm
- PRJ_SP (mazone-ma3, X68K/GCC68K/OLDVER):
  https://github.com/mazone-ma3/PRJ_SP
- Ko-Window ソースセット (Vector):
  https://www.vector.co.jp/soft/x68/util/se027930.html
- LIBC 1.1.32A (retropc.net X68000 LIBRARY):
  http://retropc.net/x68000/software/develop/lib/libc1132a/
- NetBSD libdos/libiocs (PD libc 1.1.32 由来の DOS_/IOCS_ 名):
  https://www.tuhs.org/cgi-bin/utree.pl?file=NetBSD-5.0.2/sys/arch/x68k/stand/libiocs/iocs.h

## デモ: ひつじ百裂拳 (昔風ゲームを書いて変換する)

demo/hitsuji_old.c は真里子版風の昔の書き方 (SJIS+CRLF+^Z,
DOSLIB.H/IOCSLIB.H, K&R 定義, 暗黙 int, gets, far,
__builtin_saveregs, 旧式指示子, 長さ0配列) で書いた数当てゲーム。
変換結果が demo/hitsuji_new.c (elf2x68k) と
demo/hitsuji_vbcc.c (--target vbcc) で、どちらもビルドして
run68x で遊べることを確認済み。demo/hitsuji.x は elf2x68k 版。
