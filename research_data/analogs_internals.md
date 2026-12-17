# Как аналоги смотрят пакеты и зависимости

Дата: 16 декабря 2026.
Система для проверок: CachyOS (Arch-based), 2199 установленных пакетов, 456 явно установленных, 1743 зависимости.

Документ дополняет [DependenSee_analogs_descriptions.md](DependenSee_analogs_descriptions.md): там описано, **что** умеют аналоги, здесь — **как именно** они получают данные, строят граф, ищут сирот и моделируют удаление.

## Метод

1. Исходники аналогов склонированы и прочитаны целиком (ключевые файлы указаны ниже).
2. Команды и библиотеки проверены на живой системе: `pacman`, `pactree`, `expac`, `flatpak`, `pyalpm`.
3. Собран прототип обхода графа на `pyalpm` и сверен с `pacman -Qtdq` и `pacman -Qdttq`.
4. Код аналогов **не копировался**: большинство проектов под GPL, LDG — под несвободной PEFL. Заимствованы только идеи и проверенные форматы данных.

## Сводка

| Инструмент | Платформа | Доступ к метаданным | Выход | Сироты | Симуляция удаления |
|---|---|---|---|---|---|
| **LDG** | 6 менеджеров + Flatpak/Snap/Docker | CLI и файлы БД (`pacman -Qi`, `/var/lib/dpkg/status`, `rpm`) | JSON + встроенный HTML-viewer | `!explicit && нет обратных связей` | нет |
| **Graphite** | Debian/Ubuntu | `python-apt` (`apt.Cache`) | GTK/cairo-граф | слабые компоненты < 3 узлов (не настоящие сироты) | нет |
| **Starfish** | Arch | `libalpm` через CLI `shelly`, JSON | GTK4/OpenGL-граф | нет | нет |
| **pacwall** | Arch | `libalpm` напрямую | Graphviz DOT → обои | `reason=depend && requiredby=null` | нет |
| **debtree** | Debian | `libapt-pkg-perl` (AptPkg) | DOT | нет | нет |
| **apt-rdepends** | Debian | `libapt-pkg-perl` (AptPkg) | console / DOT / VCG | нет | нет |
| **aptitude** | Debian | `libapt-pkg` (C++) | TUI/GUI/CLI | `~o`, `~g` (достижимость от manual) | да, preview резолвера |
| **mpm** | ~100 менеджеров | парсинг CLI-вывода | таблицы | родные команды менеджера | только родной dry-run |

## 1. Способы доступа к данным

### 1.1. FFI-биндинги к библиотеке менеджера

Самый надёжный путь: читать ту же базу, что и сам пакетный менеджер, без парсинга человекочитаемого текста.

- **libalpm** (Arch): `pacwall` вызывает `alpm_initialize("/", "/var/lib/pacman")`, `alpm_get_localdb()`, `alpm_pkg_compute_requiredby()`. `Starfish` использует C#-обёртку Shelly-ALPM. В Python аналог — `pyalpm`.
- **libapt-pkg** (Debian): `Graphite` использует `python-apt`; `debtree`, `apt-rdepends` — `AptPkg` (Perl); `aptitude` — C++ API напрямую.
- Плюсы: версии, `Provides`, альтернативы, причины установки, размеры — всё уже разобрано библиотекой.
- Минусы: привязка к дистрибутиву, нужен отдельный бэкенд на каждое семейство.

### 1.2. Парсинг CLI-вывода

- **mpm** сознательно работает через CLI каждого менеджера: `apt list --installed`, `pacman -Q`, `dnf repoquery`, `flatpak list`. Парсеры — регулярки, привязанные к форме строк; вывод принудительно переводится в `C`-локаль и без цветов.
- **LDG** — bash-монолит: `pacman -Qi`, `pacman -Sl`, `dpkg-query`, `/var/lib/dpkg/status`, `apt-mark showmanual`, `rpm -qa --qf`.
- Плюсы: не нужны биндинги, легко добавить новый менеджер.
- Минусы: хрупко к локализации и смене формата; `Depends`/`Provides` приходится разбирать вручную.

### 1.3. Чтение файлов базы напрямую

