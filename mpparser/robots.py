"""Перевірка robots.txt з підтримкою шаблонів * і $.

Стандартний urllib.robotparser порівнює лише префікси і не розуміє правил
на кшталт «Disallow: /*?*», які використовують Rozetka й OLX.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass
class Rule:
    allow: bool
    pattern: str
    regex: re.Pattern = field(init=False, repr=False)

    def __post_init__(self) -> None:
        anchored = self.pattern.endswith("$")
        body = self.pattern[:-1] if anchored else self.pattern
        regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
        self.regex = re.compile(regex + ("$" if anchored else ""))

    def matches(self, path: str) -> bool:
        return bool(self.regex.match(path))


class RobotsRules:
    def __init__(self, rules: list[Rule], crawl_delay: float | None = None):
        self.rules = rules
        self.crawl_delay = crawl_delay

    @classmethod
    def parse(cls, text: str, user_agent: str = "*") -> "RobotsRules":
        """Бере групу для нашого user-agent, а якщо її немає — групу «*»."""
        token = user_agent.split("/")[0].lower()
        groups: list[tuple[list[str], list[Rule], float | None]] = []
        agents: list[str] = []
        rules: list[Rule] = []
        delay = None
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    groups.append((agents, rules, delay))
                    agents, rules, delay, in_rules = [], [], None, False
                agents.append(value.lower())
            elif key in ("allow", "disallow"):
                in_rules = True
                if value:
                    rules.append(Rule(key == "allow", value))
            elif key == "crawl-delay":
                in_rules = True
                try:
                    delay = float(value)
                except ValueError:
                    pass
        if agents:
            groups.append((agents, rules, delay))

        specific = [g for g in groups if any(a != "*" and a in token for a in g[0])]
        chosen = specific or [g for g in groups if "*" in g[0]]
        merged = [rule for g in chosen for rule in g[1]]
        delays = [g[2] for g in chosen if g[2] is not None]
        return cls(merged, max(delays) if delays else None)

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        matched = [r for r in self.rules if r.matches(path)]
        if not matched:
            return True
        # Найдовше правило перемагає; при рівній довжині — Allow (як у Google).
        best = max(matched, key=lambda r: (len(r.pattern), r.allow))
        return best.allow
