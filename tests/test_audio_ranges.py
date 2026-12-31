import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


os.environ['STORYFORGE_DB'] = ':memory:'
from fastapi import HTTPException
from backend import audio


class AudioPublicationTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.root.joinpath('0' * 32 + '.wav').write_bytes(b'RIFF')
        self.patch = patch.object(audio, 'ROOT', self.root)
        self.patch.start()
        self.url = '/uploads/audio/' + '0' * 32 + '.wav'

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def publish(self, tracks, key='bgmTracks'):
        data = {key: tracks}
        chapter = {'nodes': [dict(id=str(i), type='dialogue', timelineCol=i) for i in range(3)]}
        files = {}
        audio.publish_audio(data, chapter, 7, files)
        return chapter.get(key, []), files

    def test_range_and_identity_are_published_but_out_of_range_clip_is_not(self):
        events, files = self.publish([
            dict(id='first', startIndex=0, duration=2, url=self.url, volume=.6),
            dict(id='later', startIndex=3, duration=2, url=self.url),
        ])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['duration'], 2)
        self.assertEqual(events[0]['clipId'], 'first')
        self.assertEqual(events[0]['startIndex'], 0)
        self.assertIn('url', events[0])
        self.assertEqual(len(files), 1)

    def test_legacy_clip_defaults_to_one_beat(self):
        events, _ = self.publish([dict(id='old', startIndex=1, url=self.url)])
        self.assertEqual(events[0]['duration'], 1)

    def test_continuation_segments_keep_one_stable_identity(self):
        events, _ = self.publish([
            dict(id='a', flowAudioId='shared', startIndex=0, duration=1, url=self.url),
            dict(id='b', flowAudioId='shared', startIndex=1, duration=1,
                 flowContinuation=True, url=self.url),
        ])
        self.assertEqual(len(events), 2)
        self.assertEqual({event['clipId'] for event in events}, {'shared'})

    def test_invalid_duration_is_rejected(self):
        for duration in (0, 1.5, -1):
            with self.subTest(duration=duration), self.assertRaises(HTTPException):
                self.publish([dict(startIndex=0, duration=duration, url=self.url)])
