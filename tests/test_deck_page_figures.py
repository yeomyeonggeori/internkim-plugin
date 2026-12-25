import unittest

from staged_deck_fixture import SCRIPTS_PATH  # noqa: F401

from deck.outline import OutlineFigure, OutlinePage  # noqa: E402
from deck.page_figures import with_figures, without_changed_bindings  # noqa: E402


ENTRY = OutlinePage("Results", "data", ("Pilot results",), (), figures=(
    OutlineFigure("landed", "142", "억 원", lead=True),
    OutlineFigure("planning", "10", "minutes", qualifier="under"),
    OutlineFigure("price", "38", "$ per truck"),
    OutlineFigure("quote", "128,600", "£"),
    OutlineFigure("knees", "90", "°"),
))


def filled(markup: str) -> str:
    return with_figures(f"<section>{markup}</section>", ENTRY).removeprefix("<section>").removesuffix("</section>")


class PageFigureTest(unittest.TestCase):
    def test_the_lead_figure_stands_largest_and_the_others_follow(self):
        self.assertEqual(
            filled('<h2>Landed</h2><span data-figure="1"></span><h2>Planning</h2><span data-figure="2"></span>'),
            '<h2>Landed</h2><span class="figure" data-figure="1">142<span class="unit">억 원</span></span>'
            '<h2>Planning</h2><span class="figure-medium" data-figure="2"><span class="qualifier">under </span>10<span class="unit"> minutes</span></span>',
        )

    def test_a_figure_brings_its_label_and_its_size_unless_a_word_beside_it_names_it(self):
        for loose in (
            '<div><span data-figure="4"></span></div>',
            '<div><p>A line before it.</p><span data-figure="4"></span></div>',
            '<div><p class="lead" data-figure="4"></p><p>A line of its own.</p></div>',
            '<div><p class="lead"><span data-figure="4"></span></p></div>',
        ):
            with self.subTest(loose=loose):
                self.assertRegex(filled(loose), r'class="figure-medium[ "].*£128,600.*<p class="label">quote</p>')
        for named in (
            '<div><span data-figure="4"></span><p>for the depot</p></div>',
            '<div><p class="label">Depot</p><span data-figure="4"></span></div>',
            '<li><p>Our quote</p><span data-figure="4"></span></li>',
        ):
            with self.subTest(named=named):
                self.assertNotIn(">quote<", filled(named))

    def test_a_figure_in_a_sentence_or_a_cell_is_plain_text(self):
        self.assertEqual(filled('<p>It takes <span data-figure="2"></span> a day</p>'), '<p>It takes <span data-figure="2">under 10 minutes</span> a day</p>')
        self.assertEqual(filled('<table><tr><td><span data-figure="1"></span></td></tr></table>'), '<table><tr><td><span data-figure="1">142억 원</span></td></tr></table>')

    def test_a_currency_stands_before_the_number_and_the_rest_of_the_unit_after_it(self):
        self.assertEqual(filled('<h2>Price</h2><span class="figure" data-figure="3"></span>'), '<h2>Price</h2><span class="figure" data-figure="3">$38<span class="unit"> per truck</span></span>')

    def test_a_degree_sign_belongs_to_its_number(self):
        self.assertEqual(filled('<h2>Knees</h2><span class="figure" data-figure="5"></span>'), '<h2>Knees</h2><span class="figure" data-figure="5">90°</span>')

    def test_a_word_the_page_already_wrote_around_the_figure_is_not_said_twice(self):
        self.assertIn('Under <span data-figure="2">10</span> minutes', filled('<p>Under <span data-figure="2"></span> minutes</p>'))
        self.assertIn('£<span data-figure="4">128,600</span>', filled('<table><tr><td>£<span data-figure="4"></span></td></tr></table>'))

    def test_a_figure_whose_text_was_taken_out_is_no_longer_filled(self):
        section = with_figures('<section><span data-figure="1"></span></section>', ENTRY)
        self.assertIn('data-figure="1"', without_changed_bindings(section, ENTRY))
        self.assertNotIn("data-figure", without_changed_bindings(section.replace("142", ""), ENTRY))


if __name__ == "__main__":
    unittest.main()
