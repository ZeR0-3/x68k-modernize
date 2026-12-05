/* Charlie版 2.6.3 / gcc 2.95.2 風サンプル (LIBC 使用) */
#include <stdio.h>
#include <stdlib.h>
#include <iocs.h>

pcr int counter;
static int table[8] = { [0] 1, [3] 4 };

int old_decl();
char *malloc();

void __interrupt__ handler(void)
{
    counter++;
}

int compute(int x)
{
    int y = ({ typeof(x) t = x + 1; t * 2; });
    char buf[64];
    gets(buf);
    asm volatile ("nop");
    IOCS_B_PRINT(buf);
    return y + table[3] + old_decl();
}

int old_decl(void)
{
    return 42;
}
