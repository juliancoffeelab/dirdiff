#include <string>
#include <vector>

class Counter : public Base {
 public:
  explicit Counter(int start) : value_(start) {
    reset();
  }

  int next() {
    value_ += 1;
    return value_;
  }

  int peek() const {
    return value_;
  }

 private:
  int value_;
};
