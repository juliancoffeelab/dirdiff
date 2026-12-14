enum color {
  RED,
  GREEN,
  BLUE,
};

static const int primes[] = {
  2,
  3,
  5,
  7,
};

int count(void) {
  return sizeof(primes) / sizeof(primes[0]);
}
