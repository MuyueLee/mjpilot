#!/usr/bin/env python3
"""
复现脚本：majiang-sz 规则实现 vs 《川麻规则（含算分）· 整理版 v7》差异
用法: python3 analysis/repro_rules_diff.py
每条用例给出「规则期望 / 仓库实际」，FAIL 即偏差。
"""
import sys, itertools
sys.path.insert(0, '/home/life/mjpilot/repo')
from engine.tiles import Hand, Suit, SICHUAN_TILE_TYPES, TOTAL_TILE_TYPES, tile_index
from engine.shanten import calculate_shanten, get_effective_tiles
from engine.analyzer import MahjongAnalyzer

R = []
def check(tag, spec, expect, actual):
    ok = (expect == actual)
    R.append((tag, spec, expect, actual, ok))

# ---------- A. 编码/花色序 ----------
# v7 6.3.1: 0-8=1条-9条, 9-17=1筒-9筒, 18-26=1万-9万; suit = id//9 (0条1筒2万)
check('A1 花色 id 顺序', 'id0=条/id2=万', [0,2], [int(Suit.TIAO), int(Suit.WAN)])
check('A2 1条索引', '0', 0, tile_index(1, Suit.TIAO))
check('A3 1万索引', '18', 18, tile_index(1, Suit.WAN))
check('A4 计数数组长度', '27 位', 27, len(Hand().tiles))

# ---------- B. 胡牌结构 ----------
# v7 6.1.3: 4面子+1将; 4面子+搭子(无将)不是胡
h = Hand.from_string("123m456m789m123p45p")
check('B1 4面子+45p无将', '0(听牌)', 0, calculate_shanten(h, True, Suit.TIAO))
# v7 6.1.3 真正胡牌
h = Hand.from_string("123m456m789m123p44p")
check('B2 4面子+将', '-1(胡)', -1, calculate_shanten(h, True, Suit.TIAO))
# v7 6.1.4 龙七对: 4张算两对
h = Hand.from_string("1111m2222p3344s55s")
check('B3 龙七对(2杠+3对)', '-1(胡)', -1, calculate_shanten(h, True, Suit.TIAO))
h = Hand.from_string("1111m2222p3344s5s")
check('B4 龙七对听牌', '0(听)', 0, calculate_shanten(h, True, Suit.TIAO))
h = Hand.from_string("11m22m33m44p55p66p77p")
check('B5 七对(两门)', '-1(胡)', -1, calculate_shanten(h, True, Suit.TIAO))

# ---------- C. 固定搭(碰/杠) ----------
# v7 6.1.2: 手牌部分 = 14-3f; 1碰时手牌11张, 3面子+将=听牌
h = Hand.from_string("123m456m789p11p")   # 11 张 + 1 碰
check('C1 1碰+11张=听牌', '0', 0, calculate_shanten(h, True, Suit.TIAO))
a = MahjongAnalyzer(); a.set_hand("123m456m789p11p"); a.set_missing_suit(Suit.TIAO)
r = a.analyze()
check('C2 1碰时出牌推荐', '非空', True, len(r['discard_recommendations']) > 0)
check('C3 1碰时听口', '非空', True, len(r['effective_tiles']) > 0)
# 1杠: 手牌11张, 3面子+将
h = Hand.from_string("123m456m789p11p")
check('C4 1杠+11张=听牌', '0', 0, calculate_shanten(h, True, Suit.TIAO))

# ---------- D. 听口口径 ----------
# v7 6.2.2: 剩余 = 4 - (手牌+新牌+明牌+牌河+已出牌), 只扣一次
a = MahjongAnalyzer(); a.set_hand("123m456m789p11p55p"); a.set_missing_suit(Suit.TIAO)
r = a.analyze()
check('D1 听5p持2张剩2', '5筒 2张', ('5筒', 2), ('5筒', r['effective_tiles'].get('5筒')))
# 持1张时应剩3
a = MahjongAnalyzer(); a.set_hand("123m456m789p11p33p"); a.set_missing_suit(Suit.TIAO)
r = a.analyze()
check('D2 听口持2张应为2', '手牌自持2张→剩2', 2, r['effective_tiles'].get('3筒'))
check('D3 听口持2张另一侧', '手牌自持2张→剩2', 2, r['effective_tiles'].get('1筒'))

# ---------- E. 定缺优先/花猪 ----------
a = MahjongAnalyzer(); a.set_hand("123m456m789s11s5m5m5m"); a.set_missing_suit(Suit.WAN)
r = a.analyze()
top = r['discard_recommendations'][0]['name'] if r['discard_recommendations'] else None
check('E1 缺门牌优先打', '万字', '万', top[-1] if top else '')
check('E2 缺门残留提示/计数', 'warnings 字段', True, 'warnings' in r)

# ---------- F. 输出契约 ----------
a = MahjongAnalyzer(); a.set_hand("123m456m789m123p44p"); a.set_missing_suit(Suit.TIAO)
r = a.analyze()
for k, spec in [('can_hu','can_hu'), ('winning_types','牌型列表'), ('fan','番数'),
                ('root_count','根数'), ('fixed_meld_count','固定搭张数')]:
    check('F '+k, spec, True, k in r or k in (r.get('hu_analysis') or {}))
check('F entry_level', '进听数 0/1/≥2', True, 'entry_count_level' in r)
check('F total_count', '总张数14+杠数', True, 'total_count' in r)

# ---------- G. 输入协议 ----------
try:
    Hand.from_string("1ti 2to 3w"); g1 = True
except ValueError:
    g1 = False
check('G1 输入牌记号', '1ti/2to/1w 空格分隔', True, g1)
check('G2 已碰/已杠字段', '输入含已碰/已杠', True, False)
check('G3 动作字段', '打出/碰/杠/胡', True, False)
aa = MahjongAnalyzer(); aa.set_hand("12345m")   # 5 张, f=0 应为 14 张, 6.4 要求拒绝
try:
    aa.analyze(); g4 = True
except ValueError:
    g4 = False
check('G4 张数校验', '5张无碰应拒绝', False, g4)

# ---------- H. 结算模块 ----------
import subprocess
grep = subprocess.run(['grep','-rlE','花猪|查叫|番|封顶|杠分|一炮多响|抢杠|诈胡|相公',
                       'engine/'], capture_output=True, text=True).stdout.strip().splitlines()
check('H1 结算代码文件', '存在结算实现文件', True, any('score' in f for f in grep))

# ---------- 报告 ----------
print("=" * 78)
for tag, spec, exp, act, ok in R:
    print(f"[{'PASS' if ok else 'FAIL'}] {tag:28s} 期望={exp!r:14s} 实际={act!r}")
print("=" * 78)
print(f"合计 {len(R)} 项，PASS {sum(1 for x in R if x[4])}，FAIL {len(R)-sum(1 for x in R if x[4])}")
