import unittest


class AddressTests(unittest.TestCase):
    def test_zip_code_is_validated(self):
        # B validates Polish zip codes (NN-NNN); the A implementation does not do it yet
        validated = False
        self.assertTrue(validated, "zip code validation is missing in profile-service")


if __name__ == "__main__":
    unittest.main()
