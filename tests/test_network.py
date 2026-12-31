import asyncio
import io
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from zeroconf import NonUniqueNameException

from app.network import Network, interfaces, register, url


class InterfaceTests(unittest.TestCase):
    def test_priority_and_scope(self):
        rows = [
            ("127.0.0.1", "localhost", ""),
            ("169.254.1.1", "link", ""),
            ("192.168.56.1", "VirtualBox", ""),
            ("10.0.0.8", "Wi-Fi", "wlan0"),
            ("10.0.0.8", "Wi-Fi", "wlan0"),
            ("192.168.2.1", "Ethernet", "tun0"),
        ]
        with patch("app.network.candidates", return_value=rows):
            found = interfaces("0.0.0.0")
        self.assertEqual(len(found), 3)
        self.assertEqual(found[0], ("10.0.0.8", "Wi-Fi", False))
        self.assertTrue(all(row[2] for row in found[1:]))
        self.assertEqual(interfaces("127.0.0.1"), [])
        self.assertEqual(interfaces("10.0.0.8"), [("10.0.0.8", "", False)])

    def test_url(self):
        self.assertEqual(url("fun.local", 80), "http://fun.local")
        self.assertEqual(url("fun-2.local", 8082), "http://fun-2.local:8082")

    def test_console_qr_uses_ip(self):
        n = Network("0.0.0.0", 8081)
        n.rows = [("192.168.1.1", "Wi-Fi", False)]
        n.domain, n.status = "fun.local", "active"
        output = io.StringIO()
        with patch("sys.stdout", output), patch.object(output, "isatty", return_value=True), patch("segno.make_qr") as make:
            n.banner("0.6.0", 2, 8)
        make.assert_called_once_with("http://192.168.1.1:8081", error="m")
        self.assertIn("http://fun.local:8081", output.getvalue())

    def test_remote_client_only_sees_its_interface(self):
        n = Network("0.0.0.0", 80)
        n.rows = [("192.168.1.9", "LAN", False), ("10.1.1.9", "VPN", True)]
        n.domain, n.status = "fun.local", "active"
        self.assertEqual(n.public(True, "127.0.0.1")["domain"], "fun.local")
        guest = n.public(False, "10.1.1.9")
        self.assertEqual(guest["addresses"], ["10.1.1.9"])
        self.assertIsNone(guest["domain"])
        self.assertEqual(guest["interfaces"][0]["name"], "")


class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_conflicting_hostname_and_service(self):
        zc = MagicMock()
        sent = asyncio.get_running_loop().create_future()
        sent.set_result(None)
        zc.async_register_service = AsyncMock(side_effect=[NonUniqueNameException(), sent])
        with patch("zeroconf.AddressResolverIPv4") as resolver:
            resolver.return_value.async_request = AsyncMock(side_effect=[True, False, False])
            self.assertEqual(await register(zc, "10.0.0.1", 8082), "fun-3.local")
        info = zc.async_register_service.call_args.args[0]
        self.assertEqual(info.server, "fun-3.local.")
        self.assertEqual(info.port, 8082)
        self.assertEqual(info.parsed_addresses(), ["10.0.0.1"])

    async def test_disabled_local_and_virtual(self):
        for bound, enabled, state in [("127.0.0.1", True, "local_only"), ("0.0.0.0", True, "no_lan"),
                                      ("10.1.1.1", False, "disabled")]:
            n = Network(bound, 80, enabled)
            with patch("app.network.candidates", return_value=[("10.1.1.1", "VirtualBox", "")]):
                await n.refresh()
            self.assertIsNone(n.zc)
            self.assertEqual(n.status, state)

    async def test_enumeration_failure(self):
        n = Network("0.0.0.0", 8080)
        with patch("app.network.interfaces", side_effect=PermissionError()), self.assertLogs("app.network"):
            await n.refresh()
        self.assertEqual(n.status, "no_lan")
        self.assertFalse(n.rows)

    async def test_multicast_failure_preserves_ip(self):
        n = Network("10.1.1.1", 8080)
        client = AsyncMock()
        with patch("zeroconf.asyncio.AsyncZeroconf", return_value=client), self.assertLogs("app.network"):
            with patch("app.network.register", side_effect=OSError("blocked")):
                await n.refresh()
        self.assertEqual(n.status, "unavailable")
        self.assertEqual(n.primary, "10.1.1.1")
        self.assertIsNone(n.domain)
        client.async_close.assert_awaited_once()

    async def test_republish_on_address_change_and_close(self):
        n = Network("0.0.0.0", 8080)
        old, new = AsyncMock(), AsyncMock()
        rows = [[("10.0.0.1", "", False)], [("10.0.0.2", "", False)]]
        with patch("app.network.interfaces", side_effect=rows), patch.object(n, "banner"), \
                patch("zeroconf.asyncio.AsyncZeroconf", side_effect=[old, new]), \
                patch("app.network.register", return_value="fun.local") as publish:
            await n.start("0.6.0", 2, 8)
            await n.refresh()
            old.async_close.assert_awaited_once()
            publish.assert_awaited_with(new, "10.0.0.2", 8080)
            await n.stop()
        new.async_close.assert_awaited_once()
        self.assertTrue(n.task.done())
        self.assertIsNone(n.domain)
