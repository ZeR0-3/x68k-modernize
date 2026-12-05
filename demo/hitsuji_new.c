#include <stdlib.h>
/* ひつじ数当てゲーム (真里子版 gcc 1.42 風・昔の書き方) */
#include <stdio.h>
#include <x68k/dos.h>
#include <x68k/iocs.h>

#define MAX_TRY 7

struct score {
    char *name;
    int  point;
    char memo[];
};

static struct score rank = { .point = 100, .name = "\x82\xd0\x82\xc2\x82\xb6" };
static long seed;
static int tick_count;
__attribute__((interrupt)) void tick_handler(void)

{
    /* interrupt 化済み */
    tick_count++;
}
int rnd(int n)


{
    seed = seed * 1103515245L + 12345L;
    return (int)((seed >> 16) & 0x7fff) % n;
}
int play_one(void)

{
    int answer, guess, i;
    char buf[64];
    char  *msg;

    answer = rnd(100) + 1;
    for (i = 1; i <= MAX_TRY; i++) {
        printf("%d\x89\xf1\x96\xda: 1-100 \x82\xcc\x90\x94\x82\xf0\x93\xfc\x82\xea\x82\xc4\x82\xcb > ", i);
        if (fgets(buf, sizeof buf, stdin) == NULL)
            return 0;
        guess = atoi(buf);
        if (guess == answer) {
            msg = "\x82\xa0\x82\xbd\x82\xe8! \x82\xd0\x82\xc2\x82\xb6\x82\xcd\x91\xe5\x8a\xec\x82\xd1\x82\xbe";
            _dos_print(msg);
            printf(" (%d\x89\xf1\x82\xc5\x90\xb3\x89\xf0)\n", i);
            return MAX_TRY - i + 1;
        }
        if (guess < answer)
            _dos_print("\x82\xe0\x82\xc1\x82\xc6\x91\xe5\x82\xab\x82\xa2\x82\xe6\r\n");
        else
            _dos_print("\x82\xe0\x82\xc1\x82\xc6\x8f\xac\x82\xb3\x82\xa2\x82\xe6\r\n");
    }
    printf("\x82\xb4\x82\xf1\x82\xcb\x82\xf1\x81\x41\x90\xb3\x89\xf0\x82\xcd %d \x82\xc5\x82\xb5\x82\xbd\n", answer);
    return 0;
}
int main(void)

{
    char buf[64];
    int total, games;

    seed = _iocs_timeget();
    total = 0;
    games = 0;
    _dos_print("=== \x82\xd0\x82\xc2\x82\xb6\x90\x94\x93\x96\x82\xc4\x83\x51\x81\x5b\x83\x80 ===\r\n");
    printf("\x89\xa4\x8e\xd2 %s \x82\xcc\x8b\x4c\x98\x5e\x82\xcd %d \x93\x5f\x82\xbe\x82\xe6\n", rank.name, rank.point);
    for (;;) {
        total += play_one();
        games++;
        printf("\x8d\x87\x8c\x76 %d \x93\x5f (%d \x83\x51\x81\x5b\x83\x80) \x82\xe0\x82\xa4\x88\xea\x89\xf1? (y/n) > ",
               total, games);
        if (fgets(buf, sizeof buf, stdin) == NULL || buf[0] != 'y')
            break;
    }
    _dos_print("\x82\xdc\x82\xbd\x82\xa0\x82\xbb\x82\xf1\x82\xc5\x82\xcb\r\n");
    return 0;
}