- LDG читает `/var/lib/dpkg/status` и `/var/lib/apt/extended_states`; для Arch — `pacman -Qi`, а не `/var/lib/pacman/local/*/desc`.
- Плюсы: нет зависимости от CLI.
- Минусы: внутренний формат не является стабильным API; для Debian приходится самому склеивать status, extended_states и apt-cache.

**Вывод для DependenSee:** основной путь — библиотека (`pyalpm` / `python-apt`), запасной — CLI-парсер. Файлы БД напрямую не читать, кроме случаев, когда другого пути нет.

## 2. Разбор аналогов

### 2.1. LDG (linux-dependency-guide)

Репозиторий: <https://github.com/RubensRainelli/linux-dependency-guide>, коммит `a8c7f6a`.
Лицензия: PEFL (несвободная, корпоративное использование запрещено).

Ключевые файлы: `ldg-light.sh`, `ldg-viewer.html`.

**Сбор данных.** Определяет дистрибутив по `/etc/os-release` и вызывает один из бэкендов: `backend_arch`, `backend_apt`, `backend_dnf`, `backend_zypper`, `backend_portage`, `backend_apk`. Дополнительно сканирует `flatpak`, `snap`, `docker`, `podman`, `distrobox`.

- Arch: `pacman -Qqm` (foreign), `pacman -Sl` (репозитории), `pacman -Qi` (описание, зависимости, причина установки).
- Debian: `apt-mark showmanual` + `/var/lib/apt/extended_states` + `dpkg-query -W` + `/var/lib/dpkg/status` + `apt-cache policy` для репозитория.
- RPM: `rpm -qa --qf '%{NAME}|[%{REQUIRENAME} ]'`, отбрасывает `rpmlib(...)`, `rtld(...)`, `lib*.so*` и абсолютные пути.
- Flatpak/Snap/Docker и т.п. добавляются как узлы **без рёбер зависимостей**.

**Формат экспорта.** Один JSON, `schema_version: 2.1`:

```json
{
  "meta": {
    "generator": "ldg-v1.sh",
    "distro": "...",
    "machine_name": "...",
    "generated_at": "...",
    "schema_version": "2.1",
    "repositories": ["..."]
  },
  "packages": [
    {
      "name": "bash",
      "source": "core",
      "explicit": true,
      "description": "The GNU Bourne Again shell",
      "deps": ["readline", "glibc", "ncurses"]
    }
  ]
}
```

Зависимости — плоский список имён, без версий, типов и альтернатив. `Provides` и виртуальные пакеты не разрешаются. `explicit` считается по менеджеру: `apt-mark showmanual`, причина установки pacman, `i`-флаг dpkg и т.д.

**Viewer.** HTML/JS/CSS упакован в `ldg.sh` через gzip+base64. На вход принимает JSON, строит обратные зависимости, считает сирот как `!explicit && reverseDeps.length === 0`, умеет красить по репозиториям и сравнивать два экспорта. Симуляции удаления нет.

**Уроки.**
- Единая схема `explicit/source/description/deps` удобна и переносима.
- Проверка сирот только по прямым обратным связям находит лишь вершины цепочек, но не хвосты (см. §4.3).
- Отсутствие `Provides` ломает рёбра на soname-зависимостях.

### 2.2. Graphite

Репозиторий: <https://github.com/CacheUseOnly/graphite>, коммит `b9ef55f`.
Лицензия: GPL-3.0.

Ключевые файлы: `src/apt_dependency.py`, `src/canvas.py`, `src/panel.py`.

**Сбор данных.** `apt.Cache()` и `FilteredCache` с фильтром `MarkedManualFilter`: только установленные пакеты, у которых `not pkg.is_auto_installed`.

**Построение графа.** `networkx.DiGraph`.

1. Для каждого manual-пакета добавляется узел `name=version:arch`.
2. Метпакеты (`section == "metapackages"`) пропускаются.
3. Для каждой зависимости с `rawtype == "Depends"` берётся `dep.installed_target_versions[0].package` и добавляется ребро `пакет → зависимость`.
4. OR-зависимости не обрабатываются — в коде стоит `TODO`.
5. Вес узла = `in_degree + out_degree`, размер нормализуется от веса.

