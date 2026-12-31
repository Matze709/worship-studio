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

    def test_license_holder_requires_server_verified_active_license(self):
        valid={"valid":True,"device_active":True,"customer_label":" EFK-Rosenstein "}
        self.assertEqual(license_gate.license_customer_label(valid),"EFK-Rosenstein")
        for value in (None,"",42,["EFK-Rosenstein"]):
            self.assertEqual(license_gate.license_customer_label(dict(valid,customer_label=value)),
                             "Nicht vom Lizenzserver bereitgestellt")
        self.assertEqual(license_gate.license_customer_label(dict(valid,valid=False)),"—")
        self.assertEqual(license_gate.license_customer_label(dict(valid,device_active=False)),"—")
        self.assertEqual(license_gate.license_customer_label({}),"—")

    @patch("license_gate.urllib.request.urlopen")
    def test_status_preserves_customer_label_and_device_counts(self,call):
        import json
        payload={"valid":True,"device_active":True,"reason":"active",
                 "customer_label":"EFK-Rosenstein","max_devices":5,"used_devices":2,
                 "free_devices":3,"expires_at":None}
        call.return_value.__enter__.return_value.read.return_value=json.dumps(payload).encode()
        response=license_gate.request_license("test-key","test-device","status")
        self.assertEqual(license_gate.license_customer_label(response),"EFK-Rosenstein")
        self.assertEqual(license_gate.license_summary(response),"Unbefristet")
        self.assertEqual(response["max_devices"],5)

if __name__ == "__main__":
    unittest.main()
