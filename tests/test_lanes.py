from copy import deepcopy
from unittest import TestCase

from backend.lanes import assign_lanes, clips, repair_lanes


class TestLanes(TestCase):
    def test_repair_reserves_incumbents_and_is_idempotent(self):
        chapter = dict(nodes=[dict(id='text', timelineCol=1, lane=0)],
                       backgroundTracks=[dict(id='train', lane=0, startIndex=0, duration=4)],
                       imageTracks=[dict(id='prop', lane=1, startIndex=1, duration=3, angle=15)],
                       characterTracks=[dict(id='actor', lane=2, startIndex=2, duration=2)])
        expected = deepcopy(chapter)
        expected['nodes'][0]['lane'] = 2
        expected['laneCount'] = 3
        self.assertEqual(repair_lanes([chapter]), 1)
        self.assertEqual(chapter, expected)
        self.assertEqual(repair_lanes([chapter]), 0)

    def test_extension_and_copy_only_move_incoming_clip(self):
        old = dict(id='chapter', nodes=[dict(id='n', timelineCol=4, lane=0)],
                   bgmTracks=[dict(id='a', lane=1, startIndex=3, duration=2)],
                   backgroundTracks=[dict(id='train', lane=0, startIndex=0, duration=1)])
        chapter = deepcopy(old)
        train = chapter['backgroundTracks'][0]
        train['duration'] = 5
        self.assertEqual(repair_lanes([chapter], [old]), 1)
        self.assertEqual(train['lane'], 2)
        self.assertEqual(chapter['nodes'], old['nodes'])
        self.assertEqual(chapter['bgmTracks'], old['bgmTracks'])
        old = deepcopy(chapter)
        chapter['backgroundTracks'].insert(0, dict(train, id='copy'))
        self.assertEqual(repair_lanes([chapter], [old]), 1)
        self.assertEqual([x['lane'] for x in chapter['backgroundTracks']], [3, 2])

    def test_ai_cross_type_and_adjacent_ranges(self):
        chapter = dict(nodes=[dict(id='video', videoId='clip', timelineCol=2)],
                       bgmTracks=[dict(startIndex=0, duration=2)],
                       sfxTracks=[dict(startIndex=1, duration=2)],
                       effectTracks=[dict(startIndex=2)], cgTracks=[dict(startIndex=2)])
        self.assertEqual(assign_lanes([chapter]), 5)
        self.assertEqual([x.lane for x in clips(chapter)], [0, 0, 1, 2, 3])
        self.assertEqual(assign_lanes([chapter]), 0)
