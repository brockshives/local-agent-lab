import solution
f = solution.merge_intervals
def bad(value):
    try:
        f(value)
    except ValueError:
        return True
    return False
try:
    _src = [(5, 7), (1, 3)]
    _out = f(_src)
except Exception as exc:
    _src, _out = None, repr(exc)
CASES = [([(1, 3), (2, 6), (8, 10)], [(1, 6), (8, 10)]), ([(1, 2), (2, 3)], [(1, 3)]), ([], []),
         ([(8, 10), (1, 3), (2, 6)], [(1, 6), (8, 10)]), ([(1, 10), (2, 3), (4, 5)], [(1, 10)]),
         ([(4, 4)], [(4, 4)]), ([(-3, -1), (-2, 0)], [(-3, 0)]), ([(1, 2), (5, 6)], [(1, 2), (5, 6)])]
BAD = [[(3, 1)]]
EXTRA = [("the input list to be left unchanged", _src == [(5, 7), (1, 3)]),
         ("merge_intervals([(5, 7), (1, 3)]) to return [(1, 3), (5, 7)]", _out == [(1, 3), (5, 7)])]
