"""Economy model and the event-driven single-player simulator.

The simulator never steps in fixed ticks. Income rates are piecewise constant
between purchases, so each step computes how long the player must wait for the
chosen purchase and jumps straight there. That keeps one player-month at a few
hundred to a few thousand steps and makes results exact for the model.

Decision heuristics (documented in references/economy-balancing.md):
  payback  - minimise  wait + cost / (income gained per minute)
  cheapest - minimise  wait (buy whatever becomes affordable first)
  random   - pick uniformly among things affordable within the patience window
Main-path unlocks with no measurable income effect are valued like an income
doubling (GOAL_GAIN); other zero-income upgrades like a 25% gain (MINOR_GAIN).
"""
from __future__ import annotations

import math
import random

from . import num
from .num import N
from .curves import Curve
from .profile import parse_req

GOAL_GAIN = 1.0
MINOR_GAIN = 0.25
PLAY_CHECKPOINTS = (5, 15, 30, 60, 120, 240, 480, 960, 1920, 3840)
DAY_CHECKPOINTS = {0: "day_1", 6: "day_7", 13: "day_14", 29: "day_30", 59: "day_60", 89: "day_90"}
LEVEL_MILESTONES = (2, 5, 10, 20, 30, 50, 75, 100, 150, 200)
PRESTIGE_MILESTONES = (1, 2, 3, 5, 10, 25, 50, 100)
INF = math.inf


class Effect:
    __slots__ = ("stat", "target", "curve", "group", "owner")

    def __init__(self, spec, owner):
        self.stat = spec["stat"]
        self.target = spec.get("target", "*")
        self.curve = Curve(spec["value"])
        self.group = spec.get("group")
        self.owner = owner


class Source:
    __slots__ = ("id", "name", "currency", "kind", "rate", "amount", "requires", "offline", "idx",
                 "mult_prov", "add_prov", "cycle", "streak_resets", "power", "team")

    def __init__(self, spec, idx):
        self.id = spec["id"]
        self.name = spec.get("name", spec["id"])
        self.currency = spec["currency"]
        self.kind = spec["kind"]
        self.rate = Curve(spec["rate"]) if "rate" in spec else None
        self.amount = Curve(spec["amount"]) if "amount" in spec else None
        self.requires = [parse_req(t) for t in spec.get("requires", [])]
        self.offline = spec.get("offline")
        self.idx = idx
        self.mult_prov = []
        self.add_prov = []
        self.cycle = spec.get("cycle")
        self.streak_resets = spec.get("streak_resets", False)
        self.power = bool(spec.get("scales_with_power"))
        self.team = False


class Item:
    """Anything a player can acquire: upgrade, unlock, prestige, gacha, optional sink, product."""
    __slots__ = ("id", "name", "kind", "currency", "cost", "max_level", "requires", "effects", "excl",
                 "scope", "optional", "desire", "order", "affects", "gates", "raw", "fkey", "goal",
                 "has_income", "auto")

    def __init__(self, spec, kind):
        self.id = spec["id"]
        self.name = spec.get("name", spec["id"])
        self.kind = kind
        self.currency = spec.get("currency")
        self.cost = Curve(spec["cost"]) if spec.get("cost") is not None else None
        self.max_level = spec.get("max_level")
        self.requires = [parse_req(t) for t in spec.get("requires", []) or []]
        self.effects = [Effect(e, self.id) for e in spec.get("effects", []) or [] if "stat" in e and "value" in e]
        self.excl = spec.get("exclusive_group")
        self.scope = spec.get("scope", "account")
        self.optional = bool(spec.get("optional", False))
        self.desire = spec.get("desire", 0.1)
        self.order = spec.get("order")
        self.affects = []
        self.gates = []
        self.raw = spec
        self.fkey = "%s:%s" % (kind, self.id)
        self.goal = False
        self.has_income = False
        self.auto = False


