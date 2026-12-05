/* 真里子版 gcc 1.42 風サンプル (XC ライブラリ使用) */
#include <stdio.h>
#include <DOSLIB.H>
#include <IOCSLIB.H>

#define MAX 10

struct packet {
    int size;
    char buf[0];
};
struct point { int x; int y; };
static struct point origin = { x: 3, y: 4 };

volatile int tick;
static far char *msg = "こんにちは X68000\r\n";

add(a, b)
int a;
int b;
{
    return a + b;
}

void tick_handler()
{
    __builtin_saveregs();
    tick++;
}

main(argc, argv)
int argc;
char **argv;
{
    char line[64];
    DOS_PRINT(msg);
    B_PRINT("B_PRINT ok\r\n");
    printf("add=%d origin=%d,%d argc=%d\n", add(2, 3),
           origin.x, origin.y, argc);
    if (argc > 1)
        strcpy(line, argv[1]);
    else
        strcpy(line, "default");
    printf("line=%s tick=%d\n", line, tick);
    return 0;
}
