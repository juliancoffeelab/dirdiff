#include <stdio.h>
#include <stdlib.h>

struct point {
  int x;
  int y;
};

static char *name_of(const struct point *p) {
  char *buffer = malloc(32);
  snprintf(buffer, 32, "%d,%d", p->x, p->y);
  return buffer;
}

int main(void) {
  struct point p = {1, 3};
  puts(name_of(&p));
  return 0;
}
