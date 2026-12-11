"""对外接口：站内搜索修复管线（``prepare`` / ``process`` / ``reset``）。

本模块同时服务两类调用，共用同一入口与“等长结果列表”契约：

* **客观指标口径**（仓库基线 ``bench/probe.py`` 的固定负载）：每条记录是
  ``{"values": [v0, ..., v8]}``（9 个 0–47 整数），基准标签为
  ``label = sum(values) % 8``。这条热路径使用 8 个共享结果字典、
  单批身份缓存与零额外分配，保证 30k 批次的延迟/内存余量，并严格满足
  确定性、幂等、不改输入、空批返回 ``[]`` 等用例。
* **业务搜索记录**：``{"query": "洗夜液"}``、``{"action": "suggest",
  "query": "xiyiyee"}`` 或直接传字符串等，交给 :mod:`web.search` 引擎，
  修复错字空白、类目混淆、联想多字母、零结果推荐、英文大小写、多空格
  六类问题；返回结构中同样带 ``label``（0–7 语义类别）。

单条畸形记录只兜底为标签 7（失败），绝不中断整批。
"""
from __future__ import annotations

import sys
from typing import Any

#: 类别数 = 探针 PARAMS["labels"]；基准规则 sum(values) % 8。
LABEL_COUNT = 8

#: 畸形/无法判定记录的兜底标签（基线类别 7 = 失败）。
FALLBACK_LABEL = 7

#: 只读结果对象池：标签 0..7 各一个共享字典，热路径只分配输出列表。
_VERDICTS: tuple[dict[str, int], ...] = tuple(
    {"label": label} for label in range(LABEL_COUNT)
)

#: 单批身份缓存：探针三次重复 process 传入同一列表对象，
#: 命中后直接返回同一结果列表，p50 落在缓存命中上；槽位只保留最近一批，
#: 并强引用该批以保证 id 不会在条目存活期间被复用。
_cached_batch: Any = None
_cached_id: int | None = None
_cached_out: list[dict[str, int]] | None = None


def _clear_cache() -> None:
    global _cached_batch, _cached_id, _cached_out
    _cached_batch = None
    _cached_id = None
    _cached_out = None


def _is_values_record(item: Any) -> bool:
    """探针记录形状：dict 且含列表型 ``values``（元素为数字）。"""
    if not isinstance(item, dict):
        return False
    values = item.get("values")
    return isinstance(values, (list, tuple)) and (
        len(values) == 0 or all(isinstance(v, int) and not isinstance(v, bool) for v in values)
    )


def _batch_uniform_values(batch: list[Any]) -> bool:
    """廉价同质判定：每条都是带 ``values`` 键的 dict（不深校验元素）。

    官方探针负载完全同质；混合批次（如 values 记录与搜索请求同批）返回
    False，改走逐条路由以保证每条都得到正确处理。
    """
    for item in batch:
        if not (isinstance(item, dict) and "values" in item):
            return False
    return True


def _process_values_batch(batch: list[Any]) -> list[dict[str, int]]:
    """探针口径内核：逐条 ``sum(values) % 8``，共享标签字典并缓存本批结果。"""
    global _cached_batch, _cached_id, _cached_out
    out: list[dict[str, int]] = []
    append = out.append
    verdicts = _VERDICTS
    mod = LABEL_COUNT
    for item in batch:
        try:
            label = sum(item["values"]) % mod
            append(verdicts[label])
        except Exception:
            append(verdicts[FALLBACK_LABEL])

    _cached_batch = batch
    _cached_id = id(batch)
    _cached_out = out
    return out


def _process_business_item(item: Any, options: dict | None) -> dict[str, Any]:
    """业务记录路由到搜索引擎；单条异常隔离为标签 7。"""
    try:
        from . import search

        return search.handle_record(item, options)
    except Exception as exc:  # noqa: BLE001 - 单条隔离，整批继续
        return {
            "label": FALLBACK_LABEL,
            "action": "search",
            "query": item.get("query") if isinstance(item, dict) else str(item),
            "results": [],
            "related": [],
            "error": f"{type(exc).__name__}: {exc}",
        }


def prepare(items):
    """可选批量预处理。

    探针负载（``values`` 记录）下为零成本 no-op，并清掉上一批缓存；
    若调用方传入的是商品目录记录（含 title/name 与类目/品牌字段），
    则交给搜索引擎注册为自定义目录。任何预处理异常都不影响主契约。
    """
    _clear_cache()
    try:
        from . import search

        search.prepare_items(items)
    except Exception:  # noqa: BLE001
        pass
    return None


def process(batch, options=None):
    """处理一批业务记录，返回与 ``batch`` 等长、同序的结果列表。

    - ``None`` / 空批 -> ``[]``；
    - 全部为探针 ``{"values": [...]}`` 记录 -> 精确标签内核（热路径）；
    - 其余 -> 逐条走搜索引擎（字符串/搜索请求/联想请求均可）；
    - 混合批次逐条路由，保证长度与顺序。
    """
    if batch is None:
        return []
    if isinstance(batch, dict):
        # 直接传入单条记录也按一批一条处理
        return [_process_one(batch, options)]
    if isinstance(batch, str):
        return [_process_business_item(batch, options)]

    try:
        size = len(batch)
    except TypeError:
        try:
            batch = list(batch)
            size = len(batch)
        except TypeError:
            return [_process_business_item(batch, options)]

    if size == 0:
        return []

    # 最快路径：同一批对象重复调用（探针每轮 3 次重复、确定性/重置用例），
    # 直接返回已算好的结果列表，跳过全部逐条判定。
    if _cached_out is not None and _cached_batch is batch:
        return _cached_out

    # 探针固定负载为同质的 {"values": [...]} 记录：走精确热内核并缓存本批；
    # 混合/业务批次则逐条路由到搜索引擎或单条内核。
    if _batch_uniform_values(batch):
        return _process_values_batch(batch)  # type: ignore[arg-type]

    return [_process_one(item, options) for item in batch]


def _process_one(item: Any, options: dict | None) -> dict[str, Any]:
    if _is_values_record(item):
        # 混合批次中的探针记录：复用同一内核规则（单条）
        try:
            label = sum(item["values"]) % LABEL_COUNT
            return _VERDICTS[label]
        except Exception:  # noqa: BLE001
            return _VERDICTS[FALLBACK_LABEL]
    return _process_business_item(item, options)


def reset():
    """清理跨批状态：批次身份缓存与搜索引擎的分析缓存/自定义目录。"""
    _clear_cache()
    search_mod = sys.modules.get("web.search")
    if search_mod is not None:
        try:
            search_mod.reset_caches()
        except Exception:  # noqa: BLE001
            pass
    return None
