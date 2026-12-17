RELATIONS = ("<=", ">=", "<<", ">>", "==", "!=", "=", "<", ">")


def parse_dep(spec: str) -> tuple[str, str, str]:
    spec = spec.strip()
    if not spec:
        return "", "", ""

    # Опциональные зависимости идут через ":".
    if ": " in spec:
        spec = spec.split(": ", 1)[0].strip()

    if spec.endswith(")") and "(" in spec:
        name, _, rest = spec.partition("(")
        inside = rest[:-1].strip()
        for op in RELATIONS:
            if inside.startswith(op):
                return name.strip(), op, inside[len(op) :].strip()
        return spec, "", ""

    # Ищем оператор, а не режем строку (иначе 7zip превращается в 7 и zip, а zip - хуйня)
    for index, char in enumerate(spec):
        if char not in "<>=!":
            continue
        if index + 1 < len(spec) and spec[index + 1] in "<>=":
            return (
                spec[:index].strip(),
                spec[index : index + 2],
                spec[index + 2 :].strip(),
            )
        return spec[:index].strip(), char, spec[index + 1 :].strip()

    return spec, "", ""


def parse_optdep(entry: str) -> str:
    entry = entry.replace("[installed]", "").strip()
    name, _, _ = parse_dep(entry)
    return name


def split_alternatives(group: str) -> list[str]:
    return [part.strip() for part in group.split("|") if part.strip()]


def compare_versions(left: str, right: str) -> int:
    if left == right:
        return 0
    try:
        import pyalpm

        return pyalpm.vercmp(left, right)
    except Exception:
        return (left > right) - (left < right)
