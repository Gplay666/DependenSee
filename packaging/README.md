# Системные пакеты DependenSee

Готовые пакеты собираются в `dist/`:

- `dependensee-0.1.0-1-any.pkg.tar.zst` - Arch Linux / CachyOS (pacman);
- `dependensee_0.1.0-1_all.deb` - Debian / Ubuntu (dpkg / apt);
- `dependensee-0.1.0-1.fc44.noarch.rpm` - Fedora и другие RPM-дистрибутивы.

Все три пакета устанавливают:

- Python-пакет `dependensee` в системный каталог `site-packages`;
- команды `/usr/bin/DependenSee` и `/usr/bin/dependensee`;
- фронтенд в `/usr/share/dependensee/frontend`;
- зависимости `fastapi` и `uvicorn` из штатного репозитория дистрибутива.

Имя RPM-файла зависит от версии Fedora, на которой он собран (суффикс `.fc44` у Fedora 44).

После установки активировать виртуальное окружение не нужно:

```bash
DependenSee
DependenSee --port 9000
```

## Сборка

```bash
python3 packaging/build_packages.py
```

Можно собрать отдельные форматы:

```bash
python3 packaging/build_packages.py arch
python3 packaging/build_packages.py deb
python3 packaging/build_packages.py rpm
```

Для `arch` нужны `makepkg` и пакеты `python-build`, `python-installer`, `python-setuptools`, `python-wheel`.
Для `deb` используется `dpkg-deb`, а при его отсутствии - Docker-образ `debian:trixie-slim`.
Для `rpm` используется `rpmbuild`, а при его отсутствии - Docker-образ `dependensee-rpm-builder`, который собирается из `packaging/rpm/Dockerfile`.

## Установка

Debian / Ubuntu:

```bash
sudo apt install ./dist/dependensee_0.1.0-1_all.deb
```

Fedora:

```bash
sudo dnf install ./dist/dependensee-0.1.0-1.fc44.noarch.rpm
```

Arch Linux / CachyOS:

```bash
sudo pacman -U ./dist/dependensee-0.1.0-1-any.pkg.tar.zst
```

После установки:

```bash
DependenSee
```
