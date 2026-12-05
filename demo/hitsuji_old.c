/* ひつじ数当てゲーム (真里子版 gcc 1.42 風・昔の書き方) */
#include <stdio.h>
#include <DOSLIB.H>
#include <IOCSLIB.H>

#define MAX_TRY 7

struct score {
    char *name;
    int  point;
    char memo[0];
};

static struct score rank = { point: 100, name: "ひつじ" };
static long seed;
static int tick_count;

void tick_handler()
{
    __builtin_saveregs();
    tick_count++;
}

rnd(n)
int n;
{
    seed = seed * 1103515245L + 12345L;
    return (int)((seed >> 16) & 0x7fff) % n;
}

play_one()
{
    int answer, guess, i;
    char buf[64];
    char far *msg;

    answer = rnd(100) + 1;
    for (i = 1; i <= MAX_TRY; i++) {
        printf("%d回目: 1-100 の数を入れてね > ", i);
        if (gets(buf) == NULL)
            return 0;
        guess = atoi(buf);
        if (guess == answer) {
            msg = "あたり! ひつじは大喜びだ";
            DOS_PRINT(msg);
            printf(" (%d回で正解)\n", i);
            return MAX_TRY - i + 1;
        }
        if (guess < answer)
            DOS_PRINT("もっと大きいよ\r\n");
        else
            DOS_PRINT("もっと小さいよ\r\n");
    }
    printf("ざんねん、正解は %d でした\n", answer);
    return 0;
}

main()
{
    char buf[64];
    int total, games;

    seed = IOCS_TIMEGET();
    total = 0;
    games = 0;
    DOS_PRINT("=== ひつじ数当てゲーム ===\r\n");
    printf("王者 %s の記録は %d 点だよ\n", rank.name, rank.point);
    for (;;) {
        total += play_one();
        games++;
        printf("合計 %d 点 (%d ゲーム) もう一回? (y/n) > ",
               total, games);
        if (gets(buf) == NULL || buf[0] != 'y')
            break;
    }
    DOS_PRINT("またあそんでね\r\n");
    return 0;
}
