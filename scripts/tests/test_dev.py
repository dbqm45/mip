import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import dev  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


class DevScript(unittest.TestCase):
    def test_the_local_sign_in_is_on_by_default_with_the_confirmation_the_backend_wants(self):
        env = dev.api_environment(base={})
        self.assertEqual(env["MIP_AUTH_MODE"], "dev")
        config = (ROOT / "backend" / "mip" / "config.py").read_text(encoding="utf-8")
        wanted = re.search(r'DEV_SIGN_IN_CONFIRMATION = "([^"]+)"', config).group(1)
        self.assertEqual(env["MIP_AUTH_DEV_CONFIRM"], wanted)
        self.assertIn("domain_expert", env["MIP_AUTH_ROLES"])

    def test_no_auth_leaves_the_sign_in_off(self):
        env = dev.api_environment(auth=False, base={})
        self.assertNotIn("MIP_AUTH_MODE", env)
        self.assertNotIn("MIP_AUTH_DEV_CONFIRM", env)

    def test_the_demo_can_be_left_out_and_it_has_its_own_database(self):
        env = dev.api_environment(demo=False, base={})
        self.assertEqual(env["MIP_SEED_DEMO"], "false")
        self.assertTrue(env["MIP_DATABASE_URL"].endswith("mip-dev.db"))
        self.assertNotIn("mip.db", env["MIP_DATABASE_URL"].replace("mip-dev.db", ""))  # not the development database

    def test_what_the_caller_set_is_kept(self):
        env = dev.api_environment(base={"MIP_AI_PROVIDER": "anthropic", "MIP_AUTH_MODE": "none", "MIP_DATABASE_URL": "sqlite:///x.db"})
        self.assertEqual(env["MIP_AI_PROVIDER"], "anthropic")
        self.assertEqual(env["MIP_AUTH_MODE"], "none")
        self.assertEqual(env["MIP_DATABASE_URL"], "sqlite:///x.db")

    def test_the_ports_are_the_ones_of_the_proxy_of_the_interface(self):
        vite = (ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
        self.assertIn(f"localhost:{dev.API_PORT}", vite)
        self.assertIn(f"port: {dev.UI_PORT}", vite)


if __name__ == "__main__":
    unittest.main()