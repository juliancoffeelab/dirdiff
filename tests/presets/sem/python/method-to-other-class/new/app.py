class Cart:
    pass


class Receipt:
    def header(self):
        return "Receipt"

    def total(self, prices):
        return sum(prices)
