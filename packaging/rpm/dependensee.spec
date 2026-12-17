Name:           dependensee
Version:        0.1.0
Release:        1%{?dist}
Summary:        Интерактивная карта зависимостей пакетов Linux
License:        GPL-3.0-or-later
URL:            https://github.com/Gplay666/DependenSee
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
%undefine py_auto_byte_compile

BuildRequires:  python3-devel
Requires:       python3-fastapi
Requires:       python3-uvicorn

%description
DependenSee читает локальную базу установленных пакетов (dpkg, rpm или
pacman), строит интерактивный граф зависимостей и показывает сирот и
последствия удаления пакетов.

Приложение работает только на чтение, не изменяет систему и не требует
прав root для запуска.

%prep
%autosetup -n %{name}-%{version}

%build

%install
install -d %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/DependenSee <<'EOF'
#!/usr/bin/python3
import sys

from dependensee.cli import main

if __name__ == "__main__":
    sys.exit(main())
EOF
chmod 0755 %{buildroot}%{_bindir}/DependenSee
cp -p %{buildroot}%{_bindir}/DependenSee %{buildroot}%{_bindir}/dependensee

install -d %{buildroot}%{python3_sitelib}/%{name}
cp -a backend/%{name}/. %{buildroot}%{python3_sitelib}/%{name}/
find %{buildroot}%{python3_sitelib} -name '__pycache__' -type d -prune -exec rm -rf {} +
find %{buildroot}%{python3_sitelib} -name '*.py[co]' -delete

install -d %{buildroot}%{python3_sitelib}/%{name}-%{version}.dist-info
cat > %{buildroot}%{python3_sitelib}/%{name}-%{version}.dist-info/METADATA <<'EOF'
Metadata-Version: 2.4
Name: dependensee
Version: %{version}
Summary: Интерактивная карта зависимостей пакетов Linux
License-Expression: GPL-3.0-or-later
Requires-Python: >=3.11
Requires-Dist: fastapi>=0.115
Requires-Dist: uvicorn>=0.30
Description-Content-Type: text/markdown
EOF
cat > %{buildroot}%{python3_sitelib}/%{name}-%{version}.dist-info/entry_points.txt <<'EOF'
[console_scripts]
DependenSee = dependensee.cli:main
dependensee = dependensee.cli:main
EOF
printf 'dependensee\n' > %{buildroot}%{python3_sitelib}/%{name}-%{version}.dist-info/top_level.txt

install -d %{buildroot}%{_datadir}/%{name}/frontend
cp -a frontend/. %{buildroot}%{_datadir}/%{name}/frontend/

%files
%license LICENSE
%doc README.md
%{_bindir}/DependenSee
%{_bindir}/dependensee
%{python3_sitelib}/%{name}
%{python3_sitelib}/%{name}-%{version}.dist-info
%{_datadir}/%{name}

%changelog
* Thu Dec 17 2026 DependenSee contributors <radomir355@gmail.com> - 0.1.0-1
- Initial package
