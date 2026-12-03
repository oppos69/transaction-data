#!/usr/bin/env python
"""akshare 接口名兼容层 —— 一处改名，多处不炸

背景（2026-12-03 修复）
----------------------
GitHub Actions 的「快照数据采集」从 2026-11-14 起每天失败，退出码 1，跑 18~30 秒就挂。
根因不是数据源被墙，而是 **akshare 在 2026-11-14 集中改名**，而 requirements.txt 只写了
`akshare>=1.18.60`（无上界），runner 每次 `pip install` 都拿到最新版：

  | 旧名（本仓库在用）            | 新名                            | 改名版本 |
  |-------------------------------|---------------------------------|----------|
  | `tool_trade_date_hist_sina`   | `calendar_trade_date_hist_sina` | 1.20.45  |
  | `stock_zh_a_spot`             | `stock_zh_a_spot_sina`          | 1.20.46  |
  | `stock_zh_index_daily`        | `index_zh_daily_sina`           | 1.20.x   |

新版把旧名换成了会抛 AttributeError 的桩函数（报错文案里带新名），于是：
  - `_refresh_calendar.py` 第一步就挂 → 该 workflow 步骤非 0 退出 → 整个 job 失败；
  - 其后「采集快照数据」「提交并推送」全部被跳过 → **18 天一个字节数据都没入库**。
  注意 11-13 那次是成功的（1m25s），11-14 是关键分界点，与改名日期完全吻合。

做法
----
不硬编码新名（下次再改名又会炸），而是**按需回退**：先用本项目一直用的名字，
不存在则依次尝试登记过的新名。这样新旧版本 akshare 都能跑。

用法
----
    from ak_compat import akfun
    df = akfun("stock_zh_a_spot")()          # 新旧版本都能拿到真函数

    # 想确认解析到了哪个名字（打日志/排错用）
    from ak_compat import resolve, describe
    print(resolve("stock_zh_a_spot"))        # -> 'stock_zh_a_spot_sina'
    print(describe())                        # 版本 + 全部接口解析结果
"""
import akshare as ak

# 旧名 -> 可能的新名（按优先级）。只登记本项目实际用到的接口，
# 避免变成一份「akshare 全量改名表」而长期失修。
_RENAMES = {
    "tool_trade_date_hist_sina": ("calendar_trade_date_hist_sina",),
    "stock_zh_a_spot": ("stock_zh_a_spot_sina",),
    "stock_zh_index_daily": ("index_zh_daily_sina", "index_zh_daily_em"),
    # 以下接口在 1.20.x 里未改名，登记在此只为「一处集中管理」，
    # 万一以后改名，改这张表即可，不必再翻 5 个脚本。
    "stock_board_industry_summary_ths": (),
    "stock_zh_a_spot_em": (),
    "stock_zt_pool_em": (),
    "stock_zt_pool_dtgc_em": (),
    "stock_market_pe_lg": (),
}


def akfun(name):
    """返回可调用的 akshare 接口函数（自动兼容改名）。

    找不到时抛出带排查指引的 AttributeError —— 不要静默返回 None，
    否则调用点会变成「数据为空」而不是「接口不存在」，排查成本更高。
    """
    for cand in (name, *_RENAMES.get(name, ())):
        fn = getattr(ak, cand, None)
        if callable(fn):
            return fn
    tried = ", ".join((name, *_RENAMES.get(name, ())))
    raise AttributeError(
        f"当前 akshare {getattr(ak, '__version__', '?')} 里找不到接口 {name}"
        f"（已尝试: {tried}）。可能是又改名了："
        f"用 ak.interface_info('{name}') 或看 "
        f"https://akshare.akfamily.xyz/changelog.html#changelog-rename ，"
        f"然后把新名登记到 ak_compat._RENAMES。"
    )


def resolve(name):
    """返回该接口在当前 akshare 版本里实际使用的名字；都不存在返回 None"""
    for cand in (name, *_RENAMES.get(name, ())):
        if callable(getattr(ak, cand, None)):
            return cand
    return None


def missing():
    """登记表里在当前版本解析失败的接口名列表（空列表 = 全都可用）"""
    return [n for n in _RENAMES if resolve(n) is None]


def describe():
    """一行版本信息 + 每个接口的解析结果，便于在 CI 日志里一眼定位"""
    ver = getattr(ak, "__version__", "?")
    pairs = []
    for name in _RENAMES:
        got = resolve(name)
        if got is None:
            pairs.append(f"{name}=MISSING")
        elif got != name:
            pairs.append(f"{name}→{got}")
        else:
            pairs.append(f"{name}=ok")
    return f"akshare {ver} | " + " ".join(pairs)


if __name__ == "__main__":
    print(describe())
    bad = missing()
    if bad:
        print("缺失接口:", ", ".join(bad))
        raise SystemExit(1)
