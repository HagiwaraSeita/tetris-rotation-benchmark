"""NES orientation table and the Sega / early Arika base layouts."""

# State 0 follows the benchmark's geometric orientation convention.
NES = {
    "I": ("..../..../IIII/....", "..I./..I./..I./..I."),
    "S": (".../.SS/SS.", ".S./.SS/..S"),
    "Z": (".../ZZ./.ZZ", "..Z/.ZZ/.Z."),
}
SEGA = {
    "I": ("..../IIII/..../....", "..I./..I./..I./..I."),
    "J": (".../J../JJJ", ".JJ/.J./.J.", ".../JJJ/..J", ".J./.J./JJ."),
    "L": (".../..L/LLL", ".L./.L./.LL", ".../LLL/L..", "LL./.L./.L."),
    "T": (".../.T./TTT", ".T./.TT/.T.", ".../TTT/.T.", ".T./TT./.T."),
    "S": (".../.SS/SS.", "S../SS./.S."),
    "Z": (".../ZZ./.ZZ", "..Z/.ZZ/.Z."),
}


def classic_layout(rule, piece, orientation, default):
    table = NES if rule == "nes" else SEGA
    layouts = table.get(piece)
    if layouts is None:
        return default
    return layouts[orientation % len(layouts)].split("/")
