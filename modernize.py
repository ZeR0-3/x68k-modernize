#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
x68k-modernize: X68000 用 gcc (真里子版 1.42 / Charlie版 2.6.3 / 2.95.2 系)
で書かれた C ソースを、今時の C (C17 + elf2x68k の gcc 13 系で
-Wall -Wextra が通る形) へ変換するスクリプト。

方針:
  * 機械的に安全に変換できるものだけ自動変換し、全てレポートに残す。
  * 意味が変わりうるもの (割り込みフック、pcr 変数、HAS 構文 asm、
    XC ライブラリ固有ヘッダ等) は TODO として明示し、黙って壊さない。
  * 文字列リテラル中の日本語は Shift_JIS バイト列を \\xNN エスケープで
    保存する (UTF-8 化すると X68000 上の表示が壊れるため)。
    コメントは UTF-8 化する。

使い方:
  modernize.py old.c                  # 変換結果を標準出力へ
  modernize.py old.c -o new.c
  modernize.py src/ --in-place        # .orig バックアップ付きで上書き
  modernize.py old.c --diff           # 差分表示
  modernize.py old.c --check          # 変換後に m68k-xelf-gcc で構文検査
  modernize.py a.c b.c --fix-common --report report.json
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

# ---------------------------------------------------------------------------
# elf2x68k (libx68k) の x68k/dos.h, x68k/iocs.h が提供する関数名。
# 旧名との対応:
#   DOS_PRINT   (XC doslib.h / LIBC dos.h)   -> _dos_print
#   IOCS_B_PRINT (LIBC iocs.h)               -> _iocs_b_print
#   B_PRINT     (XC iocslib.h)               -> _iocs_b_print
# ---------------------------------------------------------------------------
DOS_NAMES = "allclose bindno breakck bus_err c_cls_al c_cls_ed c_cls_st c_color c_curoff c_curon c_del c_down c_down_s c_era_al c_era_ed c_era_st c_fnkmod c_ins c_left c_locate c_print c_putc c_right c_up c_up_s c_width c_window change_pr chdir chgdrv chmod cinsns close cominp common_ck common_del common_fre common_lk common_rd common_wt comout consns coutsns create ctlabort curdir curdrv delete diskred diskred2 diskwrt diskwrt2 drvctrl drvxchg dskfre dup dup0 dup2 errabort exec2 execonly exfiles exit exit2 exnfiles fatchk fatchk2 fflush fflush_set fgetc fgets filedate files fnckeygt fnckeyst fputc fputs get_fcb_adr get_pr getassign getc getchar getdate getdpb getenv getpdb gets getss gettim2 gettime hendspic hendspio hendspip hendspir hendspmc hendspmo hendspmp hendspmr hendspsc hendspso hendspsp hendspsr indosflg inkey inpout intvcg intvcs ioctrldvctl ioctrldvgt ioctrlfdctl ioctrlfdgt ioctrlgt ioctrlis ioctrlos ioctrlrd ioctrlrh ioctrlrtset ioctrlst ioctrlwd ioctrlwh k_insmod k_keybit k_keyinp k_keysns k_sftsns keeppr keysns kflushgc kflushgp kflushgs kflushin kflushio kill_pr load loadexec loadonly lock makeassign maketmp malloc malloc0 malloc2 memcpy mfree mkdir move nameck namests newfile nfiles open open_pr os_patch pathchk print prnout prnsns pspset putchar rassign read rename retshell rmdir s_malloc s_malloc0 s_mfree s_process seek send_pr setblock setdate setenv setpdb settim2 settime sleep_pr super super_jsr suspend_pr time_pr unlock verify verifyg vernum wait write"
IOCS_NAMES = "a_joy abortjob abortrst adpcmain adpcmaot adpcminp adpcmlin adpcmlot adpcmmod adpcmout adpcmsns akconv alarmget alarmmod alarmset apage b_assign b_badfmt b_bpeek b_bpoke b_clr_al b_clr_ed b_clr_st b_color b_consol b_curdef b_curmod b_curoff b_curon b_curpat b_curpat1 b_del b_down b_down_s b_drvchk b_drvsns b_dskini b_eject b_era_al b_era_ed b_era_st b_format b_ins b_intvcs b_keyinp b_keysns b_left b_locate b_lpeek b_lpoke b_memset b_memstr b_print b_putc b_putmes b_read b_readdi b_readdl b_readid b_recali b_right b_scroll b_seek b_sftsns b_super b_up b_up_s b_verify b_wpeek b_wpoke b_write b_writed bgctrlgt bgctrlst bgscrlgt bgscrlst bgtextcl bgtextgt bgtextst bindatebcd bindateget bindateset bitsns bootinf box cache_md cache_st circle clipput contrast crtcras crtmod dakjob dateasc datebin datecnv dayasc defchr densns dmamode dmamov_a dmamov_l dmamove drawmode e_buf232c e_inp232c e_isns232c e_lof232c e_osns232c e_out232c e_pinp232c e_pset232c e_set232c e_ver232c fill fntget g_clr_on getgrm gpalet hanjob home hsvtorgb hsyncst init_prn inp232c iplerr isns232c jissft joyget key_init keydly keyrep ledctrl ledmod ledset line lof232c mpu_stat ms_curgt ms_curof ms_curon ms_curst ms_getdt ms_init ms_limit ms_offtm ms_ontm ms_patst ms_sel ms_sel2 ms_stat ontime opmintst opmset opmsns os_curof os_curon osns232c out232c outlpt outprn paint point prnintst pset putgrm rmacnv romver s_cmdout s_datain s_dataini s_dataout s_dataouti s_eject6mo1 s_format s_inquiry s_level s_modeselect s_modesense s_msgin s_msgout s_msgoutext s_pamedium s_phase s_read s_readcap s_readext s_readi s_reassign s_request s_reset s_rezerounit s_seek s_select s_selecta s_startstop s_stsin s_testunit s_verifyext s_write s_writeext scroll set232c setfntadr sftjis skey_mod skeyset snsprn sp_cgclr sp_defcg sp_gtpcg sp_init sp_off sp_on sp_reggt sp_regst spalet symbol tcolor textget textput tgusemd timeasc timebcd timebin timecnv timeget timerdst timeset tpalet tpalet2 trap15 tvctrl txbox txfill txline txrascpy txrev txxline txyline vdispst vpage vramget vramput window wipe"

DOS_SET = set(DOS_NAMES.split())
IOCS_SET = set(IOCS_NAMES.split())

# XC / LIBC 固有ヘッダの行き先。None は現代側に等価物なし (手作業)。
TARGET = "elf2x68k"   # convert_source で opts.target から設定


