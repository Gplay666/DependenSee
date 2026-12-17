from dependensee.backends.rpm_backend import DnfHistoryReader, RpmQueryParser
from dependensee.versions import compare_rpm_versions

METADATA = "\n".join(
    [
        "PKG\tbash\t(none)\t5.2.26\t1.fc39\t8000000\tGPL-3.0-or-later\t"
        "https://www.gnu.org/software/bash/\tSystem Environment/Shells\t"
        "Fedora Project\tThe GNU Bourne Again shell",
        "PKG\tglibc\t(none)\t2.38\t10.fc39\t60000000\tLGPLv2+\t"
        "https://www.gnu.org/software/libc/\tSystem Environment/Libraries\t"
        "Fedora Project\tGNU libc",
        "PKG\tapp\t1\t2.0\t3.fc39\t1000000\tMIT\thttps://example.org\t"
        "Applications/System\tFedora Project\tDemo application",
        "PKG\tkernel-core\t(none)\t6.8.1\t200.fc39\t100000000\tGPLv2\t"
        "https://kernel.org\tSystem Environment/Kernel\tFedora Project\tKernel",
        "PKG\tkernel-core\t(none)\t6.9.1\t200.fc39\t110000000\tGPLv2\t"
        "https://kernel.org\tSystem Environment/Kernel\tFedora Project\tKernel",
    ]
)

RELATIONS = "\n".join(
    [
        "PKG\tbash",
        "REQ\tbash\t=\t5.2.26",
        "REQ\trpmlib(PayloadIsZstd)\t<=\t5.4.18",
        "REQ\t/sbin/ldconfig\t\t",
        "PKG\tglibc",
        "REQ\tbash\t>=\t4.0",
        "PKG\tapp",
        "REQ\tglibc\t>=\t2.34",
        "REQ\tbash\t\t",
        "REQ\t/usr/bin/env\t\t",
        "REC\thelper",
        "SUG\tdocs",
        "PKG\tkernel-core",
    ]
)

PROVIDES = "\n".join(
    [
        "PKG\tbash",
        "PROV\tbash\t=\t5.2.26",
        "PROV\t/bin/sh\t\t",
        "PKG\tglibc",
        "PROV\tglibc\t=\t2.38",
        "PROV\tlibc.so.6()(64bit)\t\t",
        "PKG\tapp",
        "PROV\tapp\t=\t2.0-3.fc39",
        "PKG\tkernel-core",
    ]
)


def test_rpm_parser_reads_packages_and_relations():
    packages, warnings, dropped = RpmQueryParser().parse(
        METADATA,
        RELATIONS,
        PROVIDES,
        manual={"bash", "app"},
    )

    assert set(packages) == {"bash", "glibc", "app", "kernel-core"}
    assert warnings and "kernel-core" in warnings[0]
    assert dropped == 2

    bash = packages["bash"]
    assert bash.version == "5.2.26-1.fc39"
    assert bash.manual is True
    assert bash.depends == []
    assert bash.provides == ["bash = 5.2.26", "/bin/sh"]
    assert bash.repository == "Fedora Project"

    glibc = packages["glibc"]
    assert glibc.manual is False
    assert glibc.depends == ["bash >= 4.0"]
    assert glibc.depends[0] != "rpmlib(PayloadIsZstd) <= 5.4.18"

    app = packages["app"]
    assert app.version == "1:2.0-3.fc39"
    assert app.depends == ["glibc >= 2.34", "bash"]
    assert app.optdepends == ["helper", "docs"]
    assert app.provides == ["app = 2.0-3.fc39"]
    assert app.size_bytes == 1_000_000

    kernel = packages["kernel-core"]
    assert kernel.version == "6.9.1-200.fc39"
    assert kernel.size_bytes == 210_000_000


def test_rpm_parser_can_treat_all_packages_as_manual():
    packages, _, _ = RpmQueryParser().parse(METADATA, RELATIONS, PROVIDES, manual=None)
    assert all(package.manual for package in packages.values())


def test_dnf_history_replay():
    rows = [
        (1, 1, 2, "bash", "x86_64", 0, "5.2.26", "1.fc39"),
        (1, 1, 1, "glibc", "x86_64", 0, "2.38", "10.fc39"),
        (2, 1, 1, "app", "x86_64", 0, "2.0", "1.fc39"),
        (3, 8, 1, "app", "x86_64", 0, "2.0", "1.fc39"),
        (4, 1, 2, "custom", "x86_64", 0, "1.0", "1.fc39"),
        (5, 11, 2, "glibc", "x86_64", 0, "2.38", "10.fc39"),
    ]

    present = DnfHistoryReader().replay(rows)

    assert set(present) == {
        ("bash", "x86_64", "0", "5.2.26", "1.fc39"),
        ("glibc", "x86_64", "0", "2.38", "10.fc39"),
        ("custom", "x86_64", "0", "1.0", "1.fc39"),
    }
    assert DnfHistoryReader().manual_packages(
        present,
        {"bash", "glibc", "custom"},
    ) == {"bash", "glibc", "custom"}


