"""Battle event parsing and set inference from textbox text streams."""
import difflib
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
        # variant teams are suffixed like "Palmer (21)": same trainer, so
        # normalize the name and merge rosters under one key
        name = re.sub(r'\s*\(\d+\)$', '', t['name']).strip()
        key = f"{t['class']} {name}".lower()
        roster = [r.strip() for r in t['roster'].split(',') if r.strip()]
        if key in out:
            seen = set(out[key]['roster'])
            out[key]['roster'].extend(r for r in roster if r not in seen)
        else:
            out[key] = {'class': t['class'], 'name': name, 'roster': roster}
    return out


def norm_text(s):
    s = s.replace('’', "'")
    s = re.sub(r'\s+([!?.,])', r'\1', s)   # drop padding before punctuation
    s = re.sub(r'\s+', ' ', s)
    return s.strip()


RE_CHALLENGE = re.compile(r'^You are challenged by (?P<trainer>.+)!')
RE_SENT_OUT = re.compile(r"^(?P<trainer>.+?) sent out (?P<species>[A-Z0-9É'.♀♂: -]+?)!")
RE_FOE_USED = re.compile(r"^The foe's (?P<species>[A-Z0-9É'.♀♂: -]+?) used (?P<move>.+?)!")
RE_PLAYER_WON = re.compile(r'^Player defeated ')
RE_BOUNDARY = re.compile(r'restored to full health|You will be facing|was defeated|beat the challenge')


def _near_duplicate(a, b):
    """True when two lines differ only by OCR noise (a corrupted character,
    overlay debris), not by content. 0.95 keeps genuinely different messages
    like 'Attack harshly fell' vs 'Sp. Atk harshly fell' apart (~0.89)."""
    if abs(len(a) - len(b)) > 4:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() > 0.95


def clean_log(entries):
    """Keep only complete, stable messages.

    Pass 1 drops lines that don't end a sentence (partial scroll renders).
    Pass 2 drops a line when one of the next few lines (within 5s) is a
    cleaned variant of it — a prefix/extension or near-duplicate caused by
    overlay debris; the last read of a message is the confirmed one. Exact
    repeats are kept: the scanner already dedupes consecutive identical
    reads, so an identical later line is a genuine new occurrence."""
    kept = [(sec, text) for sec, text in entries
            if text.rstrip().endswith(('.', '!', '?', '…'))]
    out = []
    for i, (sec, text) in enumerate(kept):
        # a message cannot genuinely repeat back-to-back within seconds; the
        # duplicate comes from a textbox context reset (flash, overlay)
        if i + 1 < len(kept):
            nsec, ntext = kept[i + 1]
            if ntext == text and nsec - sec <= 3:
                continue
        drop = False
        for j in range(i + 1, min(i + 4, len(kept))):
            nsec, ntext = kept[j]
            if nsec - sec > 5:
                break
            if ntext == text:
                continue
            if (ntext.startswith(text) or text.startswith(ntext)
                    or _near_duplicate(text, ntext)):
                drop = True
                break
        if not drop:
            out.append((sec, text))
    return out


