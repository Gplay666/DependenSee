/*
 * Демонстрационный набор данных для фронтенда DependenSee.
 * Формат совпадает с ответом GET /api/graph:
 *   nodes: [{ id, label, type, size_mb, description }]
 *   links: [{ source, target }]  // source зависит от target
 *
 * Пакеты и размеры приближены к реальной системе Debian/Ubuntu,
 * но набор учебный и не является снимком конкретной машины.
 */
window.DEPENDENSE_MOCK_DATA = {
  meta: {
    name: 'Демо-система (Ubuntu-like)',
    description: 'Учебный граф пакетов для проверки визуализации'
  },
  nodes: [
    // --- Системный слой ---
    { id: 'libc6', label: 'libc6', type: 'system', size_mb: 13.5, description: 'Базовая библиотека C — фундамент почти любого пакета.' },
    { id: 'libstdc++6', label: 'libstdc++6', type: 'system', size_mb: 2.1, description: 'Стандартная библиотека C++ (GCC).' },
    { id: 'libgcc-s1', label: 'libgcc-s1', type: 'system', size_mb: 0.1, description: 'Вспомогательная библиотека компилятора GCC.' },

    // --- Установлены вручную ---
    { id: 'firefox', label: 'firefox', type: 'manual', size_mb: 270.4, description: 'Веб-браузер Mozilla Firefox.' },
    { id: 'code', label: 'code', type: 'manual', size_mb: 420.8, description: 'Редактор Visual Studio Code.' },
    { id: 'gimp', label: 'gimp', type: 'manual', size_mb: 120.6, description: 'Растровый графический редактор.' },
    { id: 'vlc', label: 'vlc', type: 'manual', size_mb: 45.2, description: 'Медиаплеер VLC.' },
    { id: 'libreoffice', label: 'libreoffice', type: 'manual', size_mb: 560.3, description: 'Офисный пакет LibreOffice.' },
    { id: 'steam', label: 'steam', type: 'manual', size_mb: 950.4, description: 'Игровая платформа Steam.' },
    { id: 'docker-ce', label: 'docker-ce', type: 'manual', size_mb: 110.2, description: 'Платформа контейнеризации Docker.' },
    { id: 'neovim', label: 'neovim', type: 'manual', size_mb: 35.4, description: 'Редактор Neovim.' },

    // --- Зависимости ---
    { id: 'libgtk-3-0', label: 'libgtk-3-0', type: 'dependency', size_mb: 12.4, description: 'Библиотека графического интерфейса GTK 3.' },
    { id: 'libglib2.0-0', label: 'libglib2.0-0', type: 'dependency', size_mb: 7.8, description: 'Основные библиотеки GLib / GObject.' },
    { id: 'libx11-6', label: 'libx11-6', type: 'dependency', size_mb: 1.9, description: 'Клиентская библиотека X11.' },
    { id: 'libwayland-client0', label: 'libwayland-client0', type: 'dependency', size_mb: 0.5, description: 'Клиентская библиотека протокола Wayland.' },
    { id: 'libasound2', label: 'libasound2', type: 'dependency', size_mb: 1.2, description: 'Библиотека звуковой подсистемы ALSA.' },
    { id: 'libavcodec60', label: 'libavcodec60', type: 'dependency', size_mb: 18.6, description: 'Кодеки мультимедиа из проекта FFmpeg.' },
    { id: 'libavformat60', label: 'libavformat60', type: 'dependency', size_mb: 5.4, description: 'Демультиплексоры и мультиплексоры FFmpeg.' },
    { id: 'libqt5widgets5', label: 'libqt5widgets5', type: 'dependency', size_mb: 19.2, description: 'Виджеты Qt 5.' },
    { id: 'libqt5gui5', label: 'libqt5gui5', type: 'dependency', size_mb: 14.1, description: 'Графический модуль Qt 5.' },
    { id: 'libqt5core5t64', label: 'libqt5core5t64', type: 'dependency', size_mb: 7.2, description: 'Ядро библиотеки Qt 5.' },
    { id: 'python3', label: 'python3', type: 'dependency', size_mb: 28.5, description: 'Интерпретатор Python 3.' },
    { id: 'python3-minimal', label: 'python3-minimal', type: 'dependency', size_mb: 4.1, description: 'Минимальный набор Python 3.' },
    { id: 'libpython3.12', label: 'libpython3.12', type: 'dependency', size_mb: 23.4, description: 'Разделяемая библиотека Python 3.12.' },
    { id: 'libcurl4', label: 'libcurl4', type: 'dependency', size_mb: 1.2, description: 'Библиотека передачи данных по URL (curl).' },
    { id: 'libssl3', label: 'libssl3', type: 'dependency', size_mb: 7.1, description: 'Криптографическая библиотека OpenSSL 3.' },
    { id: 'libfreetype6', label: 'libfreetype6', type: 'dependency', size_mb: 1.5, description: 'Рендеринг шрифтов FreeType.' },
    { id: 'libfontconfig1', label: 'libfontconfig1', type: 'dependency', size_mb: 1.8, description: 'Подбор и настройка шрифтов Fontconfig.' },
    { id: 'libpulse0', label: 'libpulse0', type: 'dependency', size_mb: 1.9, description: 'Клиентская библиотека звукового сервера PulseAudio.' },
    { id: 'libgl1', label: 'libgl1', type: 'dependency', size_mb: 0.8, description: 'Интерфейс OpenGL (GLVND).' },
    { id: 'libxext6', label: 'libxext6', type: 'dependency', size_mb: 0.2, description: 'Расширения X11.' },
    { id: 'libsqlite3-0', label: 'libsqlite3-0', type: 'dependency', size_mb: 2.0, description: 'Встраиваемая база данных SQLite.' },
    { id: 'libxml2', label: 'libxml2', type: 'dependency', size_mb: 2.3, description: 'XML-парсер libxml2.' },
    { id: 'libjpeg62-turbo', label: 'libjpeg62-turbo', type: 'dependency', size_mb: 0.6, description: 'Библиотека декодирования JPEG.' },
    { id: 'libpng16-16', label: 'libpng16-16', type: 'dependency', size_mb: 0.4, description: 'Библиотека работы с PNG.' },
    { id: 'libdbus-1-3', label: 'libdbus-1-3', type: 'dependency', size_mb: 0.2, description: 'Клиентская библиотека D-Bus.' },

    // --- Кандидаты в сироты ---
    { id: 'python2.7', label: 'python2.7', type: 'orphan', size_mb: 18.2, description: 'Устаревший Python 2.7 — остался после старого скрипта.' },
    { id: 'libpython2.7-minimal', label: 'libpython2.7-minimal', type: 'orphan', size_mb: 2.8, description: 'Минимальная библиотека Python 2.7.' },
    { id: 'linux-image-6.5.0-27-generic', label: 'linux-image-6.5.0-27', type: 'orphan', size_mb: 95.3, description: 'Старое ядро Linux 6.5.0-27 — занимает место на диске.' },
    { id: 'linux-headers-6.5.0-27-generic', label: 'linux-headers-6.5.0-27', type: 'orphan', size_mb: 42.7, description: 'Заголовки старого ядра Linux 6.5.0-27.' },
    { id: 'gconf2-common', label: 'gconf2-common', type: 'orphan', size_mb: 0.5, description: 'Файлы устаревшей системы настроек GConf.' },
    { id: 'libqt4-dbus', label: 'libqt4-dbus', type: 'orphan', size_mb: 0.7, description: 'D-Bus-модуль старой ветки Qt 4.' }
  ],
  links: [
    // firefox
    { source: 'firefox', target: 'libgtk-3-0' },
    { source: 'firefox', target: 'libglib2.0-0' },
    { source: 'firefox', target: 'libx11-6' },
    { source: 'firefox', target: 'libasound2' },
    { source: 'firefox', target: 'libavcodec60' },
    { source: 'firefox', target: 'libpulse0' },
    { source: 'firefox', target: 'libfreetype6' },
    { source: 'firefox', target: 'libfontconfig1' },
    { source: 'firefox', target: 'libdbus-1-3' },
    { source: 'firefox', target: 'libstdc++6' },
    { source: 'firefox', target: 'libc6' },

    // code
    { source: 'code', target: 'libgtk-3-0' },
    { source: 'code', target: 'libglib2.0-0' },
    { source: 'code', target: 'libx11-6' },
    { source: 'code', target: 'libasound2' },
    { source: 'code', target: 'libstdc++6' },
    { source: 'code', target: 'libc6' },
    { source: 'code', target: 'libcurl4' },
    { source: 'code', target: 'libssl3' },

    // gimp
    { source: 'gimp', target: 'libgtk-3-0' },
    { source: 'gimp', target: 'libglib2.0-0' },
    { source: 'gimp', target: 'libx11-6' },
    { source: 'gimp', target: 'libjpeg62-turbo' },
    { source: 'gimp', target: 'libpng16-16' },
    { source: 'gimp', target: 'libfreetype6' },
    { source: 'gimp', target: 'libfontconfig1' },
    { source: 'gimp', target: 'libc6' },

    // vlc
    { source: 'vlc', target: 'libqt5widgets5' },
    { source: 'vlc', target: 'libqt5gui5' },
    { source: 'vlc', target: 'libqt5core5t64' },
    { source: 'vlc', target: 'libavcodec60' },
    { source: 'vlc', target: 'libavformat60' },
    { source: 'vlc', target: 'libpulse0' },
    { source: 'vlc', target: 'libx11-6' },
    { source: 'vlc', target: 'libc6' },
    { source: 'vlc', target: 'libstdc++6' },

    // libreoffice
    { source: 'libreoffice', target: 'libgtk-3-0' },
    { source: 'libreoffice', target: 'libx11-6' },
    { source: 'libreoffice', target: 'libfreetype6' },
    { source: 'libreoffice', target: 'libfontconfig1' },
    { source: 'libreoffice', target: 'libxml2' },
    { source: 'libreoffice', target: 'libc6' },
    { source: 'libreoffice', target: 'libstdc++6' },
    { source: 'libreoffice', target: 'libcurl4' },

    // steam
    { source: 'steam', target: 'libgtk-3-0' },
    { source: 'steam', target: 'libgl1' },
    { source: 'steam', target: 'libx11-6' },
    { source: 'steam', target: 'libxext6' },
    { source: 'steam', target: 'libasound2' },
    { source: 'steam', target: 'libpulse0' },
    { source: 'steam', target: 'libc6' },
    { source: 'steam', target: 'libstdc++6' },
    { source: 'steam', target: 'libcurl4' },
    { source: 'steam', target: 'python3' },

    // docker-ce
    { source: 'docker-ce', target: 'libc6' },
    { source: 'docker-ce', target: 'libstdc++6' },
    { source: 'docker-ce', target: 'libcurl4' },
    { source: 'docker-ce', target: 'libssl3' },
    { source: 'docker-ce', target: 'libsqlite3-0' },

    // neovim
    { source: 'neovim', target: 'libc6' },
    { source: 'neovim', target: 'libglib2.0-0' },
    { source: 'neovim', target: 'libsqlite3-0' },

    // зависимости библиотек
    { source: 'libgtk-3-0', target: 'libglib2.0-0' },
    { source: 'libgtk-3-0', target: 'libx11-6' },
    { source: 'libgtk-3-0', target: 'libwayland-client0' },
    { source: 'libgtk-3-0', target: 'libfreetype6' },
    { source: 'libgtk-3-0', target: 'libfontconfig1' },
    { source: 'libgtk-3-0', target: 'libdbus-1-3' },
    { source: 'libgtk-3-0', target: 'libc6' },

    { source: 'libqt5widgets5', target: 'libqt5gui5' },
    { source: 'libqt5widgets5', target: 'libqt5core5t64' },
    { source: 'libqt5widgets5', target: 'libx11-6' },
    { source: 'libqt5widgets5', target: 'libc6' },
    { source: 'libqt5widgets5', target: 'libstdc++6' },

    { source: 'libqt5gui5', target: 'libqt5core5t64' },
    { source: 'libqt5gui5', target: 'libx11-6' },
    { source: 'libqt5gui5', target: 'libfreetype6' },
    { source: 'libqt5gui5', target: 'libfontconfig1' },
    { source: 'libqt5gui5', target: 'libc6' },
    { source: 'libqt5gui5', target: 'libstdc++6' },
    { source: 'libqt5gui5', target: 'libglib2.0-0' },

    { source: 'libqt5core5t64', target: 'libc6' },
    { source: 'libqt5core5t64', target: 'libstdc++6' },
    { source: 'libqt5core5t64', target: 'libglib2.0-0' },

    { source: 'libavformat60', target: 'libavcodec60' },
    { source: 'libavformat60', target: 'libc6' },
    { source: 'libavformat60', target: 'libstdc++6' },

    { source: 'libavcodec60', target: 'libc6' },
    { source: 'libavcodec60', target: 'libstdc++6' },

    { source: 'libpulse0', target: 'libglib2.0-0' },
    { source: 'libpulse0', target: 'libdbus-1-3' },
    { source: 'libpulse0', target: 'libc6' },

    { source: 'libglib2.0-0', target: 'libc6' },
    { source: 'libx11-6', target: 'libc6' },
    { source: 'libwayland-client0', target: 'libc6' },
    { source: 'libasound2', target: 'libc6' },
    { source: 'libcurl4', target: 'libssl3' },
    { source: 'libcurl4', target: 'libc6' },
    { source: 'libssl3', target: 'libc6' },
    { source: 'libfreetype6', target: 'libpng16-16' },
    { source: 'libfreetype6', target: 'libc6' },
    { source: 'libfontconfig1', target: 'libfreetype6' },
    { source: 'libfontconfig1', target: 'libc6' },
    { source: 'libxml2', target: 'libc6' },
    { source: 'libjpeg62-turbo', target: 'libc6' },
    { source: 'libpng16-16', target: 'libc6' },
    { source: 'libsqlite3-0', target: 'libc6' },
    { source: 'libgl1', target: 'libx11-6' },
    { source: 'libgl1', target: 'libc6' },
    { source: 'libxext6', target: 'libx11-6' },
    { source: 'libxext6', target: 'libc6' },
    { source: 'libdbus-1-3', target: 'libc6' },
    { source: 'libstdc++6', target: 'libgcc-s1' },
    { source: 'libstdc++6', target: 'libc6' },
    { source: 'libgcc-s1', target: 'libc6' },

    { source: 'python3', target: 'libpython3.12' },
    { source: 'python3', target: 'python3-minimal' },
    { source: 'python3', target: 'libc6' },
    { source: 'python3-minimal', target: 'libpython3.12' },
    { source: 'python3-minimal', target: 'libc6' },
    { source: 'libpython3.12', target: 'libssl3' },
    { source: 'libpython3.12', target: 'libsqlite3-0' },
    { source: 'libpython3.12', target: 'libc6' },

    // сироты
    { source: 'python2.7', target: 'libc6' },
    { source: 'python2.7', target: 'libpython2.7-minimal' },
    { source: 'libpython2.7-minimal', target: 'libc6' },
    { source: 'linux-image-6.5.0-27-generic', target: 'libc6' },
    { source: 'linux-headers-6.5.0-27-generic', target: 'libc6' },
    { source: 'gconf2-common', target: 'libglib2.0-0' },
    { source: 'gconf2-common', target: 'libc6' },
    { source: 'libqt4-dbus', target: 'libglib2.0-0' },
    { source: 'libqt4-dbus', target: 'libc6' }
  ]
};