**Сироты.** `get_orphan_nodes()` возвращает все узлы слабосвязанных компонент размером меньше 3. Это не сироты в смысле пакетного менеджера: маленький ручной пакет с одной зависимостью тоже попадёт в «сироты», а настоящая автоматическая зависимость внутри большой компоненты — нет.

**Интерфейс.** GTK4 + cairo, поиск, подсветка поддерева выбранного узла, настройка итераций/гравитации, панель с прямыми и обратными зависимостями. Граф кэшируется в pickle.

**Уроки.**
- `python-apt` даёт всё необходимое, но OR-группы и `installed_target_versions` надо разбирать аккуратно.
- Определение сирот через компоненты связности — антипример, который нельзя повторять.
- Начинать обход только с manual-пакетов полезно: это отсекает недостижимые автоматические пакеты и сразу показывает «лес» приложений.

### 2.3. Starfish

Репозиторий: <https://github.com/Seafoam-Labs/Starfish>, коммит `5eb0309`.
Лицензия: GPL-3.0.

Ключевые файлы: `Starfish.GraphWidget/Services/UnprivlegedOperationService.cs`, `PackageTraversalService.cs`, `Models/AlpmPackageDto.cs`.

**Сбор данных.** Внешний CLI `shelly` (Shelly-ALPM, обёртка libalpm) с машиночитаемым `--ui-mode`. Две команды:

- `shelly search standard --available --ui-mode` — все доступные пакеты;
- `shelly list standard --required-by --optional-for --ui-mode` — установленные, сразу с `RequiredBy` и `OptionalFor`.

Ответ — JSON, иногда в base64-обёртке `[JSON]...[/JSON]`. DTO содержит имя, версию, размер, описание, URL, репозиторий, `Replaces`, лицензии, группы, `Provides`, `Depends`, `OptDepends`, `Conflicts`, причину установки, даты, `DownloadSize`, `InstalledSize`, `RequiredBy`, `OptionalFor`.

**Построение графа.**
- `_packageMap` — имя → пакет, `_providesMap` — provide → список пакетов.
- `StripVersion()` обрезает зависимость на первом `<`, `>`, `=`.
- `ResolveDependency()` сначала ищет пакет по имени, затем всех провайдеров.
- BFS в четырёх вариантах: прямые/обратные зависимости, все/только установленные. Глубина ограничена, посещённые узлы дедуплицируются.
- Наличие `Provides` и `RequiredBy` в DTO позволяет не сканировать всю базу для обратного обхода.

**Интерфейс.** GTK4 + собственный GraphWidget, различает установленные и доступные пакеты, исследует граф от выбранного корня. Сирот и симуляции удаления нет.

**Уроки.**
- `Provides` обязателен: без него soname-зависимости теряются.
- `RequiredBy` из libalpm быстрее, чем самостоятельный пересчёт обратных рёбер.
- Ограничение глубины и BFS от корня — правильный режим для больших систем.
- Внешний CLI — лишняя точка отказа; в Python лучше `pyalpm` напрямую.

### 2.4. pacwall

Репозиторий: <https://github.com/Kharacternyk/pacwall>, коммит `d386bed`.
Лицензия: GPL-3.0.

Ключевые файлы: `src/generate.c`, `src/opts.c`, `scripts/fetchupdates.sh`, `scripts/showupdates.sh`.

**Сбор данных.** C, libalpm напрямую:

```c
alpm_handle_t *alpm = alpm_initialize("/", "/var/lib/pacman", &error);
alpm_db_t *db = alpm_get_localdb(alpm);
```

Для каждого пакета:

- `alpm_pkg_get_reason()` — `EXPLICIT` или `DEPEND`;
- принадлежность к sync-базе — репозиторий, иначе foreign;
- `alpm_pkg_compute_requiredby()` — обратные зависимости;
- `alpm_pkg_compute_optionalfor()` — кто требует опционально;
- `alpm_pkg_get_backup()` — проверка `.pacnew`;
- `alpm_pkg_get_isize()` — размер, радиус узла `sqrt(isize) * delta`.

