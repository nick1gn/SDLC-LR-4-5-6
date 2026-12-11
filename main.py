
from fastapi import FastAPI, HTTPException

app = FastAPI()


def factorize(n: int):
    factors = []
    divisor = 2

    while divisor * divisor <= n:
        count = 0

        while n % divisor == 0:
            n //= divisor
            count += 1

        if count > 0:
            factors.append((divisor, count))

        divisor += 1

    if n > 1:
        factors.append((n, 1))

    return factors


@app.get("/factorize/{n}")
def get_factorization(n: int):
    if n < 1:
        raise HTTPException(
            status_code=400,
            detail="Число должно быть натуральным"
        )

    factors = factorize(n)

    if n == 1:
        result = "1 не является простым числом и не раскладывается на простые множители"
    elif len(factors) == 1 and factors[0][1] == 1:
        result = f"{n} — число является простым"
    else:
        parts = []

        for prime, power in factors:
            if power == 1:
                parts.append(str(prime))
            else:
                parts.append(f"{prime}^{power}")

        result = f"{n} = {' * '.join(parts)}"

    print(result)

    return {"number": n, "result": result}
