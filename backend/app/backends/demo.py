from ..models import Inventory, Package
from .base import PackageBackend

MB = 1024 * 1024


class DemoBackend(PackageBackend):
    id = "demo"
    title = "Демо-данные"
    source = "demo"
    description = "Синтетический граф для разработки и тестов."

    def available(self) -> tuple[bool, str]:
        return True, ""

    def load(self) -> Inventory:
        packages = {
            "base": Package(
                name="base",
                version="1",
                description="Защищённый системный набор.",
                size_bytes=1 * MB,
                manual=True,
                depends=["libc"],
                repository="demo",
            ),
            "libc": Package(
                name="libc",
                version="1",
                description="Базовая библиотека C.",
                size_bytes=13 * MB,
                depends=[],
                repository="demo",
            ),
            "libfoo": Package(
                name="libfoo",
                version="1",
                description="Библиотека libfoo.",
                size_bytes=20 * MB,
                depends=["libc"],
                repository="demo",
            ),
            "app": Package(
                name="app",
                version="1",
                description="Приложение, установленное вручную.",
                size_bytes=50 * MB,
                manual=True,
                depends=["libfoo"],
                optdepends=["optlib: дополнительная функция"],
                repository="demo",
            ),
            "orphan": Package(
                name="orphan",
                version="1",
                description="Прямая сирота.",
                size_bytes=10 * MB,
                depends=["tail"],
                repository="demo",
            ),
            "tail": Package(
                name="tail",
                version="1",
                description="Зависимость сироты.",
                size_bytes=5 * MB,
                depends=["libc"],
                repository="demo",
            ),
            "safe": Package(
                name="safe",
                version="1",
                description="Сирота без опциональных зависимых.",
                size_bytes=1 * MB,
                depends=[],
                repository="demo",
            ),
            "optlib": Package(
                name="optlib",
                version="1",
                description="Нужна только опционально.",
                size_bytes=2 * MB,
                depends=[],
                repository="demo",
            ),
            "pinned": Package(
                name="pinned",
                version="1",
                description="Закреплённая зависимость.",
                size_bytes=7 * MB,
                depends=[],
                repository="demo",
                pinned=True,
            ),
        }

        return Inventory(
            packages=packages,
            backend=self.id,
            distro="Demo Linux",
            source=self.source,
            protected_roots=["base"],
            warnings=["используются синтетические данные"],
        )