def dos_header():
    return "dos.h" if TARGET == "vbcc" else "x68k/dos.h"


def iocs_header():
    return "iocs.h" if TARGET == "vbcc" else "x68k/iocs.h"


def interrupt_attr():
    # vbcc は __attribute__((interrupt)) を解さず __interrupt 予約語
    return "__interrupt " if TARGET == "vbcc" \
        else "__attribute__((interrupt)) "


HEADER_MAP = {
    "doslib.h": "x68k/dos.h",
    "iocslib.h": "x68k/iocs.h",
    "dos.h": "x68k/dos.h",      # LIBC の dos.h (DOS_ 呼び出しがある場合のみ)
    "iocs.h": "x68k/iocs.h",    # LIBC の iocs.h (IOCS_ 呼び出しがある場合のみ)
    "varargs.h": "stdarg.h",
}
HEADER_MANUAL = {
    "basic.h", "basic0.h", "graph.h", "mouse.h", "sprite.h", "music.h",
    "music3.h", "stick.h", "image.h", "audio.h", "conio.h", "direct.h",
    "process.h", "jstring.h", "jfctype.h", "fctype.h", "class.h",
    "scsi.h", "doscall.mac", "iocscall.mac",
    "interrupt.h", "cdecl.h",
}

# 暗黙宣言のまま使われがちな標準ライブラリ関数 -> ヘッダ
LIBC_FUNCS = {}
for _hdr, _names in {
    "stdio.h": "printf fprintf sprintf snprintf vprintf puts putchar "
               "fputs fputc fopen fclose fread fwrite fgets gets scanf "
               "fscanf sscanf perror remove rename tmpfile setvbuf",
    "stdlib.h": "malloc calloc realloc free exit abort atoi atol atof "
                "strtol strtoul rand srand qsort bsearch abs labs "
                "getenv system atexit div ldiv",
    "string.h": "strcpy strncpy strcat strncat strcmp strncmp strlen "
                "strchr strrchr strstr strtok strdup memcpy memmove "
                "memset memcmp memchr strerror",
    "ctype.h": "isalpha isdigit isalnum isspace isupper islower "
               "toupper tolower isprint ispunct isxdigit",
    "math.h": "sin cos tan asin acos atan atan2 sinh cosh tanh exp log "
              "log10 pow sqrt ceil floor fabs fmod ldexp frexp modf",
    "time.h": "time clock localtime gmtime mktime strftime difftime",
    "assert.h": "assert",
}.items():
    for _n in _names.split():
        LIBC_FUNCS[_n] = _hdr

TYPE_WORDS = {
    "void", "char", "short", "int", "long", "float", "double", "signed",
    "unsigned", "const", "volatile", "struct", "union", "enum", "static",
    "extern", "register", "auto", "typedef", "inline", "_Bool",
}
KEYWORDS = TYPE_WORDS | {
    "if", "else", "while", "for", "do", "switch", "case", "default",
    "return", "sizeof", "goto", "break", "continue",
}

MSDOS_KEYWORDS = [
    "far", "__far", "__far__", "near", "__near", "__near__",
    "huge", "__huge", "__huge__", "cdecl", "__cdecl", "__cdecl__",
    "pascal", "__pascal", "__pascal__",
]
PCR_KEYWORDS = ["pcr", "__pcr", "__pcr__", "Pcr", "__Pcr", "__Pcr__"]
INTERRUPT_KEYWORDS = ["interrupt", "__interrupt", "__interrupt__"]


class Report:
    def __init__(self, filename):
        self.filename = filename
        self.items = []

    def add(self, kind, line, message, severity="info"):
        self.items.append({
            "file": self.filename, "line": line, "kind": kind,
            "severity": severity, "message": message,
        })

    def summary(self):
        counts = {}
        for it in self.items:
            counts[it["severity"]] = counts.get(it["severity"], 0) + 1
        return counts


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


# ---------------------------------------------------------------------------
# 1. 文字コード
# ---------------------------------------------------------------------------
def decode_source(data, report):
    if data.endswith(b"\x1a"):          # Human68k / MS-DOS の EOF マーク
        data = data.rstrip(b"\x1a")
        report.add("encoding", 1, "末尾の ^Z (EOF マーク) を除去")
    try:
        text = data.decode("utf-8")
        enc = "utf-8"
    except UnicodeDecodeError:
        text = data.decode("cp932", errors="replace")
        enc = "shift_jis"
        report.add("encoding", 1,
                   "Shift_JIS と判定し UTF-8 へ変換 (文字列はバイト保存)")
    if "\r\n" in text:
        text = text.replace("\r\n", "\n")
        report.add("encoding", 1, "CRLF を LF へ変換")
    return text.replace("\r", "\n"), enc


LITERAL_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.DOTALL)


def escape_nonascii_literals(text, report):
    """文字列/文字リテラル中の非 ASCII を Shift_JIS バイトの \\xNN にする。

    X68000 上で表示されるバイト列を変えないための措置。
    """
    def repl(m):
        lit = m.group(0)
        if all(ord(c) < 128 for c in lit):
            return lit
        quote, body = lit[0], lit[1:-1]
        if quote == "'":
            # 非ASCII文字定数: SJIS バイト列を整数値として保存
            raw = body.encode("cp932", errors="replace")
            val = int.from_bytes(raw, "big")
            report.add("literal", line_of(text, m.start()),
                       f"非ASCII文字定数 {lit} を 0x{val:X} に変換 "
                       "(値は処理系定義だったもの)", "warn")
            return f"0x{val:X}"
        out, i = [], 0
        while i < len(body):
            c = body[i]
            if c == "\\" and i + 1 < len(body):
                out.append(body[i:i + 2])
                i += 2
            elif ord(c) < 128:
                out.append(c)
                i += 1
            else:
                for b in c.encode("cp932", errors="replace"):
                    out.append(f"\\x{b:02x}")
                i += 1
                # 直後が16進数字だと \\xNN に食われるのでリテラルを分割
                if i < len(body) and body[i] in "0123456789abcdefABCDEF":
                    out.append('" "')
        report.add("literal", line_of(text, m.start()),
                   "文字列中の日本語を Shift_JIS バイトの \\xNN "
                   "エスケープで保存 (表示バイト列は不変)")
        return '"' + "".join(out) + '"'
    return LITERAL_RE.sub(repl, text)


# ---------------------------------------------------------------------------
# 2. マスキング: 文字列・コメント・プリプロセッサ行を退避する
# ---------------------------------------------------------------------------
MASK_RE = re.compile(
    r'"(?:\\.|[^"\\])*"'
    r"|\'(?:\\.|[^\'\\])*\'"
    r"|/\*.*?\*/"
    r"|//[^\n]*"
    r"|^[ \t]*#[^\n]*(?:\\\n[^\n]*)*",
    re.DOTALL | re.MULTILINE)


