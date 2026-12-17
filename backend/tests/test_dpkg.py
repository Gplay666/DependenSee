from dependensee.backends.dpkg_backend import DpkgStatusParser
from dependensee.versions import compare_debian_versions

STATUS = """Package: base-files
Status: install ok installed
Priority: required
Section: admin
Installed-Size: 400
Architecture: amd64
Version: 13ubuntu10
Description: Debian base system miscellaneous files
 This package contains the basic filesystem hierarchy.
Homepage: https://www.debian.org/

Package: libc6
Status: install ok installed
Priority: optional
Section: libs
Installed-Size: 13101
Architecture: amd64
Multi-Arch: same
Version: 2.39-0ubuntu8.4
Provides: libc6 (= 2.39)
Depends: libgcc-s1 (>= 3.3.1)
Recommends: libidn2-0
Essential: yes
Protected: yes
Description: GNU C Library: Shared libraries

Package: libgcc-s1
Status: install ok installed
Priority: optional
Section: libs
Installed-Size: 200
Architecture: amd64
Version: 14.2.0-4ubuntu2
Description: GCC support library

Package: app
Status: hold ok installed
Priority: optional
Section: utils
Installed-Size: 5120
Architecture: amd64
Version: 1:2.0-1
Depends: libc6 (>= 2.34) | libc6.1, python3:any, missing (>= 1)
Recommends: helper, docs
Homepage: https://example.org
Description: Demo application
 This line is a continuation of the long description.

Package: old
Status: deinstall ok config-files
Priority: optional
Installed-Size: 10
Architecture: amd64
Version: 1.0
Description: Removed package
"""


def test_status_parser_reads_installed_packages():
    packages, warnings = DpkgStatusParser().parse(
        STATUS,
        auto={("libc6", "amd64"), ("libgcc-s1", "amd64")},
        native="amd64",
    )

    assert set(packages) == {"base-files", "libc6", "libgcc-s1", "app"}
    assert warnings == []

    base = packages["base-files"]
    assert base.manual is True
    assert base.essential is True
    assert base.size_bytes == 400 * 1024
    assert base.description == "Debian base system miscellaneous files"

    libc = packages["libc6"]
    assert libc.manual is False
    assert libc.essential is True
    assert libc.depends == ["libgcc-s1 (>= 3.3.1)"]
    assert libc.optdepends == ["libidn2-0"]
    assert libc.provides == ["libc6 (= 2.39)"]
    assert libc.repository == "dpkg"

    app = packages["app"]
    assert app.version == "1:2.0-1"
    assert app.manual is True
    assert app.pinned is True
    assert app.essential is False
    assert app.depends == [
        "libc6 (>= 2.34) | libc6.1",
        "python3",
        "missing (>= 1)",
    ]
    assert app.optdepends == ["helper", "docs"]
    assert app.size_bytes == 5 * 1024 * 1024
    assert app.description == "Demo application"
    assert app.url == "https://example.org"


def test_status_parser_merges_architectures():
    text = """Package: libfoo
Status: install ok installed
Priority: optional
Installed-Size: 1000
Architecture: i386
Version: 1.0-2
Depends: libc6
Description: Foreign architecture copy

Package: libfoo
Status: install ok installed
Priority: optional
Installed-Size: 2000
Architecture: amd64
Version: 1.0-1
Depends: libbar
Description: Native architecture copy
"""

    packages, warnings = DpkgStatusParser().parse(text, native="amd64")
    libfoo = packages["libfoo"]

    assert set(packages) == {"libfoo"}
    assert libfoo.version == "1.0-1"
    assert libfoo.size_bytes == 3000 * 1024
    assert set(libfoo.depends) == {"libc6", "libbar"}
    assert warnings and "libfoo" in warnings[0]


def test_status_parser_treats_missing_auto_data_as_manual():
    packages, _ = DpkgStatusParser().parse(STATUS, auto=None, native="amd64")

    assert all(package.manual for package in packages.values())


def test_dpkg_backend_loads_status(monkeypatch, tmp_path):
    import dependensee.backends.dpkg_backend as module

    status = tmp_path / "status"
    status.write_text(STATUS, encoding="utf-8")
    extended = tmp_path / "extended_states"
    extended.write_text(
        "Package: libc6\nArchitecture: amd64\nAuto-Installed: 1\n\n"
        "Package: libgcc-s1\nArchitecture: amd64\nAuto-Installed: 1\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(module, "STATUS", status)
    monkeypatch.setattr(module, "EXTENDED_STATES", extended)
    monkeypatch.setattr(module.DpkgBackend, "_native_arch", lambda self: "amd64")

    inventory = module.DpkgBackend().load()

    assert inventory.backend == "dpkg"
    assert inventory.source == "system"
    assert inventory.version_cmp is compare_debian_versions
    assert inventory.packages["libc6"].manual is False
    assert inventory.packages["app"].manual is True
    assert {"base-files", "libc6"} <= set(inventory.protected_roots)
    assert inventory.warnings == []


def test_dpkg_backend_without_extended_states(monkeypatch, tmp_path):
    import dependensee.backends.dpkg_backend as module

    status = tmp_path / "status"
    status.write_text(STATUS, encoding="utf-8")

    monkeypatch.setattr(module, "STATUS", status)
    monkeypatch.setattr(module, "EXTENDED_STATES", tmp_path / "missing")
    monkeypatch.setattr(module.DpkgBackend, "_native_arch", lambda self: "amd64")

    inventory = module.DpkgBackend().load()

    assert all(package.manual for package in inventory.packages.values())
    assert "все пакеты считаются ручными" in inventory.warnings[0]