**Сироты и «ненужные».**

```c
if (reason == ALPM_PKG_REASON_DEPEND && requiredby == NULL) {
    /* orphan */
    if (optionalfor == NULL) {
        /* unneeded */
    }
}
```

То есть сирота — автоматически установленный пакет, которого никто не требует; «ненужный» — сирота, который ещё и никому не нужен опционально. Это прямой аналог `pacman -Qtd` / `-Qdtt`.

**Обновления.** Копирует sync-базы во временный каталог, запускает `pacman -Sy` с `--dbpath` под `fakeroot`, затем `pacman -Qqu --dbpath` и красит устаревшие узлы. Оригинальная идея, но требует сети и записи в кэш.

**Выход.** Graphviz DOT: узлы с атрибутами, рёбра `requiredby → пакет` (жёсткие) и `optionalfor → пакет` (пунктирные). Затем hook рисует картинку и ставит обоями. API и симуляции удаления нет.

**Уроки.**
- `reason` + `requiredby` — минимальный набор для сирот на Arch.
- Различать «сирота» и «ненужный» полезно: первый термин про зависимости, второй — про опциональные связи.
- `sqrt(isize)` — хорошая формула размера узла.

### 2.5. debtree

Источник: <https://sources.debian.org/src/debtree/1.1.2/debtree/>.
Лицензия: GPL-2+.

Perl + `AptPkg` (libapt-pkg-perl). Строит DOT для подграфа вокруг указанных пакетов.

**Что умеет:**
- типы зависимостей: `PreDepends`, `Depends`, `Recommends`, `Suggests`, `Conflicts`, `Build-Depends`, `Build-Depends-Indep`;
- альтернативы (`a | b`) — отдельные record-узлы с несколькими полями;
- виртуальные пакеты и `Provides` — промежуточные узлы;
- обратные зависимости (`--rdeps`, `--rdeps-depth`), в том числе от провайдеров;
- ограничение глубины, максимального числа провайдеров и обратных зависимостей;
- версии и архитектурные условия на рёбрах;
- стили: `PreDepends` — фиолетовый жирный, `Depends` — синий, `Suggests` — пунктир, `Conflicts` — красный;
- режим «только установленные»;
- build-dependencies через `apt-cache showsrc`.

**Чего нет:** сирот, симуляции удаления, JSON API. Это офлайн-генератор картинки.

**Уроки.**
- Альтернативы и провайдеры лучше показывать отдельными узлами/группами, иначе граф теряет смысл.
- Ограничение `max-providers` обязательно: один виртуальный пакет может иметь десятки провайдеров.
- Разные типы зависимостей стоит различать стилем, а не только цветом.

### 2.6. apt-rdepends

Источник: <https://sources.debian.org/src/apt-rdepends/1.3.0-10/apt-rdepends/>.
Лицензия: GPL-2+.

Perl + `AptPkg`. Рекурсивный обход вперёд или назад (`--reverse`) от заданных пакетов.

- `follow` / `show` — какие типы зависимостей обходить и показывать;
- `state-follow` / `state-show` — фильтр по состояниям пакетов (installed, virtual и т.д.);
- вывод: console, DOT (`--dotty`), VCG (`--vcg`);
- build-depends через source-кэш;
- посещённые пакеты дедуплицируются, рекурсия ограничена только графом.

Зависимости берутся из `VersionList->[0]->DependsList` (первая версия) или `RevDependsList`. Это те же данные libapt-pkg, что и у debtree, но без богатой визуализации альтернатив.

**Уроки.**
- Фильтры «идти по типам» и «показывать типы» — разные вещи; в API это должны быть отдельные параметры.
- Направление обхода — первоклассная функция, а не флаг отображения.

### 2.7. aptitude

Источник: <https://sources.debian.org/src/aptitude/0.8.13-8.1/>.
Лицензия: GPL-2+.

C++ + libapt-pkg, собственный резолвер зависимостей с весами (safety, priority, ...), интерактивный просмотр и утверждение решений, `why` / `why-not`.

