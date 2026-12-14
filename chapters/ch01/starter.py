from decimal import Decimal as D

def unexplained(opening, closing, drivers):
    return closing - opening - sum(drivers)

drivers = [D("-5"), D("2")]
assert unexplained(D("12"), D("9"), drivers) == 0
residual = unexplained(D("12"), D("8.6"), drivers)
assert residual == D("-0.4")
print(f"Unexplained change: {residual} million")
