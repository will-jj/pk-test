"""Battle event parsing and set inference from textbox text streams."""
import json
import os
import re

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
SETDATA_PATH = os.path.join(DATA_DIR, 'setData.json')
TRAINERS_PATH = os.path.join(DATA_DIR, 'trainers-en.json')


def load_sets(path=SETDATA_PATH):
    with open(path, encoding='utf-8') as f:
        return {s['setName']: s for s in json.load(f)}


def load_trainers(path=TRAINERS_PATH):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    out = {}
    for t in data['trainers']:
        key = f"{t['class']} {t['name']}".lower()
        roster = [r.strip() for r in t['roster'].split(',') if r.strip()]
        out[key] = {'class': t['class'], 'name': t['name'], 'roster': roster}
    return out


def norm_text(s):
    s = s.replace('’', "'")
    s = re.sub(r'\s+([!?.,])', r'\1', s)   # drop padding before punctuation
    s = re.sub(r'\s+', ' ', s)
    return s.strip()


RE_CHALLENGE = re.compile(r'^You are challenged by (?P<trainer>.+?)!')
RE_SENT_OUT = re.compile(r"^(?P<trainer>.+?) sent out (?P<species>[A-Z0-9É'.♀♂: -]+?)!")
RE_FOE_USED = re.compile(r"^The foe's (?P<species>[A-Z0-9É'.♀♂: -]+?) used (?P<move>.+?)!")
RE_BOUNDARY = re.compile(r'restored to full health|You will be facing|was defeated|beat the challenge')


def clean_log(entries):
    """Drop partially-scrolled text renders, keeping only complete messages:
    a line that is a prefix of the next line, or that does not end a
    sentence, is an artifact of the text scroll animation."""
    out = []
    for i, (sec, text) in enumerate(entries):
        nxt = entries[i + 1][1] if i + 1 < len(entries) else None
        if nxt and nxt.startswith(text):
            continue
        if not text.rstrip().endswith(('.', '!', '?', '…')):
            continue
        out.append((sec, text))
    return out


class BattleParser:
    """State machine over (seconds, text) events producing battle records."""

    def __init__(self, sets, trainers):
        self.sets = sets
        self.trainers = trainers
        self.battles = []
        self.cur = None

    def _close(self):
        if self.cur and self.cur['pokemon']:
            self.cur['log'] = clean_log(self.cur['log'])
            self.battles.append(self.cur)
        self.cur = None

    def _match_trainer(self, raw):
        key = raw.lower().strip()
        if key in self.trainers:
            return self.trainers[key]
        # tolerate small OCR noise: best trainer by positional char overlap
        best, bs = None, 0.0
        for k, t in self.trainers.items():
            if abs(len(k) - len(key)) > 3:
                continue
            same = sum(1 for a, b in zip(k, key) if a == b)
            score = same / max(len(k), len(key))
            if score > bs:
                bs, best = score, t
        return best if bs >= 0.8 else None

    def _species_canonical(self, caps):
        """Map the all-caps on-screen name to the roster's species spelling."""
        if not self.cur:
            return None
        target = caps.upper().replace(' ', '')
        for set_name in self.cur['trainer']['roster']:
            s = self.sets.get(set_name)
            species = s['species'] if s else set_name.rsplit('-', 1)[0]
            if species.upper().replace(' ', '') == target:
                return species
        return None

    def feed(self, sec, text):
        text = norm_text(text)

        m = RE_CHALLENGE.match(text)
        if m:
            trainer = self._match_trainer(m.group('trainer'))
            if trainer and not (self.cur and self.cur['trainer'] is trainer):
                self._close()
                intro = f"You are challenged by {trainer['class']} {trainer['name']}!"
                self.cur = {'trainer': trainer, 'sec': sec, 'pokemon': [],
                            'moves': {}, 'log': [(sec, intro)]}
            return

        if RE_BOUNDARY.search(text):
            self._close()
            return

        if not self.cur:
            return
        self.cur['log'].append((sec, text))

        m = RE_SENT_OUT.match(text)
        if m:
            species = self._species_canonical(m.group('species'))
            if species and species not in self.cur['pokemon']:
                self.cur['pokemon'].append(species)
            return

        m = RE_FOE_USED.match(text)
        if m:
            species = self._species_canonical(m.group('species'))
            if species:
                self.cur['moves'].setdefault(species, set()).add(m.group('move').strip())

    def finish(self):
        self._close()
        return self.battles

    def infer_sets(self, battle, species):
        """Roster candidates for the species, narrowed by observed moves."""
        cands = []
        for set_name in battle['trainer']['roster']:
            s = self.sets.get(set_name)
            if s and s['species'] == species:
                cands.append(s)
        moves = {m.lower() for m in battle['moves'].get(species, set())}
        if moves:
            narrowed = [s for s in cands
                        if moves <= {s[k].lower() for k in ('move1', 'move2', 'move3', 'move4')}]
            if narrowed:
                cands = narrowed
        return [s['setName'] for s in cands]


def video_id_from_url(url):
    m = re.search(r'(?:youtu\.be/|[?&]v=)([A-Za-z0-9_-]{6,})', url)
    return m.group(1) if m else re.sub(r'[^A-Za-z0-9_-]+', '_', url)[-24:]


def _fmt_ts(sec):
    sec = int(sec)
    return f'{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}' if sec >= 3600 \
        else f'{sec // 60}:{sec % 60:02d}'


def to_battle_data(battles, parser, video_url):
    sep = '&' if '?' in video_url else '?'
    vid = video_id_from_url(video_url)
    out = []
    for b in battles:
        out.append({
            'trainerName': b['trainer']['name'],
            'trainerClass': b['trainer']['class'],
            'timestamp': f"{video_url}{sep}t={int(b['sec'])}",
            'log': f"logs/{vid}/t{int(b['sec'])}",
            'pokemon': [
                {'species': sp, 'sets': parser.infer_sets(b, sp)}
                for sp in b['pokemon']
            ],
        })
    return out


def battle_log_markdown(battle, video_url):
    """Render one battle's text log as a markdown page; every line links to
    its exact moment in the VOD."""
    sep = '&' if '?' in video_url else '?'
    t = battle['trainer']
    sec = int(battle['sec'])
    lines = [
        '---',
        f"title: \"{t['class']} {t['name']} [{_fmt_ts(sec)}]\"",
        '---',
        '',
        f"[Watch battle]({video_url}{sep}t={sec})",
        '',
    ]
    for s, text in battle['log']:
        s = int(s)
        lines.append(f'- [`{_fmt_ts(s)}`]({video_url}{sep}t={s}) {text}')
    lines.append('')
    return '\n'.join(lines)