**Семантика автоматически установленных пакетов** (doc/en/aptitude.xml, раздел «Managing automatically installed packages»):

> пакет будет удалён, когда не существует пути по `Depends`, `PreDepends` или `Recommends` к нему от вручную установленного пакета; если `APT::AutoRemove::SuggestsImportant` включён, достаточно и `Suggests`.

Это важнее, чем «нет прямых обратных связей»: aptitude считает **достижимость от ручных пакетов**, а не только локальную степень вершины.

**Поисковые шаблоны:**
- `~o` — автоматически установлен и никем не требуется;
- `~g` / `?garbage` — не установлен, либо автоматически установлен и недостижим от установленных пакетов;
- `-W` / `Aptitude::CmdLine::Show-Why` — показать ручные пакеты, из-за которых стоит каждый автоматический.

**Симуляция удаления.** Резолвер строит решение, показывает список удаляемых/устанавливаемых пакетов и проблемы, пользователь утверждает или отклоняет. Это не «dry-run команды», а полноценная модель транзакции.

**Уроки.**
- Для сирот нужна достижимость от manual-пакетов, а не только `requiredby`.
- «Почему этот пакет здесь?» — отдельная ценная функция (`why`).
- Предпросмотр должен показывать не только удаляемое, но и **что сломается**.

### 2.8. mpm (meta-package-manager)

Репозиторий: <https://github.com/kdeldycke/meta-package-manager>, коммит `4f60255`, версия 8.4.0.dev0.
Лицензия: GPL-2.0.

Python-слой над ~100 менеджерами. Не строит граф, но даёт готовую карту «как спросить каждый менеджер о пакетах и сиротах».

**Установленные пакеты:**
- apt: `apt --quiet list --installed`, разбор `name/suite version arch [installed,automatic]`;
- pacman: `pacman -Q`, причина установки видна по `-Qe`/`-Qd`, но mpm для инвентаря причину не запрашивает;
- dnf: `dnf repoquery --userinstalled`;
- flatpak: `flatpak list --app --columns=name,application,version --ostree-verbose`.

**Сироты — всегда родная команда менеджера:**

| Менеджер | Команда | Что считает |
|---|---|---|
| apt | `apt autoremove --simulate` | auto-пакеты, ставшие ненужными; вывод `Remv name [version]` |
| pacman | `pacman -Qtd` | auto-пакет без обратных зависимостей |
| dnf | `dnf repoquery --unneeded` | auto-пакет без зависимых |
| zypper | `zypper packages --unneeded` | то же |
| xbps | `xbps-query --list-orphans` | то же |
| flatpak | `flatpak uninstall --unused` (cleanup) | runtime/extension без приложений; **pinned runtime не трогает** |

**Удаление:**
- apt: `apt remove --auto-remove` или `apt autoremove`;
- pacman: `pacman -R` / `-Rs` (recursive сносит осиротевшие зависимости);
- dnf: `dnf remove` (внутри запускает autoremove);
- flatpak: `flatpak uninstall --unused --noninteractive`.

**Уроки.**
- У каждого менеджера своя семантика сирот; нельзя использовать одну формулу для всех.
- `--simulate`/`--dry-run` есть не у всех; для pacman `-R --print` печатает только цели и **не** показывает каскад.
- Flatpak «сирота» — это runtime, а не пакет; pinned runtime removable не считается.

## 3. Сравнение по ключевым признакам

| Признак | LDG | Graphite | Starfish | pacwall | debtree | apt-rdepends | aptitude | mpm |
|---|---|---|---|---|---|---|---|---|
| Читает reason установки | да | да | да | да | через apt | через apt | да | частично |
| Разрешает Provides | нет | нет | да | да (libalpm) | да | частично | да | нет |
| OR-зависимости | нет | TODO | через provides | нет (Arch их нет) | да | да | да | нет |
| Опциональные зависимости | нет | нет | да | да (пунктир) | да | да | да | нет |
| Обратные зависимости | считает viewer | predecessors | да | да | да | да | да | нет |
| Ограничение глубины | нет | нет | да | нет | да | да | н/д | н/д |
| Сироты | прямые | компоненты <3 | нет | reason+requiredby | нет | нет | `~o`/`~g` | родные команды |
| Симуляция удаления | нет | нет | нет | нет | нет | нет | да (резолвер) | родной dry-run |
| Экспорт | JSON + HTML | pickle/экран | экран | DOT/PNG | DOT | console/DOT/VCG | TUI/CLI | таблицы |
| Лицензия | PEFL (несвободная) | GPL-3.0 | GPL-3.0 | GPL-3.0 | GPL-2+ | GPL-2+ | GPL-2+ | GPL-2.0 |

