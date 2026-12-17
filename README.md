# DependenSee
Это мой учебный проект, пока что на крайне ранней стадии разработки. Если вы нашли его случайно, то нормальный функционал честно будет, но позже. Пока что README написано не для вас и не то, чтобы является красивым лицом проекта.

(Ну вот совсем не клянчу у вас звёздочку, но если вам не жалко...)

## О сборе данных
Собрал статистику с пачки форумов и собрал их в таблички. Применял скрипты для сбора всего этого и агентов, чтобы убрать лишнее, что на самом деле к теме не относится.
Нашёл несколько аналогов, таблички со сравнением тоже есть. 
Есть почти полный аналог, но даже у него нашёл пару фич, которые я планировал реализации, но которых не видел в нём.
Все данные лежат в research_data/
(Вирусов в проекте нет, честно, можно открывать в Trust mode в VScode)

## Установка пакета

Готовые системные пакеты лежат в [релизах проекта](https://github.com/Gplay666/DependenSee/releases) и ставят `DependenSee` в `/usr/bin`
вместе с фронтендом и зависимостями из репозитория дистрибутива:

```bash
# Debian / Ubuntu
sudo apt install ./dist/dependensee_0.1.0-1_all.deb

# Fedora / RPM
sudo dnf install ./dist/dependensee-0.1.0-1.fc44.noarch.rpm

# Arch Linux / CachyOS
sudo pacman -U ./dist/dependensee-0.1.0-1-any.pkg.tar.zst
```
После установки:

```bash
DependenSee
```
или на конкретном порту:
```bash
DependenSee --port 9000
```

Как собрать пакеты самостоятельно — в [packaging/README.md](packaging/README.md).

## Запуск из исходников

Из корня проекта:

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e .
DependenSee
```

На Arch Linux флаг `--system-site-packages` нужен для системного `pyalpm`; на Debian/Ubuntu и RPM-системах можно обойтись без него.

По умолчанию сервер слушает все интерфейсы на порту 8000 и печатает адреса, по которым доступен граф:

```
DependenSee: http://192.168.0.100:8000/
  Локально: http://127.0.0.1:8000/
  API:      http://192.168.0.100:8000/api/docs
  Остановка: Ctrl+C
```

Порт можно выбрать аргументом `--port` или `-p`:

```bash
DependenSee --port 9000
DependenSee -p 9000
```

`--host 127.0.0.1` ограничит доступ локальной машиной. Переменные окружения `DEPENDENSE_HOST` и `DEPENDENSE_PORT` тоже поддерживаются.

## Фронтенд
Демо-фронтенд (Навайбкоженный мусор) с интерактивным графом зависимостей (в стиле Obsidian Graph View) лежит в `frontend/`. Как запустить, контракт API и список использованных сторонних библиотек — в [frontend/README.md](frontend/README.md).

## Бэкенд
Read-only бэкенд на Python + FastAPI: читает локальную базу пакетов через `pyalpm` / `pacman -Qi` на Arch Linux, `/var/lib/dpkg/status` на Debian/Ubuntu или `rpm -qa` на RPM-дистрибутивах. Строит граф, ищет сирот и моделирует удаление. Источники: `?source=pyalpm`, `pacman-cli`, `dpkg`, `rpm` или `demo`. API и семантика - в [backend/README.md](backend/README.md).

## License
GPL-3.0-or-later [LICENSE](LICENSE).
