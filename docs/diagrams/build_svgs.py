"""Build the README diagrams as hand-laid-out SVG (light + dark variants).

Run from the repo root:  python docs/diagrams/build_svgs.py
Numbers come from the seeded synthetic data (`triage seed-logs`, `triage ingest`),
`triage ask --mcp "INC-1002: ..."` and `triage eval` with the offline defaults.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent

SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, "
    "sans-serif, 'Apple Color Emoji', 'Segoe UI Emoji'"
)
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "fg": "#1f2328",
        "muted": "#59636e",
        "card": "#ffffff",
        "stroke": "#d0d7de",
        "arrow": "#59636e",
        "user": ("#f0f3f6", "#6e7781"),
        "agent": ("#ffeff7", "#bf3989"),
        "server": ("#fbefff", "#8250df"),
        "search": ("#e7f0fd", "#0969da"),
        "logs": ("#fff8c5", "#9a6700"),
        "docs": ("#dafbe1", "#1a7f37"),
        "good": ("#e6f4ea", "#1a7f37"),
        "red": ("#ffebe9", "#cf222e"),
        "bm25": "#bc4c00",
        "dense": "#0969da",
        "chips": {
            "llm": ("#ffeff7", "#bf3989"),
            "loop": ("#d8f6f6", "#0b6e78"),
            "mcp": ("#fbefff", "#8250df"),
            "python": ("#ddf4ff", "#0969da"),
            "markdown": ("#dafbe1", "#1a7f37"),
            "bm25": ("#fff1e5", "#bc4c00"),
            "numpy": ("#fff8c5", "#7d4e00"),
            "sqlite": ("#eef1ff", "#3e4fb8"),
        },
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "fg": "#e6edf3",
        "muted": "#9198a1",
        "card": "#0d1117",
        "stroke": "#3d444d",
        "arrow": "#9198a1",
        "user": ("#161b22", "#8b949e"),
        "agent": ("#3a0f2a", "#ff9bce"),
        "server": ("#2b1a4a", "#d2a8ff"),
        "search": ("#0c2140", "#58a6ff"),
        "logs": ("#2a2310", "#e3b341"),
        "docs": ("#0f2d18", "#56d364"),
        "good": ("#0f2419", "#3fb950"),
        "red": ("#3a1418", "#ff7b72"),
        "bm25": "#ffa657",
        "dense": "#58a6ff",
        "chips": {
            "llm": ("#3a0f2a", "#ff9bce"),
            "loop": ("#0b3036", "#56d4dd"),
            "mcp": ("#2b1a4a", "#d2a8ff"),
            "python": ("#0c2d6b", "#79c0ff"),
            "markdown": ("#0f2d18", "#56d364"),
            "bm25": ("#3d1d00", "#ffa657"),
            "numpy": ("#3b2f00", "#e3b341"),
            "sqlite": ("#1b2048", "#a5b4fc"),
        },
    },
}

# Engine / tool chips: key -> (label, palette, width in px).
CHIPS = {
    "llm": ("LLM", "llm", 48),
    "loop": ("Agent loop", "loop", 92),
    "mcp": ("MCP SDK", "mcp", 80),
    "stdio": ("JSON-RPC / stdio", "mcp", 136),
    "python": ("Python", "python", 66),
    "markdown": ("Markdown", "markdown", 84),
    "bm25": ("rank-bm25", "bm25", 88),
    "numpy": ("NumPy", "numpy", 64),
    "sqlite": ("SQLite", "sqlite", 64),
}
LEGEND = ["llm", "loop", "mcp", "python", "markdown", "bm25", "numpy", "sqlite"]


def _est(s: str, mono: bool, size: int = 13) -> float:
    """Generous text-width estimate, used only to space chips and text."""
    per = size * (0.6 if mono else 0.53)
    return round(sum(per * 1.4 if ord(ch) > 0x2000 else per for ch in s), 2)


class Svg:
    def __init__(self, w: int, h: int, t: dict, title: str):
        self.w, self.h, self.t = w, h, t
        self.parts: list[str] = []
        self.title = title

    def add(self, s: str) -> None:
        self.parts.append(s)

    def rect(self, x, y, w, h, fill, stroke=None, rx=10, sw=1.5, dash=None):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{st}{da}/>')

    def text(self, x, y, s, size=14, weight=400, fill=None, anchor="start", mono=False):
        fam = MONO if mono else SANS
        self.add(
            f'<text x="{round(x, 2)}" y="{y}" font-family="{escape(fam, {chr(39): "&apos;"})}" '
            f'font-size="{size}" font-weight="{weight}" fill="{fill or self.t["fg"]}" '
            f'text-anchor="{anchor}" xml:space="preserve">{escape(s)}</text>'
        )

    def lines(self, x, y, items, size=14, lh=20, anchor="start", fill=None):
        """items: str (sans) or (str, dict(mono/weight/fill/size))."""
        for i, it in enumerate(items):
            s, kw = (it, {}) if isinstance(it, str) else it
            self.text(
                x,
                y + i * lh,
                s,
                size=kw.get("size", size),
                weight=kw.get("weight", 400),
                fill=kw.get("fill", fill),
                anchor=anchor,
                mono=kw.get("mono", False),
            )

    def line(self, x1, y1, x2, y2, color=None, sw=2, dash=None, head=True):
        c = color or self.t["arrow"]
        da = f' stroke-dasharray="{dash}"' if dash else ""
        mk = ' marker-end="url(#ah)"' if head else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{sw}"{da}{mk}/>')

    def path_arrow(self, d, color=None, dash=None):
        c = color or self.t["arrow"]
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2"{da} marker-end="url(#ah)"/>')

    def badge(self, cx, cy, n, color, r=13):
        self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/>')
        self.text(cx, cy + 5, str(n), size=14, weight=700, fill=self.t["bg"], anchor="middle")

    def header(self, title, subtitle):
        self.text(24, 38, title, size=21, weight=700)
        self.text(24, 62, subtitle, size=14, fill=self.t["muted"])

    def chip(self, x, y, key) -> float:
        """Draw a tool chip with its text baseline at y; return the right edge."""
        label, pal, w = CHIPS[key]
        fill, accent = self.t["chips"][pal]
        self.rect(x, y - 15, w, 21, fill, accent, rx=10.5, sw=1.2)
        self.text(x + w / 2, y, label, size=13, weight=700, fill=accent, anchor="middle")
        return x + w

    @staticmethod
    def _item(it):
        """'@key' -> chip, ('mono', s) -> monospace, ('bold', s), plain str -> sans."""
        if isinstance(it, str) and it.startswith("@"):
            return "chip", it[1:], CHIPS[it[1:]][2]
        kind, s = ("sans", it) if isinstance(it, str) else it
        return kind, s, _est(s, kind == "mono")

    def chain_width(self, items, gap=6) -> float:
        return sum(self._item(it)[2] for it in items) + gap * (len(items) - 1)

    def chain(self, x, y, items, gap=6, fill=None, end=None, center=None) -> float:
        """Lay out chips and text left to right; right-align at `end` or center on `center`."""
        if end is not None:
            x = end - self.chain_width(items, gap)
        if center is not None:
            x = center - self.chain_width(items, gap) / 2
        for it in items:
            kind, s, w = self._item(it)
            if kind == "chip":
                self.chip(x, y, s)
            else:
                self.text(
                    x,
                    y,
                    s,
                    size=13,
                    weight=700 if kind == "bold" else 400,
                    mono=kind == "mono",
                    fill=fill or (self.t["muted"] if s == "→" else None),
                )
            x += w + gap
        return x - gap

    def legend(self, x, y, caption="Who does the work:"):
        x = self.chain(x, y, [("bold", caption)], fill=self.t["muted"]) + 10
        for k in LEGEND:
            x = self.chip(x, y, k) + 8

    def render(self) -> str:
        t = self.t
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title)}">\n'
            f"<title>{escape(self.title)}</title>\n"
            f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
            f'fill="{t["arrow"]}"/></marker></defs>\n'
            f'<rect x="0.75" y="0.75" width="{self.w - 1.5}" height="{self.h - 1.5}" rx="14" '
            f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>\n' + "\n".join(self.parts) + "\n</svg>\n"
        )


def card(s: Svg, x, y, w, h, key, title, body, size=13, lh=19):
    band, accent = s.t[key]
    s.rect(x, y, w, h, band, accent, rx=12)
    s.add(f'<rect x="{x}" y="{y}" width="{w}" height="6" rx="3" fill="{accent}"/>')
    s.text(x + w / 2, y + 32, title, size=15, weight=700, anchor="middle")
    s.lines(x + w / 2, y + 58, body, size=size, lh=lh, anchor="middle")


# --------------------------------------------------------------------------- 1
def big_picture(t: dict) -> Svg:
    s = Svg(960, 532, t, "Big picture: an AI agent triages an incident with MCP tools and cited runbooks")
    s.header(
        "The big picture",
        "An alert in plain words  →  tools gather evidence  →  an answer where every step cites a runbook",
    )
    y, h = 92, 250
    # user, agent, server cards: (x, w, key, title, body, chip rows)
    cards = [
        (
            20,
            160,
            "user",
            "👤 On-call engineer",
            [
                "pastes an alert or",
                "describes it:",
                "",
                "“INC-1002: order",
                "emails are late and",
                "the orders queue",
                "keeps growing”",
            ],
            [],
        ),
        (
            216,
            196,
            "agent",
            "🤖 Triage agent",
            [
                "runs a loop: sends the",
                "chat + tool list to the",
                "LLM, runs the tools it",
                "picks, repeats (≤ 5 steps)",
            ],
            [["@llm"], ["@loop"]],
        ),
        (
            448,
            186,
            "server",
            "🧰 MCP server",
            [
                "speaks MCP, so Claude",
                "Desktop or VS Code",
                "can use it too:",
                ("search_runbooks", {"mono": True}),
                ("query_logs", {"mono": True}),
                ("get_incident", {"mono": True}),
            ],
            [["@mcp"], ["@python"]],
        ),
    ]
    for x, w, key, title, body, chip_rows in cards:
        card(s, x, y, w, h, key, title, body)
        cy = y + h - 22 - 30 * (len(chip_rows) - 1)
        for row in chip_rows:
            s.chain(0, cy, row, center=x + w / 2)
            cy += 30
    s.lines(
        314,
        y + 150,
        ["LLM: offline mock by", "default, or OpenAI / Azure"],
        size=12,
        lh=17,
        anchor="middle",
        fill=t["muted"],
    )
    for x1, x2, lbl in [(182, 213, "alert"), (414, 445, "calls")]:
        s.line(x1, y + 125, x2, y + 125)
        s.text((x1 + x2) / 2, y + 113, lbl, size=11, fill=t["muted"], anchor="middle")

    # data stores on the right
    stores = [
        (
            92,
            "search",
            "🔎 Runbook search",
            ["27 runbooks → 108 sections", "keyword + vector, fused by rank"],
            ["@markdown", "@bm25", "@numpy"],
        ),
        (
            225,
            "logs",
            "🗄 Logs & incidents",
            ["6,261 log rows · 12 incidents", "read-only, parameterised SQL"],
            ["@sqlite"],
        ),
    ]
    for sy, key, title, body, chips in stores:
        band, accent = t[key]
        s.rect(670, sy, 270, 117, band, accent, rx=12)
        s.add(f'<rect x="670" y="{sy}" width="6" height="117" rx="3" fill="{accent}"/>')
        s.text(686, sy + 28, title, size=15, weight=700)
        s.lines(686, sy + 52, body, size=13, lh=19)
        s.chain(686, sy + 101, chips)
        s.line(636, sy + 58, 667, sy + 58)

    # answer path back to the engineer
    ry = 372
    s.rect(20, ry, 614, 100, t["card"], t["stroke"], rx=12, sw=1.2, dash="5 4")
    s.path_arrow(f"M 314 {y + h + 2} L 314 {ry + 40} L 36 {ry + 40}", color=t["good"][1])
    s.text(330, ry + 26, "Cited answer back to the engineer", size=13, weight=700)
    s.text(
        36, ry + 64, "likely issue · incident · log evidence · Diagnose / Mitigate / Escalate", size=13, fill=t["muted"]
    )
    s.text(
        36,
        ry + 85,
        "✔ every [runbook#section] citation is checked against what was retrieved",
        size=13,
        weight=700,
        fill=t["good"][1],
    )
    band, accent = t["docs"]
    s.rect(670, ry, 270, 100, band, accent, rx=12)
    s.add(f'<rect x="670" y="{ry}" width="6" height="100" rx="3" fill="{accent}"/>')
    s.text(686, ry + 28, "📏 Eval gate in CI", size=15, weight=700)
    s.lines(
        686,
        ry + 52,
        ["50 golden questions on every push", "recall@5 0.98 · MRR 0.96", "citations grounded 1.00"],
        size=13,
        lh=18,
    )
    s.legend(24, 508)
    return s


# --------------------------------------------------------------------------- 2
def how_it_works(t: dict) -> Svg:
    rows = [
        (
            "agent",
            "The alert reaches the agent loop",
            [
                "The loop sends a system prompt, the alert text and the specs of the 3 tools to the LLM.",
                "The prompt insists on an inline [runbook#section] citation after every runbook claim.",
            ],
            ["@loop", "→", "@llm"],
        ),
        (
            "agent",
            "The LLM picks the first tools",
            [
                ('search_runbooks(query=<the alert>, k=5)   get_incident("INC-1002")', {"mono": True}),
                ('query_logs(service="orders-worker", window="1h", level="WARN")', {"mono": True}),
            ],
            ["@llm"],
        ),
        (
            "server",
            "The tools run behind an MCP server",
            [
                "Each call travels as JSON-RPC over stdio (or in-process in tests and evals). Bad arguments",
                "come back as {“error”: …}, so the model can read the message and retry instead of crashing.",
            ],
            ["@loop", "→", "@stdio", "→", "@mcp"],
        ),
        (
            "search",
            "Hybrid runbook search",
            [
                "BM25 ranks exact words (error strings, flag names); hashing vectors rank paraphrases.",
                "Reciprocal Rank Fusion merges the two lists by rank: score = Σ 1 / (60 + rank).",
            ],
            ["@bm25", "@numpy"],
        ),
        (
            "logs",
            "Logs and the incident record",
            [
                "SQLite opened read-only; service, window and level are bound parameters.",
                "Returns counts, the most frequent messages and a few samples, not a raw dump.",
            ],
            ["@sqlite"],
        ),
        (
            "agent",
            "One follow-up, then the answer",
            [
                "The LLM reads the results, runs one focused search for the top runbook, then writes",
                "the answer: likely issue, evidence, Diagnose / Mitigate / Escalate, every line cited.",
            ],
            ["@llm", "@loop"],
        ),
        (
            "good",
            "Every citation is checked",
            [
                "Each [runbook#section] in the answer must match a section that search really returned.",
                "Anything else is flagged as ungrounded. The CI eval gate demands 100% grounded.",
            ],
            ["@python"],
        ),
    ]
    rh, top = 98, 88
    s = Svg(960, top + rh * len(rows) + 40, t, "How one triage works, step by step")
    s.header("How it works, step by step", "What happens between pasting an alert and reading a cited answer")
    for i, (key, title, body, chips) in enumerate(rows):
        y = top + i * rh
        band, accent = t[key]
        s.rect(20, y, 920, rh - 12, band, accent, rx=12)
        s.add(f'<rect x="20" y="{y}" width="6" height="{rh - 12}" rx="3" fill="{accent}"/>')
        s.badge(52, y + 26, i + 1, accent)
        s.text(76, y + 31, title, size=16, weight=700)
        s.chain(0, y + 31, chips, end=922)
        s.lines(76, y + 56, body, size=13, lh=19)
    s.legend(24, top + rh * len(rows) + 18)
    return s


# --------------------------------------------------------------------------- 3
def hybrid_search(t: dict) -> Svg:
    s = Svg(960, 548, t, "Inside search_runbooks: heading-aware chunks and hybrid retrieval")
    s.header(
        "Inside search_runbooks",
        "Runbooks are split into citable sections once; each query ranks them two ways and fuses the ranks",
    )
    s.chain(20, 100, [("bold", "Once, at ingest"), ("mono", "triage ingest")], fill=t["muted"])
    boxes = [
        ("docs", "27 runbooks", ["Markdown + front matter:", "id, service, severity, tags"], ["@markdown"]),
        ("docs", "108 sections", ["split on ## headings,", "cite key: runbook#section"], ["@python"]),
        ("search", "Index text", ["title + section + tags", "+ body, for context"], ["@python"]),
        ("search", "Two indexes", ["BM25 word statistics", "2,048-dim hashing vectors"], ["@bm25", "@numpy"]),
    ]
    for i, (key, title, body, chips) in enumerate(boxes):
        x, y = 20 + i * 236, 112
        band, accent = t[key]
        s.rect(x, y, 212, 106, band, accent, rx=12)
        s.text(x + 106, y + 27, title, size=15, weight=700, anchor="middle")
        s.lines(x + 106, y + 50, body, size=13, lh=18, anchor="middle")
        s.chain(0, y + 94, chips, center=x + 106)
        if i < 3:
            s.line(x + 214, y + 53, x + 233, y + 53)

    s.chain(
        20,
        254,
        [("bold", "Per query"), ("mono", "search_runbooks(q)"), ("sans", "— golden question q26")],
        fill=t["muted"],
    )
    ub, ua = t["user"]
    s.rect(20, 266, 920, 40, ub, ua, rx=10)
    s.text(36, 292, "“Our app needs 90 seconds to boot and Kubernetes keeps killing it before it is ready.”", 14, 700)

    good, bad = t["good"][1], t["red"][1]
    panels = [
        (
            20,
            "BM25 (exact words)",
            "@bm25",
            [
                ("memory-leak-oom#mitigation", bad),
                ("kubernetes-pod-crashloop#diagnosis", good),
                ("memory-leak-oom#escalation", bad),
            ],
            None,
        ),
        (
            330,
            "Vectors (meaning)",
            "@numpy",
            [
                ("kubernetes-pod-crashloop#mitigation", good),
                ("kubernetes-pod-crashloop#diagnosis", good),
                ("kubernetes-pod-crashloop#escalation", good),
            ],
            None,
        ),
        (
            640,
            "Fused (RRF)",
            "@python",
            [
                ("kubernetes-pod-crashloop#diagnosis", good),
                ("memory-leak-oom#mitigation", bad),
                ("kubernetes-pod-crashloop#escalation", good),
            ],
            None,
        ),
    ]
    py = 326
    for x, title, chip, rows, _ in panels:
        s.rect(x, py, 300, 128, t["card"], t["stroke"], rx=12, sw=1.2)
        s.text(x + 16, py + 26, title, size=14, weight=700)
        s.chain(0, py + 26, [chip], end=x + 286)
        for j, (name, color) in enumerate(rows):
            ry = py + 56 + j * 26
            s.text(x + 16, ry, str(j + 1), size=13, weight=700, fill=t["muted"])
            s.text(x + 34, ry, name, size=12, mono=True, fill=color, weight=700 if color == bad else 400)
    s.text(36, py + 156, "RRF score = Σ 1 / (60 + rank)", size=13, weight=700)
    s.text(
        272,
        py + 156,
        "crashloop#diagnosis = 1/62 + 1/62 = 0.0323 > oom#mitigation = 1/61 + 1/70 = 0.0307",
        size=12,
        mono=True,
    )
    s.lines(
        36,
        py + 182,
        [
            "BM25 alone ranks the wrong runbook first, on shared words. Both rankings put the crashloop diagnosis",
            "at #2, so fusion lifts the section both agree on. It uses ranks only, so no score calibration is needed.",
        ],
        size=13,
        lh=19,
        fill=t["muted"],
    )
    return s


# --------------------------------------------------------------------------- 4
def worked_example(t: dict) -> Svg:
    steps = [
        (
            1,
            'search_runbooks("INC-1002: order confirmation…", k=5)',
            "top: orders-queue-backlog (BM25 #1, vector #1)",
            "search",
        ),
        (1, 'get_incident("INC-1002")', "SEV2, active · queue depth 72k, oldest 11 min", "logs"),
        (1, 'query_logs("orders-worker", "1h", "WARN")', "36 events · top “ack timeout on orders.created” ×14", "logs"),
        (2, 'search_runbooks("Orders queue backlog diagn…", k=8)', "all 4 sections of orders-queue-backlog", "search"),
    ]
    answer = [
        ("Likely issue: ", "Orders queue backlog", "[orders-queue-backlog#symptoms]"),
        ("Diagnose: ", "compare publish rate vs ack rate on the “Orders / Queue” dashboard", "[…#diagnosis]"),
        ("Mitigate: ", "kubectl scale deploy/orders-worker -n orders --replicas=24", "[…#mitigation]"),
        ("Mitigate: ", "do not purge the queue: every message is a paid order", "[…#mitigation]"),
        ("Escalate: ", "inform Customer Support if confirmations are more than 1 hour late", "[…#escalation]"),
    ]
    rh, top = 44, 132
    ay = top + 40 + rh * len(steps) + 8
    h = ay + 32 + 22 * len(answer) + 54
    s = Svg(960, h, t, "Worked example: triaging INC-1002 in four tool calls")
    s.header(
        "Worked example: INC-1002 in four tool calls",
        "A real run of  triage ask --mcp  against the seeded data (offline mock LLM, real MCP server over stdio)",
    )
    ub, ua = t["user"]
    s.rect(20, 78, 920, 40, ub, ua, rx=10)
    s.text(36, 104, "👤", size=15)
    s.text(62, 104, "“INC-1002: order confirmation emails are late and the orders queue keeps growing”", 15, 700)
    s.chain(36, top + 26, ["@llm", "@loop", ("bold", "TOOL CALL")])
    s.chain(570, top + 26, ["@mcp", ("bold", "RESULT")])
    for i, (step, call, result, key) in enumerate(steps):
        y = top + 40 + i * rh
        sb, sa = t["server"]
        s.rect(20, y, 528, rh - 8, sb, sa, rx=8, sw=1.2)
        s.text(36, y + 23, f"{i + 1}", size=13, weight=700, fill=sa)
        s.text(56, y + 23, call, size=12.5, mono=True)
        s.text(536, y + 23, f"loop step {step}", size=11, fill=t["muted"], anchor="end")
        s.line(550, y + (rh - 8) / 2, 567, y + (rh - 8) / 2)
        fb, fa = t[key]
        s.rect(570, y, 370, rh - 8, fb, fa, rx=8, sw=1.2)
        s.text(584, y + 23, result, size=13)
    gb, ga = t["good"]
    s.rect(20, ay, 920, 32 + 22 * len(answer) + 40, gb, ga, rx=12)
    s.text(36, ay + 26, "🤖 The agent’s answer (abridged)", size=15, weight=700, fill=ga)
    for i, (lead, body, cite) in enumerate(answer):
        y = ay + 52 + i * 22
        x = s.chain(36, y, [("bold", lead.strip())]) + 8
        s.text(x, y, body, size=13, mono=body.startswith("kubectl"))
        s.text(924, y, cite, size=12.5, mono=True, fill=t["muted"], anchor="end")
    s.text(
        36,
        ay + 52 + 22 * len(answer) + 10,
        "✔ 4 distinct citations, 4 grounded in sections the agent actually retrieved (100%)",
        size=13.5,
        weight=700,
        fill=ga,
    )
    return s


# --------------------------------------------------------------------------- 5
def eval_gate(t: dict) -> Svg:
    metrics = [
        ("recall@5", 0.980, 0.95),
        ("MRR", 0.957, 0.90),
        ("citation correctness", 0.891, 0.85),
        ("citations grounded", 1.000, 1.00),
        ("key-fact coverage", 0.830, 0.80),
    ]
    s = Svg(960, 404, t, "The eval gate: 50 golden questions, thresholds enforced in CI")
    s.header(
        "The eval gate",
        "50 hand-written questions with expected runbooks and key facts; CI fails if any metric drops",
    )
    s.rect(20, 84, 560, 268, t["card"], t["stroke"], rx=12, sw=1.2)
    s.text(36, 112, "Offline run (mock LLM + hashing vectors)", size=15, weight=700)
    s.chain(0, 112, ["@python"], end=566)
    x0, bw = 184, 200
    bb, ba = t["search"]
    for i, (name, v, th) in enumerate(metrics):
        y = 146 + i * 38
        s.text(36, y + 4, name, size=13)
        s.rect(x0, y - 9, bw, 16, bb, None, rx=4)
        s.rect(x0, y - 9, round(bw * v, 1), 16, ba, None, rx=4)
        tx = round(x0 + bw * th, 1)
        s.add(f'<line x1="{tx}" y1="{y - 14}" x2="{tx}" y2="{y + 12}" stroke="{t["fg"]}" stroke-width="2.5"/>')
        s.text(x0 + bw + 14, y + 4, f"{v:.3f}", size=13, weight=700, mono=True)
        s.text(x0 + bw + 70, y + 4, f"≥ {th:.2f}", size=12, mono=True, fill=t["muted"])
        s.text(566, y + 4, "PASS", size=12, weight=700, fill=t["good"][1], anchor="end")
    s.add(f'<line x1="36" y1="{338 - 10}" x2="36" y2="{338 + 2}" stroke="{t["fg"]}" stroke-width="2.5"/>')
    s.text(46, 338, "CI threshold   ·   bars run from 0 to 1", size=12, fill=t["muted"])

    s.rect(596, 84, 344, 268, t["card"], t["stroke"], rx=12, sw=1.2)
    s.text(612, 112, "Retrieval ablation (same 50)", size=15, weight=700)
    cols = [760, 830, 900]
    for c, hdr in zip(cols, ["R@1", "R@5", "MRR"], strict=True):
        s.text(c, 142, hdr, size=12, weight=700, fill=t["muted"], anchor="end")
    rows = [
        ("BM25 only", ("0.900", "0.980", "0.945")),
        ("Vectors only", ("0.920", "1.000", "0.960")),
        ("Hybrid (RRF)", ("0.920", "0.980", "0.957")),
    ]
    for i, (name, vals) in enumerate(rows):
        y = 172 + i * 30
        s.text(612, y, name, size=13, weight=700 if name.startswith("Hybrid") else 400)
        for c, v in zip(cols, vals, strict=True):
            s.text(c, y, v, size=13, mono=True, anchor="end")
    s.lines(
        612,
        270,
        [
            "Small corpus: all three are strong.",
            "Fusion fixes cases like q26, where one",
            "ranking is fooled; it matters more as",
            "the corpus grows.",
        ],
        size=12.5,
        lh=18,
        fill=t["muted"],
    )
    s.text(
        24,
        382,
        "Offline and deterministic: no API key in CI, identical numbers on every run. "
        "Run  triage eval --provider openai  to score a real model.",
        size=12.5,
        fill=t["muted"],
    )
    return s


DIAGRAMS = {
    "big-picture": big_picture,
    "how-it-works": how_it_works,
    "hybrid-search": hybrid_search,
    "worked-example": worked_example,
    "eval-gate": eval_gate,
}


def main() -> None:
    for name, fn in DIAGRAMS.items():
        for theme, suffix in (("light", ""), ("dark", "-dark")):
            path = OUT / f"{name}{suffix}.svg"
            path.write_text(fn(THEMES[theme]).render(), encoding="utf-8", newline="\n")
            print("wrote", path.relative_to(OUT.parent.parent))


if __name__ == "__main__":
    main()
