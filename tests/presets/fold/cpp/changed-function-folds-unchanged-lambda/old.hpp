template <typename T>
T& first(std::vector<T>& items) {
  return items.front();
}

inline int total(const std::vector<int>& items) {
  auto add = [](int left, int right) {
    int sum = left + right;
    return sum;
  };
  int result = 0;
  for (int item : items) {
    result = add(result, item);
  }
  return result;
}

enum class Mode {
  Fast,
  Slow,
};