class Economy:
    """Compiled, immutable view of a profile (+ optional monetization catalog).
    Build it after num.set_mode()."""

    def __init__(self, profile, catalog=None, use_events=True):
        self.profile = profile
        self.name = profile["meta"]["name"]
        self.genre = profile["meta"].get("genre", "other")
        self.ZERO, self.ONE = N(0), N(1)
        self.cur = {}
        for c in profile["currencies"]:
            self.cur[c["id"]] = {
                "start": N(c.get("start", 0)),
                "cap": N(c["cap"]) if c.get("cap") is not None else None,
                "kind": c.get("kind", "soft"),
                "scope": c.get("scope", "account"),
                "tradable": bool(c.get("tradable", False)),
                "name": c.get("name", c["id"]),
            }
        self.cur_ids = list(self.cur)
        soft = [c for c in self.cur_ids if self.cur[c]["kind"] == "soft"]
        self.primary = soft[0] if soft else self.cur_ids[0]

        self.sources = [Source(s, i) for i, s in enumerate(profile.get("sources", []))]
        self.flow_sources = [s for s in self.sources if s.kind in ("active", "passive")]
        self.once_sources = [s for s in self.sources if s.kind == "once"]
        self.daily_sources = [s for s in self.sources if s.kind == "daily"]
        self.session_sources = [s for s in self.sources if s.kind == "per_session"]
        self.src_by_id = {s.id: s for s in self.sources}

        self.items = {}
        self.buyables = []
        self.recurring = []
        for u in profile.get("upgrades", []):
            self._add(Item(u, "upgrade"))
        for u in profile.get("unlocks", []):
            it = Item(u, "unlock")
            it.max_level = 1
            it.auto = it.cost is None and not u.get("paid_only")
            self._add(it, buyable=(it.cost is not None and not u.get("paid_only")))
        for p in profile.get("prestige", []):
            it = Item(p, "prestige")
            it.max_level = p.get("max_count")
            self._add(it)
        for s in profile.get("sinks", []):
            if s["kind"] == "recurring":
                self.recurring.append({"id": s["id"], "currency": s["currency"], "rate": N(s["cost_per_minute"]),
                                       "requires": [parse_req(t) for t in s.get("requires", [])]})
            else:
                it = Item(s, "sink")
                it.optional = True
                self._add(it)

        col = profile.get("collectibles") or {}
        inv = col.get("inventory") or {}
        self.rarities = col.get("rarities") or sorted({i["rarity"] for i in col.get("items", [])})
        self.rank = {r: i for i, r in enumerate(self.rarities)}
        self.col_items = {i["id"]: i for i in col.get("items", [])}
        self.capacity = inv.get("capacity")
        self.equip_slots = inv.get("equip_slots", 3)
        self.combine = inv.get("combine", "sum")
        self.team_stat = inv.get("stat", "income_mult")
        self.team_target = inv.get("target", "*")
        self.dup = col.get("duplicates") or {"mode": "keep"}
        self.gachas = {}
        for g in col.get("gachas", []):
            it = Item(g, "gacha")
            pool = []
            tot = sum(float(e.get("weight", e.get("probability", 0)) or 0) for e in g["pool"])
            for e in g["pool"]:
                w = float(e.get("weight", e.get("probability", 0)) or 0)
                if w > 0 and tot > 0:
                    pool.append((e["item"], w / tot))
            self.gachas[g["id"]] = {"pool": pool, "pity": g.get("pity"),
                                    "luck_min": self.rank.get(g.get("luck_min_rarity"), 1), "item": it}
            self._add(it, buyable=(it.cost is not None and it.currency is not None and not g.get("robux_priced")))

        self.events = []
        if use_events:
            for ev in profile.get("events", []):
                it = Item(ev, "event")
                self.items[it.id] = it
                self.events.append({"id": ev["id"], "start": ev["start_day"], "end": ev["start_day"] + ev["duration_days"],
                                    "grants": ev.get("grants", []), "item": it})
        self.products = {}
        for p in list(profile.get("products", [])) + list((catalog or {}).get("products", [])):
            it = Item(p, "product")
            self.items[it.id] = it
            self.products[it.id] = it

        lv = profile.get("levels")
        self.levels = None
        if lv:
            self.levels = {"currency": lv["currency"], "req": Curve(lv["requirement"]), "max": lv.get("max_level"),
                           "rewards": [(g["currency"], Curve(g.get("amount", 0))) for g in lv.get("rewards", [])]}
        off = profile.get("offline") or {}
        self.offline = None
        if off.get("enabled"):
            self.offline = {"eff": float(off.get("efficiency", 1.0)), "cap": off.get("cap_minutes"),
                            "sources": off.get("sources", "passive")}
        rules = profile.get("multiplier_rules") or {}
        self.max_mult = N(rules["max_total_income_mult"]) if rules.get("max_total_income_mult") is not None else None
        self.base_power = float(rules.get("base_power", 1.0))

        # ---- index effects ------------------------------------------------
        self.stat_prov = {}
        for it in self.items.values():
            for e in it.effects:
                self.stat_prov.setdefault(e.stat, []).append(e)
        self.has_power = bool(self.stat_prov.get("power_add") or self.stat_prov.get("power_mult")
                              or (self.team_stat == "power_mult" and self.col_items))
        self.has_cost_mult = bool(self.stat_prov.get("cost_mult"))
        for s in self.sources:
            keys = (s.id, s.currency, "*")
            s.mult_prov = [e for e in self.stat_prov.get("income_mult", []) if e.target in keys]
            s.add_prov = [e for e in self.stat_prov.get("income_add", []) if e.target == s.id]
            s.team = bool(self.col_items) and self.team_stat == "income_mult" and self.team_target in keys
        power_srcs = [s for s in self.flow_sources if s.power]
        for it in self.items.values():
            aff = []
            for s in self.flow_sources:
                hit = any(e in s.mult_prov or e in s.add_prov for e in it.effects)
                if not hit and any(r[0] == it.id for r in s.requires):
                    hit = True
                if not hit and s in power_srcs and any(e.stat in ("power_add", "power_mult") for e in it.effects):
                    hit = True
                if hit:
                    aff.append(s)
            it.affects = aff
            it.has_income = bool(aff)
        for it in self.buyables:
            for r in it.requires:
                parent = self.items.get(r[0])
                if parent is not None and it not in parent.gates:
                    parent.gates.append(it)
        for it in self.items.values():
            it.goal = it.kind in ("unlock", "prestige") and not it.optional
        self.main_unlocks = [it for it in self.buyables if it.kind == "unlock" and not it.optional]
        self.auto_items = [it for it in self.items.values() if it.auto]

        self.prestige_resets = {}
        for p in profile.get("prestige", []):
            rs = p.get("resets") or {}
            curs = rs.get("currencies", [])
            ups = rs.get("upgrades", "all")
            if ups == "all":
                ups = [u["id"] for u in profile.get("upgrades", []) if u["currency"] in curs]
            elif ups == "none":
                ups = []
            unl = rs.get("unlocks", "none")
            if unl == "all":
                unl = [u["id"] for u in profile.get("unlocks", []) if u.get("currency") in curs]
            elif unl == "none":
                unl = []
            self.prestige_resets[p["id"]] = {"currencies": curs, "ids": list(ups) + list(unl),
                                             "grants": [(g["currency"], Curve(g.get("amount", 0))) for g in p.get("grants", [])]}
        self.session_items = [it for it in self.items.values() if it.scope == "session"]
        self.session_curs = [c for c in self.cur_ids if self.cur[c]["scope"] == "session"]

    def _add(self, it, buyable=True):
        self.items[it.id] = it
        if buyable:
            self.buyables.append(it)


class State:
    __slots__ = ("bal", "earned", "spent", "wasted", "lv", "level", "xp_bank", "inv", "collected", "eq", "team",
                 "pity", "t_play", "t_real", "day", "raw", "src", "rate", "net", "upkeep", "flows_in", "flows_out",
                 "boosts", "excl", "robux", "streak", "last_claim_day", "last_end_real", "offline_earned",
                 "claimed", "sessions", "rolls", "ver")

    def __init__(self, eco):
        z = eco.ZERO
        self.bal = {c: eco.cur[c]["start"] for c in eco.cur_ids}
        self.earned = {c: z for c in eco.cur_ids}
        self.spent = {c: z for c in eco.cur_ids}
        self.wasted = {c: z for c in eco.cur_ids}
        self.offline_earned = {c: z for c in eco.cur_ids}
        self.lv = {}
        self.level = 0
        self.xp_bank = z
        self.inv = {}
        self.collected = set()
        self.eq = []
        self.team = 1.0
        self.pity = {}
        self.t_play = 0.0
        self.t_real = 0.0
        self.day = 0
        n = len(eco.sources)
        self.raw = [z] * n
        self.src = [z] * n
        self.ver = [0] * n
        self.rate = {c: z for c in eco.cur_ids}
        self.net = {c: z for c in eco.cur_ids}
        self.upkeep = {c: z for c in eco.cur_ids}
        self.flows_in = {}
        self.flows_out = {}
        self.boosts = {}
        self.excl = {}
        self.robux = 0.0
        self.streak = {}
        self.last_claim_day = {}
        self.last_end_real = None
        self.claimed = set()
        self.sessions = 0
        self.rolls = 0


