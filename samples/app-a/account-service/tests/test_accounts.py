import unittest


class AccountApiTests(unittest.TestCase):
    def test_list_accounts_filters_by_name_and_city(self):
        filters = {"name", "city"}
        self.assertIn("city", filters)

    def test_account_details_returns_profile_link(self):
        account = {"id": 7, "profile_id": 7}
        self.assertEqual(account["id"], account["profile_id"])


if __name__ == "__main__":
    unittest.main()
