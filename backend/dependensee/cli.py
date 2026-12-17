"""Командная строка DependenSee."""

import argparse
import os
import socket

import uvicorn

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8000


def port_number(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("порт должен быть целым числом") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("порт должен быть в диапазоне 1–65535")
    return port


def _default_port() -> int:
    try:
        return port_number(os.environ.get("DEPENDENSE_PORT", str(DEFAULT_PORT)))
    except argparse.ArgumentTypeError:
        return DEFAULT_PORT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="DependenSee",
        description="Запуск DependenSee — интерактивной карты зависимостей пакетов Linux.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "-p",
        "--port",
        type=port_number,
        default=_default_port(),
        metavar="PORT",
        help="порт HTTP-сервера",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("DEPENDENSE_HOST", DEFAULT_HOST),
        metavar="HOST",
        help="адрес, на котором слушать; 0.0.0.0 — все интерфейсы",
    )
    return parser


def _ssh_server_address() -> str | None:
    fields = os.environ.get("SSH_CONNECTION", "").split()
    if len(fields) < 3:
        return None
    address = fields[2]
    if not address or address.startswith("127.") or ":" in address:
        return None
    return address


def _interface_addresses() -> list[str]:
    try:
        import fcntl
        import struct
    except ImportError:
        return []

    request = 0x8915  # SIOCGIFADDR
    physical: list[str] = []
    virtual: list[str] = []
    for _, name in socket.if_nameindex():
        if name == "lo":
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                data = fcntl.ioctl(
                    sock.fileno(),
                    request,
                    struct.pack("256s", name[:15].encode()),
                )
            except OSError:
                continue
        address = socket.inet_ntoa(data[20:24])
        if address.startswith(("127.", "169.254.")):
            continue
        bucket = physical if os.path.exists(f"/sys/class/net/{name}/device") else virtual
        if address not in bucket:
            bucket.append(address)
    return physical or virtual


def _default_route_address() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("1.1.1.1", 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def _lan_addresses() -> list[str]:
    addresses: list[str] = []
    candidates = [_ssh_server_address(), *_interface_addresses()]
    if not any(candidates):
        candidates.append(_default_route_address())
    for address in candidates:
        if address and not address.startswith("127.") and address not in addresses:
            addresses.append(address)
    return addresses


def format_banner(host: str, port: int) -> str:
    wildcard = host in ("", "0.0.0.0", "::", "[::]")
    lan = _lan_addresses() if wildcard else []
    primary = lan[0] if lan else ("127.0.0.1" if wildcard else host)
    primary_url = f"http://{primary}:{port}/"

    lines = ["", f"DependenSee: {primary_url}"]

    local_url = f"http://127.0.0.1:{port}/"
    if wildcard and local_url != primary_url:
        lines.append(f"  Локально: {local_url}")

    for address in lan[1:]:
        lines.append(f"  В сети:   http://{address}:{port}/")

    lines.append(f"  API:      {primary_url}api/docs")
    lines.append("  Остановка: Ctrl+C")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(format_banner(args.host, args.port), flush=True)

    try:
        uvicorn.run("dependensee.main:app", host=args.host, port=args.port, reload=False)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