## 4. Что это значит для DependenSee

### 4.1. Слой доступа к данным

Нужен интерфейс `PackageBackend` с реализациями:

1. **PyAlpmBackend** (Arch, основная на этой машине) — `pyalpm.Handle("/", "/var/lib/pacman")`, локальная база, `pkg.reason`, `pkg.depends`, `pkg.provides`, `pkg.optdepends`, `pkg.isize`, `pkg.desc`. Проверено: 2199 пакетов, построение полного графа ~0,05 с.
2. **AptBackend** (Debian/Ubuntu) — `python-apt`, `apt.Cache()`, `is_auto_installed`, `installed.dependencies` с `rawtype` и OR-группами, `installed_size`. Если `python-apt` нет — `DpkgStatusBackend` поверх `/var/lib/dpkg/status` + `apt-cache` (медленнее и без полной семантики).
3. **PacmanCliBackend** (fallback без pyalpm) — `LC_ALL=C pacman -Qi`, парсинг полей, `pacman -Qqe`/`-Qqd` для причины.
4. **FlatpakBackend** (опционально) — `flatpak list --app`, `flatpak info --show-metadata` (там есть `runtime=` и `sdk=`), `flatpak info --show-size`. Узлы приложений → runtime; runtime без приложений — «неиспользуемые».
5. **RpmBackend/DnfBackend** — позже; `dnf repoquery --userinstalled`, `--unneeded`, `rpm -qa --qf`.

Ключевой принцип: **бэкенд только читает**, никаких `sudo`, установок и удалений.

### 4.2. Разбор зависимостей — самое опасное место

Нельзя делать `dep.split("=")[0]` или ленивую регулярку без оператора. Пример с живой системы:

- зависимость `7zip` при разборе регуляркой `^([^<>=]+?)(>=|<=|=|>|<)?(.*)$` превращается в имя `7` и «версию» `zip`;
- из-за одной нерешённой зависимости `7zip` отвалился целый куст из ~950 пакетов, и число «недостижимых» выросло с 188 до 1147. Это не гипотетическая ошибка, а реальный результат неверного парсера.

Правильный разбор:

```python
def parse_dep(s):
    for i, ch in enumerate(s):
        if ch in "<>=":
            if i + 1 < len(s) and s[i + 1] == "=":
                return s[:i].strip(), s[i:i+2], s[i+2:].strip()
            return s[:i].strip(), ch, s[i+1:].strip()
    return s.strip(), "", ""
```

Дополнительно:
- **soname-зависимости** (`libreadline.so=8-64`) удовлетворяются только провайдером с совпадающей версией. Нельзя индексировать `provides` по части до `=`: `lib32-libbpf` предоставляет `libbpf.so=1-32` и не должен удовлетворять `libbpf.so=1-64` у 64-битного пакета. Проверено: наивная индексация даёт ложные рёбра и занижает число сирот.
- **версии** сравнивать через `pyalpm.vercmp` (или `apt_pkg.version_compare`), а не строково.
- **альтернативы** (Debian `a | b`) — это OR-группа; ребро должно идти к установленному кандидату, а остальные варианты хранить в метаданных.
- **виртуальные пакеты** — узел-провайдер выбирать детерминированно (точное имя → наибольшая версия → лексикографический порядок), альтернативы хранить списком.
- **опциональные зависимости** не включать в основной граф: иначе граф превращается в паутину. Хранить отдельно и показывать в карточке пакета.

### 4.3. Сироты: прямые и каскадные

На живой системе (правильный резолвер):

