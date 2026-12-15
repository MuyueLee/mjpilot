"""core.tiles 单测：id 边界、往返、非法字符、超 4 张、两套后缀、dump 顺序。"""

import unittest

from mjpilot.core import tiles
from mjpilot.core.tiles import (
    TILE_TYPES, SUIT_CN, SUIT_KEY,
    tid, suit, rank, tname, deftcode, parse, dump, sort_tiles, counts_from, total,
)


def zero():
    return [0] * TILE_TYPES


class TestId(unittest.TestCase):
    def test_id_boundaries(self):
        self.assertEqual(tid(0, 1), 0)
        self.assertEqual(tid(0, 9), 8)
        self.assertEqual(tid(1, 1), 9)
        self.assertEqual(tid(2, 9), 26)
        self.assertEqual(TILE_TYPES, 27)

    def test_suit_rank_at_boundaries(self):
        for t, s, r in ((0, 0, 1), (8, 0, 9), (9, 1, 1), (17, 1, 9), (18, 2, 1), (26, 2, 9)):
            with self.subTest(t=t):
                self.assertEqual(suit(t), s)
                self.assertEqual(rank(t), r)

    def test_id_roundtrip(self):
        for t in range(TILE_TYPES):
            with self.subTest(t=t):
                self.assertEqual(tid(suit(t), rank(t)), t)

    def test_suit_constant(self):
        self.assertEqual(SUIT_CN, '条筒万')
        self.assertEqual(SUIT_KEY, 'T/G/W')

    def test_tid_invalid(self):
        for s, r in ((-1, 1), (3, 1), (0, 0), (0, 10), (2, -1)):
            with self.subTest(suit=s, rank=r):
                with self.assertRaises(ValueError):
                    tid(s, r)

    def test_id_out_of_range(self):
        for t in (-1, 27, 100):
            with self.subTest(t=t):
                with self.assertRaises(ValueError):
                    suit(t)
                with self.assertRaises(ValueError):
                    rank(t)
                with self.assertRaises(ValueError):
                    tname(t)
                with self.assertRaises(ValueError):
                    deftcode(t)


class TestNames(unittest.TestCase):
    def test_tname(self):
        self.assertEqual(tname(0), '1条')
        self.assertEqual(tname(10), '2筒')
        self.assertEqual(tname(26), '9万')

    def test_deftcode(self):
        self.assertEqual(deftcode(0), '1T')
        self.assertEqual(deftcode(10), '2G')
        self.assertEqual(deftcode(26), '9W')


class TestParse(unittest.TestCase):
    def test_long_suffix(self):
        self.assertEqual(parse('1ti 2to 3w'), counts_from([0, 10, 20]))

    def test_short_suffix(self):
        self.assertEqual(parse('1s 2p 3m'), counts_from([0, 10, 20]))

    def test_two_suffix_sets_match(self):
        self.assertEqual(parse('1ti 2to 3w 9ti 9to 9w'),
                         parse('1s 2p 3m 9s 9p 9m'))

    def test_compact(self):
        self.assertEqual(parse('123m'), counts_from([18, 19, 20]))
        self.assertEqual(parse('123m/456p'), counts_from([18, 19, 20, 12, 13, 14]))
        self.assertEqual(parse('456p/123s'), parse('4p 5p 6p 1s 2s 3s'))

    def test_whitespace_variants(self):
        self.assertEqual(parse('  1ti\t2ti\n3ti  '), counts_from([0, 1, 2]))
        self.assertEqual(parse('1ti/2ti/3ti'), counts_from([0, 1, 2]))

    def test_dump_output_is_parsable(self):
        c = counts_from([0, 1, 2, 13])
        self.assertEqual(dump(c), '1T2T3T5G')
        self.assertEqual(parse(dump(c)), c)

    def test_empty(self):
        self.assertEqual(parse(''), zero())
        self.assertEqual(parse('   '), zero())

    def test_returns_27_list(self):
        self.assertEqual(len(parse('1ti')), TILE_TYPES)

    def test_over_four(self):
        with self.assertRaises(ValueError):
            parse('11111m')
        with self.assertRaises(ValueError):
            parse('5ti 5ti 5ti 5ti 5ti')
        parse('1ti 1ti 1ti 1ti')

    def test_illegal_text(self):
        for text in ('1x', 'ti', '1ti2', '1ti2x', '0ti', '10ti', '1ti-', '1 ti',
                     'x1ti', '1ti,2ti', '1tito', '1 ti '):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse(text)

    def test_non_string(self):
        with self.assertRaises(ValueError):
            parse(None)
        with self.assertRaises(ValueError):
            parse(['1ti'])


class TestDump(unittest.TestCase):
    def test_order_suit_major(self):
        # 条 → 筒 → 万，各花色点数升序
        c = counts_from([18, 0, 1, 2, 13, 9, 26])
        self.assertEqual(dump(c), '1T2T3T1G5G1W9W')

    def test_zero_is_empty(self):
        self.assertEqual(dump(zero()), '')

    def test_roundtrip(self):
        c = counts_from([0, 4, 4, 9, 10, 12, 17, 18, 26])
        self.assertEqual(parse(dump(c)), c)
        for text, want in (('1ti 2ti 3ti', '1T2T3T'), ('123m/456p', '4G5G6G1W2W3W'),
                           ('1T 5G 9W', '1T5G9W'), ('1ti 1ti 2to 9w', '1T1T2G9W')):
            with self.subTest(text=text):
                self.assertEqual(dump(parse(text)), want)

    def test_invalid_counts(self):
        with self.assertRaises(ValueError):
            dump([])
        with self.assertRaises(ValueError):
            dump([0] * 27 + [0])
        with self.assertRaises(ValueError):
            dump([0] * 26 + [-1])
        with self.assertRaises(ValueError):
            dump(None)


class TestCountsHelpers(unittest.TestCase):
    def test_sort_tiles_order(self):
        self.assertEqual(sort_tiles(parse('3w 1ti 2ti 2to')), [0, 1, 10, 20])
        self.assertEqual(sort_tiles(zero()), [])

    def test_counts_from(self):
        self.assertEqual(counts_from([26, 0, 0]), counts_from([0, 0, 26]))
        self.assertEqual(total(counts_from([26, 0, 0])), 3)
        with self.assertRaises(ValueError):
            counts_from([27])
        with self.assertRaises(ValueError):
            counts_from([-1])

    def test_total(self):
        self.assertEqual(total(zero()), 0)
        self.assertEqual(total(parse('1ti 2ti 3ti 4ti 5to 6to 7w 8w 9w')), 9)

    def test_sort_roundtrip(self):
        c = parse('9w 1ti 5to 5to 3ti')
        self.assertEqual(counts_from(sort_tiles(c)), c)


if __name__ == '__main__':
    unittest.main()
