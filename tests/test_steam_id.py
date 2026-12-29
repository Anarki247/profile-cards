"""Offline examples for Steam Community identity resolution."""

import unittest
from unittest.mock import patch

from profile_cards import steam_id
from profile_cards.common import Problem


STEAM_ID = "76561197960265729"
XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f"<profile><steamID64>{STEAM_ID}</steamID64>"
    "<customURL><![CDATA[Sample_Name-42]]></customURL></profile>"
)


class ResolveTests(unittest.TestCase):
    def setUp(self):
        mock_page = patch.object(steam_id, "public_page", return_value=XML)
        self.fetch = mock_page.start()
        self.addCleanup(mock_page.stop)

    def test_numeric_profiles_need_no_request(self):
        for value in (
            f"  {STEAM_ID}  ",
            f"https://steamcommunity.com/profiles/{STEAM_ID}/",
            f"https://steamcommunity.com/profiles/{STEAM_ID}/myworkshopfiles/?appid=42",
            f"https://steamcommunity.com/profiles/{STEAM_ID}/sharedfiles",
        ):
            with self.subTest(value=value):
                self.assertEqual(steam_id.resolve(value), STEAM_ID)
        self.fetch.assert_not_called()

    def test_custom_urls_use_only_the_validated_name(self):
        for value in (
            "sample_Name-42",
            "https://steamcommunity.com/id/sample_Name-42",
            "https://STEAMCOMMUNITY.COM/id/sample_Name-42/",
            "https://steamcommunity.com/id/sample_Name-42/myworkshopfiles/?appid=42",
            "https://steamcommunity.com/id/sample_Name-42/workshop/#section",
            "https://steamcommunity.com/id/sample_Name-42/?next=https://example.org/",
        ):
            with self.subTest(value=value):
                self.fetch.reset_mock()
                self.assertEqual(steam_id.resolve(value), STEAM_ID)
                self.fetch.assert_called_once_with(
                    "https://steamcommunity.com/id/sample_Name-42/?xml=1"
                )

    def test_explicit_id_path_can_identify_a_numeric_vanity_name(self):
        self.fetch.return_value = f"<profile><steamID64>{STEAM_ID}</steamID64></profile>"
        self.assertEqual(steam_id.resolve("https://steamcommunity.com/id/123/"), STEAM_ID)
        self.fetch.assert_called_once_with("https://steamcommunity.com/id/123/?xml=1")

    def test_bad_inputs_never_trigger_requests(self):
        for value in (
            "", "   ", "Display Name", "12345", "１" * 17, "name\nother",
            "https://steamcommunity.com/profiles/wrong",
            "https://steamcommunity.com/id/",
            "https://steamcommunity.com/id/../other",
            "https://steamcommunity.com/id/user%2Fother",
            "https://steamcommunity.com/sharedfiles/filedetails/?id=42",
            "https://steamcommunity.com/id/sample/friends",
            "http://steamcommunity.com/id/sample",
            "https://steamcommunity.com.example.org/id/sample",
            "https://steamcommunity.com@localhost/id/sample",
            "https://localhost@steamcommunity.com/id/sample",
            "https://steamcommunity.com:9000/id/sample",
            "https://steamcommunity.com\\@example.org/id/sample",
            "//steamcommunity.com/id/sample",
            "file:///example",
        ):
            with self.subTest(value=value), self.assertRaises(Problem):
                steam_id.resolve(value)
        self.fetch.assert_not_called()

    def test_only_one_matching_profile_id_is_accepted(self):
        for response in (
            "", "<html>unavailable</html>", "<response><error>Not found</error></response>",
            "<profile><steamID64>123</steamID64></profile>",
            f"<profile><friend><steamID64>{STEAM_ID}</steamID64></friend></profile>",
            f"<profile><steamID64>{STEAM_ID}</steamID64><steamID64>{STEAM_ID}</steamID64></profile>",
            f"<profile><steamID64>{STEAM_ID}</steamID64><customURL>another</customURL></profile>",
            f'<!DOCTYPE profile [<!ENTITY id "{STEAM_ID}">]>'
            "<profile><steamID64>&id;</steamID64></profile>",
        ):
            with self.subTest(response=response), self.assertRaises(Problem):
                self.fetch.return_value = response
                steam_id.resolve("sample")

    def test_redirect_or_transport_rejection_propagates(self):
        self.fetch.side_effect = Problem("Rejected redirect")
        with self.assertRaisesRegex(Problem, "Rejected redirect"):
            steam_id.resolve("sample")
        self.fetch.assert_called_once()
