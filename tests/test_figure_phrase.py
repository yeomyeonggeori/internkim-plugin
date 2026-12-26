import unittest

import doc_fixture  # noqa: F401
from core.figure_phrase import figure_phrase


class FigurePhraseTest(unittest.TestCase):
    def test_a_phrase_is_split_at_its_number_and_reads_the_same_joined(self):
        cases = {
            "about $4,500": ("about", "$4,500", ""),
            "약 6.2시간": ("약", "6.2", "시간"),
            "7%": ("", "7", "%"),
            "6.2 hours (median 5.1)": ("", "6.2", " hours (median 5.1)"),
            "3조 2,000억 원": ("", "3조 2,000", "억 원"),
            "USD 4,500": ("USD", "4,500", ""),
            "US$1.2M": ("", "US$1.2", "M"),
            "−3.2%p": ("", "−3.2", "%p"),
            "4.03 / 5": ("", "4.03 / 5", ""),
            "09:00–18:00": ("", "09:00–18:00", ""),
            "between 20 and 30 days": ("", "between 20 and 30 days", ""),
        }
        for text, parts in cases.items():
            with self.subTest(text):
                phrase = figure_phrase(text)
                self.assertEqual((phrase.qualifier, phrase.number, phrase.unit), parts)
                self.assertEqual(phrase.text, text)


if __name__ == "__main__":
    unittest.main()