| Метрика | Значение |
|---|---|
| Установлено пакетов | 2199 |
| Явно установлено | 456 |
| Автоматически установлено | 1743 |
| Прямые сироты (нет жёстких входящих рёбер) | 103 |
| Безопасные сироты (`pacman -Qtdq`) | 83 |
| Недостижимы от manual-пакетов (каскад) | 188 |
| «Хвосты» цепочек | 85 |
| Суммарный размер каскада | ~3,6 ГБ |

Здесь легко перепутать две команды:

- `pacman -Qtdq` показывает 83 — это автоматические пакеты, у которых нет ни жёстких, ни опциональных зависимых;
- `pacman -Qdttq` показывает 103 — сюда добавляются пакеты, которые нужны только опционально (например, `aria2` для `yt-dlp`);
- это **не** каскад: полный каскад считается BFS от manual-пакетов и даёт 188 пакетов. Разница в 85 — зависимости сирот, которые сами имеют входящие рёбра.

**Правильная модель:**
- `manual` — `reason == explicit`;
- `orphan_direct` — auto и нет жёстких входящих рёбер (103);
- `orphan_safe` — direct без опциональных входящих (83, аналог `pacman -Qtdq`);
- `unused` / каскад — auto и недостижим от manual по рёбрам `Depends` (для apt — `Depends + PreDepends + Recommends`) — 188;
- для UI тип `orphan` можно ставить прямым сиротам, а `safe` и каскад отдавать отдельными полями. Иначе 85 «хвостов» выглядят как обычные зависимости, хотя при удалении уйдут вместе с сиротой.

Проверка: BFS от manual-пакетов по 11 205 рёбрам занимает доли миллисекунды; полный цикл с резолвом — ~0,05 с.

### 4.4. Симуляция удаления

Родных симуляторов мало и они неполные:
- `apt autoremove --simulate` — только сироты, не удаление конкретного пакета;
- `apt-get -s remove pkg` — полноценнее, но парсить текст;
- `pacman -R --print pkg` печатает только цель и **не** показывает, что сломается;
- `dnf remove --assumeno` — интерактивно и тяжело;
- `aptitude` — лучший пример, но это отдельный резолвер.

Для DependenSee нужен собственный **read-only** симулятор:

```
simulate_remove(targets):
    kept = installed - targets
    # 1. Что сломается у явно установленных пакетов?
    broken = []
    for pkg in kept where reason == explicit:
        for dep in pkg.deps:
            if no satisfier(dep) in kept:
                broken.append({pkg, dep})

    # 2. Какие auto-пакеты станут недостижимы?
    reachable_before = bfs(manual, depends)
    reachable_after  = bfs(manual & kept, depends)
    cascade = (reachable_before - reachable_after) & auto & kept

    # 3. Итог
    remove = targets | cascade
    freed  = sum(size(p) for p in remove)
    return {remove, broken, freed}
```

Важно:
- не включать в `cascade` сирот, которые были недостижимы **до** удаления (иначе любой предпросмотр будет показывать все 188 пакетов);
- учитывать `Provides`: удаление одного провайдера не ломает зависимость, если есть другой;
- явно установленные пакеты не удалять автоматически — только показывать `broken`;
- защищённые системные пакеты (`base` и его замыкание) не предлагать к удалению;
- никаких реальных команд, только модель.

### 4.5. Производительность и кэш

Замеры на этой машине (pyalpm 0.12.0, Python 3.14):

| Операция | Время |
|---|---|
| Загрузка локальной базы (2199 пакетов) | < 0,01 с |
| Загрузка базы с определением репозиториев | ~0,3 с |
| Построение полного графа с резолвом | ~0,05 с |
| Все `compute_requiredby()` | ~0,34 с |
| BFS достижимости | < 0,01 с |

Полный граф (~2200 узлов, ~11 200 рёбер) можно строить на каждый запрос, но лучше кэшировать с инвалидацией по mtime:
`/var/lib/pacman/local` (Arch), `/var/lib/dpkg/status` + `/var/lib/apt/lists` (Debian), установки Flatpak.

JSON на 2200 узлов и 11 000 рёбер — примерно 1,5 МБ; включать gzip-сжатие в FastAPI обязательно.

