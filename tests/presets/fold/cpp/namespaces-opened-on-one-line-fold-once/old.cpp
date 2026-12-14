namespace app { namespace detail {

struct Point {
  int x;
  int y;
};

int Point::sum() const {
  return x + y;
}

}}  // namespace app::detail

int main() {
  return 0;
}
