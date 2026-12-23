import solution
f = solution.parse_duration
def bad(text):
    try:
        f(text)
    except ValueError:
        return True
    return False
CASES = [("1h30m", 5400), ("2d 3h", 183600), ("45s", 45), ("90", 90), (" 10M ", 600), ("1d1h1m1s", 90061),
         ("0s", 0), ("3H 20m", 12000)]
BAD = ["", "   ", "5x", "h", "1.5h", "-5s", "1h2h", "10 minutes", "m5"]
