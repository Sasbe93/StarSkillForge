"""Wave budget per difficulty (MIS-DIFF-05, playtest feedback: The Long Dusk on Easy sent huge numbers of waves).
The per-source scale factors were checked, the summed pressure and the melee AI's own attacks never were."""
import json, os, re
from checks import check, P, F, W

EASY_BAND = (0.25, 0.50)       # Easy supply per minute against Normal, every phase
HARD_MAX, BRUTAL_MAX = 2.0, 2.6
_FOOD = None

def food(u):
    global _FOOD
    if _FOOD is None:
        _FOOD = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "sc2forge", "data", "unit_facts.json")))["units"]
    f = (_FOOD.get(u) or {}).get("food")
    return abs(float(f)) if f else 1.0

def budget(wb):
    """{d: [(phase, units, supply, supply per minute)]} from the manifest wave budget."""
    out = {}
    for d, ph in wb["phases"].items():
        rows = []
        for name, t0, t1 in ph:
            u = s = 0
            for tl in wb["timelines"]:
                for t, p, units, lab in tl["events"].get(d, []):
                    if t0 <= t < t1: u += sum(n for _, n in units); s += sum(food(x) * n for x, n in units)
            for sg in wb["surges"]:
                if sg["phase"] == name:
                    u += sg["count"] * sum(n for _, n in sg["units"].get(d, [])); s += sg["count"] * sum(food(x) * n for x, n in sg["units"].get(d, []))
            rows.append((name, u, s, 60.0 * s / max(1.0, t1 - t0)))
        out[d] = rows
    return out

@check("wave_budget", ["MIS-DIFF-05"], "static", kinds=("mission",))
def wave_budget(c):
    """The summed enemy wave pressure per difficulty: every timed wave (MapProject.wave_timeline) and every event surge
    (wave_surge, at most its count) per phase, as supply per minute. Easy %d-%d %% of Normal in every phase; Easy <
    Normal < Hard < Brutal; Hard at most %.1f x and Brutal %.1f x Normal. The melee AI attacks on its own on top of any
    scripted waves, so a mission with a wave budget runs its computer players on the campaign AI (computer(ai=
    'campaign')). The script must send exactly the budgeted waves (one // WT spawn per budgeted unit entry)."""
    wb = c.manifest.get("wave_budget")
    if not wb:
        if re.search(r"vsf_Wave\(|vsf_Drop\(", c.script.split("// Mission logic")[-1]): return [W("scripted waves without a wave budget (MapProject.wave_timeline): their summed pressure per difficulty is not measured")]
        return [P("no scripted waves")]
    out = []; sc = c.script
    for tl in wb["timelines"]:
        if "bool vsf_WT_%s (" % tl["name"] not in sc: out.append(F("wave timeline %s is not in the script" % tl["name"])); continue
        want = sum(len([1 for x in e[2] if x[1] > 0]) for v in tl["events"].values() for e in v)
        got = sc.count("// WT %s\n" % tl["name"])
        if got != want: out.append(F("wave timeline %s: script sends %d spawns, the budget lists %d" % (tl["name"], got, want)))
    for sg in wb["surges"]:
        if sc.count("// WS %s\n" % sg["name"]) != sum(len(v) for v in sg["units"].values()): out.append(F("surge %s: script and budget differ" % sg["name"]))
    if "MeleeInitAI();" in sc and any(p.get("control") == "computer" for p in c.manifest.get("players", [])):
        out.append(F("computer players run the melee AI, which attacks on its own on top of the budgeted waves: use computer(ai='campaign')"))
    B = budget(wb)
    if set(B) != {"1", "2", "3", "4"}: return out + [F("wave budget needs all four difficulties (has %s)" % sorted(B))]
    lo, hi = EASY_BAND
    for i, (name, _, _, n) in enumerate(B["2"]):
        e, h, b = B["1"][i][3], B["3"][i][3], B["4"][i][3]
        if n <= 0: out.append(F("phase %s: no Normal pressure" % name)); continue
        if not (lo <= e / n <= hi): out.append(F("phase %s: Easy %.1f supply/min is %d %% of Normal %.1f (band %d-%d %%)" % (name, e, round(100 * e / n), n, lo * 100, hi * 100)))
        if not (e < n < h < b): out.append(F("phase %s: pressure does not rise Easy < Normal < Hard < Brutal (%.1f, %.1f, %.1f, %.1f)" % (name, e, n, h, b)))
        if h > HARD_MAX * n or b > BRUTAL_MAX * n: out.append(F("phase %s: Hard %.1f / Brutal %.1f above %.1f x / %.1f x Normal" % (name, h, b, HARD_MAX, BRUTAL_MAX)))
    tab = "; ".join("%s %s" % (n_, " / ".join("%.1f" % B[d][i][3] for d in "1234")) for i, (n_, _, _, _) in enumerate(B["2"]))
    return out or [P("supply per minute Easy / Normal / Hard / Brutal: %s" % tab)]
wave_budget.__doc__ = wave_budget.__doc__ % (EASY_BAND[0] * 100, EASY_BAND[1] * 100, HARD_MAX, BRUTAL_MAX)
