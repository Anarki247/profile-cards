"""Offline Steam Community and Web API fixtures."""

import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from profile_cards import steam
from profile_cards.common import Problem


OWNER = "76561197960265729"
OTHER = "76561197960265730"
KEY = "test-key-not-for-public-mode"


def listing(first, last, total, ids):
    noun = "entry" if total == 1 else "entries"
    label = (
        '<div class="info workshopBrowsePagingInfo">'
        f"Showing <span>{first:,}</span> &ndash; {last:,} of {total:,} {noun}</div>"
    )
    links = "".join(
        f'<a class="preview ugc" data-publishedfileid="{fid}" '
        f'href="https://steamcommunity.com/sharedfiles/filedetails/?id={fid}"></a>'
        for fid in ids
    )
    return label + links + label


def item(fid, game=42, **changes):
    row = dict(result=1, publishedfileid=str(fid), creator=OWNER, title="  Example\nTitle ",
               visibility=0, banned=False, consumer_app_id=game, subscriptions=5,
               lifetime_subscriptions=12, favorited=2, views=23)
    row.update(changes)
    return row


def details(*rows):
    return {"response": {"result": 1, "publishedfiledetails": list(rows)}}


def api_page(start, total, *rows):
    records = []
    for row in rows:
        record = dict(row)
        record["consumer_appid"] = record.pop("consumer_app_id")
        record.setdefault("file_type", 0)
        records.append(record)
    return {"response": dict(startindex=start, total=total, publishedfiledetails=records)}


