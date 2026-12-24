"""The looks of the app («Лоция», «Рубка»): design/looks/*.css + icons.json → site/looks.css and site/look.js.

Every rule is tied to its own html[data-look="…"], so the third look («Прежний») is styles.css untouched and one look
never leaks into another. color-mix() is worked out here: iPhones before iOS 16.2 do not know it.

  python scripts/build_looks.py      (then scripts/build_index.py N)
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC, SITE = ROOT / "design" / "looks", ROOT / "site"
LOOKS = ("lociya", "rubka")


def split_top(s, sep=","):
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += ch in "([" and 1 or (-1 if ch in ")]" else 0)
        if ch == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [x.strip() for x in out + [cur] if x.strip()]


def scope(sel, look):
    a = f'[data-look="{look}"]' if look else "[data-look]"
    night = 'html[data-theme="night"]'
    if sel in (":root", "html"):
        return f"html{a}"
    for head in (f"{night}[data-look]", night):
        if sel.startswith(head):
            return night + a + sel[len(head):]
    if sel.startswith("html[data-look]"):
        return f"html{a}" + sel[len("html[data-look]"):]
    assert not sel.startswith(("html", ":root")), sel
    return f":where(html{a}) {sel}"  # :where adds no weight: the order in the file decides, as in the sketch


def rules(css):
    """[(prelude, body)] of the top level."""
    css, i, out = re.sub(r"/\*.*?\*/", "", css, flags=re.S), 0, []
    while (j := css.find("{", i)) >= 0:
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        out.append((css[i:j].strip(), css[j + 1:k - 1].strip()))
        i = k
    return out


def scoped(css, look):
    out = []
    for pre, body in rules(css):
        if pre.startswith("@font-face"):
            out.append(f"{pre} {{ {body.replace('font-display: block', 'font-display: swap')} }}")
        elif pre.startswith("@media"):
            out.append(f"{pre} {{\n{scoped(body, look)}\n}}")
        else:
            out.append(", ".join(scope(s, look) for s in split_top(pre)) + f" {{ {body} }}")
    return "\n".join(out)


def rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def no_mix(css):
    """color-mix(in srgb, var(--a) N%, var(--b)|transparent) → a variable with the finished colour, day and night."""
    day = dict(re.findall(r"(--[\w-]+):(#[0-9a-f]{6})", re.search(r":root \{(.*?)\}", css, re.S).group(1)))
    night = {**day, **dict(re.findall(r"(--[\w-]+):(#[0-9a-f]{6})", re.search(r'html\[data-theme="night"\] \{(.*?)\}', css, re.S).group(1)))}
    made = {}

    def one(m):
        a, n, b = m.group(1), int(m.group(2)) / 100, m.group(3)
        name = f"--mix{len(made) + 1}"

        def val(p):
            c = rgb(p[a])
            if b == "transparent":
                return f"rgba({c[0]}, {c[1]}, {c[2]}, {n:g})"
            d = rgb(p[b[4:-1]])
            return "#" + "".join(f"{round(x * n + y * (1 - n)):02x}" for x, y in zip(c, d))
        for k, v in made.items():
            if v == (val(day), val(night)):
                return f"var({k})"
        made[name] = (val(day), val(night))
        return f"var({name})"
    css = re.sub(r"color-mix\(in srgb, var\((--[\w-]+)\) (\d+)%, (var\(--[\w-]+\)|transparent)\)", one, css)
    assert "color-mix" not in css
    return css + "\n:root { " + " ".join(f"{k}: {v[0]};" for k, v in made.items()) + ' }\nhtml[data-theme="night"] { ' \
        + " ".join(f"{k}: {v[1]};" for k, v in made.items()) + " }\n"


parts = ["/* Built by scripts/build_looks.py from design/looks/ — do not edit here. */"]
for look in LOOKS:
    parts.append(scoped(no_mix((SRC / f"{look}.css").read_text(encoding="utf-8")), look))
common = scoped((SRC / "common.css").read_text(encoding="utf-8"), "")
# the sketch had: the colours, what is common, then the look's own drawing
head = [parts[0]]
own = []
for look, css in zip(LOOKS, parts[1:]):
    rows = css.split("\n")
    vars_ = [r for r in rows if r.startswith("@font-face") or (re.match(r'html(\[data-theme="night"\])?\[data-look="\w+"\] \{ --', r))]
    head += vars_
    own += [r for r in rows if r not in vars_]
(SITE / "looks.css").write_text("\n".join(head + [common] + own) + "\n", encoding="utf-8", newline="\n")

icons = json.loads((SRC / "icons.json").read_text(encoding="utf-8"))
js = (SRC / "look.js").read_text(encoding="utf-8").replace("/*ICONS*/{}", json.dumps(icons, ensure_ascii=False, separators=(",", ":")))
(SITE / "look.js").write_text(js, encoding="utf-8", newline="\n")
print("looks.css", (SITE / "looks.css").stat().st_size, "look.js", (SITE / "look.js").stat().st_size)
