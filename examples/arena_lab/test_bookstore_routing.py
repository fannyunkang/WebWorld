import unittest

from policies import NoMatch, choose_visible


class DirectShelfTest(unittest.TestCase):
    labels = ["Short Stories", "Mystery", "History", "Crime"]

    def test_genre_over_format(self):
        self.assertEqual(choose_visible("detective stories", self.labels, None, []), "Mystery")
        self.assertEqual(choose_visible("Short Stories", self.labels, None, []), "Short Stories")

    def test_insufficient_or_ambiguous_subject(self):
        for query in ("stories", "mystery crime", "detective"):
            labels = ["Short Stories", "History"] if query == "detective" else self.labels
            with self.assertRaises(NoMatch):
                choose_visible(query, labels, None, [])

    def test_poetic_forms_require_a_unique_menu_target(self):
        for query in ("verse", "poems", "Poem shelf"):
            hits = []
            self.assertEqual(choose_visible(query, ["Music", "Poetry"], None, hits), "Poetry")
            self.assertEqual(hits, [])
        for labels in (["Poetry Criticism", "Poetry Collections"], ["Music", "History"]):
            with self.assertRaises(NoMatch):
                choose_visible("verse", labels, None, [])
        self.assertEqual(choose_visible("verse", ["Verse", "Poetry"], None, []), "Verse")