class Masker:
    def __init__(self):
        self.parts = []

    def mask(self, text):
        def repl(m):
            self.parts.append(m.group(0))
            nl = m.group(0).count("\n")
            # 行番号を保つため、潰した改行の数をプレースホルダに記録する
            return f" \x00{len(self.parts) - 1}:{nl}\x00 " + "\n" * nl
        return MASK_RE.sub(repl, text)

    def unmask(self, text):
        def repl(m):
            return self.parts[int(m.group(1))]
        def sub(m):
            return self.parts[int(m.group(1))]
        return re.sub(r" ?\x00(\d+):(\d+)\x00 ?\n{0,99}", sub, text) \
            if False else self._unmask(text)

    def _unmask(self, text):
        out, pos = [], 0
        for m in re.finditer(r" ?\x00(\d+):(\d+)\x00 ?", text):
            out.append(text[pos:m.start()])
            out.append(self.parts[int(m.group(1))])
            pos = m.end() + int(m.group(2))   # 記録した改行を食う
        out.append(text[pos:])
        return "".join(out)


def brace_spans(text):
    """最上位の { } スパンの (開始, 終了) 一覧。"""
    spans, depth, start = [], 0, None
    for i, c in enumerate(text):
        if c == "{":
            if depth == 0:
                start = i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0 and start is not None:
                spans.append((start, i))
                start = None
    return spans


def depth_at(text, pos):
    return text.count("{", 0, pos) - text.count("}", 0, pos)


# ---------------------------------------------------------------------------
# 3. ヘッダ変換 (プリプロセッサ行はマスク前に処理)
# ---------------------------------------------------------------------------
SYSTEM_HEADERS = set(
    "stdio.h stdlib.h string.h strings.h ctype.h math.h time.h assert.h "
    "errno.h limits.h float.h signal.h setjmp.h stdarg.h stddef.h "
    "ctype.h locale.h fcntl.h unistd.h doslib.h iocslib.h".split())


def convert_headers(text, report, opts):
    included = set()
    has_dos_call = bool(re.search(r"\bDOS_[A-Z0-9_]+\s*\(", text))
    has_iocs_call = bool(re.search(r"\bIOCS_[A-Z0-9_]+\s*\(", text))
    out = []
    for ln, line in enumerate(text.split("\n"), 1):
        m = re.match(r'^(\s*#\s*include\s*)[<"]([^>"]+)[>"]', line)
        if not m:
            out.append(line)
            continue
        raw = m.group(2)
        name = raw.replace("\\", "/").split("/")[-1].lower()
        if "\\" in raw:
            report.add("header", ln, f"include パスの \\ を / に変換: {raw}")
        if name in HEADER_MAP and (
                name not in ("dos.h", "iocs.h")
                or (name == "dos.h" and has_dos_call)
                or (name == "iocs.h" and has_iocs_call)):
            new = HEADER_MAP[name]
            if TARGET == "vbcc":
                new = {"x68k/dos.h": "dos.h",
                       "x68k/iocs.h": "iocs.h"}.get(new, new)
            included.add(new)
            report.add("header", ln, f"#include <{raw}> -> <{new}>")
            out.append(f"#include <{new}>")
        elif name in HEADER_MANUAL:
            included.add(name)
            report.add("header", ln,
                       f"#include <{raw}> は当時のライブラリ固有で現代側に"
                       "等価物なし。そのまま残すので手作業で置換が必要",
                       "manual")
            out.append(line)
        else:
            included.add(name)
            included.add(raw.replace("\\", "/").lower())
            # "MgButton.h" のような自前ヘッダは大文字小文字を保持する
            # (現代の FS は区別する)。<STDIO.H> 等の既知システム
            # ヘッダだけ小文字化する
            if raw != name and "/" not in raw and "<" in line.split('"')[0] \
                    and name in SYSTEM_HEADERS:
                report.add("header", ln,
                           f"#include <{raw}> の大文字小文字を正規化")
                out.append(f"#include <{name}>")
            else:
                out.append(line)
    return "\n".join(out), included


def scan_preprocessor_extensions(text, report):
    """マクロ定義の中の拡張はマスクで見えなくなるので先に拾う。"""
    for ln, line in enumerate(text.split("\n"), 1):
        if not re.match(r"^\s*#\s*define\b", line):
            continue
        if "__builtin_saveregs" in line:
            report.add("interrupt", ln,
                       "マクロ定義内の __builtin_saveregs "
                       "(IJUMP/IRTE/IRTS 系)。使用箇所ごとに手作業が必要",
                       "manual")
        elif re.search(r"\basm\s*\(", line):
            report.add("asm", ln,
                       "マクロ定義内の asm (PRAMREG/RETREG 系の"
                       "レジスタ変数マクロ等)。要目視確認", "manual")
    for pat, msg in [
        (r"\b__MARIKO_CC__\b|\bMARIKO_CC\b",
         "真里子版判定マクロ __MARIKO_CC__ あり。現代 gcc では未定義"),
        (r"\b__SX_GCC__\b|\b__LIBSXC__\b",
         "SX-Window 用 gcc 判定マクロあり。SX 固有コードの可能性"),
        (r"\b__MSHORT__\b",
         "__MSHORT__ (int 16bit モード) 判定あり。現代側は -mshort 相当だが"
         "ライブラリ境界の型幅に注意"),
        (r"\b__(?:common|remote|relocate|SXCALL)\b",
         "SX-Window 拡張予約語 __common/__remote/__relocate/__SXCALL あり。"
         "再配置セマンティクスが失われるので要手作業"),
    ]:
        for m in re.finditer(pat, text):
            if "SXCALL" in pat:
                # コード中のものは除去側で報告する。ここでは
                # プリプロセッサ行 (#define __common 等) だけ拾う
                line_start = text.rfind("\n", 0, m.start()) + 1
                if not text[line_start:m.start()].lstrip().startswith("#"):
                    continue
            sev = "manual" if "SXCALL" in pat else "warn"
            report.add("x68k-ext", line_of(text, m.start()), msg, sev)


# ---------------------------------------------------------------------------
# 4. 各種変換 (マスク済みテキストに対して)
# ---------------------------------------------------------------------------
def convert_p_macro(text, report):
    # LIBC 流の __P((int, char *)) -> (int, char *)
    def repl(m):
        report.add("proto", line_of(text, m.start()),
                   "__P((...)) を通常のプロトタイプに展開")
        return "(" + m.group(1) + ")"
    return re.sub(r"\b__P\s*\(\s*\((.*?)\)\s*\)", repl, text, flags=re.DOTALL)


