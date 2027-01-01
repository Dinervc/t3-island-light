import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from tools import deploy


class DeployTests(unittest.TestCase):
    def test_deploy_twice_then_restore_on_failed_health_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plist = root / "agent.plist"
            initial = {"Label": deploy.LABEL, "ProgramArguments": [
                "python3", str(deploy.ROOT / "status_server.py"), "--project", "/workspace"]}
            plist.write_bytes(plistlib.dumps(initial))
            phone = root / "phone.json"
            phone.write_text(json.dumps({"id": "com.dinervc.t3status", "script": "old", "prefs": [1]}))

            def copy(device, direction, path):
                src, dst = (phone, path) if direction == "from" else (path, phone)
                dst.write_bytes(src.read_bytes())

            with patch.object(deploy, "PLIST", plist), patch.object(deploy, "DATA", root), \
                    patch.object(deploy, "copy_widget", side_effect=copy), \
                    patch.object(deploy, "run"), patch.object(deploy, "verify") as verify, \
                    patch.object(deploy, "urlopen") as get, patch("builtins.print"), \
                    patch("sys.argv", ["deploy", "--device", "fixture"]), \
                    patch.object(deploy.subprocess, "check_output", return_value="1234567"), \
                    patch.object(deploy.subprocess, "run"):
                get.return_value.__enter__.return_value.headers = {
                    "X-T3-iPhone-Display": deploy.build_widget.phone_display()[0]}
                deploy.main()
                deploy.main()
                args = plistlib.loads(plist.read_bytes())["ProgramArguments"]
                self.assertEqual(args.count("--update-phone-display"), 1)
                self.assertEqual(args[2:4], ["--project", "/workspace"])
                self.assertEqual(json.loads(phone.read_bytes())["prefs"], [1])
                good = plist.read_bytes()
                phone.write_text(json.dumps({"id": "com.dinervc.t3status", "script": "saved"}))
                verify.side_effect = RuntimeError("no live status")
                with self.assertRaisesRegex(RuntimeError, "no live status"):
                    deploy.main()
                self.assertEqual(plist.read_bytes(), good)
                self.assertEqual(json.loads(phone.read_bytes())["script"], "saved")
