"""站内搜索引擎：修复题面六类搜索体验故障（纯标准库、确定性、离线可用）。

修复点与算法对应
================
1. ``洗夜液``（``洗衣液`` 的近音/形近错字）结果空白：
   有界编辑距离 + 紧凑拼音双重纠错，命中后用纠正词重搜并回传
   ``correction`` / ``corrected_query``，绝不返回空白页。
2. ``跑步机`` 首屏全是 ``跑步鞋``：
   类目词典做“强类目意图”识别，精确类目命中的商品进入优先层；
   仅共享语素 ``跑步`` 的鞋类只能靠 bigram 弱信号排在后面。
3. 输入法多打一个字母导致联想词整页换掉：
   联想匹配支持拼音/拉丁串的有界编辑距离与“前缀+容错”，
   多一个字母仍命中同一批核心联想词，顺序由确定性词表热度保证。
4. 不存在的型号只有“无结果”：
   零结果时给出 ``related`` 相近推荐（同品牌/同类目/全局热门）、
   ``did_you_mean`` 与联想词，而不是空页面。
5. 英文品牌大小写混打命中率不稳：
   所有拉丁文本先 NFKC + casefold 归一，品牌键统一，
   ``nike/NIKE/NiKe`` 得到完全相同的排序与结果。
6. ``儿童 安全 座椅`` 多打空格少三分之二结果：
   空白（含全角空格/Tab/NBSP）统一折叠，中文匹配在“去空白紧凑串”
   上进行，任意空格数量/位置的写法分析结果完全一致。

对外仍通过 :mod:`web.pipeline` 的 ``prepare/process/reset`` 契约暴露；
本模块也提供 CLI 自检：``python -m web.search check``。
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

from . import search_data as D

# ---------------------------------------------------------------------------
# 文本归一化
# ---------------------------------------------------------------------------
_WS_RE = re.compile(r"\s+", re.UNICODE)
_CJK_RUN_RE = re.compile(r"[一-鿿]+")
_LATIN_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")
_HAN_RE = re.compile(r"[一-鿿]")


def normalize_text(text: Any) -> str:
    """NFKC 归一 + 大小写折叠 + 空白折叠（全角空格/多空格/Tab 都算一个空格）。"""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    text = unicodedata.normalize("NFKC", text).casefold()
    return _WS_RE.sub(" ", text).strip()


def compact_text(text: Any) -> str:
    """归一后删除全部空白：中文连写匹配与空格数量无关。"""
    return _WS_RE.sub("", normalize_text(text))


def to_pinyin(text: str) -> str:
    """把含汉字的紧凑串转成无声调拼音串；已知汉字查表，拉丁数字原样保留。"""
    out: list[str] = []
    for ch in text:
        if _HAN_RE.match(ch):
            out.append(D.CHAR_PINYIN.get(ch, ch))
        elif ch.isalnum():
            out.append(ch.lower())
        # 其余符号（连字符等）丢弃
    return "".join(out)


def levenshtein(a: str, b: str, cutoff: int | None = None) -> int:
    """带可选早停的 Levenshtein 距离；超过 cutoff 返回 cutoff+1。"""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb if cutoff is None or lb <= cutoff else cutoff + 1
    if lb == 0:
        return la if cutoff is None or la <= cutoff else cutoff + 1
    if cutoff is not None and abs(la - lb) > cutoff:
        return cutoff + 1
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * lb
        row_min = i
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if cur[j] < row_min:
                row_min = cur[j]
        if cutoff is not None and row_min > cutoff:
            return cutoff + 1
        prev = cur
    return prev[lb]


def typo_budget(length: int) -> int:
    """错别字预算：短串容 1 个编辑，长串容 2 个（“typo budget”）。"""
    return 1 if length <= 5 else 2


# ---------------------------------------------------------------------------
# 查询分析（结果只依赖归一化后的文本，确定性、与空格/大小写写法无关）
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Query:
    raw: str
    text: str            # 归一化、空白折叠后的文本
    compact: str         # 去空白紧凑串
    cjk_units: tuple[str, ...]   # 中文最长切词单元（长度>=2）
    bigrams: frozenset[str]      # 中文二元组
    latin: tuple[str, ...]       # 拉丁/数字型号 token
    pinyin: str                  # 紧凑串拼音


def _build_lexicon() -> tuple[str, ...]:
    words: set[str] = set()
    for _cid, name, aliases in D.CATEGORIES:
        for term in (name, *aliases):
            if _HAN_RE.search(term) and len(compact_text(term)) >= 2:
                words.add(compact_text(term))
    for alias in D.BRAND_ALIASES:
        if _HAN_RE.search(alias) and len(alias) >= 2:
            words.add(alias)
    for w in D.MODIFIER_WORDS:
        if _HAN_RE.search(w) and len(w) >= 2:
            words.add(compact_text(w))
    for w in ("儿童", "安全", "座椅", "跑步", "洗衣", "运动", "健身", "配件", "型号"):
        words.add(w)
    return tuple(sorted(words, key=lambda w: (-len(w), w)))


LEXICON = _build_lexicon()
_LEX_MAXLEN = max((len(w) for w in LEXICON), default=4)


def _segment_cjk(run: str) -> tuple[str, ...]:
    """前向最大匹配切词；词典未覆盖的字跳过（由 bigram 信号兜底）。"""
    units: list[str] = []
    i = 0
    n = len(run)
    while i < n:
        matched = ""
        upper = min(_LEX_MAXLEN, n - i)
        for L in range(upper, 1, -1):
            cand = run[i:i + L]
            if cand in LEXICON_SET:
                matched = cand
                break
        if matched:
            units.append(matched)
            i += len(matched)
        else:
            i += 1
    return tuple(units)


LEXICON_SET = set(LEXICON)


def _bigrams_of(compact: str) -> frozenset[str]:
    grams: set[str] = set()
    for run in _CJK_RUN_RE.findall(compact):
        if len(run) == 1:
            grams.add(run)
        for i in range(len(run) - 1):
            grams.add(run[i:i + 2])
    return frozenset(grams)


def analyze(raw: Any) -> Query:
    raw_s = "" if raw is None else str(raw)
    text = normalize_text(raw_s)
    compact = compact_text(text)
    units: list[str] = []
    for run in _CJK_RUN_RE.findall(compact):
        for u in _segment_cjk(run):
            if u not in units:
                units.append(u)
    latin = tuple(dict.fromkeys(_LATIN_TOKEN_RE.findall(text)))
    return Query(
        raw=raw_s,
        text=text,
        compact=compact,
        cjk_units=tuple(units),
        bigrams=_bigrams_of(compact),
        latin=latin,
        pinyin=to_pinyin(compact),
    )


# ---------------------------------------------------------------------------
# 可纠正词项索引（类目/品牌/联想词/型号），用于纠错与联想容错
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Term:
    display: str
    compact: str
    pinyin: str
    latin: tuple[str, ...]
    order: int
    kind: str


def _build_terms() -> tuple[Term, ...]:
    terms: list[Term] = []
    seen: set[str] = set()

    def add(display: str, kind: str, order: int) -> None:
        if not display:
            return
        tc = compact_text(display)
        key = tc.casefold()
        if not key or key in seen:
            return
        seen.add(key)
        terms.append(Term(display, tc, to_pinyin(tc),
                          tuple(_LATIN_TOKEN_RE.findall(normalize_text(display))),
                          order, kind))

    order = 0
    for _cid, name, aliases in D.CATEGORIES:
        add(name, "category", order)
        order += 1
        for a in aliases:
            add(a, "category_alias", order)
    for alias, (_key, display) in D.BRAND_ALIASES.items():
        add(display, "brand", order)
    for s in D.SUGGESTIONS:
        add(s, "suggestion", order)
    for p in D.PRODUCTS:
        if p.get("model"):
            add(str(p["model"]), "model", order)
    return tuple(sorted(terms, key=lambda t: (t.order, len(t.compact))))


TERMS = _build_terms()

# 评分阈值：>=12 视为存在实质性命中（短语/切词/拉丁精确）；
# 仅靠单个中文 bigram 的弱相关最高约 9.6 分，不会触发纠错。
MIN_SCORE = 5.0
STRONG_SCORE = 12.0


@dataclass
class Field:
    kind: str
    weight: float
    value: str
    compact: str
    pinyin: str
    bigrams: frozenset[str]
    latin: frozenset[str]


@dataclass
class IndexedProduct:
    raw: dict
    fields: tuple[Field, ...]
    brand_key: str
    cat: str
    pop: int


def _brand_key_of(brand: str) -> str:
    nb = normalize_text(brand)
    for alias, (key, _display) in D.BRAND_ALIASES.items():
        na = normalize_text(alias)
        if na and (na == nb or na in nb or nb in na):
            return key
    return ""


def _index_products(products: Iterable[dict]) -> tuple[IndexedProduct, ...]:
    indexed: list[IndexedProduct] = []
    for p in products:
        fields: list[Field] = []

        def add_field(kind: str, weight: float, value: str) -> None:
            if not value:
                return
            nv = normalize_text(value)
            nc = compact_text(nv)
            fields.append(Field(
                kind=kind, weight=weight, value=nv, compact=nc,
                pinyin=to_pinyin(nc), bigrams=_bigrams_of(nc),
                latin=frozenset(_LATIN_TOKEN_RE.findall(nv)),
            ))

        add_field("title", 5.0, str(p.get("title", "")))
        add_field("brand", 7.0, str(p.get("brand", "")))
        cat_name = next((name for cid, name, _a in D.CATEGORIES if cid == p.get("cat")),
                         str(p.get("cat", "")))
        add_field("category", 8.0, cat_name)
        add_field("model", 6.0, str(p.get("model", "")))
        for a in p.get("aliases", ()) or ():
            add_field("alias", 6.0, str(a))
        for t in p.get("tags", ()) or ():
            add_field("tag", 3.0, str(t))
        indexed.append(IndexedProduct(
            raw=p, fields=tuple(fields),
            brand_key=_brand_key_of(str(p.get("brand", ""))),
            cat=str(p.get("cat", "")), pop=int(p.get("pop", 0)),
        ))
    return tuple(indexed)


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------
class SearchEngine:
    def __init__(self, products: tuple[dict, ...] = D.PRODUCTS) -> None:
        self._default_products = tuple(products)
        self.products = _index_products(products)
        self._cache: dict[str, Query] = {}

    # -- 状态管理 -----------------------------------------------------------
    def register_catalog(self, items: Iterable[dict]) -> int:
        """用调用方提供的商品记录替换目录（prepare 可选预处理用）。"""
        cleaned: list[dict] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            title = it.get("title") or it.get("name") or ""
            if not title:
                continue
            cleaned.append({
                "id": str(it.get("id") or f"C{len(cleaned) + 1}"),
                "title": str(title),
                "brand": str(it.get("brand", "")),
                "cat": str(it.get("category_id") or it.get("cat") or it.get("category") or "custom"),
                "model": str(it.get("model", "")),
                "aliases": tuple(it.get("aliases", ()) or ()),
                "tags": tuple(it.get("tags", ()) or ()),
                "pop": int(it.get("pop", 0) or 0),
            })
        if cleaned:
            self.products = _index_products(cleaned)
        self._cache.clear()
        return len(cleaned)

    def reset_caches(self) -> None:
        """恢复内置目录并清空分析缓存（pipeline.reset 调用）。"""
        self.products = _index_products(self._default_products)
        self._cache.clear()

    def analyze(self, raw: Any) -> Query:
        key = normalize_text(raw)
        q = self._cache.get(key)
        if q is None:
            q = analyze(key)
            if len(self._cache) < 4096:
                self._cache[key] = q
        return q

    # -- 意图识别 -----------------------------------------------------------
    def detect_category(self, compact: str) -> tuple[str, str] | None:
        """返回命中的 (category_id, 类目词)；取最长命中。"""
        best: tuple[int, str, str] | None = None  # (词长, cid, term)
        for cid, name, aliases in D.CATEGORIES:
            for term in (name, *aliases):
                tc = compact_text(term)
                if not tc or not _HAN_RE.search(tc):
                    continue  # 拉丁别名由品牌/分词路径处理
                if tc in compact and (best is None or len(tc) > best[0]):
                    best = (len(tc), cid, tc)
        return None if best is None else (best[1], best[2])

    def detect_brand(self, q: Query) -> str | None:
        """查询是否精确指向某个品牌键（拉丁 token 或中文品牌名）。"""
        for tok in q.latin:
            if tok in D.BRAND_ALIASES:
                return D.BRAND_ALIASES[tok][0]
        if q.compact in D.BRAND_ALIASES:
            return D.BRAND_ALIASES[q.compact][0]
        for alias, (key, _disp) in D.BRAND_ALIASES.items():
            if _HAN_RE.search(alias) and alias in q.compact and len(alias) >= 2:
                return key
        return None

    @staticmethod
    def _strong_category(q: Query, cat: tuple[str, str] | None) -> tuple[str, str] | None:
        if cat is None:
            return None
        cid, term = cat
        rest = q.compact.replace(term, "", 1)
        # 剥掉修饰词/规格片段后无剩余 => 纯类目意图
        probe = rest
        for w in sorted(D.MODIFIER_WORDS, key=len, reverse=True):
            probe = probe.replace(compact_text(w), "")
        probe = re.sub(r"[0-9a-z.\-+×x寸岁kgmlL]+", "", probe)
        if not probe or len(term) >= max(2, int(0.6 * len(q.compact))):
            return cat
        return None

    # -- 打分 ---------------------------------------------------------------
    def score(self, p: IndexedProduct, q: Query) -> float:
        total = 0.0
        for f in p.fields:
            if q.compact and (q.compact == f.compact or q.text == f.value):
                total += 40.0 * f.weight
            else:
                if q.compact and q.compact in f.compact:
                    total += 10.0 * f.weight
                elif q.text and q.text in f.value:
                    total += 10.0 * f.weight
                if q.pinyin and f.pinyin:
                    if q.pinyin == f.pinyin:
                        total += 8.0 * f.weight
                    elif len(q.pinyin) >= 3 and q.pinyin in f.pinyin:
                        total += 3.0 * f.weight
            for u in q.cjk_units:
                if u in f.compact:
                    total += 4.0 * f.weight
            overlap = q.bigrams & f.bigrams
            if overlap:
                total += 1.2 * f.weight * len(overlap)
            if q.latin:
                for tok in q.latin:
                    if tok in f.latin:
                        total += 5.0 * f.weight
                    elif len(tok) >= 3 and tok in f.compact:
                        total += 2.0 * f.weight
        return total

    def _rank(self, q: Query) -> list[tuple[IndexedProduct, float]]:
        scored = [(p, self.score(p, q)) for p in self.products]
        return [(p, s) for p, s in scored if s >= MIN_SCORE]

    @staticmethod
    def _public(p: IndexedProduct, score: float | None = None) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": p.raw["id"],
            "title": p.raw["title"],
            "brand": p.raw.get("brand", ""),
            "category_id": p.cat,
            "category": next((name for cid, name, _a in D.CATEGORIES if cid == p.cat), p.cat),
            "model": p.raw.get("model", ""),
        }
        if score is not None:
            out["score"] = round(float(score), 2)
        return out

    # -- 纠错 ---------------------------------------------------------------
    def find_correction(self, q: Query) -> dict[str, Any] | None:
        """在受控词项里找有界编辑/拼音最近的正确词。"""
        qc, qp = q.compact, q.pinyin
        has_han = bool(_HAN_RE.search(qc))
        best: tuple[int, int, int, Term] | None = None  # (dist, script_pref, order, term)

        def consider(dist: int, t: Term, via: str) -> None:
            nonlocal best
            if dist < 1:
                return
            key = (dist, 0 if via == "char" else 1, t.order, t)
            if best is None or key[:3] < best[:3]:
                best = key  # type: ignore[assignment]

        for t in TERMS:
            if has_han:
                bud = typo_budget(len(qc))
                if abs(len(qc) - len(t.compact)) <= bud:
                    d = levenshtein(qc, t.compact, cutoff=bud)
                    if d <= bud:
                        consider(d, t, "char")
            if qp and t.pinyin:
                bud = typo_budget(len(qp))
                d = levenshtein(qp, t.pinyin, cutoff=bud)
                if d <= bud:
                    consider(d, t, "pinyin")
                # 前缀容错：多打/错打一个字母时，与词项拼音等长前缀比较
                if len(qp) >= 4 and abs(len(qp) - len(t.pinyin)) <= bud + 1:
                    dpre = levenshtein(qp, t.pinyin[:len(qp)], cutoff=bud)
                    if dpre <= bud:
                        consider(dpre, t, "pinyin_prefix")
        if best is None:
            return None
        dist, _pref, _order, term = best  # type: ignore[misc]
        char_d = levenshtein(qc, term.compact,
                             cutoff=typo_budget(len(qc))) if has_han else None
        via = "char" if char_d is not None and char_d <= typo_budget(len(qc)) else "pinyin"
        return {
            "from": q.raw,
            "to": term.display,
            "term_compact": term.compact,
            "distance": dist,
            "via": via,
            "confidence": round(max(0.5, 1.0 - 0.15 * dist), 2),
        }

    # -- 联想 ---------------------------------------------------------------
    def suggest(self, query: Any, limit: int = 10) -> dict[str, Any]:
        q = self.analyze(query)
        qc, qp = q.compact, q.pinyin
        scored: list[tuple[float, int, str, bool]] = []
        tolerant = False
        if not q.text:
            terms = list(D.SUGGESTIONS[:limit])
            return {"label": 1, "action": "suggest", "query": str(query or ""),
                    "suggestions": terms, "tolerant": False}
        for order, term in enumerate(D.SUGGESTIONS):
            tq = self.analyze(term)
            tc, tp, tn = tq.compact, tq.pinyin, tq.text
            best_score = 0.0
            tol = False
            if q.text == tn or qc == tc or qp == tp:
                best_score = 100.0
            else:
                if qc and tc and tc.startswith(qc) and _HAN_RE.search(qc):
                    best_score = max(best_score, 82.0)
                if qp and tp and tp.startswith(qp):
                    best_score = max(best_score, 78.0)
                if tn.startswith(q.text) and q.latin:
                    best_score = max(best_score, 74.0)
                bud = typo_budget(max(len(qc), len(qp)))
                if _HAN_RE.search(qc) and abs(len(qc) - len(tc)) <= bud:
                    d = levenshtein(qc, tc, cutoff=bud)
                    if d <= bud:
                        best_score = max(best_score, 46.0 - 6 * d)
                        tol = True
                if qp and tp:
                    d = levenshtein(qp, tp, cutoff=bud)
                    if d <= bud:
                        best_score = max(best_score, 44.0 - 6 * d)
                        tol = True
                    if len(qp) >= 4:
                        dpre = levenshtein(qp, tp[:len(qp)], cutoff=bud)
                        if dpre <= bud:
                            best_score = max(best_score, 40.0 - 5 * dpre)
                            tol = True
                if qc and qc in tc:
                    best_score = max(best_score, 30.0)
                if qp and qp in tp:
                    best_score = max(best_score, 28.0)
            if best_score > 0:
                scored.append((best_score, order, term, tol))
                tolerant = tolerant or tol
        if not scored:
            # 任何输入都给出确定性的热门联想，而不是整页空白/换掉
            return {"label": 4 if tolerant else 1, "action": "suggest",
                    "query": q.raw, "suggestions": list(D.SUGGESTIONS[:limit]),
                    "tolerant": False, "fallback": "popular"}
        scored.sort(key=lambda x: (-x[0], x[1]))
        return {"label": 4 if tolerant else 1, "action": "suggest",
                "query": q.raw, "suggestions": [s[2] for s in scored[:limit]],
                "tolerant": tolerant}

    # -- 主搜索 -------------------------------------------------------------
    def search(self, query: Any, limit: int = 10, options: dict | None = None) -> dict[str, Any]:
        opts = options or {}
        try:
            limit = int(opts.get("limit", limit) or 10)
        except (TypeError, ValueError):
            limit = 10
        limit = max(1, min(limit, 100))
        raw = "" if query is None else str(query)
        q = self.analyze(raw)

        if not q.text:
            popular = [self._public(p, None) for p in sorted(
                self.products, key=lambda p: (-p.pop, p.raw["id"]))[:limit]]
            return {"label": 1, "action": "search", "query": raw, "normalized": "",
                    "corrected_query": None, "correction": None, "total": len(popular),
                    "results": popular, "related": [], "did_you_mean": [],
                    "suggestions": list(D.SUGGESTIONS[:5]), "empty": False,
                    "message": "热门商品"}

        cat = self.detect_category(q.compact)
        strong_cat = self._strong_category(q, cat)
        brand = self.detect_brand(q)
        strong_brand = None
        if strong_cat is None and brand and (len(q.latin) >= 1 or q.compact in D.BRAND_ALIASES):
            strong_brand = brand

        ranked = self._rank(q)
        correction = None
        used_q = q
        if not ranked or max(s for _p, s in ranked) < STRONG_SCORE:
            corr = self.find_correction(q)
            if corr is not None:
                q2 = self.analyze(corr["to"])
                ranked2 = self._rank(q2)
                if ranked2 and max(s for _p, s in ranked2) >= STRONG_SCORE:
                    correction = corr
                    used_q = q2
                    ranked = ranked2
                    cat = self.detect_category(q2.compact)
                    strong_cat = self._strong_category(q2, cat)
                    brand = self.detect_brand(q2)
                    strong_brand = brand if strong_cat is None and brand else None

        def tier_of(p: IndexedProduct) -> int:
            if strong_cat is not None and p.cat == strong_cat[0]:
                return 0
            if strong_brand is not None and p.brand_key == strong_brand:
                return 0
            return 1

        ranked.sort(key=lambda ps: (tier_of(ps[0]), -ps[1], -ps[0].pop, ps[0].raw["id"]))

        suggestions = self.suggest(raw, limit=5)["suggestions"]
        did_you_mean: list[str] = []
        # 型号 token 未精确命中时，给最近的已知型号作为“相近型号”
        model_terms = [t for t in TERMS if t.kind == "model"]
        for tok in q.latin:
            if any(tok in f.latin for p, _s in ranked for f in p.fields):
                continue
            for t in model_terms:
                d = levenshtein(tok, t.compact, cutoff=2)
                if d <= 2:
                    did_you_mean.append(t.display)
        did_you_mean = list(dict.fromkeys(did_you_mean))[:5]

        if ranked:
            results = [self._public(p, s) for p, s in ranked[:limit]]
            label = 0 if correction is not None else 1
            return {
                "label": label,
                "action": "search",
                "query": raw,
                "normalized": q.text,
                "corrected_query": correction["to"] if correction else None,
                "correction": correction,
                "total": len(ranked),
                "results": results,
                "related": [],
                "did_you_mean": did_you_mean,
                "suggestions": suggestions,
                "empty": False,
                "message": (f"你是不是想找：{correction['to']}？" if correction else ""),
            }

        # 零结果兜底：同类目/同品牌/全局热门的相近推荐
        related_pool = self.products
        if cat is not None:
            related_pool = [p for p in self.products if p.cat == cat[0]] or self.products
        elif brand is not None:
            related_pool = [p for p in self.products if p.brand_key == brand] or self.products
        related_sorted = sorted(related_pool, key=lambda p: (-p.pop, p.raw["id"]))
        related = [self._public(p, None) for p in related_sorted[:8]]
        return {
            "label": 3,
            "action": "search",
            "query": raw,
            "normalized": q.text,
            "corrected_query": None,
            "correction": None,
            "total": 0,
            "results": [],
            "related": related,
            "did_you_mean": did_you_mean or suggestions[:3],
            "suggestions": suggestions,
            "empty": True,
            "message": f"没有找到与「{raw}」完全匹配的商品，已为你推荐相近商品",
        }

    # -- 业务记录入口 --------------------------------------------------------
    def handle_record(self, record: Any, options: dict | None = None) -> dict[str, Any]:
        if isinstance(record, str):
            return self.search(record, options=options)
        if not isinstance(record, dict):
            return {"label": 7, "action": "search", "query": "", "results": [],
                    "related": [], "error": f"unsupported record type: {type(record).__name__}"}
        action = str(record.get("action") or record.get("mode") or record.get("type") or "search").strip().lower()
        query = ""
        for key in ("query", "q", "keyword", "kw", "text", "word", "query_text", "search", "input"):
            val = record.get(key)
            if isinstance(val, str) and val.strip():
                query = val
                break
            if isinstance(val, dict):
                inner = val.get("text") or val.get("query")
                if isinstance(inner, str) and inner.strip():
                    query = inner
                    break
        opts: dict[str, Any] = dict(options or {})
        if isinstance(record.get("options"), dict):
            opts.update(record["options"])
        if "limit" in record:
            opts["limit"] = record["limit"]
        if action in ("suggest", "suggestion", "completion", "联想", "联想词"):
            return self.suggest(query, limit=int(opts.get("limit", 10) or 10))
        if action in ("recommend", "recommendations", "related", "推荐"):
            out = self.search(query, options=opts)
            out.setdefault("related", out.get("results") or [])
            return out
        return self.search(query, options=opts)


engine = SearchEngine()


# ---------------------------------------------------------------------------
# 模块级便捷函数（pipeline 与 CLI 使用）
# ---------------------------------------------------------------------------
def search(query: Any, limit: int = 10, options: dict | None = None) -> dict[str, Any]:
    return engine.search(query, limit=limit, options=options)


def suggest(query: Any, limit: int = 10) -> dict[str, Any]:
    return engine.suggest(query, limit=limit)


def handle_record(record: Any, options: dict | None = None) -> dict[str, Any]:
    return engine.handle_record(record, options)


def prepare_items(items: Any) -> None:
    """pipeline.prepare 的业务侧钩子：识别商品目录则注册，其余（如探针 values）忽略。"""
    if isinstance(items, (list, tuple)) and items and isinstance(items[0], dict):
        first = items[0]
        if ("title" in first or "name" in first) and (
            "category" in first or "category_id" in first or "cat" in first or "brand" in first
        ):
            engine.register_catalog(items)


def reset_caches() -> None:
    engine.reset_caches()


# ---------------------------------------------------------------------------
# 内置六场景自检：python -m web.search check
# ---------------------------------------------------------------------------
def self_check() -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    # 1) 洗夜液 -> 纠错命中洗衣液，且有结果、有纠正提示
    r1 = search("洗夜液", limit=10)
    ids1 = [x["id"] for x in r1["results"]]
    check("1 错字『洗夜液』纠错到『洗衣液』并出结果",
          r1["label"] == 0 and r1.get("corrected_query") == "洗衣液"
          and any(p["category_id"] == "laundry" for p in r1["results"]) and len(ids1) >= 5,
          f"label={r1['label']} corrected={r1.get('corrected_query')} ids={ids1[:6]}")

    # 2) 跑步机：前 6 个（类目全量）必须全是跑步机，第一名也是跑步机
    r2 = search("跑步机", limit=10)
    top6 = r2["results"][:6]
    check("2 『跑步机』首屏前列全部是跑步机而非跑步鞋",
          r2["results"][0]["category_id"] == "treadmill"
          and all(x["category_id"] == "treadmill" for x in top6)
          and not any(x["category_id"] == "running_shoes" for x in top6),
          "top=" + ",".join(f"{x['id']}:{x['category_id']}" for x in r2["results"][:8]))

    # 3) 拼音多打一个字母：联想核心词不被换掉
    s3a = suggest("xiyiye", limit=10)["suggestions"]
    s3b = suggest("xiyiyee", limit=10)["suggestions"]
    check("3 拼音多一个字母联想仍保留『洗衣液』且首位一致",
          s3a[0] == "洗衣液" and s3b[0] == "洗衣液" and "洗衣液" in s3b[:5],
          f"xiyiye={s3a[:4]} | xiyiyee={s3b[:4]}")

    # 3b) 中文输入多字母的等价鲁棒：paobuji 与 paobujii
    s3c = suggest("paobuji", limit=8)["suggestions"]
    s3d = suggest("paobujii", limit=8)["suggestions"]
    check("3b 跑步机拼音多字母联想稳定",
          any("跑步机" in s for s in s3c[:5]) and any("跑步机" in s for s in s3d[:5]),
          f"{s3c[:4]} | {s3d[:4]}")

    # 4) 不存在的型号：零结果但有相近推荐
    r4 = search("型号 XQ-9999X 不存在", limit=10)
    check("4 不存在型号给出相近推荐而非空白",
          r4["label"] == 3 and r4["empty"] is True and r4["results"] == []
          and len(r4["related"]) >= 5 and bool(r4["message"]),
          f"label={r4['label']} related={[x['id'] for x in r4['related']][:5]} msg={r4['message']}")
    r4b = search("Dyson V999", limit=10)
    check("4b 近似型号 Dyson V999 推荐同品牌 V12 等商品",
          any(x["brand"].lower().startswith("dyson") or "戴森" in x["brand"] for x in r4b["results"]),
          f"ids={[x['id'] for x in r4b['results'][:5]]} dym={r4b['did_you_mean']}")

    # 5) 英文品牌大小写三种写法结果完全一致
    rs = [search(q, limit=10) for q in ("nike", "NIKE", "NiKe")]
    idsets = [[x["id"] for x in r["results"]] for r in rs]
    check("5 英文品牌大小写混打结果与排序一致",
          idsets[0] == idsets[1] == idsets[2] and any(i == "P201" for i in idsets[0]),
          repr(idsets))

    # 6) 多空格：三种空格写法结果集合/顺序一致，且全部是儿童安全座椅
    qs = ("儿童安全座椅", "儿童 安全 座椅", "儿童  安全   座椅")
    rs6 = [search(q, limit=10) for q in qs]
    id6 = [[x["id"] for x in r["results"]] for r in rs6]
    seat_top5 = [x["category_id"] for x in rs6[1]["results"][:5]]
    seat_ids = {x["id"] for x in rs6[0]["results"] if x["category_id"] == "child_seat"}
    check("6 多空格不丢结果且三种写法排序一致",
          id6[0] == id6[1] == id6[2] and len(id6[0]) >= 5
          and seat_top5 == ["child_seat"] * 5
          and seat_ids == {"P301", "P302", "P303", "P304", "P305"},
          repr(id6))

    # 7) 接口契约：字符串记录、suggest 记录、空批由 pipeline 处理（这里测引擎）
    r7 = handle_record({"action": "suggest", "query": "NIKE", "limit": 5})
    check("7 业务记录 action=suggest 可用", r7["action"] == "suggest" and len(r7["suggestions"]) >= 1,
          str(r7.get("suggestions", [])[:5]))
    return checks


def _demo() -> int:
    scenarios = [
        ("1 错字", "洗夜液", "search"),
        ("2 类目混淆", "跑步机", "search"),
        ("3 联想多字母", "xiyiyee", "suggest"),
        ("4 不存在型号", "型号 XQ-9999X 不存在", "search"),
        ("5 大小写", "NiKe", "search"),
        ("6 多空格", "儿童  安全   座椅", "search"),
    ]
    for title, q, kind in scenarios:
        print(f"\n=== {title}: {q!r} ===")
        if kind == "suggest":
            print(json_dumps(suggest(q)))
        else:
            r = search(q, limit=8)
            print(f"label={r['label']} corrected={r.get('corrected_query')} empty={r['empty']}")
            if r.get("correction"):
                print("correction:", r["correction"])
            print("results:", [(x["id"], x["title"][:28], x["category_id"], x.get("score")) for x in r["results"]])
            if r.get("related"):
                print("related:", [(x["id"], x["title"][:28]) for x in r["related"]])
            print("suggestions:", r["suggestions"][:6])
    print("\n=== self check ===")
    ok_all = True
    for name, ok, detail in self_check():
        ok_all &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}  {detail if not ok else ''}")
    print("ALL CHECKS PASSED" if ok_all else "SOME CHECKS FAILED")
    return 0 if ok_all else 1


def json_dumps(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json
    parser = argparse.ArgumentParser(description="站内搜索引擎（六类体验修复）")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("demo", help="运行六场景演示与自检")
    sub.add_parser("check", help="运行六场景断言自检")
    p_search = sub.add_parser("search", help="执行搜索并输出 JSON")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=10)
    p_sug = sub.add_parser("suggest", help="联想词")
    p_sug.add_argument("query")
    p_sug.add_argument("--limit", type=int, default=10)
    args = parser.parse_args(argv)
    if args.cmd == "check":
        ok_all = True
        for name, ok, detail in self_check():
            ok_all &= ok
            print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -> {detail}" if not ok else ""))
        print("ALL BUSINESS CHECKS PASSED" if ok_all else "BUSINESS CHECKS FAILED")
        return 0 if ok_all else 1
    if args.cmd == "search":
        print(json.dumps(search(args.query, limit=args.limit), ensure_ascii=False, indent=2, default=str))
        return 0
    if args.cmd == "suggest":
        print(json.dumps(suggest(args.query, limit=args.limit), ensure_ascii=False, indent=2, default=str))
        return 0
    return _demo()


if __name__ == "__main__":
    raise SystemExit(main())
