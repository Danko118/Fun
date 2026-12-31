"""IPv4 discovery and optional mDNS for the single-process launcher."""
import asyncio
import ipaddress
import logging
import re
import socket
import sys
from contextlib import suppress

log = logging.getLogger(__name__)
VIRTUAL = re.compile(
    r"virtual|hyper-v|vmware|vbox|vpn|docker|tailscale|zerotier|wsl|wireguard|"
    r"^(?:br-|tun|tap|wg\d|veth|utun|ham|zt\w+)", re.I
)
SERVICE = "_http._tcp.local."
RU = {
    "local": "На этом устройстве", "lan": "В локальной сети", "games": "Игры",
    "avatars": "Аватары", "port": "Порт", "quit": "Для остановки нажмите Ctrl+C",
    "disabled": "отключён", "local_only": "доступ только на этом устройстве",
    "unavailable": "не удалось объявить имя, используйте IP",
    "no_lan": "нет подходящей локальной сети", "checking": "проверка имени",
    "qr": "QR для открытия Fun. Приглашение в комнату доступно в лобби.",
    "conflict": "Имя fun.local занято. Выбрано другое имя.",
    "qr_error": "Для подключения используйте адрес из консоли.",
}


def url(host, port):
    return f"http://{host}" + ("" if port == 80 else f":{port}")


def candidates():
    try:
        import ifaddr
        rows = [(ip.ip, adapter.nice_name, adapter.name)
                for adapter in ifaddr.get_adapters()
                for ip in adapter.ips if ip.is_IPv4]
    except Exception:
        rows = []
    if any(not value.startswith("127.") for value, _, _ in rows):
        return rows
    # Some Android environments restrict interface enumeration. Ask the OS
    # which source address it would select. No datagram is sent.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return [(probe.getsockname()[0], "", "")]
    except OSError:
        try:
            return [(row[4][0], "", "") for row in
                    socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
        except OSError:
            return []


def interfaces(bound):
    if bound != "0.0.0.0":
        return [] if ipaddress.ip_address(bound).is_loopback else [(bound, "", False)]
    found = {}
    for value, label, name in candidates():
        try:
            ip = ipaddress.IPv4Address(value)
        except ValueError:
            continue
        if (ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified
                or ip.is_reserved or not ip.is_private):
            continue
        virtual = bool(VIRTUAL.search(label or "") or VIRTUAL.search(name or ""))
        found[value] = (value, label or name or "", virtual)
    return sorted(found.values(), key=lambda row: (
        row[2], not row[0].startswith("192.168."), not row[0].startswith("10."), row[0]
    ))


async def register(zc, address, port):
    from zeroconf import AddressResolverIPv4, DNSQuestionType, NonUniqueNameException, ServiceInfo
    for index in range(1, 10):
        label = "fun" if index == 1 else f"fun-{index}"
        hostname = label + ".local"
        # Service instance uniqueness alone doesn't guarantee a free host name.
        if await AddressResolverIPv4(hostname + ".").async_request(
            zc.zeroconf, 1450, question_type=DNSQuestionType.QM
        ):
            continue
        info = ServiceInfo(SERVICE, f"{label}.{SERVICE}", server=hostname + ".",
                           port=port, parsed_addresses=[address], properties={"path": "/"})
        try:
            announced = await zc.async_register_service(info)
            await announced
            return hostname
        except NonUniqueNameException:
            continue
    raise RuntimeError("No free mDNS name")


class Network:
    def __init__(self, bound, port, enabled=True):
        self.bound = bound
        self.port = port
        self.enabled = enabled
        self.rows = []
        self.domain = None
        self.status = "disabled"
        self.zc = None
        self.task = None

    @property
    def primary(self):
        return next((ip for ip, _, virtual in self.rows if not virtual), None)

    async def withdraw(self):
        zc, self.zc = self.zc, None
        self.domain = None
        if zc is not None:
            try:
                # async_close also sends goodbye records for all registered services.
                await asyncio.wait_for(zc.async_close(), 4)
            except Exception as exc:
                log.warning("mDNS shutdown: %s", type(exc).__name__)

    async def publish(self):
        from zeroconf import IPVersion
        from zeroconf.asyncio import AsyncZeroconf
        self.zc = AsyncZeroconf(interfaces=[self.primary], ip_version=IPVersion.V4Only)
        self.domain = await register(self.zc, self.primary, self.port)
        self.status = "active"

    async def refresh(self):
        old = self.primary
        try:
            self.rows = await asyncio.wait_for(asyncio.to_thread(interfaces, self.bound), 3)
        except Exception as exc:
            log.warning("LAN: %s", type(exc).__name__)
            self.rows = []
        if self.domain and self.primary == old:
            return
        await self.withdraw()
        if not self.enabled:
            self.status = "disabled"
        elif not self.primary:
            self.status = "local_only" if self.bound != "0.0.0.0" else "no_lan"
        else:
            self.status = "checking"
            try:
                await asyncio.wait_for(self.publish(), 7)
            except Exception as exc:
                self.status = "unavailable"
                log.warning("mDNS: %s", type(exc).__name__)
                await self.withdraw()

    async def start(self, version, game_count, avatar_count):
        await self.refresh()
        self.banner(version, game_count, avatar_count)
        if self.bound == "0.0.0.0":
            self.task = asyncio.create_task(self.watch())

    async def watch(self):
        while True:
            await asyncio.sleep(45 if self.status == "unavailable" else 15)
            before = self.primary, self.domain, self.status
            await self.refresh()
            if before != (self.primary, self.domain, self.status):
                self.print_links()

    async def stop(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        await self.withdraw()

    def public(self, local, server_ip):
        rows = self.rows if local else [r for r in self.rows if r[0] == server_ip]
        domain = self.domain if local or self.primary == server_ip else None
        return {
            "addresses": [ip for ip, _, _ in rows],
            "interfaces": [{"ip": ip, "name": label if local else "", "virtual": virtual}
                           for ip, label, virtual in rows],
            "port": self.port,
            "domain": domain,
            "mdns": self.status if local or domain else "disabled",
            "primary": self.primary if local else server_ip,
        }

    def print_links(self):
        if self.primary:
            print(f"  {RU['lan']}: {url(self.primary, self.port)}")
        if self.domain and self.domain != "fun.local":
            print("  " + RU["conflict"])
        print("  mDNS:", url(self.domain, self.port) if self.domain else RU[self.status], flush=True)

    inventory = (0, 0, 0)

    def banner(self, version, game_count, avatar_count):
        if sys.stdout.isatty():
            print(r"""
   _____   _   _   _   _
  |  ___| | | | | | \ | |
  | |_    | | | | |  \| |
  |  _|   | |_| | | |\  |
  |_|      \___/  |_| \_|
""")
        print(f"  Fun | Local Games v{version}")
        tools, themes, languages = self.inventory
        print(f"  Инструменты: {tools}    Темы: {themes}    Языки: {languages}")
        print(f"  {RU['port']}: {self.port}    {RU['games']}: {game_count}    {RU['avatars']}: {avatar_count}")
        local = "127.0.0.1" if self.bound == "0.0.0.0" else self.bound
        print(f"  {RU['local']}: {url(local, self.port)}")
        self.print_links()
        if self.primary and sys.stdout.isatty():
            try:
                import segno
                print("  " + RU["qr"])
                segno.make_qr(url(self.primary, self.port), error="m").terminal(compact=True)
            except Exception:
                print("  " + RU["qr_error"])
        print("  " + RU["quit"] + "\n", flush=True)
