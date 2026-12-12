"""Compile one vocabulary into a bounded llama.cpp grammar and a full-match validator."""
from collections import defaultdict
from functools import lru_cache
import json
import re


class CallGrammar:
    def __init__(self, vocab):
        self.limit = vocab['max_chars']
        self.endings = vocab['ending_emotions']
        self.units = {}
        if type(self.limit) is not int or self.limit < 1 or set(self.endings) != set('!?….'):
            raise ValueError('Invalid Usagi length or ending rules')
        seen = set()
        for row in vocab['calls']:
            form, marks = row['form'], row['endings']
            if (not re.fullmatch('[가-힣]+', form) or form in seen or type(row['enabled']) is not bool
                    or not isinstance(marks, str) or set(marks) - self.endings.keys()):
                raise ValueError(f'Invalid Usagi unit: {form}')
            seen.add(form)
            if row['enabled']:
                self.units[form] = row['emotion']
                for mark in marks:
                    self.units[form + mark] = self.endings[mark] or row['emotion']
        if not self.units or max(map(len, self.units)) > self.limit:
            raise ValueError('Check enabled Usagi units and max_chars')

        unit = '(?:' + '|'.join(map(re.escape, self.units)) + ')'
        self.pattern = re.compile(rf'(?:{unit},? ){{0,2}}(?P<last>{unit})')
        self.gbnf = self._grammar()

    def match(self, text):
        if isinstance(text, str) and len(text) <= self.limit:
            return self.pattern.fullmatch(text)
        return None

    def emotion(self, text):
        result = self.match(text)
        return self.units[result['last']] if result else None

    def _grammar(self):
        # Group literals by width. A suffix rule spends the remaining character
        # budget on up to two more units, counting separators and punctuation.
        groups = defaultdict(list)
        for unit in self.units:
            groups[len(unit)].append(json.dumps(unit, ensure_ascii=False))
        rules = {f'unit-{width}': choices for width, choices in groups.items()}

        @lru_cache(maxsize=None)
        def sequence(slots, budget):
            name = 'root' if slots == 3 else f'calls-{slots}-{budget}'
            choices = []
            for width in sorted(groups):
                if width > budget:
                    continue
                unit = f'unit-{width}'
                choices.append(unit)
                if slots > 1:
                    for separator in (' ', ', '):
                        remaining = budget - width - len(separator)
                        if remaining >= min(groups):
                            suffix = sequence(slots - 1, remaining)
                            choices.append(f'{unit} "{separator}" {suffix}')
            rules[name] = choices
            return name

        sequence(3, self.limit)
        return '\n'.join(f"{key} ::= {' | '.join(rules[key])}" for key in ['root', *sorted(rules.keys() - {'root'})])