def migrate_state(old: State, eco_new: Economy):
    """Carry a player's state into a changed economy. Returns (state, losses)."""
    st = State(eco_new)
    losses = []
    for c, v in old.bal.items():
        if c in st.bal:
            cap = eco_new.cur[c]["cap"]
            if cap is not None and v > cap:
                losses.append({"kind": "currency_capped", "id": c, "lost": num.out(v - cap)})
                v = cap
            st.bal[c] = v
            st.earned[c] = old.earned.get(c, eco_new.ZERO)
            st.spent[c] = old.spent.get(c, eco_new.ZERO)
        elif v > 0:
            losses.append({"kind": "currency_removed", "id": c, "lost": num.out(v)})
    for i, l in old.lv.items():
        if not l:
            continue
        it = eco_new.items.get(i)
        if it is None or it.kind == "event":
            if i in eco_new.src_by_id:
                st.lv[i] = l
            elif it is None:
                losses.append({"kind": "owned_removed", "id": i, "level": l})
            continue
        if it.max_level is not None and l > it.max_level:
            losses.append({"kind": "level_clamped", "id": i, "from": l, "to": it.max_level})
            l = it.max_level
        st.lv[i] = l
        if it.excl:
            st.excl[it.excl] = it.id
    for (iid, tier), cnt in old.inv.items():
        if iid in eco_new.col_items:
            st.inv[(iid, tier)] = cnt
            st.collected.add(iid)
        else:
            losses.append({"kind": "item_removed", "id": iid, "count": cnt})
    st.level, st.xp_bank = old.level, old.xp_bank
    st.t_play, st.t_real, st.day = old.t_play, old.t_real, old.day
    st.robux, st.sessions, st.rolls = old.robux, old.sessions, old.rolls
    st.streak, st.last_claim_day = dict(old.streak), dict(old.last_claim_day)
    st.last_end_real = old.last_end_real
    st.claimed = set(old.claimed)
    st.pity = dict(old.pity)
    return st, losses


def _dist(spec, default):
    if spec is None:
        return default, 0.0
    if isinstance(spec, dict):
        return float(spec["mean"]), float(spec.get("sd", 0.0))
    return float(spec), 0.0


def _lognormal(rng, mean, sd):
    if sd <= 0 or mean <= 0:
        return mean
    var = sd * sd
    mu = math.log(mean * mean / math.sqrt(var + mean * mean))
    sigma = math.sqrt(math.log(1 + var / (mean * mean)))
    return rng.lognormvariate(mu, sigma)


