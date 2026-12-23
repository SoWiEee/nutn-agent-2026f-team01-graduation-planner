"""Expiry, room and single use, with a clock the test moves by hand."""

import unittest
from typing import Any

from nutn_agent.short_lived import Full, ShortLived


class ShortLivedTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0

    def store(self, **options: Any) -> ShortLived[dict]:
        return ShortLived(ttl=10, cap=2, clock=lambda: self.now, **options)

    def test_an_entry_expires_at_its_deadline_and_touch_restarts_it(self):
        store = self.store()
        fixed, touched = store.add({}), store.add({"touched": True})
        self.now += 6
        store.touch(touched)
        self.now += 4
        self.assertIsNone(store.get(fixed))
        self.assertEqual({"touched": True}, store.get(touched))
        store.touch(fixed)
        self.assertEqual(1, len(store))

    def test_a_popped_entry_is_gone_and_an_expired_one_cannot_be_popped(self):
        store = self.store()
        first, late = store.add({"n": 1}), store.add({"n": 2})
        self.assertEqual({"n": 1}, store.pop(first))
        self.assertIsNone(store.pop(first))
        self.now += 10
        self.assertIsNone(store.pop(late))

    def test_a_full_store_drops_the_entry_nearest_its_deadline(self):
        dropped: list[str] = []
        store = self.store(on_drop=dropped.append)
        first = store.add({})
        self.now += 1
        second = store.add({})
        store.touch(first)
        self.now += 1
        store.touch(first)
        store.add({})
        self.assertEqual([second], dropped)
        self.assertIsNotNone(store.get(first))

    def test_entries_in_use_outlive_their_deadline_and_are_never_dropped(self):
        store = self.store(in_use=lambda value: value["busy"])
        busy = [store.add({"busy": True}), store.add({"busy": True})]
        self.now += 50
        with self.assertRaises(Full):
            store.add({"busy": False})
        entry = store.get(busy[0])
        assert entry is not None
        entry["busy"] = False
        self.assertIsNone(store.get(busy[0]))

    def test_a_store_may_refuse_instead_of_dropping(self):
        store = self.store(drop_oldest=False)
        store.add({}, key="a")
        store.add({}, key="b")
        with self.assertRaises(Full):
            store.add({})
        self.assertIsNotNone(store.get("a"))


if __name__ == "__main__":
    unittest.main()