### 4.6. Что отдавать фронтенду

Текущий контракт (`frontend/README.md`) поддерживает только `nodes[].type` из четырёх значений и рёбра без типа. Этого достаточно для MVP:

- `manual` — явно установленные, не системные;
- `dependency` — остальные достижимые;
- `orphan` — прямые сироты;
- `system` — замыкание `base` (146 пакетов на этой машине).

Дополнительные поля (`unused`, `reason`, `repository`, `version`, `optdepends`, `required_by`) уже добавлены в JSON — фронтенд их игнорирует, но они пригодятся карточке пакета и будущим эндпоинтам.

Для больших систем нужны:
- `GET /api/graph?root=...&depth=2` — подграф от пакета;
- `GET /api/packages/{name}` — карточка с версией, репозиторием, опциональными зависимостями и обратными связями;
- `GET /api/orphans` — прямые сироты + каскад + размер;
- `POST /api/simulate-remove` — предпросмотр удаления.

### 4.7. Лицензионная гигиена

- Graphite, Starfish, pacwall, debtree, apt-rdepends, aptitude — GPL; mpm — GPL-2.0; LDG — PEFL с запретом корпоративного использования.
- Код этих проектов **нельзя** копировать в DependenSee без совместимой лицензии. В документе и в коде бэкенда фиксируем: изучены подходы, реализация самостоятельная.
- Форматы данных (JSON-схема LDG, DTO Starfish) и команды менеджеров не являются объектами авторского права; их можно использовать как образец.

## 5. Итоговая архитектура бэкенда

```
backend/
├── app/
│   ├── main.py              # FastAPI, CORS, gzip, статика frontend/
│   ├── service.py           # кэш снимков, сборка ответов API
│   ├── graph.py             # модель графа, BFS, сироты, симуляция
│   ├── resolver.py          # имена, Provides, версии, альтернативы
│   ├── deps.py              # разбор зависимостей и версий
│   ├── models.py            # dataclasses
│   └── backends/
│       ├── base.py          # PackageBackend
│       ├── pyalpm_backend.py # Arch, основной
│       ├── pacman_cli.py    # Arch, fallback
│       └── demo.py          # синтетика для разработки
├── tests/
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

API MVP:

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/health` | статус, выбранный бэкенд, число пакетов |
| GET | `/api/sources` | доступные источники |
| GET | `/api/graph` | полный граф в формате фронтенда |
| GET | `/api/graph?root=firefox&depth=2` | подграф |
| GET | `/api/packages/{name}` | карточка пакета |
| GET | `/api/why/{name}` | почему пакет установлен |
| GET | `/api/orphans` | прямые сироты, safe и каскад |
| POST | `/api/simulate-remove` | предпросмотр удаления |

Дальше: Debian/Ubuntu (`python-apt`), Flatpak, `GET /api/search`, экспорт JSON/DOT, сравнение снимков.

## Источники

- LDG: <https://github.com/RubensRainelli/linux-dependency-guide> (PEFL)
- Graphite: <https://github.com/CacheUseOnly/graphite> (GPL-3.0)
- Starfish: <https://github.com/Seafoam-Labs/Starfish> (GPL-3.0)
- pacwall: <https://github.com/Kharacternyk/pacwall> (GPL-3.0)
- debtree: <https://sources.debian.org/src/debtree/1.1.2/debtree/> (GPL-2+)
- apt-rdepends: <https://sources.debian.org/src/apt-rdepends/1.3.0-10/apt-rdepends/> (GPL-2+)
- aptitude: <https://sources.debian.org/src/aptitude/0.8.13-8.1/> (GPL-2+)
- mpm: <https://github.com/kdeldycke/meta-package-manager> (GPL-2.0)
- pyalpm: <https://github.com/falconindy/pyalm>
- python-apt: <https://salsa.debian.org/apt-team/python-apt>
- Flatpak CLI: <https://docs.flatpak.org/en/latest/flatpak-command-reference.html>
- pacman: <https://man.archlinux.org/man/pacman.8>
- APT autoremove: <https://manpages.debian.org/unstable/apt/apt.8.en.html>
