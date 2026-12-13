import unittest
from unittest.mock import patch, MagicMock
import license_gate

class LicenseTests(unittest.TestCase):
    @patch("license_gate.urllib.request.urlopen")
    def test_valid(self, call):
        call.return_value.__enter__.return_value.read.return_value = b'{"valid":true}'
        self.assertTrue(license_gate.verify("key","device"))
    @patch("license_gate.urllib.request.urlopen")
    def test_revoked(self, call):
        call.return_value.__enter__.return_value.read.return_value = b'{"valid":false}'
        self.assertFalse(license_gate.verify("key","device"))
    @patch("license_gate.urllib.request.urlopen",side_effect=OSError("offline"))
    def test_offline_fails_closed(self, call):
        with self.assertRaises(OSError):
            license_gate.verify("key","device")

if __name__ == "__main__":
    unittest.main()