def test_dnf_history_upgrade_keeps_new_version():
    rows = [
        (1, 1, 2, "bash", "x86_64", 0, "5.1", "1.fc39"),
        (2, 6, 2, "bash", "x86_64", 0, "5.2", "1.fc39"),
        (2, 7, 2, "bash", "x86_64", 0, "5.1", "1.fc39"),
    ]

    present = DnfHistoryReader().replay(rows)

    assert set(present) == {("bash", "x86_64", "0", "5.2", "1.fc39")}


def test_dnf_history_treats_unknown_packages_as_manual():
    rows = [(1, 1, 1, "glibc", "x86_64", 0, "2.38", "10.fc39")]

    present = DnfHistoryReader().replay(rows)

    assert DnfHistoryReader().manual_packages(
        present,
        {"glibc", "installed-by-rpm"},
    ) == {"installed-by-rpm"}


def test_dnf_history_reinstall_keeps_package():
    rows = [
        (1, 1, 2, "bash", "x86_64", 0, "5.2.26", "1.fc39"),
        (2, 9, 2, "bash", "x86_64", 0, "5.2.26", "1.fc39"),
        (2, 10, 2, "bash", "x86_64", 0, "5.2.26", "1.fc39"),
    ]

    present = DnfHistoryReader().replay(rows)

    assert set(present) == {("bash", "x86_64", "0", "5.2.26", "1.fc39")}


def test_dnf_history_reads_libdnf_database(monkeypatch, tmp_path):
    import sqlite3

    import dependensee.backends.rpm_backend as module

    path = tmp_path / "history.sqlite"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE trans (id INTEGER PRIMARY KEY, state INTEGER NOT NULL);
        CREATE TABLE item (id INTEGER PRIMARY KEY, item_type INTEGER NOT NULL);
        CREATE TABLE trans_item (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trans_id INTEGER,
            item_id INTEGER,
            repo_id INTEGER,
            action INTEGER NOT NULL,
            reason INTEGER NOT NULL,
            state INTEGER NOT NULL
        );
        CREATE TABLE rpm (
            item_id INTEGER UNIQUE NOT NULL,
            name TEXT NOT NULL,
            epoch INTEGER NOT NULL,
            version TEXT NOT NULL,
            release TEXT NOT NULL,
            arch TEXT NOT NULL
        );
        INSERT INTO trans VALUES (1, 1);
        INSERT INTO trans VALUES (2, 1);
        INSERT INTO item VALUES (1, 1);
        INSERT INTO item VALUES (2, 1);
        INSERT INTO item VALUES (3, 1);
        INSERT INTO rpm VALUES (1, 'bash', 0, '5.2.26', '1.fc39', 'x86_64');
        INSERT INTO rpm VALUES (2, 'glibc', 0, '2.38', '10.fc39', 'x86_64');
        INSERT INTO rpm VALUES (3, 'app', 0, '2.0', '1.fc39', 'x86_64');
        INSERT INTO trans_item
            (trans_id, item_id, repo_id, action, reason, state)
        VALUES (1, 1, NULL, 1, 2, 1);
        INSERT INTO trans_item
            (trans_id, item_id, repo_id, action, reason, state)
        VALUES (1, 2, NULL, 1, 1, 1);
        INSERT INTO trans_item
            (trans_id, item_id, repo_id, action, reason, state)
        VALUES (2, 3, NULL, 1, 1, 1);
        """
    )
    connection.commit()
    connection.close()

    monkeypatch.setattr(module, "DNF_HISTORY", (path,))

    manual = module.DnfHistoryReader().read({"bash", "glibc", "app"})

    assert manual == {"bash"}


def test_rpm_backend_loads_queries(monkeypatch):
    import dependensee.backends.rpm_backend as module

    backend = module.RpmBackend()
    queries = iter([METADATA, RELATIONS, PROVIDES])

    monkeypatch.setattr(backend, "available", lambda: (True, ""))
    monkeypatch.setattr(backend, "_query", lambda query: next(queries))
    monkeypatch.setattr(
        backend,
        "_manual_packages",
        lambda installed: ({"bash", "app"}, ""),
    )

    inventory = backend.load()

    assert inventory.backend == "rpm"
    assert inventory.version_cmp is compare_rpm_versions
    assert inventory.packages["app"].manual is True
    assert inventory.packages["glibc"].manual is False
    assert {"bash", "glibc"} <= set(inventory.protected_roots)
    assert any("внешние зависимости" in warning for warning in inventory.warnings)