class SteamTests(unittest.TestCase):
    def setUp(self):
        page = patch.object(steam, "public_page", autospec=True)
        api = patch.object(steam, "fetch", autospec=True)
        self.page = page.start()
        self.addCleanup(page.stop)
        self.fetch = api.start()
        self.addCleanup(api.stop)

    def test_only_item_anchors_are_discovered(self):
        noise = (
            '<a href="/sharedfiles/filedetails/?id=2">Related item</a>'
            '<a class="not-ugc" data-publishedfileid="3"></a>'
            '<div class="ugc" data-publishedfileid="4"></div>'
            '<script>var link = \'<a class="ugc" data-publishedfileid="5"></a>\';</script>'
            '<!-- <a class="ugc" data-publishedfileid="6"></a> -->'
            '<a class="ugc" data-publishedfileid="7" href="/profiles/123/"></a>'
            '<a class="ugc" data-publishedfileid="8" '
            'href="https://example.org/sharedfiles/filedetails/?id=8"></a>'
            '<a class="ugc" data-publishedfileid="9" href="https://[invalid"></a>'
        )
        self.page.return_value = noise + listing(1, 1, 1, [1]).replace("&ndash;", "-")
        self.assertEqual(steam.discover(OWNER), ["1"])
        self.page.assert_called_once()

    def test_item_links_allow_legacy_markup_and_additional_parameters(self):
        href = 'href="https://steamcommunity.com/sharedfiles/filedetails/?id=1"'
        for link in ("", 'href="/sharedfiles/filedetails/?l=english&amp;id=1#comments"',
                     'href="//steamcommunity.com/workshop/filedetails?id=1"'):
            with self.subTest(link=link):
                self.page.return_value = listing(1, 1, 1, [1]).replace(href, link)
                self.assertEqual(steam.discover(OWNER), ["1"])
        self.fetch.assert_not_called()

    def test_missing_conflicting_or_duplicate_link_ids_abort_collection(self):
        for query in ("l=english", "id=2", "id=1&amp;id=2", "id=1&amp;id="):
            with self.subTest(query=query), self.assertRaises(Problem):
                self.page.return_value = listing(1, 1, 1, [1]).replace("?id=1", "?" + query)
                steam.collect(OWNER)
        self.fetch.assert_not_called()

    def test_public_pages_and_post_batches_never_use_key(self):
        self.page.side_effect = [listing(1, 30, 32, range(1, 31)), listing(31, 32, 32, [31, 32])]
        self.fetch.side_effect = [details(*(item(i) for i in range(1, 31))),
                                  details(item(32, game=99), item(31))]
        stats, items = steam.collect(OWNER, key=KEY)
        self.assertEqual(stats, dict(items=32, games=2, active=160, lifetime=384,
                                     favorites=64, views=736))
        self.assertEqual(items["32"], dict(title="Example Title", game=99, active=5,
                                          lifetime=12, favorites=2, views=23))
        self.assertEqual(set(items), {str(i) for i in range(1, 33)})
        self.assertEqual(self.page.call_count, 2)
        for i, request in enumerate(self.page.call_args_list, 1):
            url = urlsplit(request.args[0])
            self.assertEqual(url[:3], ("https", "steamcommunity.com",
                                       f"/profiles/{OWNER}/myworkshopfiles/"))
            self.assertEqual(parse_qs(url.query), dict(l=["english"], browsefilter=["myfiles"],
                                                       p=[str(i)], numperpage=["30"]))
        self.assertEqual(self.fetch.call_count, 2)
        for request, batch in zip(self.fetch.call_args_list, (range(1, 31), [31, 32])):
            self.assertEqual(request.args[0], "https://api.steampowered.com/"
                             "ISteamRemoteStorage/GetPublishedFileDetails/v1/")
            self.assertEqual(request.kwargs["headers"],
                             {"Content-Type": "application/x-www-form-urlencoded"})
            expected = {f"publishedfileids[{i}]": [str(fid)] for i, fid in enumerate(batch)}
            expected["itemcount"] = [str(len(batch))]
            self.assertEqual(parse_qs(request.kwargs["data"].decode("ascii")), expected)
        self.assertNotIn(KEY, str(self.page.call_args_list) + str(self.fetch.call_args_list))

    def test_private_profile_or_challenge_does_not_start_details(self):
        for html in ("", "<p>This profile is private.</p>", "<title>Verify you are human</title>",
                     '<a class="ugc" data-publishedfileid="123"></a>'):
            with self.subTest(html=html), self.assertRaisesRegex(Problem, "public Workshop"):
                self.page.return_value = html
                steam.collect(OWNER)
        self.fetch.assert_not_called()

    def test_listing_must_be_complete_and_consistent(self):
        first = listing(1, 2, 4, [1, 2])
        cases = {
            "repeated page": [first, first],
            "duplicate ID": [first, listing(3, 4, 4, [2, 4])],
            "missing item": [first, listing(3, 4, 4, [3])],
            "missing page": [first, ""],
            "changed total": [first, listing(3, 4, 5, [3, 4])],
            "skipped range": [first, listing(4, 4, 4, [4])],
            "inconsistent headers": [first + listing(1, 2, 3, [])],
            "above limit": [listing(1, 1, 3001, [1])],
            "invalid ID": [listing(1, 1, 1, ["1e5"])],
        }
        for reason, pages in cases.items():
            with self.subTest(reason=reason), self.assertRaises(Problem):
                self.page.side_effect = pages
                steam.collect(OWNER)
        self.fetch.assert_not_called()

    def test_page_limit_cannot_truncate_statistics(self):
        self.page.return_value = listing(1, 1, 2, [1])
        self.fetch.return_value = api_page(1, 2, item(1))
        with patch.object(steam, "_MAX_PAGES", 1):
            for mode in ("public", "api"):
                with self.subTest(mode=mode), self.assertRaises(Problem):
                    steam.collect(OWNER, mode, key=KEY)
        self.page.assert_called_once()
        self.fetch.assert_called_once()

    def test_manual_ids_deduplicate_and_filter_foreign_or_hidden_rows(self):
        self.fetch.return_value = details(
            item(2, creator=OTHER), item(1, banned=0), item(3, visibility=1),
            item(4, banned=True), item(5, file_type=2), item(6, subscriptions=0),
        )
        stats, items = steam.collect(OWNER, "items", key=KEY, item_ids="2, 1\n3\t4,5,2,6")
        self.assertEqual(set(items), {"1", "6"})
        self.assertEqual(stats, dict(items=2, games=1, active=5, lifetime=24,
                                     favorites=4, views=46))
        self.page.assert_not_called()
        self.fetch.assert_called_once()
        self.assertNotIn(KEY, str(self.fetch.call_args))
        self.assertNotIn("x-webapi-key", self.fetch.call_args.kwargs["headers"])
        form = parse_qs(self.fetch.call_args.kwargs["data"].decode("ascii"))
        self.assertEqual(form["itemcount"], ["6"])
        self.assertEqual([form[f"publishedfileids[{i}]"][0] for i in range(6)],
                         ["2", "1", "3", "4", "5", "6"])

    def test_no_verified_items_is_an_error(self):
        self.fetch.return_value = details(item(1, creator=OTHER), item(2, visibility=2))
        with self.assertRaisesRegex(Problem, "No verified"):
            steam.collect(OWNER, "items", item_ids="1,2")

    def test_invalid_inputs_never_send_requests(self):
        for sid in ("", "12", "x" * 17, "１" * 17, OWNER + "?page=2", None, int(OWNER)):
            for operation in (steam.discover, steam.collect):
                with self.subTest(sid=sid, operation=operation.__name__), self.assertRaises(Problem):
                    operation(sid)
        for ids in ("", "0", "1,-2", "1,abc", "３", "1" * 21, "1&key=x", "1," * 3000 + "2"):
            with self.subTest(ids=ids[:20]), self.assertRaises(Problem):
                steam.collect(OWNER, "items", item_ids=ids)
        for mode in ("wrong", [], "api"):
            with self.subTest(mode=mode), self.assertRaises(Problem):
                steam.collect(OWNER, mode)
        with self.assertRaises(Problem):
            steam.collect(OWNER, "items", item_ids=[1])
        for key in (None, "  ", 123):
            with self.subTest(key=key), self.assertRaises(Problem):
                steam.collect(OWNER, "api", key=key)
        self.page.assert_not_called()
        self.fetch.assert_not_called()

    def test_details_must_match_the_requested_ids(self):
        for response in (
            {}, {"response": None}, {"response": {"publishedfiledetails": "unavailable"}},
            {"response": {"result": 2, "publishedfiledetails": [item(1), item(2)]}},
            details(item(1)), details(item(1), item(1)), details(item(1), item(3)),
            details(item(1), item(2, result=9)), details(item(1), {"publishedfileid": "2"}),
        ):
            with self.subTest(response=response), self.assertRaises(Problem):
                self.fetch.return_value = response
                steam.collect(OWNER, "items", item_ids="1,2")

    def test_incomplete_second_batch_discards_the_first(self):
        self.fetch.side_effect = [details(*(item(i) for i in range(1, 31))), details()]
        with self.assertRaises(Problem):
            steam.collect(OWNER, "items", item_ids=",".join(map(str, range(1, 32))))
        self.assertEqual(self.fetch.call_count, 2)

    def test_invalid_fields_do_not_produce_partial_statistics(self):
        for changes in ({"subscriptions": -1}, {"lifetime_subscriptions": "12"}, {"views": True},
                        {"favorited": 0.5}, {"title": None}, {"visibility": None},
                        {"consumer_app_id": -1}):
            with self.subTest(changes=changes), self.assertRaises(Problem):
                self.fetch.return_value = details(item(1), item(2, **changes))
                steam.collect(OWNER, "items", item_ids="1,2")

    def test_api_pages_send_key_only_as_header_and_filter_before_counting(self):
        self.fetch.side_effect = [
            api_page(1, 6, item(1), item(2, visibility=2), item(3, banned=True)),
            api_page(4, 6, item(4, file_type=2), item(5, creator=OTHER), item(6, game=99)),
        ]
        stats, items = steam.collect(OWNER, "api", key=KEY)
        self.assertEqual(stats, dict(items=2, games=2, active=10, lifetime=24,
                                     favorites=4, views=46))
        self.assertEqual(set(items), {"1", "6"})
        self.assertEqual(items["6"]["game"], 99)
        self.page.assert_not_called()
        self.assertEqual(self.fetch.call_count, 2)
        for i, request in enumerate(self.fetch.call_args_list, 1):
            url = urlsplit(request.args[0])
            self.assertEqual(url[:3], ("https", "api.steampowered.com",
                                       "/IPublishedFileService/GetUserFiles/v1/"))
            self.assertEqual(parse_qs(url.query), dict(steamid=[OWNER], appid=["0"],
                             type=["myfiles"], filetype=["0"], page=[str(i)],
                             numperpage=["30"], return_vote_data=["false"]))
            self.assertNotIn(KEY, str(request.args))
            self.assertEqual(request.kwargs, {"headers": {"x-webapi-key": KEY}})

    def test_api_rejects_page_drift_empty_rows_and_invalid_ids(self):
        first = api_page(1, 2, item(1))
        for second in (first, api_page(2, 2, item(1)), api_page(2, 3, item(2)),
                       api_page(3, 2, item(2)), api_page(2, 2), api_page(2, 2, item("bad")),
                       api_page(2, 2, item(2), item(3)), {"response": {}}):
            with self.subTest(second=second), self.assertRaises(Problem):
                self.fetch.side_effect = [first, second]
                steam.collect(OWNER, "api", key=KEY)

    def test_request_errors_propagate_without_falling_back(self):
        self.page.side_effect = Problem("Redirect rejected")
        with self.assertRaisesRegex(Problem, "Redirect rejected"):
            steam.collect(OWNER, key=KEY)
        self.fetch.assert_not_called()
        self.fetch.side_effect = Problem("HTTP 403")
        with self.assertRaisesRegex(Problem, "HTTP 403"):
            steam.collect(OWNER, "api", key=KEY)
        self.page.assert_called_once()
        self.fetch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
