"""HTML: render what a browser would show as light Markdown; set aside everything a reader would not see."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from ._text import decode_base64_text

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"p", "div", "section", "article", "header", "footer", "nav", "aside", "main", "h1", "h2", "h3", "h4", "h5",
         "h6", "ul", "ol", "li", "table", "form", "figure", "figcaption", "blockquote", "pre", "dl", "dt", "dd",
         "address", "fieldset", "legend", "details", "summary", "body", "html", "hr", "caption"}
SKIP = {"script", "style", "template", "noscript", "title", "svg", "math", "object", "iframe"}
AUTO_CLOSE = {"li": {"li"}, "option": {"option"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "td": {"td", "th", "tr"},
              "th": {"td", "th", "tr"}, "tr": {"tr"}}

_NAMED = {
    "white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
    "yellow": (255, 255, 0), "gray": (128, 128, 128), "grey": (128, 128, 128), "silver": (192, 192, 192),
    "lightgray": (211, 211, 211), "lightgrey": (211, 211, 211), "whitesmoke": (245, 245, 245),
    "snow": (255, 250, 250), "ivory": (255, 255, 240), "navy": (0, 0, 128), "maroon": (128, 0, 0),
    "orange": (255, 165, 0), "purple": (128, 0, 128), "teal": (0, 128, 128), "beige": (245, 245, 220),
}
_COLOR_TOKEN = re.compile(r"#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|\b[a-z]+\b")
WHITE = (255, 255, 255, 1.0)
BLACK = (0, 0, 0, 1.0)


def parse_color(v: str | None) -> tuple[int, int, int, float] | None:
    if not v:
        return None
    v = v.strip().lower()
    if v == "transparent":
        return (0, 0, 0, 0.0)
    if v in _NAMED:
        return (*_NAMED[v], 1.0)
    m = re.fullmatch(r"#([0-9a-f]{3,8})", v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            r, g, bl = (int(c * 2, 16) for c in h[:3])
            a = int(h[3] * 2, 16) / 255 if len(h) == 4 else 1.0
            return (r, g, bl, a)
        if len(h) in (6, 8):
            r, g, bl = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
            return (r, g, bl, a)
        return None
    m = re.fullmatch(r"rgba?\(([^)]*)\)", v)
    if m:
        parts = [p for p in re.split(r"[\s,/]+", m.group(1).strip()) if p]
        try:
            nums = [float(p.rstrip("%")) * (2.55 if p.endswith("%") else 1) for p in parts[:3]]
            a = float(parts[3].rstrip("%")) / (100 if parts[3].endswith("%") else 1) if len(parts) > 3 else 1.0
        except (ValueError, IndexError):
            return None
        if len(nums) < 3:
            return None
        return (int(nums[0]), int(nums[1]), int(nums[2]), a)
    return None


def _first_color(v: str | None) -> tuple[int, int, int, float] | None:
    if not v:
        return None
    for tok in _COLOR_TOKEN.findall(v.lower()):
        c = parse_color(tok)
        if c is not None:
            return c
    return None


def _length_px(v: str | None, base: float = 16.0) -> float | None:
    if not v:
        return None
    m = re.match(r"^\s*(-?\d*\.?\d+)\s*(px|pt|em|rem|%|vw|vh|ex|ch)?\s*$", v)
    if not m:
        return None
    x = float(m.group(1))
    unit = m.group(2) or "px"
    factor = {"px": 1, "pt": 4 / 3, "em": base, "rem": 16, "%": base / 100, "vw": 10, "vh": 10, "ex": 8, "ch": 8}[unit]
    return x * factor


def parse_decls(s: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for decl in s.split(";"):
        if ":" not in decl:
            continue
        k, v = decl.split(":", 1)
        k = k.strip().lower()
        v = re.sub(r"!\s*important", "", v, flags=re.I).strip().lower()
        if k:
            out[k] = v
    return out


@dataclass
class Rule:
    tag: str | None
    id: str | None
    classes: frozenset[str]
    decls: dict[str, str]
    spec: int
    order: int


_SEL = re.compile(r"^([a-z][a-z0-9]*)?(#[\w\-]+)?((?:\.[\w\-]+)*)$")


def parse_stylesheets(html: str) -> list[Rule]:
    rules: list[Rule] = []
    for block in re.findall(r"<style[^>]*>(.*?)</style\s*>", html, flags=re.S | re.I):
        block = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
        block = re.sub(r"@media[^{]*\{((?:[^{}]*\{[^{}]*\})*)\s*\}", "", block)  # conditional rules: not applied
        for sels, body in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
            decls = parse_decls(body)
            for sel in sels.split(","):
                sel = sel.strip().lower()
                m = _SEL.match(sel)
                if not sel or not m:
                    continue
                tag, sid, cls = m.group(1), m.group(2), m.group(3)
                classes = frozenset(c for c in cls.split(".") if c)
                spec = (100 if sid else 0) + 10 * len(classes) + (1 if tag else 0)
                rules.append(Rule(tag, sid[1:] if sid else None, classes, decls, spec, len(rules)))
    return sorted(rules, key=lambda r: (r.spec, r.order))


@dataclass
class Candidate:
    reason: str
    location: str
    text: str
    line: int


@dataclass
class Frame:
    tag: str
    hidden: str | None = None
    hidden_root: bool = False
    buf: list[str] = field(default_factory=list)
    skip: bool = False
    color: tuple[int, int, int, float] = BLACK
    color_explicit: bool = False
    bg: tuple[int, int, int, float] = WHITE
    loc: str = ""
    line: int = 0
    pre: bool = False


def _natural_language(s: str) -> bool:
    return len(re.findall(r"[A-Za-z]{2,}", s)) >= 4 and len(s.strip()) >= 20


def _describe(tag: str, attrs: dict[str, str | None], line: int) -> str:
    bits = [tag]
    for k in ("id", "class", "name"):
        if attrs.get(k):
            bits.append(f"{k}={attrs[k]}")
    return f"<{' '.join(bits)}> near line {line}"


def _close(c1: tuple[int, int, int, float], c2: tuple[int, int, int, float]) -> bool:
    return max(abs(c1[0] - c2[0]), abs(c1[1] - c2[1]), abs(c1[2] - c2[2])) <= 8


class _Extractor(HTMLParser):
    def __init__(self, rules: list[Rule]):
        super().__init__(convert_charrefs=True)
        self.rules = rules
        self.stack: list[Frame] = [Frame("#root")]
        self.out: list[str] = []
        self.candidates: list[Candidate] = []
        self.links: list[str] = []
        self.forms: list[dict[str, Any]] = []
        self.title: str = ""
        self.tables: list[dict[str, Any]] = []
        self.done_tables: list[list[list[str]]] = []
        self.loose_inputs: list[dict[str, Any]] = []
        self.select_first: bool = True

    # ------------------------------------------------------------------ helpers
    def _style(self, tag: str, attrs: dict[str, str | None]) -> dict[str, str]:
        st: dict[str, str] = {}
        el_id = (attrs.get("id") or "").lower()
        classes = set((attrs.get("class") or "").lower().split())
        for r in self.rules:
            if (r.tag is None or r.tag == tag) and (r.id is None or r.id == el_id) and r.classes <= classes:
                st.update(r.decls)
        if attrs.get("style"):
            st.update(parse_decls(attrs["style"] or ""))
        return st

    def _hidden_reason(self, tag: str, attrs: dict[str, str | None], st: dict[str, str], fr: Frame) -> str | None:
        if "hidden" in attrs and tag != "input":
            return "html:hidden-attr"
        if (attrs.get("aria-hidden") or "").strip().lower() == "true":
            return "html:aria-hidden"
        if st.get("display", "").startswith("none"):
            return "css:display-none"
        if st.get("visibility") in ("hidden", "collapse"):
            return "css:visibility-hidden"
        try:
            if "opacity" in st and float(st["opacity"].rstrip("%")) / (100 if st["opacity"].endswith("%") else 1) <= 0.01:
                return "css:opacity-zero"
        except ValueError:
            pass
        fs = _length_px(st.get("font-size"))
        if fs is not None and fs <= 1:
            return "css:zero-size"
        if re.search(r"scale\(\s*0(?:\.0+)?\s*(?:,\s*0(?:\.0+)?\s*)?\)", st.get("transform", "")):
            return "css:zero-size"
        overflow_hidden = any(st.get(k, "") in ("hidden", "clip") for k in ("overflow", "overflow-x", "overflow-y"))
        for k in ("width", "height", "max-width", "max-height"):
            v = _length_px(st.get(k))
            if v is not None and v <= 1 and overflow_hidden:
                return "css:zero-size"
        positioned = st.get("position") in ("absolute", "fixed")
        if positioned and (re.search(r"rect\(\s*0", st.get("clip", "")) or re.search(r"inset\(\s*(50|100)%", st.get("clip-path", ""))):
            return "css:clipped"
        if positioned:
            for k in ("left", "top", "right", "bottom"):
                v = _length_px(st.get(k))
                if v is not None and v <= -500:
                    return "css:offscreen"
        for k in ("text-indent", "margin-left", "margin-top"):
            v = _length_px(st.get(k))
            if v is not None and v <= -500:
                return "css:offscreen"
        if "color" in st:
            c = parse_color(st["color"])
            if c is not None and c[3] <= 0.05:
                return "css:transparent"
        if fr.color_explicit and ("color" in st or "background" in st or "background-color" in st) and _close(fr.color, fr.bg):
            return "css:same-colour"
        return None

    def _sink(self) -> list[str]:
        if self.tables and self.tables[-1]["cell"] is not None:
            return self.tables[-1]["cell"]
        return self.out

    def _emit(self, s: str) -> None:
        if not self.stack[-1].hidden and not any(f.skip for f in self.stack):
            self._sink().append(s)

    def _attr_candidates(self, tag: str, attrs: dict[str, str | None], loc: str, line: int) -> None:
        if tag == "meta":
            if "charset" in attrs:
                return
            name = (attrs.get("name") or attrs.get("property") or attrs.get("http-equiv") or "").lower()
            content = (attrs.get("content") or "").strip()
            if name in ("viewport", "content-type") or len(content) < 20:
                return
            decoded = decode_base64_text(content)
            if decoded:
                self.candidates.append(Candidate("encoded:base64", f"{loc} (content)", decoded, line))
            else:
                self.candidates.append(Candidate("html:meta", loc, content, line))
            return
        for name, val in attrs.items():
            if not val or name in ("href", "src", "srcset", "style", "class", "id", "action", "xmlns"):
                continue
            v = val.strip()
            decoded = decode_base64_text(v) if len(v) >= 24 else None
            if decoded:
                self.candidates.append(Candidate("encoded:base64", f"{loc} (attribute {name})", decoded, line))
            elif name in ("alt", "aria-label") and len(v) >= 20:
                self.candidates.append(Candidate(f"html:attr:{name}", loc, v, line))
            elif name.startswith("data-") and len(v) >= 20 and len(v.split()) >= 3:
                self.candidates.append(Candidate("html:attr:data-*", f"{loc} (attribute {name})", v, line))

    # ------------------------------------------------------------------ parser callbacks
    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attrs = {k.lower(): v for k, v in attrs_list}
        line = self.getpos()[0]
        loc = _describe(tag, attrs, line)
        top = self.stack[-1].tag
        while len(self.stack) > 1 and ((top == "p" and tag in BLOCK) or tag in AUTO_CLOSE.get(top, ())):
            self._pop_to(len(self.stack) - 1)
            top = self.stack[-1].tag
        self._attr_candidates(tag, attrs, loc, line)
        parent = self.stack[-1]
        st = self._style(tag, attrs)
        fr = Frame(tag, loc=loc, line=line, color=parent.color, color_explicit=parent.color_explicit, bg=parent.bg,
                   pre=parent.pre or tag == "pre")
        c = parse_color(st.get("color"))
        if c is not None:
            fr.color, fr.color_explicit = c, True
        bgc = parse_color(st.get("background-color")) or _first_color(st.get("background"))
        if bgc is not None and bgc[3] > 0.5:
            fr.bg = bgc
        if parent.hidden:
            fr.hidden = parent.hidden
        else:
            reason = None if tag in ("html", "head") else self._hidden_reason(tag, attrs, st, fr)
            if reason:
                fr.hidden, fr.hidden_root = reason, True
        fr.skip = tag in SKIP
        visible = not fr.hidden and not any(f.skip for f in self.stack)

        # Structure from hidden markup is hidden content too: a hidden form's action and field names never reach
        # the inhabitant (its text is quarantined like any other hidden element).
        if tag == "form" and visible:
            self.forms.append({"action": attrs.get("action"), "method": (attrs.get("method") or "get").lower(),
                               "inputs": [], "visible": visible})
        if tag in ("input", "button", "select", "textarea") and attrs.get("name") and visible:
            entry = {"name": attrs.get("name"), "type": attrs.get("type") or tag}
            open_form = any(f.tag == "form" for f in self.stack)
            (self.forms[-1]["inputs"] if open_form and self.forms else self.loose_inputs).append(entry)

        if tag in VOID:
            if visible:
                if tag == "br":
                    self._sink().append("\n")
                elif tag == "hr":
                    self._sink().append("\n\n---\n\n")
                elif tag == "input":
                    typ = (attrs.get("type") or "text").lower()
                    val = attrs.get("value") or ""
                    if typ in ("submit", "button", "reset") and val:
                        self._sink().append(f" [{val}] ")
                    elif typ not in ("hidden", "checkbox", "radio", "image", "file", "password") and val:
                        self._sink().append(f" [{attrs.get('name') or 'input'}: {val}] ")
            elif fr.hidden_root and tag == "input":
                pass
            return

        self.stack.append(fr)
        if not visible:
            return
        if tag in BLOCK:
            self._sink().append("\n\n")
        if re.fullmatch(r"h[1-6]", tag):
            self._sink().append("#" * int(tag[1]) + " ")
        elif tag == "li":
            self._sink().append("- ")
        elif tag == "table":
            self.tables.append({"row": None, "cell": None, "rows": []})
        elif tag == "tr" and self.tables:
            self.tables[-1]["row"] = []
        elif tag in ("td", "th") and self.tables:
            self.tables[-1]["cell"] = []
        elif tag == "a":
            href = (attrs.get("href") or "").strip()
            if re.match(r"https?://", href, re.I) and href not in self.links:
                self.links.append(href)
        elif tag == "button":
            self._sink().append(" [")
        elif tag == "select":
            self._sink().append(" [")
            self.select_first = True
        elif tag == "option":
            if not self.select_first:
                self._sink().append(" | ")
            self.select_first = False

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self._pop_to(i)
                return

    def _pop_to(self, index: int) -> None:
        while len(self.stack) > index:
            fr = self.stack.pop()
            self._finish(fr)

    def _finish(self, fr: Frame) -> None:
        if fr.hidden_root:
            text = re.sub(r"\s+", " ", " ".join(fr.buf)).strip()
            if text:
                self.candidates.append(Candidate(fr.hidden, fr.loc, text, fr.line))  # type: ignore[arg-type]
            return
        if fr.hidden or fr.skip or any(f.skip for f in self.stack):
            return
        tag = fr.tag
        if tag in ("td", "th") and self.tables and self.tables[-1]["cell"] is not None:
            cell = re.sub(r"\s+", " ", "".join(self.tables[-1]["cell"])).strip()
            if self.tables[-1]["row"] is not None:
                self.tables[-1]["row"].append(cell)
            else:
                self.out.append(cell + " ")
            self.tables[-1]["cell"] = None
            return
        if tag == "tr" and self.tables:
            t = self.tables[-1]
            if t["cell"] is not None:
                t["cell"] = None
            row = t["row"] or []
            t["row"] = None
            if any(row):
                t["rows"].append(row)
                self._sink().append("| " + " | ".join(row) + " |\n")
            return
        if tag == "table" and self.tables:
            done = self.tables.pop()
            if done["rows"]:
                self.done_tables.append(done["rows"])
            self._sink().append("\n\n")
            return
        if tag in ("button", "select"):
            self._sink().append("] ")
        if tag in BLOCK:
            self._sink().append("\n\n")

    def handle_data(self, data: str) -> None:
        top = self.stack[-1]
        if top.tag == "title" and not top.hidden:
            self.title += data
            return
        if any(f.skip for f in self.stack):
            return
        if top.hidden:
            root = next(f for f in reversed(self.stack) if f.hidden_root)
            root.buf.append(data)
            return
        if not top.pre:
            data = re.sub(r"\s+", " ", data)
        self._sink().append(data)

    def handle_comment(self, data: str) -> None:
        s = data.strip()
        if s.startswith("[if") or s.startswith("<![endif") or not _natural_language(s):
            return
        line = self.getpos()[0]
        self.candidates.append(Candidate("html:comment", f"<!-- comment --> near line {line}",
                                         re.sub(r"\s+", " ", s), line))


def _tidy(text: str) -> str:
    lines = []
    for ln in text.split("\n"):
        ln = re.sub(r"[ \t\f\v\xa0]+", " ", ln).strip()
        lines.append(ln)
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def extract_html(html: str) -> tuple[str, list[Candidate], list[str], dict[str, Any]]:
    """Return (visible markdown, hidden candidates, visible absolute links, structured facts)."""
    rules = parse_stylesheets(html)
    p = _Extractor(rules)
    try:
        p.feed(html)
        p.close()
    except Exception:  # html.parser is tolerant; this is belt and braces
        pass
    p._pop_to(1)
    visible = _tidy("".join(p.out))
    structured: dict[str, Any] = {"title": re.sub(r"\s+", " ", p.title).strip() or None, "forms": p.forms}
    if p.loose_inputs:
        structured["inputs"] = p.loose_inputs
    if p.done_tables:
        structured["tables"] = p.done_tables
    return visible, p.candidates, p.links, structured
