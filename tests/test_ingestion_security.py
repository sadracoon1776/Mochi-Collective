"""Regression tests for public-source DNS validation and pinned HTTPS connections."""
from __future__ import annotations

import http.client
import unittest
from unittest.mock import Mock, patch

from mochi.ingestion import _ValidatedHTTPSConnection, _public_addresses, _validate_public_https_url


class IngestionSecurityTests(unittest.TestCase):
    def test_nat64_private_ipv4_destination_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _validate_public_https_url("https://[64:ff9b::7f00:1]/")

    def test_ipv4_mapped_loopback_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _validate_public_https_url("https://[::ffff:127.0.0.1]/")

    def test_connection_uses_the_same_resolved_public_ip(self) -> None:
        fake_socket = Mock()
        wrapped_socket = Mock()
        fake_context = Mock()
        fake_context.wrap_socket.return_value = wrapped_socket
        resolved = [(2, 1, 6, "", ("93.184.216.34", 443))]
        connection = _ValidatedHTTPSConnection("example.org", timeout=5)
        connection._context = fake_context

        with patch("mochi.ingestion.socket.getaddrinfo", return_value=resolved) as resolve:
            with patch("mochi.ingestion.socket.create_connection", return_value=fake_socket) as connect:
                connection.connect()

        resolve.assert_called_once_with("example.org", 443, type=1)
        connect.assert_called_once_with(("93.184.216.34", 443), 5, None)
        fake_context.wrap_socket.assert_called_once_with(fake_socket, server_hostname="example.org")
        self.assertIs(connection.sock, wrapped_socket)

    def test_all_resolved_addresses_must_be_public(self) -> None:
        resolved = [
            (2, 1, 6, "", ("93.184.216.34", 443)),
            (2, 1, 6, "", ("127.0.0.1", 443)),
        ]
        with patch("mochi.ingestion.socket.getaddrinfo", return_value=resolved):
            with self.assertRaises(ValueError):
                _public_addresses("example.org", 443)


if __name__ == "__main__":
    unittest.main()
