SPAWN = {
    "I": ("....", "IIII", "....", "...."),
    "J": ("J..", "JJJ", "..."),
    "L": ("..L", "LLL", "..."),
    "O": ("OO", "OO"),
    "S": (".SS", "SS.", "..."),
    "T": (".T.", "TTT", "..."),
    "Z": ("ZZ.", ".ZZ", "..."),
}
DIRECTIONS = {"CW": 1, "CCW": -1}


def states(grid):
    layouts = [grid]
    for _ in range(3):
        layouts.append(tuple("".join(column) for column in zip(*layouts[-1][::-1])))
    return layouts
