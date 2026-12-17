def compare_debian_versions(left: str, right: str) -> int:
    left_epoch, left_upstream, left_revision = _debian_parts(left)
    right_epoch, right_upstream, right_revision = _debian_parts(right)

    if left_epoch != right_epoch:
        return -1 if left_epoch < right_epoch else 1

    result = _debian_verrevcmp(left_upstream, right_upstream)
    if result:
        return result
    return _debian_verrevcmp(left_revision, right_revision)


def compare_rpm_versions(left: str, right: str) -> int:
    left_epoch, left_version = _rpm_parts(left)
    right_epoch, right_version = _rpm_parts(right)

    if left_epoch != right_epoch:
        return -1 if left_epoch < right_epoch else 1
    return _rpm_vercmp(left_version, right_version)


def _debian_parts(version: str) -> tuple[int, str, str]:
    epoch = 0
    rest = version.strip()

    if ":" in rest:
        epoch_text, _, candidate = rest.partition(":")
        if epoch_text.isdigit():
            epoch = int(epoch_text)
            rest = candidate

    if "-" in rest:
        upstream, _, revision = rest.rpartition("-")
        return epoch, upstream, revision
    return epoch, rest, "0"


def _debian_verrevcmp(left: str, right: str) -> int:
    left_index = 0
    right_index = 0

    while left_index < len(left) or right_index < len(right):
        while (
            left_index < len(left) and not left[left_index].isdigit()
        ) or (
            right_index < len(right) and not right[right_index].isdigit()
        ):
            left_char = left[left_index] if left_index < len(left) else ""
            right_char = right[right_index] if right_index < len(right) else ""
            result = _debian_order(left_char) - _debian_order(right_char)
            if result:
                return -1 if result < 0 else 1
            if left_index < len(left):
                left_index += 1
            if right_index < len(right):
                right_index += 1

        while left_index < len(left) and left[left_index] == "0":
            left_index += 1
        while right_index < len(right) and right[right_index] == "0":
            right_index += 1

        left_start = left_index
        right_start = right_index
        while left_index < len(left) and left[left_index].isdigit():
            left_index += 1
        while right_index < len(right) and right[right_index].isdigit():
            right_index += 1

        left_length = left_index - left_start
        right_length = right_index - right_start
        if left_length != right_length:
            return -1 if left_length < right_length else 1
        if left[left_start:left_index] != right[right_start:right_index]:
            return -1 if left[left_start:left_index] < right[right_start:right_index] else 1

    return 0


def _debian_order(char: str) -> int:
    if not char:
        return 0
    if char == "~":
        return -1
    if char.isdigit():
        return 0
    if char.isalpha():
        return ord(char)
    return ord(char) + 256


def _rpm_parts(version: str) -> tuple[int, str]:
    if ":" in version:
        epoch_text, _, rest = version.partition(":")
        if epoch_text.isdigit():
            return int(epoch_text), rest
    return 0, version


def _rpm_vercmp(left: str, right: str) -> int:
    left_index = 0
    right_index = 0

    while left_index < len(left) or right_index < len(right):
        while (
            left_index < len(left)
            and not _is_alnum(left[left_index])
            and left[left_index] not in "~^"
        ):
            left_index += 1
        while (
            right_index < len(right)
            and not _is_alnum(right[right_index])
            and right[right_index] not in "~^"
        ):
            right_index += 1

        left_char = left[left_index] if left_index < len(left) else ""
        right_char = right[right_index] if right_index < len(right) else ""

        if left_char == "~" or right_char == "~":
            if left_char != "~":
                return 1
            if right_char != "~":
                return -1
            left_index += 1
            right_index += 1
            continue

        if left_char == "^" or right_char == "^":
            if left_index >= len(left):
                return -1
            if right_index >= len(right):
                return 1
            if left_char != "^":
                return 1
            if right_char != "^":
                return -1
            left_index += 1
            right_index += 1
            continue

        if left_index >= len(left) or right_index >= len(right):
            break

        left_start = left_index
        right_start = right_index

        if left[left_index].isdigit():
            while left_index < len(left) and left[left_index].isdigit():
                left_index += 1
            while right_index < len(right) and right[right_index].isdigit():
                right_index += 1
            numeric = True
        else:
            while left_index < len(left) and _is_alpha(left[left_index]):
                left_index += 1
            while right_index < len(right) and _is_alpha(right[right_index]):
                right_index += 1
            numeric = False

        if left_start == left_index:
            return -1
        if right_start == right_index:
            return 1 if numeric else -1

        if numeric:
            while left_start < left_index and left[left_start] == "0":
                left_start += 1
            while right_start < right_index and right[right_start] == "0":
                right_start += 1
            left_length = left_index - left_start
            right_length = right_index - right_start
            if left_length != right_length:
                return -1 if left_length < right_length else 1

        left_segment = left[left_start:left_index]
        right_segment = right[right_start:right_index]
        if left_segment != right_segment:
            for left_part, right_part in zip(left_segment, right_segment):
                if left_part != right_part:
                    return -1 if left_part < right_part else 1
            return -1 if len(left_segment) < len(right_segment) else 1

    if left_index < len(left):
        return 1
    if right_index < len(right):
        return -1
    return 0


def _is_alpha(char: str) -> bool:
    return "a" <= char <= "z" or "A" <= char <= "Z"


def _is_alnum(char: str) -> bool:
    return char.isdigit() or _is_alpha(char)