def _poisson(rng, lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


REFERENCE_ARCHETYPE = {"id": "reference", "name": "Reference player (efficiency 1.0, payback-optimal, continuous play)",
                       "efficiency": 1.0, "afk_fraction": 0.0, "policy": "payback", "knowledge": 1.0,
                       "claims_offline": False}


class PlayerSim:
    def __init__(self, eco, arch, rng, days=30, max_play_minutes=None, record=False, state=None,
                 start_day=0, continuous_minutes=None, max_steps=200000, spending=True, banned=None,
                 event_day_offset=0):
        self.eco, self.a, self.rng = eco, arch, rng
        self.days, self.max_play = days, max_play_minutes
        self.record = record
        self.st = state if state is not None else State(eco)
        self.start_day = start_day
        self.continuous = continuous_minutes
        self.max_steps = max_steps
        self.banned = set(banned or ())
        self.event_day_offset = event_day_offset  # event start_day counts from this day (the update day for veterans)
        self.risk = float(arch.get("risk_tolerance", 0.5))
        m, s = _dist(arch.get("efficiency"), 1.0)
        self.eff = max(0.01, _lognormal(rng, m, s))
        self.afk = float(arch.get("afk_fraction", 0.0))
        self.fa = N(self.eff * (1.0 - self.afk))
        self.policy = arch.get("policy", "payback")
        self.knowledge = float(arch.get("knowledge", 1.0 if self.policy == "payback" else 0.0))
        self.col_pri = float(arch.get("collection_priority", 0.2))
        self.patience = float(arch.get("patience_minutes", 20.0))
        self.claims_offline = bool(arch.get("claims_offline", True))
        self.steps = 0
        self.truncated = False
        self.stalled = False
        self.milestones = {}
        self.snaps = {}
        self.gaps = []
        self.last_buy_t = self.st.t_play
        self.n_buys = 0
        self.buys_first_15 = 0
        self.max_gap = 0.0
        self.max_gap_at = 0.0
        self.decisions = []
        self.timeline = []
        self.robux_log = []
        self.next_cp = 0
        self._cps = [c for c in PLAY_CHECKPOINTS]
        while self.next_cp < len(self._cps) and self._cps[self.next_cp] <= self.st.t_play:
            self.next_cp += 1
        self._prob_cache = {}
        self._gcache = {}
        self._main_done = False
        self.rules = []
        sp = arch.get("spending") or {}
        if spending:
            for r in sp.get("rules", []):
                pid = r["product"]
                if pid.startswith("category:"):
                    cat = pid.split(":", 1)[1]
                    cands = [p for p in eco.products.values() if p.raw.get("category") == cat]
                    if not cands:
                        continue
                    pid = min(cands, key=lambda p: p.raw.get("price_robux", 0)).id
                if pid not in eco.products:
                    continue
                active = rng.random() < float(r.get("probability", 1.0))
                rep = r.get("repeat_every_days")
                self.rules.append({"pid": pid, "active": active, "r": r, "count": 0, "next_day": 0,
                                   "max": r.get("max_purchases", None if rep else 1)})
        self.initial_rate = None
        self._recent_mark = None
        self._forced_acc = 0.0      # time with nothing affordable since the last purchase
        self._forced_open = True    # False once something became affordable and the player kept saving

    # ---------------------------------------------------------------- rates
    def req_ok(self, reqs):
        lv = self.st.lv
        for rid, n in reqs:
            if rid == "level":
                if self.st.level < n:
                    return False
            elif lv.get(rid, 0) < n:
                return False
        return True

    def _stat(self, stat, keys, additive=False):
        st, total, groups = self.st, (0.0 if additive else 1.0), None
        for e in self.eco.stat_prov.get(stat, ()):
            if e.target in keys:
                L = st.lv.get(e.owner, 0)
                if L:
                    v = num.to_float(e.curve.at(L))
                    if additive:
                        total += v
                    elif e.group:
                        if groups is None:
                            groups = {}
                        groups[e.group] = groups.get(e.group, 0.0) + (v - 1.0)
                    else:
                        total *= v
        if groups:
            for g in groups.values():
                total *= (1.0 + g)
        return total

    def power(self):
        eco = self.eco
        p = (eco.base_power + self._stat("power_add", ("*",), True)) * self._stat("power_mult", ("*",))
        if eco.team_stat == "power_mult" and eco.col_items:
            p *= self.st.team
        return p

    def power_index(self):
        if self.eco.has_power:
            return self.power()
        r = self.st.rate[self.eco.primary]
        if self.initial_rate and self.initial_rate > 0:
            return num.to_float(r / self.initial_rate)
        return num.to_float(r)

    def src_raw(self, s):
        st, lv = self.st, self.st.lv
        if not self.req_ok(s.requires):
            return self.eco.ZERO
        base = s.rate.at(st.level)
        for e in s.add_prov:
            L = lv.get(e.owner, 0)
            if L:
                base = base + e.curve.at(L)
        mult = self.eco.ONE
        groups = None
        for e in s.mult_prov:
            L = lv.get(e.owner, 0)
            if L:
                v = e.curve.at(L)
                if e.group:
                    if groups is None:
                        groups = {}
                    groups[e.group] = groups.get(e.group, 0) + (v - 1)
                else:
                    mult = mult * v
        if groups:
            for g in groups.values():
                mult = mult * (1 + g)
        if s.team and st.team != 1.0:
            mult = mult * N(st.team)
        if s.power:
            mult = mult * N(self.power())
        cap = self.eco.max_mult
        if cap is not None and mult > cap:
            mult = cap
        return base * mult

    def recompute(self, only=None):
        """Refresh source rates. `only` limits the expensive part to the sources an
        upgrade touches; totals are always re-summed so no float drift builds up."""
        eco, st = self.eco, self.st
        fa = self.fa
        for s in (only if only is not None else eco.flow_sources):
            r = self.src_raw(s)
            st.ver[s.idx] += 1
            st.raw[s.idx] = r
            st.src[s.idx] = r * fa if s.kind == "active" else r
        rate = {c: eco.ZERO for c in eco.cur_ids}
        src = st.src
        for s in eco.flow_sources:
            e = src[s.idx]
            if e:
                rate[s.currency] = rate[s.currency] + e
        st.rate = rate
        if eco.recurring:
            up = {c: eco.ZERO for c in eco.cur_ids}
            for rs in eco.recurring:
                if self.req_ok(rs["requires"]):
                    up[rs["currency"]] = up[rs["currency"]] + rs["rate"]
            st.upkeep = up
            st.net = {c: rate[c] - up[c] for c in eco.cur_ids}
        else:
            st.net = rate
        if self.initial_rate is None:
            self.initial_rate = rate[eco.primary]
        if not num.is_finite(rate[eco.primary]):
            self.truncated = True  # float overflow: stop instead of simulating with infinities

    # -------------------------------------------------------- availability
    def available(self, it):
        st = self.st
        if it.id in self.banned:
            return False
        l = st.lv.get(it.id, 0)
        if it.max_level is not None and l >= it.max_level:
            return False
        if it.excl and st.excl.get(it.excl, it.id) != it.id:
            return False
        return self.req_ok(it.requires)

    def cost(self, it):
        c = it.cost.at(self.st.lv.get(it.id, 0))
        if self.eco.has_cost_mult:
            m = self._stat("cost_mult", ("*", it.id, it.kind))
            if m != 1.0:
                c = c * N(m)
        return c

    def gain(self, it, cache=True):
        """Relative income gain from buying one more of `it` (sum over currencies).
        The absolute delta per affected source is cached until that source is
        recomputed (its version stamp changes) or the item's level changes."""
        aff = it.affects
        if not aff:
            return 0.0
        st, lv = self.st, self.st.lv
        old = lv.get(it.id, 0)
        ver, rate, src = st.ver, st.rate, st.src
        ent = self._gcache.get(it.id) if cache else None
        if ent is None:
            ent = {}
            if cache:
                self._gcache[it.id] = ent
        g = 0.0
        mutated = False
        try:
            for s in aff:
                i = s.idx
                e = ent.get(i)
                if e is not None and e[0] == old and e[1] == ver[i]:
                    d = e[2]
                else:
                    if not mutated:
                        lv[it.id] = old + 1
                        mutated = True
                    new = self.src_raw(s)
                    if s.kind == "active":
                        new = new * self.fa
                    d = new - src[i]
                    ent[i] = (old, ver[i], d)
                if d > 0:
                    tot = rate[s.currency]
                    g += num.to_float(d / tot) if tot > 0 else 1.0
        finally:
            if mutated:
                if old:
                    lv[it.id] = old
                else:
                    del lv[it.id]
        return g

    # ---------------------------------------------------------- collectibles
    def gacha_probs(self, gid):
        g = self.eco.gachas[gid]
        luck = self._stat("luck_mult", ("*", gid)) if self.eco.stat_prov.get("luck_mult") else 1.0
        key = (gid, round(luck, 6))
        hit = self._prob_cache.get(key)
        if hit is not None:
            return hit
        eco = self.eco
        ws = []
        for iid, p in g["pool"]:
            r = eco.rank.get(eco.col_items[iid]["rarity"], 0)
            ws.append((iid, p * (luck if r >= g["luck_min"] else 1.0)))
        tot = sum(w for _, w in ws) or 1.0
        res = [(iid, w / tot) for iid, w in ws]
        self._prob_cache[key] = res
        return res

    def _item_value(self, iid, tier=0):
        v = float(self.eco.col_items[iid].get("value", 0.0))
        if tier:
            v *= float(self.eco.dup.get("merge_value_mult", 2.0)) ** tier
        return v

    def _combine(self, vals):
        mode = self.eco.combine
        if not vals:
            return 1.0
        if mode == "sum":
            return 1.0 + sum(vals)
        if mode == "product":
            p = 1.0
            for v in vals:
                p *= max(v, 1e-12)
            return p
        return max(1.0, max(vals))

    def _slots(self):
        k = self.eco.equip_slots
        if self.eco.stat_prov.get("equip_slots_add"):
            k += int(self._stat("equip_slots_add", ("*",), True))
        return max(1, k)

    def refresh_team(self):
        st = self.st
        vals = []
        for (iid, tier), cnt in st.inv.items():
            if cnt > 0:
                vals.extend([self._item_value(iid, tier)] * min(cnt, 12))
        vals.sort(reverse=True)
        st.eq = vals[: self._slots()]
        st.team = self._combine(st.eq)

    def gacha_gain(self, it):
        st = self.st
        eq, k = st.eq, self._slots()
        team = st.team
        exp_gain, p_new = 0.0, 0.0
        for iid, p in self.gacha_probs(it.id):
            if iid not in st.collected:
                p_new += p
            v = self._item_value(iid)
            if len(eq) < k:
                new = self._combine(eq + [v])
            elif v > eq[-1]:
                new = self._combine(eq[:-1] + [v])
            else:
                continue
            if new > team:
                exp_gain += p * (new / team - 1.0)
        if self.eco.team_stat != "income_mult" and not any(s.power for s in self.eco.flow_sources):
            exp_gain *= MINOR_GAIN
        return exp_gain, p_new

    def roll(self, gid):
        eco, st, rng = self.eco, self.st, self.rng
        g = eco.gachas[gid]
        probs = self.gacha_probs(gid)
        pity = g["pity"]
        if pity:
            cnt = st.pity.get(gid, 0) + 1
            pr = eco.rank.get(pity["rarity"], 0)
            if cnt >= pity["threshold"]:
                sub = [(i, p) for i, p in probs if eco.rank.get(eco.col_items[i]["rarity"], 0) >= pr]
                if sub:
                    t = sum(p for _, p in sub)
                    probs = [(i, p / t) for i, p in sub]
        x, acc, chosen = rng.random(), 0.0, probs[-1][0]
        for iid, p in probs:
            acc += p
            if x < acc:
                chosen = iid
                break
        rarity = eco.col_items[chosen]["rarity"]
        if pity:
            st.pity[gid] = 0 if eco.rank.get(rarity, 0) >= eco.rank.get(pity["rarity"], 0) else st.pity.get(gid, 0) + 1
        st.rolls += 1
        self.mark("item:" + chosen)
        self.mark("rarity:" + rarity)
        dup = eco.dup
        if chosen in st.collected and dup.get("mode") == "convert":
            amt = N((dup.get("convert_amount") or {}).get(rarity, 0))
            if amt > 0:
                self.grant(dup["convert_currency"], amt, "duplicate_convert")
            return chosen
        st.collected.add(chosen)
        key = (chosen, 0)
        st.inv[key] = st.inv.get(key, 0) + 1
        if dup.get("mode") == "merge":
            mc, mt, tier = int(dup.get("merge_count", 3)), int(dup.get("max_tier", 1)), 0
            while tier < mt and st.inv.get((chosen, tier), 0) >= mc:
                st.inv[(chosen, tier)] -= mc
                st.inv[(chosen, tier + 1)] = st.inv.get((chosen, tier + 1), 0) + 1
                tier += 1
        cap = eco.capacity
        if cap is not None:
            if eco.stat_prov.get("capacity_add"):
                cap += int(self._stat("capacity_add", ("*",), True))
            total = sum(st.inv.values())
            while total > cap:
                worst = min((k for k, c in st.inv.items() if c > 0), key=lambda k: self._item_value(*k))
                st.inv[worst] -= 1
                total -= 1
        if len(st.collected) == len(eco.col_items) and eco.col_items:
            self.mark("collection_complete")
        if all(i in st.collected for i, _ in g["pool"]):
            self.mark("collection_complete:" + gid)
        self.refresh_team()
        return chosen

    # ------------------------------------------------------------- choosing
    def choose(self, wait_cap=INF):
        eco, st, rng = self.eco, self.st, self.rng
        policy = self.policy
        if policy == "payback" and self.knowledge < 1.0 and rng.random() >= self.knowledge:
            policy = "cheapest"
        elif policy == "cheapest" and self.knowledge > 0.0 and rng.random() < self.knowledge:
            policy = "payback"
        per_cur = {}
        n_alt = 0
        min_wait = INF
        rand_pool = []
        for it in eco.buyables:
            if not self.available(it):
                continue
            cost = self.cost(it)
            c = it.currency
            cap = eco.cur[c]["cap"]
            if cap is not None and cost > cap:
                continue
            need = cost - st.bal[c]
            if need <= 0:
                wait = 0.0
            else:
                r = st.net[c]
                if r <= 0:
                    continue
                wait = num.to_float(need / r)
                if not math.isfinite(wait):
                    continue
            score, g = self.score(it, cost, wait, policy)
            if score is None:
                continue
            n_alt += 1
            if wait < min_wait and score >= 0:
                min_wait = wait
            if policy == "random":
                if wait <= self.patience:
                    rand_pool.append((it, wait, cost, g))
            cur_best = per_cur.get(c)
            if cur_best is None or score < cur_best[1] or (score == cur_best[1] and cost < cur_best[3]):
                per_cur[c] = (it, score, wait, cost, g)
        # Each currency is its own budget: take the best purchase per currency, then whichever
        # of those can be bought soonest (spending gems never delays a coin purchase).
        best, best_score, best_wait, best_cost, best_gain = None, INF, INF, None, 0.0
        for cand in per_cur.values():
            if cand[2] < best_wait or (cand[2] == best_wait and cand[1] < best_score):
                best, best_score, best_wait, best_cost, best_gain = cand
        if policy == "random" and rand_pool:
            best, best_wait, best_cost, best_gain = rand_pool[int(rng.random() * len(rand_pool))]
        main = per_cur.get(eco.primary)
        self._last = (best_score, best_gain, n_alt, min_wait, main[0].id if main else None)
        return best, best_wait, best_cost

    def score(self, it, cost, wait, policy):
        st = self.st
        kind = it.kind
        if kind == "sink" or it.optional:
            if wait == 0.0 and cost <= st.bal[it.currency] * N(it.desire):
                return -1.0, 0.0
            return None, 0.0
        if kind == "gacha":
            g, p_new = self.gacha_gain(it)
            g = g * (0.5 + self.risk) + self.col_pri * p_new * 0.5  # risk-tolerant players value a chance more
            if g < 0.005:
                return None, 0.0
        else:
            g = self.gain(it)
        if policy != "payback":
            if g <= 0 and kind == "upgrade" and it.has_income:
                return None, 0.0
            return wait, g
        R = st.net[it.currency]
        mins = num.to_float(cost / R) if R > 0 else None
        if g > 0:
            return wait + ((mins / g) if mins is not None else 1.0 / g), g
        if it.gates:
            lv = st.lv
            old = lv.get(it.id, 0)
            lv[it.id] = old + 1
            best2 = INF
            try:
                for it2 in it.gates:
                    if it2.optional or not self.available(it2):
                        continue
                    g2 = self.gacha_gain(it2)[0] if it2.kind == "gacha" else self.gain(it2, cache=False)
                    if g2 <= 0:
                        continue
                    if it2.currency == it.currency and R > 0:
                        tot = cost + self.cost(it2)
                        s2 = max(0.0, num.to_float((tot - st.bal[it.currency]) / R)) + num.to_float(tot / R) / g2
                    else:
                        s2 = wait + (mins if mins is not None else 1.0) / g2
                    best2 = min(best2, s2)
            finally:
                if old:
                    lv[it.id] = old
                else:
                    del lv[it.id]
            if best2 < INF:
                return best2, 0.0
        fallback = GOAL_GAIN if it.goal else MINOR_GAIN
        return wait + ((mins if mins is not None else 1.0) / fallback), 0.0

    # -------------------------------------------------------------- actions
    def mark(self, key):
        if key not in self.milestones:
            self.milestones[key] = (self.st.t_play, self.st.t_real / 1440.0)

    def grant(self, cur, amount, key):
        st = self.st
        if amount <= 0:
            return
        st.bal[cur] = st.bal[cur] + amount
        st.earned[cur] = st.earned[cur] + amount
        fk = (key, cur)
        st.flows_in[fk] = st.flows_in.get(fk, self.eco.ZERO) + amount
        cap = self.eco.cur[cur]["cap"]
        if cap is not None and st.bal[cur] > cap:
            st.wasted[cur] = st.wasted[cur] + (st.bal[cur] - cap)
            st.bal[cur] = cap
        if self.eco.levels and cur == self.eco.levels["currency"]:
            st.xp_bank = st.xp_bank + amount

    def pay(self, cur, amount, key):
        st = self.st
        st.bal[cur] = st.bal[cur] - amount
        if st.bal[cur] < 0:
            st.bal[cur] = self.eco.ZERO
        st.spent[cur] = st.spent[cur] + amount
        fk = (key, cur)
        st.flows_out[fk] = st.flows_out.get(fk, self.eco.ZERO) + amount

    def accrue(self, dt):
        if dt <= 0:
            return
        eco, st = self.eco, self.st
        d = N(dt)
        for s in eco.flow_sources:
            r = st.src[s.idx]
            if r:
                amt = r * d
                fk = (s.id, s.currency)
                st.flows_in[fk] = st.flows_in.get(fk, eco.ZERO) + amt
        for c in eco.cur_ids:
            r = st.rate[c]
            if r:
                amt = r * d
                st.bal[c] = st.bal[c] + amt
                st.earned[c] = st.earned[c] + amt
                if eco.levels and c == eco.levels["currency"]:
                    st.xp_bank = st.xp_bank + amt
            u = st.upkeep[c]
            if u:
                due = u * d
                if due > st.bal[c]:
                    due = st.bal[c]
                st.bal[c] = st.bal[c] - due
                st.spent[c] = st.spent[c] + due
                fk = ("upkeep", c)
                st.flows_out[fk] = st.flows_out.get(fk, eco.ZERO) + due
            cap = eco.cur[c]["cap"]
            if cap is not None and st.bal[c] > cap:
                st.wasted[c] = st.wasted[c] + (st.bal[c] - cap)
                st.bal[c] = cap
        st.t_play += dt
        st.t_real += dt
        if eco.levels:
            self.level_check()

    def level_check(self):
        eco, st = self.eco, self.st
        lv = eco.levels
        changed = False
        while lv["max"] is None or st.level < lv["max"]:
            req = lv["req"].at(st.level)
            if req <= 0 or st.xp_bank < req:
                break
            st.xp_bank = st.xp_bank - req
            st.level += 1
            changed = True
            for cur, curve in lv["rewards"]:
                self.grant(cur, curve.at(st.level), "level_reward")
            if st.level in LEVEL_MILESTONES:
                self.mark("level:%d" % st.level)
            self.steps += 1
            if self.steps > self.max_steps:
                self.truncated = True
                break
        if changed:
            self.sweep()
            self.recompute()

    def sweep(self):
        """Grant one-off rewards and free unlocks whose requirements are now met."""
        eco, st = self.eco, self.st
        again = True
        changed = False
        while again:
            again = False
            for s in eco.once_sources:
                if not st.lv.get(s.id) and self.req_ok(s.requires):
                    st.lv[s.id] = 1
                    self.grant(s.currency, s.amount.at(0), s.id)
                    again = changed = True
            for it in eco.auto_items:
                if not st.lv.get(it.id) and self.req_ok(it.requires):
                    st.lv[it.id] = 1
                    self.mark("unlock:" + it.id)
                    again = changed = True
        if not self._main_done and eco.main_unlocks and all(st.lv.get(i.id) for i in eco.main_unlocks):
            self._main_done = True
            self.mark("all_main_unlocks")
        return changed

    def buy(self, it, cost, wait):
        eco, st = self.eco, self.st
        score, g, n_alt, min_wait, blocked_on = self._last
        kind = it.kind
        level_before = st.lv.get(it.id, 0)
        pre_balance = st.bal[eco.primary]
        forced_total = self._forced_acc + (min(min_wait if min_wait < INF else wait, wait) if self._forced_open else 0.0)
        self._forced_acc, self._forced_open = 0.0, True
        if self.record:
            R = st.net[it.currency]
            mins = num.to_float(cost / R) if R > 0 else None
            self.decisions.append({
                "t": st.t_play, "id": it.id, "kind": kind, "level": level_before + 1, "cost": num.out(cost),
                "currency": it.currency, "wait": wait, "min_wait": forced_total, "blocked_on": blocked_on or it.id,
                "gain": g, "alternatives": n_alt,
                "cost_minutes": mins, "payback_minutes": (mins / g) if (mins is not None and g > 0) else None,
            })
        self.pay(it.currency, cost, it.fkey)
        if kind == "gacha":
            got = self.roll(it.id)
            st.lv[it.id] = level_before + 1
            if self.record:
                self.decisions[-1]["rolled"] = got
        elif kind == "prestige":
            rs = eco.prestige_resets[it.id]
            for c in rs["currencies"]:
                st.bal[c] = eco.cur[c]["start"]
            for i in rs["ids"]:
                if st.lv.pop(i, 0):
                    ex = eco.items[i].excl
                    if ex and st.excl.get(ex) == i:
                        del st.excl[ex]
            st.lv[it.id] = level_before + 1
            for cur, curve in rs["grants"]:
                self.grant(cur, curve.at(level_before), it.fkey)
            if (level_before + 1) in PRESTIGE_MILESTONES:
                self.mark("prestige:%s:%d" % (it.id, level_before + 1))
        else:
            st.lv[it.id] = level_before + 1
            if it.excl:
                st.excl[it.excl] = it.id
            if level_before == 0:
                self.mark("%s:%s" % (kind, it.id))
            if it.max_level is not None and level_before + 1 == it.max_level and kind == "upgrade":
                self.mark("upgrade_max:" + it.id)
        if kind != "sink":
            t = st.t_play
            gap = t - self.last_buy_t
            self.gaps.append(gap)
            if gap > self.max_gap:
                self.max_gap, self.max_gap_at = gap, self.last_buy_t
            self.last_buy_t = t
            self.n_buys += 1
            if t <= 15.0:
                self.buys_first_15 += 1
            self.mark("first_purchase")
        swept = self.sweep()
        if eco.stat_prov.get("equip_slots_add") and eco.col_items:
            self.refresh_team()
        if kind == "upgrade" and not swept and not it.gates and not eco.recurring:
            self.recompute(it.affects)
        else:
            self.recompute()
        if self.record:
            pt = self.point(it.id)
            # chart the balance the player had saved up, not the near-zero left after paying
            pt["bal"], pt["bal_log10"] = num.out(pre_balance), num.log10(pre_balance)
            self.timeline.append(pt)

    def point(self, label=None):
        st, p = self.st, self.eco.primary
        return {"t": st.t_play, "bal": num.out(st.bal[p]), "bal_log10": num.log10(st.bal[p]),
                "rate": num.out(st.rate[p]), "rate_log10": num.log10(st.rate[p]),
                "power": self.power_index(), "event": label}

    # --------------------------------------------------------------- robux
    def check_spending(self, wait=None):
        st = self.st
        for rule in self.rules:
            if not rule["active"]:
                continue
            if rule["max"] is not None and rule["count"] >= rule["max"]:
                continue
            r = rule["r"]
            if st.day < rule["next_day"]:
                continue
            if "at_minute" in r and st.t_play < r["at_minute"]:
                continue
            if "at_day" in r and st.day < r["at_day"]:
                continue
            if "when_wait_exceeds_minutes" in r and (wait is None or wait <= r["when_wait_exceeds_minutes"]):
                continue
            p = self.eco.products[rule["pid"]]
            if not p.raw.get("repeatable") and st.lv.get(p.id) and p.raw.get("type") != "subscription":
                rule["active"] = False
                continue
            if not self.req_ok(p.requires):
                continue
            self.buy_product(p)
            rule["count"] += 1
            rep = r.get("repeat_every_days")
            rule["next_day"] = st.day + (rep if rep else 0)
            return True
        return False

    def apply_product(self, p):
        eco, st = self.eco, self.st
        raw = p.raw
        for g in raw.get("grants", []) or []:
            if "minutes_of_income" in g:
                amt = st.rate[g["currency"]] * N(g["minutes_of_income"])
            else:
                amt = Curve(g.get("amount", 0)).at(0)
            self.grant(g["currency"], amt, "product:" + p.id)
        for u in raw.get("unlocks", []) or []:
            if not st.lv.get(u):
                st.lv[u] = 1
                self.mark("unlock:" + u)
        if raw.get("gacha") in eco.gachas:
            self.roll(raw["gacha"])
        if raw.get("duration_minutes"):
            st.boosts[p.id] = max(st.boosts.get(p.id, st.t_play), st.t_play) + float(raw["duration_minutes"])
        st.lv[p.id] = 1
        for sub in raw.get("bundle_of", []) or []:
            if sub in eco.products:
                self.apply_product(eco.products[sub])

    def buy_product(self, p):
        st = self.st
        price = float(p.raw.get("price_robux", 0) or 0)
        st.robux += price
        self.robux_log.append({"t": st.t_play, "day": st.day, "product": p.id, "robux": price})
        self.apply_product(p)
        self.mark("product:" + p.id)
        self.sweep()
        self.recompute()
        if self.record:
            self.timeline.append(self.point("robux:" + p.id))

    # ------------------------------------------------------------- sessions
    def session(self, length):
        st = self.st
        end = st.t_play + length
        if self.max_play is not None:
            end = min(end, self.max_play)
        while st.t_play < end - 1e-9 and not self.truncated:
            self.steps += 1
            if self.steps > self.max_steps:
                self.truncated = True
                break
            it, wait, cost = self.choose()
            if self.rules and self.check_spending(wait if it is not None else INF):
                continue
            boundary = end
            if st.boosts:
                boundary = min(boundary, min(st.boosts.values()))
            if self.next_cp < len(self._cps):
                boundary = min(boundary, self._cps[self.next_cp])
            remaining = max(0.0, boundary - st.t_play)
            if it is None or wait > remaining:
                if self._forced_open:
                    mw = self._last[3]
                    if mw >= remaining:
                        self._forced_acc += remaining
                    else:
                        self._forced_acc += mw
                        self._forced_open = False
                self.accrue(remaining)
                st.t_play = max(st.t_play, boundary)
                self.boundaries()
                continue
            self.accrue(wait)
            if st.bal[it.currency] < cost:
                # float rounding can leave the balance a hair short of the price
                if cost - st.bal[it.currency] <= cost * N(1e-9):
                    st.bal[it.currency] = cost
                else:
                    continue
            self.buy(it, cost, wait)
            self.boundaries()
        self.stalled = it_none_stalled(self)

    def boundaries(self):
        st = self.st
        if st.boosts:
            expired = [pid for pid, t in st.boosts.items() if st.t_play >= t - 1e-9]
            for pid in expired:
                del st.boosts[pid]
                st.lv[pid] = 0
            if expired:
                self.recompute()
        while self.next_cp < len(self._cps) and st.t_play >= self._cps[self.next_cp] - 1e-9:
            self.snapshot("play_%dm" % self._cps[self.next_cp])
            self.next_cp += 1

    def offline(self, gap):
        eco, st = self.eco, self.st
        off = eco.offline
        if not off or not self.claims_offline or gap <= 0:
            return
        cap = off["cap"]
        if cap is not None and eco.stat_prov.get("offline_cap_add"):
            cap = cap + self._stat("offline_cap_add", ("*",), True)
        t = gap if cap is None else min(gap, cap)
        for s in eco.flow_sources:
            sel = off["sources"]
            if s.offline is False:
                continue
            ok = s.offline is True or sel == "all" or (sel == "passive" and s.kind == "passive") or (
                isinstance(sel, list) and s.id in sel)
            if not ok:
                continue
            r = st.raw[s.idx]
            if not r:
                continue
            m = off["eff"]
            if eco.stat_prov.get("offline_mult"):
                m *= self._stat("offline_mult", ("*", s.currency, s.id))
            amt = r * N(m * t)
            st.offline_earned[s.currency] = st.offline_earned[s.currency] + amt
            self.grant(s.currency, amt, "offline:" + s.id)
        if eco.levels:
            self.level_check()

    def start_session(self, day, real_start):
        eco, st = self.eco, self.st
        if st.last_end_real is not None:
            self.offline(real_start - st.last_end_real)
        st.t_real = real_start
        st.sessions += 1
        for ev in eco.events:
            if st.lv.get(ev["id"]) and ev["id"] not in st.claimed:
                st.claimed.add(ev["id"])
                for g in ev["grants"]:
                    if "minutes_of_income" in g:
                        amt = st.rate[g["currency"]] * N(g["minutes_of_income"])
                    else:
                        amt = Curve(g.get("amount", 0)).at(0)
                    self.grant(g["currency"], amt, "event:" + ev["id"])
        for s in eco.daily_sources:
            if st.last_claim_day.get(s.id) == day or not self.req_ok(s.requires):
                continue
            last = st.last_claim_day.get(s.id)
            streak = st.streak.get(s.id, -1) + 1
            if last is not None and day - last > 1 and s.streak_resets:
                streak = 0
            st.streak[s.id] = streak
            st.last_claim_day[s.id] = day
            idx = streak % s.cycle if s.cycle else streak
            self.grant(s.currency, s.amount.at(idx), s.id)
        for s in eco.session_sources:
            if self.req_ok(s.requires):
                self.grant(s.currency, s.amount.at(st.sessions - 1), s.id)
        if eco.levels:
            self.level_check()
        self.sweep()
        self.recompute()

    def end_session(self):
        eco, st = self.eco, self.st
        st.last_end_real = st.t_real
        changed = False
        for c in eco.session_curs:
            st.bal[c] = eco.cur[c]["start"]
        for it in eco.session_items:
            if st.lv.pop(it.id, 0):
                changed = True
                if it.excl and st.excl.get(it.excl) == it.id:
                    del st.excl[it.excl]
        if changed:
            self.recompute()

    def set_day(self, day):
        st = self.st
        st.day = day
        changed = False
        ev_day = day - self.event_day_offset
        for ev in self.eco.events:
            on = 1 if ev["start"] <= ev_day < ev["end"] else 0
            if st.lv.get(ev["id"], 0) != on:
                st.lv[ev["id"]] = on
                changed = True
        if changed:
            self.recompute()

    def snapshot(self, label):
        eco, st = self.eco, self.st
        min_wait, avail, afford = None, 0, 0
        for it in eco.buyables:
            if it.optional or it.kind == "sink" or not self.available(it):
                continue
            avail += 1
            need = self.cost(it) - st.bal[it.currency]
            if need <= 0:
                afford += 1
                w = 0.0
            else:
                r = st.net[it.currency]
                w = num.to_float(need / r) if r > 0 else INF
            if min_wait is None or w < min_wait:
                min_wait = w
        p = eco.primary
        rp = st.rate[p]
        recent = dict(st.rate)
        if self._recent_mark is not None and st.t_play - self._recent_mark[1] > 1.0:
            span = N(st.t_play - self._recent_mark[1])
            recent = {c: (st.earned[c] - self._recent_mark[0][c]) / span for c in eco.cur_ids}
        self.snaps[label] = {
            "recent_rate": recent,
            "play_minutes": st.t_play, "real_days": st.t_real / 1440.0,
            "bal": dict(st.bal), "earned": dict(st.earned), "spent": dict(st.spent), "rate": dict(st.rate),
            "offline_earned": dict(st.offline_earned),
            "power": self.power_index(), "unlocks": sum(1 for i in eco.items.values() if i.kind == "unlock" and st.lv.get(i.id)),
            "upgrade_levels": sum(st.lv.get(i.id, 0) for i in eco.items.values() if i.kind == "upgrade"),
            "prestiges": sum(st.lv.get(i.id, 0) for i in eco.items.values() if i.kind == "prestige"),
            "level": st.level, "next_wait": min_wait, "available": avail, "affordable": afford,
            "idle_minutes": num.to_float(st.bal[p] / rp) if rp > 0 else None,
            "robux": st.robux, "collected": len(st.collected), "purchases": self.n_buys,
        }

    # ------------------------------------------------------------------ run
    def run(self):
        eco, st, rng, a = self.eco, self.st, self.rng, self.a
        self.set_day(self.start_day)
        self.sweep()
        self.recompute()
        if st.t_play == 0:
            first = None
            if any(v > eco.cur[c]["start"] for c, v in st.bal.items()):
                first = 0.0
            else:
                rates = [num.to_float(r) for r in st.rate.values() if r > 0]
                if rates:
                    first = 1.0 / max(rates)
            if first is not None:
                self.milestones["first_reward"] = (first, first / 1440.0)
        if self.record:
            self.timeline.append(self.point("start"))
        if self.continuous is not None:
            self.start_session(self.start_day, st.t_real)
            self.session(self.continuous)
            self.end_session()
            self.snapshot("end")
            return self.result()
        sm, ssd = _dist(a.get("session_minutes"), 20.0)
        spd = float(a.get("sessions_per_day", 1.0))
        part = float(a.get("daily_participation", 1.0))
        away = int(a.get("returns_after_days", 0))
        first_done = st.sessions > 0
        for d in range(self.days):
            day = self.start_day + d
            self.set_day(day)
            active = (d == 0 and self.start_day == 0) or rng.random() < part
            if away and 0 < d <= away:
                active = False
            if active and not self.truncated and (self.max_play is None or st.t_play < self.max_play):
                n = max(1, _poisson(rng, spd))
                for k in range(n):
                    length = min(720.0, max(0.5, _lognormal(rng, sm, ssd)))
                    real_start = max(day * 1440.0 + k * (1440.0 / n), st.t_real)
                    self.start_session(day, real_start)
                    self.session(length)
                    self.end_session()
                    if not first_done:
                        first_done = True
                        self.snapshot("first_session")
                    if self.truncated or (self.max_play is not None and st.t_play >= self.max_play):
                        break
            if d in DAY_CHECKPOINTS:
                self.snapshot(DAY_CHECKPOINTS[d])
            if d == self.days - 4 and self.days >= 6:
                self._recent_mark = (dict(st.earned), st.t_play)
        self.snapshot("end")
        return self.result()

    def result(self):
        st = self.st
        gaps = sorted(self.gaps)
        res = {
            "archetype": self.a.get("id", "?"), "efficiency": self.eff,
            "milestones": self.milestones, "snaps": self.snaps,
            "n_purchases": self.n_buys, "purchases_first_15": self.buys_first_15,
            "max_gap": self.max_gap if gaps else None, "max_gap_at": self.max_gap_at,
            "median_gap": gaps[len(gaps) // 2] if gaps else None,
            "flows_in": st.flows_in, "flows_out": st.flows_out,
            "earned": st.earned, "spent": st.spent, "bal": st.bal, "wasted": st.wasted,
            "offline_earned": st.offline_earned,
            "stalled": self.stalled, "truncated": self.truncated,
            "robux": st.robux, "robux_log": self.robux_log, "products_bought": len(self.robux_log),
            "play_minutes": st.t_play, "sessions": st.sessions, "rolls": st.rolls,
            "levels": {k: v for k, v in st.lv.items() if v},
        }
        if self.record:
            res["decisions"] = self.decisions
            res["timeline"] = self.timeline
            res["gaps"] = self.gaps
        return res


def it_none_stalled(sim):
    """True when nothing is reachable any more but main-path content remains."""
    eco, st = sim.eco, sim.st
    remaining = False
    for it in eco.buyables:
        if it.optional or it.kind in ("sink", "gacha"):
            continue
        if it.id in sim.banned:
            continue
        l = st.lv.get(it.id, 0)
        if it.max_level is not None and l >= it.max_level:
            continue
        if it.max_level is None and it.kind != "unlock":
            continue
        remaining = True
        if not sim.available(it):
            continue
        need = sim.cost(it) - st.bal[it.currency]
        if need <= 0 or st.net[it.currency] > 0:
            return False
    return remaining


def reference_run(eco, minutes=600.0, policy="payback", efficiency=1.0, seed=0, banned=None, state=None,
                  max_steps=200000):
    arch = dict(REFERENCE_ARCHETYPE)
    arch["policy"] = policy
    arch["knowledge"] = 1.0 if policy == "payback" else 0.0
    arch["efficiency"] = efficiency
    sim = PlayerSim(eco, arch, random.Random(seed), continuous_minutes=minutes, record=True, spending=False,
                    banned=banned, state=state, max_steps=max_steps)
    res = sim.run()
    res["minutes"] = minutes
    res["policy"] = policy
    return res, sim