def convert_call_names(text, report, included):
    """DOS_XXX / IOCS_XXX / (XC流) XXX の呼び出しを _dos_xxx / _iocs_xxx へ。"""
    bare_iocs = bool(included & {"x68k/iocs.h", "iocs.h"})

    def repl_dos(m):
        name = m.group(1).lower()
        if name in DOS_SET:
            report.add("call", line_of(text, m.start()),
                       f"DOS_{m.group(1)} -> _dos_{name}")
            return f"_dos_{name}("
        report.add("call", line_of(text, m.start()),
                   f"DOS_{m.group(1)} は libx68k に無い。未変換", "manual")
        return m.group(0)

    def repl_iocs(m):
        name = m.group(1).lower()
        if name in IOCS_SET:
            report.add("call", line_of(text, m.start()),
                       f"IOCS_{m.group(1)} -> _iocs_{name}")
            return f"_iocs_{name}("
        report.add("call", line_of(text, m.start()),
                   f"IOCS_{m.group(1)} は libx68k に無い。未変換", "manual")
        return m.group(0)

    text = re.sub(r"\bDOS_([A-Z0-9_]+)\s*\(", repl_dos, text)
    text = re.sub(r"\bIOCS_([A-Z0-9_]+)\s*\(", repl_iocs, text)
    if bare_iocs:
        def repl_bare(m):
            name = m.group(1).lower()
            if name in IOCS_SET:
                report.add("call", line_of(text, m.start()),
                           f"{m.group(1)} -> _iocs_{name} (XC iocslib 流)")
                return f"_iocs_{name}("
            return m.group(0)
        text = re.sub(r"\b([A-Z][A-Z0-9_]{2,})\s*\(", repl_bare, text)
    return text


def remove_keywords(text, report, keywords, kind, note, severity="warn"):
    """宣言位置にある拡張予約語だけを除去する (同名変数を壊さないため)。"""
    pat = re.compile(
        r"(?<=[\s\*\(,;{])(" + "|".join(map(re.escape, keywords)) +
        r")(?=\s+[\w\*]|\s*\()")
    def repl(m):
        report.add(kind, line_of(text, m.start()),
                   f"拡張予約語 {m.group(1)} を除去。{note}", severity)
        return ""
    return pat.sub(repl, text)


def extract_interrupt_keywords(text, report):
    """interrupt 系予約語を除去し、対象関数名の集合を返す。

    形式は2つ:  void __interrupt__ handler(void)
                interrupt void handler(void)
    """
    names = set()
    kw = r"(?:" + "|".join(INTERRUPT_KEYWORDS) + r")"
    typewords = r"(?:(?:" + "|".join(sorted(TYPE_WORDS)) + r")\s+)+"

    def repl_a(m):
        names.add(m.group(2))
        report.add("interrupt", line_of(text, m.start()),
                   f"interrupt 宣言の {m.group(2)} を "
                   "__attribute__((interrupt)) に変換")
        return f"{m.group(1).strip()} {m.group(2)}("

    def repl_b(m):
        if m.group(1) in TYPE_WORDS:
            return m.group(0)
        names.add(m.group(1))
        report.add("interrupt", line_of(text, m.start()),
                   f"interrupt 宣言の {m.group(1)} を "
                   "__attribute__((interrupt)) に変換")
        return f"{m.group(1)}("

    text = re.sub(r"\b" + kw + r"\b\s+(" + typewords + r")"
                  r"([A-Za-z_]\w*)\s*\(", repl_a, text)
    text = re.sub(r"\b" + kw + r"\b\s+([A-Za-z_]\w*)\s*\(",
                  repl_b, text)
    return text, names


