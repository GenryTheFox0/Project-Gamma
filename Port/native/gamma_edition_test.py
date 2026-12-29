"""Check the edition address map and the round trip between Europe code and its USA view. No game files needed."""
import json, os, sys, unittest
from pathlib import Path

os.environ['GAMMA_EDITION'] = 'europe'
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamma_edition as edition

# A Europe function. 82002A88 stays in place, 820683D0 moved by 0x40 and 82E78040 did not move.
CODE = '''PPC_FUNC(__imp__sub_825E7C30) {
\t// 825E7C30 addis r11, r0, -32249
\tr11 = 0xFFFFFFFF82070000ull;
\t// 825E7C34 addi r4, r11, -31792
\tr4 = r11 - 31792ull;
\t// 825E7C38 addis r10, r0, -32256
\tr10 = 0xFFFFFFFF82000000ull;
\t// 825E7C3C lfs f0, 10888(r10)
\tf0 = ppc_ldf32(PPC_DISP(r10, 10888));
\t// 825E7C40 bl 0x82739900
\tlr = 0x825E7C44ull;
\tsub_82739900(ctx, base);
}
'''


class AddressMapTest(unittest.TestCase):
    def setUp(self):
        self.map = edition.addresses()

    def test_ranges_do_not_overlap_in_either_direction(self):
        for runs in (self.map.usa, self.map.europe):
            for (_, end, _), (start, _, _) in zip(runs, runs[1:]):
                self.assertLessEqual(end, start)

    def test_known_landmarks(self):
        for usa, europe in ((0x824C6158, 0x824C6710), (0x8219F920, 0x8219F960), (0x82E09858, 0x82E09AA8)):
            self.assertEqual(self.map.to_europe(usa), europe)
            self.assertEqual(self.map.to_usa(europe), usa)

    def test_unknown_address_has_no_counterpart(self):
        self.assertIsNone(self.map.to_europe(0x82611744 + 0x40))


class LocalizeTest(unittest.TestCase):
    def test_live_address_without_counterpart_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, 'hook.cpp: no Europe address for 82611784'):
            edition.localize('sub_82611784(ctx, base);', 'hook.cpp')

    def test_comment_and_foreign_numbers_stay(self):
        text = '// see 82611784\nuint32_t id = 0x8397fc8au;'
        self.assertEqual(edition.localize(text), text)

    def test_letter_case_is_kept(self):
        self.assertEqual(edition.localize('0x824c6158u sub_824C6158'), '0x824c6710u sub_824C6710')


class ViewTest(unittest.TestCase):
    def setUp(self):
        self.found = {}
        self.view = edition.to_view(CODE, self.found)
        self.records = {}
        for view, block in self.found.items():
            self.records.setdefault(edition.MARK.match(view)[1], []).append([view, block])

    def test_view_shows_usa_addresses(self):
        self.assertIn('PPC_FUNC(__imp__sub_825E7668)', self.view)
        self.assertIn('// 825E766C addi r4, r11, -31856\n\tr4 = r11 - 31856ull;', self.view)
        self.assertIn('r11 = 0xFFFFFFFF82070000ull;', self.view)
        self.assertIn('10888(r10)', self.view)

    def test_round_trip_restores_the_europe_code(self):
        self.assertNotEqual(self.view, CODE)
        self.assertEqual(edition.from_view(self.view, self.records), CODE)

    def test_hook_on_a_moved_address_needs_a_review(self):
        changed = self.view.replace('r4 = r11 - 31856ull;', 'r4 = Hook(r11 - 31856ull);')
        with self.assertRaisesRegex(ValueError, 'review the changed split address at 825E766C'):
            edition.from_view(changed, self.records)


if __name__ == '__main__':
    unittest.main()
