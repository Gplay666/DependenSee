from dependensee.backends.pacman_cli import PacmanInfoParser

SAMPLE = """Name            : bash
Version         : 5.3.20-3
Description     : The GNU Bourne Again shell
Architecture    : x86_64
URL             : https://www.gnu.org/software/bash/
Licenses        : GPL-3.0-or-later
Groups          : None
Provides        : sh
Depends On      : readline  libreadline.so=8-64  glibc
                  ncurses
Optional Deps   : bash-completion: for tab completion [installed]
                  ble.sh: for interactive features
Required By     : None
Installed Size  : 8.50 MiB
Install Reason  : Explicitly installed
Installed From  : core

Name            : 7zip
Version         : 25.01-1
Description     : File archiver
Provides        : None
Depends On      : 7zip
Optional Deps   : None
Installed Size  : 0.00 B
Install Reason  : Installed as a dependency for another package
Installed From  : extra
"""


def test_parser_reads_fields_and_wrapped_lines():
    packages = PacmanInfoParser().parse(SAMPLE)
    bash = packages["bash"]

    assert bash.version == "5.3.20-3"
    assert bash.manual is True
    assert bash.repository == "core"
    assert bash.depends == [
        "readline",
        "libreadline.so=8-64",
        "glibc",
        "ncurses",
    ]
    assert bash.provides == ["sh"]
    assert bash.optdepends == [
        "bash-completion: for tab completion [installed]",
        "ble.sh: for interactive features",
    ]
    assert bash.size_bytes == int(8.5 * 1024 * 1024)


def test_parser_does_not_split_7zip():
    packages = PacmanInfoParser().parse(SAMPLE)
    assert packages["7zip"].depends == ["7zip"]
    assert packages["7zip"].manual is False
    assert packages["7zip"].size_bytes == 0


def test_parse_size():
    parser = PacmanInfoParser()

    assert parser.parse_size("1.00 GiB") == 1024 ** 3
    assert parser.parse_size("0.00 B") == 0
    assert parser.parse_size("None") == 0