def convert_saveregs(text, report, interrupt_names):
    """__builtin_saveregs() の処理。引数なし=割り込み関数化。"""
    spans = brace_spans(text)

    def enclosing_func(pos):
        for s, e in spans:
            if s < pos < e:
                head = text[max(0, s - 400):s]
                m = list(re.finditer(r"([A-Za-z_]\w*)\s*\([^()]*\)\s*$",
                                     head.rstrip()))
                # K&R 形式では ) と { の間に宣言が入るため緩く探す
                if not m:
                    m = list(re.finditer(
                        r"([A-Za-z_]\w*)\s*\((?:[^()]|\([^()]*\))*\)"
                        r"(?:[^;{}]*)?$", head.rstrip(), re.DOTALL))
                if m:
                    return m[-1].group(1)
        return None

    # 後ろから置換してオフセットを保つ。LIBC interrupt.h の
    # マクロ呼び出し IRTE/IRTS/IJUMP/IJUMP_RTE も同じ扱い
    starts = [(m.start(), m.group(1)) for m in re.finditer(
        r"\b(__builtin_saveregs|IRTE|IRTS|IJUMP_RTE|IJUMP)\s*\(", text)]
    for start, macro in reversed(starts):
        open_paren = text.index("(", start)
        depth = 0
        end = None
        for i in range(open_paren, len(text)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if end is None:
            continue
        arg = text[open_paren + 1:end - 1].strip()
        stmt_end = end
        if text[stmt_end:stmt_end + 1] == ";":
            stmt_end += 1
        ln = line_of(text, start)
        if macro in ("IRTS", "IJUMP", "IJUMP_RTE"):
            kind = {"IRTS": "全レジスタ退避・rts 復帰",
                    "IJUMP": "フック/ジャンプ形式",
                    "IJUMP_RTE": "rte へのジャンプ形式"}[macro]
            report.add("interrupt", ln,
                       f"{macro}({arg}) ({kind}) は現代 gcc に等価物なし。"
                       "除去したので要手作業", "manual")
            text = text[:start] + \
                f"/* TODO(x68k-modernize): {macro} 要手作業 */" + \
                text[stmt_end:]
        elif arg == "" or macro == "IRTE":
            fname = enclosing_func(start)
            if fname:
                interrupt_names.add(fname)
                report.add("interrupt", ln,
                           f"{macro}() を {fname} の "
                           "__attribute__((interrupt)) 化に変換")
            else:
                report.add("interrupt", ln,
                           f"{macro}() の所属関数を特定できず"
                           "除去のみ", "manual")
            text = text[:start] + "/* interrupt 化済み */" + text[stmt_end:]
        elif arg in ("NULL", "0", "(void *)0"):
            report.add("interrupt", ln,
                       "__builtin_saveregs(NULL) (全レジスタ退避・rts 復帰) "
                       "は現代 gcc に等価物なし。除去したので要手作業",
                       "manual")
            text = text[:start] + \
                "/* TODO(x68k-modernize): saveregs(NULL) 要手作業 */" + \
                text[stmt_end:]
        else:
            report.add("interrupt", ln,
                       f"__builtin_saveregs({arg}) (フック/ジャンプ形式) "
                       "は自動変換不可。除去したので要手作業", "manual")
            text = text[:start] + \
                "/* TODO(x68k-modernize): saveregs(引数あり) 要手作業 */" + \
                text[stmt_end:]
    return text


def convert_reg_macros(text, report):
    """interrupt.h の RETREG/PRAMREG/SET_FRAME マクロ呼び出し。"""
    def repl_reg(m):
        report.add("interrupt", line_of(text, m.start()),
                   f"{m.group(1)}({m.group(2)}, {m.group(3)}) をレジスタ変数"
                   "宣言に変換。元の 'extern reg' (呼び出し側割り当て) "
                   "セマンティクスは失われるので要確認", "manual")
        return f'register int {m.group(2)} __asm__ ("{m.group(3)}")'
    text = re.sub(r"\b(RETREG|PRAMREG)\s*\(\s*([A-Za-z_]\w*)\s*,"
                  r"\s*([A-Za-z0-9]+)\s*\)", repl_reg, text)

    def repl_frame(m):
        report.add("interrupt", line_of(text, m.start()),
                   f"SET_FRAME({m.group(1)}) は現代 gcc に等価物なし。"
                   "除去したので要手作業", "manual")
        return "/* TODO(x68k-modernize): SET_FRAME 要手作業 */"
    text = re.sub(r"\bSET_FRAME\s*\(\s*[A-Za-z0-9]+\s*\)",
                  repl_frame, text)
    return text


def parse_kr_decls(decls):
    """K&R 引数宣言 'int a; char *b, c;' -> {名前: 型文字列}"""
    decls = re.sub(r" ?\x00\d+:\d+\x00 ?", " ", decls)
    result = {}
    for stmt in decls.split(";"):
        stmt = stmt.strip()
        if not stmt:
            continue
        # 先頭の型部分と declarator 群を分ける
        m = re.match(r"^((?:[A-Za-z_]\w*\s+)+)(.+)$", stmt, re.DOTALL)
        if not m:
            continue
        base, rest = m.group(1).strip(), m.group(2)
        for decl in rest.split(","):
            decl = decl.strip()
            mm = re.match(r"^(\*+)?\s*([A-Za-z_]\w*)\s*(\[.*\])?$", decl)
            if mm:
                stars = mm.group(1) or ""
                arr = mm.group(3)
                if arr is not None:      # 配列引数はポインタ化
                    stars += "*"
                result[mm.group(2)] = (base + " " + stars).strip()
    return result


def convert_function_definitions(text, report, interrupt_names):
    """K&R 定義・暗黙 int・空引数リストを現代形へ。最上位の { } 単位で処理。"""
    spans = brace_spans(text)
    # 後ろから処理してオフセットを保つ
    for idx in range(len(spans) - 1, -1, -1):
        s, e = spans[idx]
        region_start = spans[idx - 1][1] + 1 if idx > 0 else 0
        region = text[region_start:s]
        if "=" in region.rsplit(";", 1)[-1] and "struct" not in region:
            pass  # 初期化子かどうかは下の照合で判定する
        # 関数ヘッダ: name(params) [K&R宣言; ...] {  の形を末尾から探す
        m = None
        for cand in re.finditer(
                r"([A-Za-z_]\w*)\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)"
                r"((?:[^;{}()]+;)*)\s*$", region, re.DOTALL):
            m = cand
        if not m or m.group(1) in KEYWORDS:
            continue
        name = m.group(1)
        params = m.group(2).strip()
        kr = m.group(3).strip()
        # 戻り値型 = 直前の ; } から関数名までの部分
        pre_start = max(region.rfind(";", 0, m.start()),
                        region.rfind("}", 0, m.start())) + 1
        # マスク済みトークン (プリプロセッサ行・コメント) は戻り値型に
        # 含めない。最後のトークンの後ろからを型とみなす
        # (Ko-Window clip.c: #include 群が型に吸い込まれて改行が消えた)
        for ph in re.compile(r" ?\x00\d+:(\d+)\x00 ?").finditer(
                region, pre_start, m.start()):
            # トークン後ろの記録改行は unmask が食うので型に含めない
            pre_start = ph.end() + int(ph.group(1))
        pre_raw = region[pre_start:m.start()]
        if "=" in pre_raw or "," in pre_raw:
            continue            # 初期化子や宣言リストの { であって関数でない
        pre = " ".join(pre_raw.split())
        if pre.split() and pre.split()[0] in ("struct", "union", "enum",
                                              "typedef"):
            continue
        head_start = region_start + pre_start
        ln = line_of(text, head_start)
        changed = False

        if not pre:
            pre = "int"
            changed = True
            report.add("kr", ln, f"{name}: 暗黙 int の戻り値型を int と明記")
        if name == "main" and pre in ("void", "static void"):
            pre = pre.replace("void", "int")
            changed = True
            report.add("kr", ln, "void main を int main に変換")

        if params == "":
            new_params = "void"
            changed = True
            report.add("kr", ln, f"{name}(): 空引数リストを (void) に変換")
        elif kr and all(re.fullmatch(r"[A-Za-z_]\w*", p.strip())
                        for p in params.split(",")):
            decls = parse_kr_decls(kr)
            parts = []
            for p in params.split(","):
                p = p.strip()
                if p in decls:
                    t = decls[p]
                    parts.append(f"{t} {p}" if not t.endswith("*")
                                 else f"{t}{p}")
                else:
                    parts.append(f"int {p}")
                    report.add("kr", ln,
                               f"{name}: 引数 {p} は型宣言なし "
                               "(K&R では int) なので int とした")
            new_params = ", ".join(parts)
            changed = True
            report.add("kr", ln,
                       f"{name}: K&R 形式の定義をプロトタイプ形式に変換")
        elif kr:
            report.add("kr", ln,
                       f"{name}: プロトタイプと K&R 宣言の混在。未変換",
                       "manual")
            continue
        else:
            new_params = " ".join(params.split())

        attr = ""
        if name in interrupt_names:
            attr = interrupt_attr()
            changed = True
        if not changed:
            continue
        # 置換範囲内のマスク済みトークン (宣言間のコメント等) を失わない
        saved = re.findall(r" ?\x00\d+:\d+\x00 ?", text[head_start:s])
        orig_nl = text[head_start:s].count("\n")
        # unmask はトークン後ろの記録改行数を食うので、その分改行を付ける
        new_header = "".join(
            tok.strip() + "\n" * int(tok.split(":")[1].split("\x00")[0])
            for tok in saved) + \
            f"\n{attr}{pre} {name}({new_params})\n" + \
            "\n" * max(0, orig_nl - 2 - len(saved))
        text = text[:head_start] + new_header + text[s:]
    return text


def convert_declarations(text, report):
    """最上位の旧式宣言: int foo(); / foo(); / int (*fp)(); / 既知 libc 宣言除去。"""
    out_lines = []
    depth = 0
    for ln, line in enumerate(text.split("\n"), 1):
        stripped = line.strip()
        if depth == 0:
            m = re.match(r"^([A-Za-z_][\w\s\*]*?)\b([A-Za-z_]\w*)\s*"
                         r"\(\s*\)\s*;$", stripped)
            if m and m.group(2) not in KEYWORDS:
                ret, name = " ".join(m.group(1).split()), m.group(2)
                if name in LIBC_FUNCS:
                    report.add("decl", ln,
                               f"標準関数 {name} の旧式宣言を除去 "
                               f"(<{LIBC_FUNCS[name]}> に任せる)")
                    continue
                if not ret:
                    ret = "int"
                    report.add("decl", ln,
                               f"{name}(): 暗黙 int 宣言を int {name}(void) に変換")
                else:
                    report.add("decl", ln,
                               f"{name}(): 空引数リストを (void) に変換")
                indent = line[:len(line) - len(line.lstrip())]
                out_lines.append(f"{indent}{ret} {name}(void);")
                depth += line.count("{") - line.count("}")
                continue
            m = re.match(r"^(.*\(\s*\*\s*[A-Za-z_]\w*\s*\))\s*\(\s*\)\s*;$",
                         stripped)
            if m:
                report.add("decl", ln,
                           "関数ポインタの空引数リストを (void) に変換")
                indent = line[:len(line) - len(line.lstrip())]
                out_lines.append(f"{indent}{m.group(1)}(void);")
                depth += line.count("{") - line.count("}")
                continue
        out_lines.append(line)
        depth += line.count("{") - line.count("}")
    return "\n".join(out_lines)


def convert_implicit_int_vars(text, report):
    pat = re.compile(
        r"(?m)^([ \t]*(?:static|extern|const|volatile|register)"
        r"(?:\s+(?:const|volatile))*)\s+([A-Za-z_]\w*)(\s*(?:;|=|\[))")
    def repl(m):
        if m.group(2) in TYPE_WORDS:
            return m.group(0)
        report.add("decl", line_of(text, m.start()),
                   f"暗黙 int 変数 {m.group(2)} に int を補完")
        return f"{m.group(1)} int {m.group(2)}{m.group(3)}"
    return pat.sub(repl, text)


def convert_zero_arrays(text, report):
    """struct メンバ等の char buf[0]; -> char buf[]; (添字 a[0] は対象外)"""
    pat = re.compile(
        r"(?m)^([ \t]*(?:[A-Za-z_]\w*\s+)+)(\*?\s*[A-Za-z_]\w*)\s*\[\s*0\s*\]"
        r"(\s*;)")
    def repl(m):
        report.add("decl", line_of(text, m.start()),
                   "長さ 0 の配列をフレキシブル配列メンバ [] に変換 "
                   "(末尾メンバでない場合は要確認)", "warn")
        return f"{m.group(1)}{m.group(2)}[]{m.group(3)}"
    return pat.sub(repl, text)


def convert_old_designators(text, report):
    """GNU 旧式の指示子 { x: 1, [3] 4 } -> { .x = 1, [3] = 4 }"""
    spans = []
    for m in re.finditer(r"=\s*\{", text):
        start = text.index("{", m.start())
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    spans.append((start, i))
                    break
    for s, e in reversed(spans):
        body = text[s:e]
        new = re.sub(r"([,{]\s*)([A-Za-z_]\w*)\s*:(?!:)",
                     r"\1.\2 =", body)
        new = re.sub(r"([,{]\s*\[\s*\d+\s*\])\s+(?![=,}\]])",
                     r"\1 = ", new)
        if new != body:
            report.add("init", line_of(text, s),
                       "旧式指示子 (field: / [n] value) を C99 形式に変換")
            text = text[:s] + new + text[e:]
    return text


def convert_gets(text, report):
    pat = re.compile(r"\bgets\s*\(\s*([A-Za-z_]\w*(?:\s*(?:\.|->)\s*"
                     r"[A-Za-z_]\w*)?)\s*\)")
    def repl(m):
        report.add("unsafe", line_of(text, m.start()),
                   f"gets({m.group(1)}) を fgets(..., sizeof, stdin) に変換 "
                   "(引数がポインタの場合は sizeof が誤るので要確認)", "warn")
        return f"fgets({m.group(1)}, sizeof {m.group(1)}, stdin)"
    return pat.sub(repl, text)


def convert_asm(text, report):
    def repl_reg(m):
        report.add("asm", line_of(text, m.start()),
                   "レジスタ変数宣言の asm を __asm__ に変換 "
                   "(割り込み関数内では退避されない点に注意)", "warn")
        return m.group(1) + "__asm__ ("
    text = re.sub(r"(\bregister\s+[^;{}]*?)\basm\s*\(", repl_reg, text)

    def repl(m):
        report.add("asm", line_of(text, m.start()),
                   "asm 文を __asm__ volatile に変換。中身が HAS 構文なら "
                   "GAS 構文への書き換えが別途必要", "manual")
        return "__asm__ volatile ("
    text = re.sub(r"\basm\s*(?:volatile\s*)?\(", repl, text)
    return text


def detect_gnu_extensions(text, report):
    checks = [
        (r"\(\s*\{", "文式 ({ ... }) は GNU 拡張 (gcc では可、C17 標準外)"),
        (r"\b__FUNCTION__\b|\b__PRETTY_FUNCTION__\b",
         "__FUNCTION__ 系は GNU 拡張"),
        (r"\balloca\s*\(", "alloca は非標準 (<alloca.h> が必要)"),
        (r"\bcase\s+[^:]+?\s*\.\.\.\s*[^:]+?:",
         "case 範囲指定は GNU 拡張"),
        (r"\b__GNUC__\b", "__GNUC__ による条件分岐あり (要目視確認)"),
        (r"\bva_alist\b", "varargs.h 形式の可変引数。要手作業"),
    ]
    for pat, msg in checks:
        for m in re.finditer(pat, text):
            sev = "manual" if "va_alist" in pat else "info"
            report.add("gnu-ext", line_of(text, m.start()), msg, sev)
    # 入れ子関数: 関数本体の中の関数定義らしきもの
    for s, e in brace_spans(text):
        body = text[s:e]
        for m in re.finditer(
                r"(?m)^[ \t]*(?:[A-Za-z_][\w\s\*]*?)\b([A-Za-z_]\w*)\s*"
                r"\([^()]*\)\s*\{", body):
            if m.group(1) not in KEYWORDS:
                report.add("gnu-ext", line_of(text, s + m.start()),
                           f"入れ子関数 {m.group(1)} の可能性 "
                           "(GNU 拡張、要目視確認)", "warn")


def add_missing_includes(text, report, included, filename=""):
    needed = []
    for name, hdr in LIBC_FUNCS.items():
        if hdr in included or hdr == os.path.basename(filename).lower():
            continue
        if re.search(r"\b" + name + r"\s*\(", text):
            # 自前定義がある場合は追加しない
            if re.search(r"(?m)^[A-Za-z_][\w\s\*]*\b" + name +
                         r"\s*\([^;]*\)\s*\{", text):
                continue
            if hdr not in needed:
                needed.append(hdr)
    if needed:
        for hdr in needed:
            report.add("header", 1,
                       f"暗黙宣言で使われている標準関数用に "
                       f"#include <{hdr}> を追加")
        text = "".join(f"#include <{h}>\n" for h in needed) + text
    return text


def tentative_definitions(text):
    """最上位の仮定義 (extern も初期化子も無い変数宣言) の名前一覧。"""
    names = []
    depth = 0
    for line in text.split("\n"):
        s = line.strip()
        if depth == 0:
            m = re.match(
                r"^(?!extern\b|typedef\b|static\b)"
                r"(?:[A-Za-z_]\w*\s+)+(\*?\s*[A-Za-z_]\w*)"
                r"\s*(?:\[[^\]]*\])?\s*;$", s)
            if m:
                name = m.group(1).replace("*", "").strip()
                if name not in KEYWORDS:
                    names.append(name)
        depth += line.count("{") - line.count("}")
    return names


# ---------------------------------------------------------------------------
# 5. ファイル単位の変換
# ---------------------------------------------------------------------------
def fold_for_declarations(text, report):
    """頭にまとめた変数宣言のうち for 専用のものを for (int i = ...) へ。

    保守的に: 単独宣言・初期化なし・アドレス取得なし・
    for の前後で使われていない場合だけ畳む。
    """
    decl_re = re.compile(
        r"(?m)^([ \t]*)((?:unsigned\s+|signed\s+)?"
        r"(?:int|long|short|char))\s+([A-Za-z_]\w*)\s*;[ \t]*\n")
    # 後ろから処理してオフセットを保つ
    for m in reversed(list(decl_re.finditer(text))):
        typ, name = " ".join(m.group(2).split()), m.group(3)
        # 所属関数 (最上位ブロック) を特定
        func = None
        for bs, be in brace_spans(text):
            if bs < m.start() < be:
                func = (bs, be)
                break
        if not func:
            continue
        body = text[func[0]:func[1]]
        if re.search(r"&\s*" + name + r"\b", body):
            continue
        fors = list(re.finditer(
            r"\bfor\s*\(\s*" + name + r"\s*=(?!=)", text))
        fors = [f for f in fors if func[0] < f.start() < func[1]
                and f.start() > m.end()]
        if len(fors) != 1:
            continue
        f = fors[0]
        header = text[f.start():text.index(";", f.start())]
        if "," in header:
            continue
        # 宣言が for の直前にあること (間は空白・コメントのみ)。
        # 離れているとマクロ経由の使用等が見えず危ない
        between = re.sub(r" ?\x00\d+:\d+\x00 ?", "", text[m.end():f.start()])
        if between.strip():
            continue
        # for ヘッダの終わりとループ本体の終わり
        depth, i = 0, text.index("(", f.start())
        while i < len(text):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        j = i + 1
        while j < len(text) and text[j] in " \t\n":
            j += 1
        if j < len(text) and text[j] == "{":
            depth, k = 0, j
            while k < len(text):
                if text[k] == "{":
                    depth += 1
                elif text[k] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            loop_end = k + 1
        else:
            semi = text.index(";", j)
            loop_end = semi + 1
        # ループの後で使われていないこと
        if re.search(r"\b" + name + r"\b", text[loop_end:func[1]]):
            continue
        report.add("style", line_of(text, m.start()),
                   f"{name} の宣言を for ({typ} {name} = ...) に畳んだ")
        # for 側を書き換えてから宣言行を消す (後ろから)
        text = text[:f.start()] + re.sub(
            r"(\bfor\s*\(\s*)" + name + r"(\s*=)",
            r"\g<1>" + typ + " " + name + r"\g<2>",
            text[f.start():f.end() + 8], count=1) + text[f.end() + 8:]
        text = text[:m.start()] + text[m.end():]
    return text


def convert_source(data, filename, opts):
    global TARGET
    TARGET = getattr(opts, "target", "elf2x68k")
    report = Report(filename)
    text, _enc = decode_source(data, report)
    if opts.strings == "escape":
        text = escape_nonascii_literals(text, report)
    text, included = convert_headers(text, report, opts)
    scan_preprocessor_extensions(text, report)

    masker = Masker()
    text = masker.mask(text)

    text = convert_p_macro(text, report)
    text = convert_call_names(text, report, included)
    text = remove_keywords(
        text, report, MSDOS_KEYWORDS, "msdos",
        "-fmsdos で無視されていた予約語")
    text = remove_keywords(
        text, report, ["DOSCALL", "__DOSCALL"],
        "x68k-ext", "DOSCALL 宣言用予約語。呼び出し規約が失われる",
        "manual")
    text = remove_keywords(
        text, report, ["__common", "__remote", "__relocate", "__SXCALL"],
        "x68k-ext", "SX-Window 拡張予約語。再配置セマンティクスは失われる",
        "manual")
    text = remove_keywords(
        text, report, PCR_KEYWORDS, "pcr",
        "PC 相対アクセス強制は失われる。常駐/再配置コードでは"
        "意味が変わるので要確認", "manual")
    text, interrupt_names = extract_interrupt_keywords(text, report)
    text = convert_saveregs(text, report, interrupt_names)
    text = convert_reg_macros(text, report)
    text = convert_function_definitions(text, report, interrupt_names)
    text = fold_for_declarations(text, report)
    # interrupt 宣言だけあって定義が別形式だった場合の属性付与
    for name in interrupt_names:
        if not re.search(r"(?:__attribute__\(\(interrupt\)\)|"
                         r"__interrupt)[^;{]*\b" + name + r"\s*\(",
                         text):
            text, n = re.subn(
                r"(?m)^([A-Za-z_][\w\s\*]*\b" + name + r"\s*\()",
                interrupt_attr() + r"\1", text, count=1)
            if n:
                report.add("interrupt", 1,
                           f"{name} の宣言/定義に interrupt 属性を付与")
    text = convert_declarations(text, report)
    text = convert_implicit_int_vars(text, report)
    text = convert_zero_arrays(text, report)
    text = convert_old_designators(text, report)
    text = convert_gets(text, report)
    def _typeof(m):
        report.add("gnu-ext", line_of(text, m.start()),
                   "typeof を __typeof__ に変換 (-std=c17 でも通る形)")
        return "__typeof__ ("
    text = re.sub(r"\btypeof\s*\(", _typeof, text)
    text = convert_asm(text, report)
    detect_gnu_extensions(text, report)

    text = masker.unmask(text)
    text = add_missing_includes(text, report, included, filename)
    # DOS/IOCS 呼び出しがあるのにヘッダが無い場合
    base = os.path.basename(filename).lower()
    for prefix, hdr in (("_dos_", dos_header()),
                        ("_iocs_", iocs_header())):
        already = hdr in included or f"#include <{hdr}>" in text or \
            base in ("dos.h", "iocs.h", "doslib.h", "iocslib.h") or \
            bool(included & {"sys/dos.h", "sys/iocs.h", "doslib.h",
                             "iocslib.h"})
        if prefix in text and not already:
            report.add("header", 1, f"#include <{hdr}> を追加")
            text = f"#include <{hdr}>\n" + text
    if not text.endswith("\n"):
        text += "\n"
    return text, report


# ---------------------------------------------------------------------------
# 6. CLI
# ---------------------------------------------------------------------------
def collect_files(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _dirs, names in os.walk(p):
                for n in sorted(names):
                    if n.lower().endswith((".c", ".h")):
                        files.append(os.path.join(root, n))
        else:
            files.append(p)
    return files


def run_check(converted, filename, opts):
    cc = shutil.which("m68k-xelf-gcc") or os.path.expanduser(
        "~/workspace/tools/m68k-xelf/bin/m68k-xelf-gcc")
    if not os.path.exists(cc):
        cc = shutil.which("gcc") or "gcc"
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, os.path.basename(filename))
        with open(src, "w", encoding="utf-8") as f:
            f.write(converted)
        cmd = [cc, "-std=c17", "-Wall", "-Wextra", "-fsyntax-only", src]
        r = subprocess.run(cmd, capture_output=True, text=True)
        return cc, r


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="X68000 gcc 時代の C ソースを現代 C へ変換する")
    ap.add_argument("paths", nargs="+", help="入力ファイルまたはディレクトリ")
    ap.add_argument("-o", "--output", help="出力ファイル (入力1つの場合)")
    ap.add_argument("--in-place", action="store_true",
                    help=".orig バックアップを作って上書き")
    ap.add_argument("--diff", action="store_true", help="差分を表示")
    ap.add_argument("--check", action="store_true",
                    help="変換後に m68k-xelf-gcc -std=c17 -Wall -Wextra "
                         "-fsyntax-only で検査")
    ap.add_argument("--report", help="レポート JSON の出力先")
    ap.add_argument("--fix-common", action="store_true",
                    help="複数ファイルに重複する仮定義を extern 化 "
                         "(現代 gcc の -fno-common 対策)")
    ap.add_argument("--target", choices=("elf2x68k", "vbcc"),
                    default="elf2x68k",
                    help="受け皿: elf2x68k (既定, <x68k/dos.h>) / "
                         "vbcc (<dos.h>, __interrupt 予約語)")
    ap.add_argument("--strings", choices=("escape", "keep"),
                    default="escape",
                    help="文字列中の日本語: escape=SJISバイト保存 (既定), "
                         "keep=UTF-8 のまま")
    opts = ap.parse_args(argv)

    files = collect_files(opts.paths)
    results = {}       # path -> (converted, report)
    for path in files:
        with open(path, "rb") as f:
            data = f.read()
        results[path] = convert_source(data, path, opts)

    # 仮定義の重複チェック (-fno-common 対策)
    seen = {}
    for path in files:
        for name in tentative_definitions(results[path][0]):
            seen.setdefault(name, []).append(path)
    for name, where in seen.items():
        if len(where) > 1:
            for path in where:
                results[path][1].add(
                    "common", 1,
                    f"仮定義 {name} が複数ファイルに存在 {where}。"
                    "現代 gcc (-fno-common) ではリンクエラーになる",
                    "warn")
            if opts.fix_common:
                for path in where[1:]:
                    text, rep = results[path]
                    text = re.sub(
                        r"(?m)^((?:[A-Za-z_]\w*\s+)+(\*?\s*" + name +
                        r")\s*(?:\[[^\]]*\])?\s*;)",
                        r"extern \1", text, count=1)
                    rep.add("common", 1,
                            f"仮定義 {name} を extern 宣言に変換")
                    results[path] = (text, rep)

    all_items = []
    exit_code = 0
    for path in files:
        converted, report = results[path]
        all_items.extend(report.items)
        for it in report.items:
            print(f"{path}:{it['line']}: [{it['severity']}] "
                  f"{it['message']}", file=sys.stderr)
        if opts.diff:
            with open(path, "rb") as f:
                orig, _ = decode_source(f.read(), Report(path))
            sys.stdout.writelines(difflib.unified_diff(
                orig.splitlines(keepends=True),
                converted.splitlines(keepends=True),
                fromfile=path, tofile=path + " (modernized)"))
        elif opts.in_place:
            shutil.copy2(path, path + ".orig")
            with open(path, "w", encoding="utf-8") as f:
                f.write(converted)
        elif opts.output:
            with open(opts.output, "w", encoding="utf-8") as f:
                f.write(converted)
        elif len(files) == 1 and not opts.check:
            sys.stdout.write(converted)
        if opts.check:
            cc, r = run_check(converted, path, opts)
            status = "OK" if r.returncode == 0 else "NG"
            print(f"[check] {path}: {status} ({os.path.basename(cc)} "
                  f"-std=c17 -Wall -Wextra)", file=sys.stderr)
            if r.stderr:
                print(r.stderr, file=sys.stderr)
            if r.returncode != 0:
                exit_code = 1
        manual = report.summary().get("manual", 0)
        if manual:
            print(f"[summary] {path}: 手作業が必要な箇所 {manual} 件",
                  file=sys.stderr)

    if opts.report:
        with open(opts.report, "w", encoding="utf-8") as f:
            json.dump(all_items, f, ensure_ascii=False, indent=2)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
