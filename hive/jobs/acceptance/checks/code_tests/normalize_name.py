import solution
f = solution.normalize_name
def bad(text):
    try:
        f(text)
    except ValueError:
        return True
    return False
CASES = [("  mcDONALD,  john  a. ", "John A. McDonald"), ("mary ANN o'neil", "Mary Ann O'Neil"),
         ("BLAIR, james kennedy", "James Kennedy Blair"), ("andrew mccrindle", "Andrew McCrindle"),
         ("O'HARA,   bridget", "Bridget O'Hara"), ("  hugh   WALLACE ", "Hugh Wallace"),
         ("MUIR, d. w.", "D. W. Muir")]
BAD = ["", "    "]
