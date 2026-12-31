"""Timeline occupancy. Run python -m backend.lanes PATH_TO_DB for a read-only audit."""
from collections import defaultdict
from dataclasses import dataclass
import json

# Keep in sync with studio-assets/lanes.js. Video nodes are single story beats.
DEFAULTS = dict(nodes=0, backgroundTracks=1, characterTracks=2, imageTracks=3,
                bgmTracks=3, sfxTracks=3, cgTracks=0, effectTracks=0)


@dataclass
class Clip:
    key: tuple
    ref: dict
    start: int
    end: int  # exclusive
    lane: int
    explicit: bool
    video: bool = False

    def position(self):
        return self.start, self.end, self.lane


def clips(chapter, generated=False):
    for key, fallback in DEFAULTS.items():
        for i, ref in enumerate(chapter.get(key) or []):
            node = key == 'nodes'
            start = ref.get('timelineCol') if node else ref.get('startIndex')
            start = max(0, int(start if start not in (None, '') else i if node else 0))
            length = 1 if node else max(1, int(ref.get('duration') or 1))
            explicit = ref.get('lane') not in (None, '') and int(ref['lane']) >= 0
            lane = int(ref['lane']) if explicit else (0 if generated else fallback)
            identity = str(ref.get('id') or i)
            yield Clip((key, identity), ref, start, start+length, lane, explicit)
            if node and (ref.get('videoId') or ref.get('videoUrl')):
                explicit = ref.get('videoLane') not in (None, '') and int(ref['videoLane']) >= 0
                lane = int(ref['videoLane']) if explicit else (0 if generated else fallback)
                yield Clip((key, identity+'::video'), ref, start, start+1, lane, explicit, True)


def repair_lanes(chapters, previous=(), *, generated=False):
    """Reserve unchanged positions first. Only change lane metadata, never ranges."""
    old = {c.get('id', i): c for i, c in enumerate(previous or [])}
    changed = 0
    for i, chapter in enumerate(chapters or []):
        prior = old.get(chapter.get('id', i))
        original = {x.key: x.position() for x in clips(prior)} if prior else {}
        occupied = defaultdict(list)

        def busy(x, lane):
            return any(a < x.end and x.start < b for a, b in occupied[lane])

        objects = list(clips(chapter, generated))
        if not generated:
            objects.sort(key=lambda x: (not x.explicit, x.start, x.start-x.end))
        else:
            objects.sort(key=lambda x: not x.explicit)
        pending = []
        for x in objects:
            if (prior and original.get(x.key) != x.position()) or busy(x, x.lane):
                pending.append(x)
            else:
                occupied[x.lane].append((x.start, x.end))
        for x in pending:
            lane = x.lane
            while busy(x, lane):
                lane += 1
            occupied[lane].append((x.start, x.end))
            x.lane = lane
        for x in objects:
            before = int(x.ref['videoLane' if x.video else 'lane']) if x.explicit else DEFAULTS[x.key[0]]
            if x.lane != before or (generated and not x.explicit):
                x.ref['videoLane' if x.video else 'lane'] = x.lane
                chapter['laneCount'] = max(int(chapter.get('laneCount') or 0), x.lane+1)
                changed += 1
    return changed


def assign_lanes(chapters):
    return repair_lanes(chapters, generated=True)


if __name__ == '__main__':
    import argparse
    import sqlite3
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('--export', type=Path, help='write corrected copies into a new directory')
    args = parser.parse_args()
    if args.export:
        args.export.mkdir(exist_ok=False)
    with sqlite3.connect(args.database.resolve().as_uri()+'?mode=ro', uri=True) as conn:
        for work, raw in conn.execute('SELECT work_id,story_json FROM work_stories'):
            story = json.loads(raw)
            chapters = story.get('chapters', [])
            count = repair_lanes(chapters)
            print(f'work={work} chapters={len(chapters)} conflicting_clips={count}')
            if args.export:
                (args.export/f'{int(work)}.json').write_text(json.dumps(story, ensure_ascii=False), encoding='utf8')