class BattleParser:
    """State machine over (seconds, text) events producing battle records."""

    def __init__(self, sets, trainers):
        self.sets = sets
        self.trainers = trainers
        self.battles = []
        self.cur = None
        self.warnings = []
        self.move_vocab = sorted({s[k] for s in sets.values()
                                  for k in ('move1', 'move2', 'move3', 'move4')})
        self.species_vocab = sorted({s['species'].upper() for s in sets.values()})

    def _fix_species_token(self, token):
        """Repair an OCR'd all-caps species name; None when ambiguous."""
        if token in self.species_vocab:
            return token
        close = difflib.get_close_matches(token, self.species_vocab, n=2, cutoff=0.75)
        return close[0] if len(close) == 1 else None

    def _fix_move(self, raw):
        """Repair an OCR'd move name against the known move vocabulary."""
        raw = raw.strip()
        if raw in self.move_vocab:
            return raw
        close = difflib.get_close_matches(raw, self.move_vocab, n=1, cutoff=0.75)
        return close[0] if close else raw

    def _close(self):
        if self.cur:
            if not self.cur['pokemon']:
                t = self.cur['trainer']
                self.warnings.append(
                    (self.cur['sec'],
                     f"dropped battle vs {t['class']} {t['name']}: no pokemon recognized"))
            else:
                log = clean_log(self.cur['log'])
                # repair OCR-corrupted move and species names
                fixed = []
                for sec, text in log:
                    m = re.match(r'^(.+ used )(.+?)!$', text)
                    if m:
                        text = f"{m.group(1)}{self._fix_move(m.group(2))}!"
                    # species repair only on foe/send-out lines, so all-caps
                    # player nicknames are never rewritten
                    if "foe's" in text or ' sent out ' in text:
                        text = re.sub(
                            r"[A-ZÉ'’.♀♂-]{4,}",
                            lambda m2: self._fix_species_token(m2.group(0)) or m2.group(0),
                            text)
                    fixed.append((sec, text))
                self.cur['log'] = fixed
                self.battles.append(self.cur)
        self.cur = None

    def _match_trainer(self, raw):
        key = raw.lower().strip()
        # drop leading overlay debris before the class name
        key = re.sub(r"^[^a-z]+", '', key)
        if key in self.trainers:
            return self.trainers[key]
        # tolerate OCR noise (misread or dropped characters)
        best, bs = None, 0.0
        for k, t in self.trainers.items():
            if abs(len(k) - len(key)) > 4:
                continue
            score = difflib.SequenceMatcher(None, k, key).ratio()
            if score > bs:
                bs, best = score, t
        return best if bs >= 0.8 else None

    def _species_canonical(self, caps):
        """Map the all-caps on-screen name to the roster's species spelling."""
        if not self.cur:
            return None
        target = caps.upper().replace(' ', '')
        roster_species = []
        for set_name in self.cur['trainer']['roster']:
            s = self.sets.get(set_name)
            species = s['species'] if s else set_name.rsplit('-', 1)[0]
            if species.upper().replace(' ', '') == target:
                return species
            roster_species.append(species)
        # tolerate OCR noise: unique close match within the roster
        by_upper = {sp.upper().replace(' ', ''): sp for sp in roster_species}
        close = difflib.get_close_matches(target, by_upper.keys(), n=2, cutoff=0.75)
        return by_upper[close[0]] if len(close) == 1 else None

    def feed(self, sec, text):
        text = norm_text(text)

        m = RE_CHALLENGE.match(text)
        if m:
            trainer = self._match_trainer(m.group('trainer'))
            if trainer is None:
                self.warnings.append(
                    (sec, f"unmatched trainer in challenge line: {text!r}"))
            elif not (self.cur and self.cur['trainer'] is trainer
                      and not self.cur.get('ended')):
                # same trainer with the current battle ended = a genuine
                # back-to-back rematch, not a re-read of the same intro
                self._close()
                intro = f"You are challenged by {trainer['class']} {trainer['name']}!"
                self.cur = {'trainer': trainer, 'sec': sec, 'pokemon': [],
                            'moves': {}, 'log': [(sec, intro)]}
            return

        if RE_BOUNDARY.search(text):
            self._close()
            return

        m = RE_SENT_OUT.match(text)
        if m:
            # a send-out names the trainer: recover battles whose challenge
            # intro was missed, or correct the active trainer
            sender = self._match_trainer(m.group('trainer'))
            if sender and not (self.cur and self.cur['trainer'] is sender):
                self._close()
                self.warnings.append(
                    (sec, f"battle started from send-out (challenge intro missed): "
                          f"{sender['class']} {sender['name']}"))
                self.cur = {'trainer': sender, 'sec': sec, 'pokemon': [],
                            'moves': {}, 'log': []}
            if not self.cur:
                return
            self.cur['log'].append((sec, text))
            species = self._species_canonical(m.group('species'))
            if species and species not in self.cur['pokemon']:
                self.cur['pokemon'].append(species)
            return

        if not self.cur:
            return
        self.cur['log'].append((sec, text))

        if RE_PLAYER_WON.match(text):
            self.cur['ended'] = True
            return

        m = RE_FOE_USED.match(text)
        if m:
            species = self._species_canonical(m.group('species'))
            if species:
                self.cur['moves'].setdefault(species, set()).add(
                    self._fix_move(m.group('move')))

    def finish(self):
        self._close()
        return self.battles

    def infer_sets(self, battle, species):
        """Roster candidates for the species, narrowed per observed move.
        Moves that match no candidate (OCR noise, unknown) are ignored
        instead of invalidating the narrowing."""
        cands = []
        for set_name in battle['trainer']['roster']:
            s = self.sets.get(set_name)
            if s and s['species'] == species:
                cands.append(s)
        for mv in battle['moves'].get(species, set()):
            mv = mv.lower()
            matching = [s for s in cands
                        if mv in {s[k].lower() for k in ('move1', 'move2', 'move3', 'move4')}]
            if matching:
                cands = matching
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
    its moment in the VOD."""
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
