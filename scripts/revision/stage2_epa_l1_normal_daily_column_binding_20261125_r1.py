"""Bind only the original 44 L1 sample-LMMSE/Tikhonov daily coordinates.

This local pure correction is not connected to an execution consumer. The
failed three-block reader, its source and its sole intent remain unchanged.
"""
CASE = 'L1__full_training'
METHODS = ('sample_lmmse', 'tikhonov')
BUDGETS = (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63)
VIEWS = ('all_network', 'fixed_sentinel')


def bind_normal_l1_columns(ledger_rows):
    wanted = {(CASE, method, budget, view) for method in METHODS for budget in BUDGETS for view in VIEWS}
    result = {}
    for row in ledger_rows:
        key = tuple(row[:4])
        if key not in wanted:
            continue
        coordinate = (row[2], row[1], row[3])
        if (coordinate in result or row[4] != 'available' or type(row[5]) is not int
                or not 0 <= row[5] < 88):
            raise ValueError('required original L1 daily coordinate unavailable, repeated or invalid')
        result[coordinate] = row[5]
    expected = {(budget, method, view) for budget in BUDGETS for method in METHODS for view in VIEWS}
    if set(result) != expected or len(set(result.values())) != 44:
        raise ValueError('required original 44 L1 daily columns missing or reused')
    return result
