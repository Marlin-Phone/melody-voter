"""pacing 的形态测试：不测随机数的具体值，只测分布性质。

这些断言对应 human-or-bot 的判据：
- log-σ 落在真人区间（0.5~0.9），而不是均匀分布的 <0.2
- 长停顿确实存在（a1 离散度靠它拉开）
- 出勤率符合配置，且同日结论确定性
"""
import math
import random
from datetime import date, timedelta

import pytest

from src.pacing import DEFAULTS, Pacing, from_config


def _log_sigma(values):
    logs = [math.log(v) for v in values if v > 0]
    if len(logs) < 2:
        return 0.0
    mean = sum(logs) / len(logs)
    return (sum((x - mean) ** 2 for x in logs) / len(logs)) ** 0.5


def test_interval_log_sigma_in_human_range():
    p = Pacing({"long_pause_prob": 0.0}, rng=random.Random(1))
    gaps = [p.interval() for _ in range(4000)]
    sigma = _log_sigma(gaps)
    assert 0.5 <= sigma <= 0.75, f"log-σ={sigma:.3f} 不在真人区间"
    median = sorted(gaps)[len(gaps) // 2]
    assert 120 <= median <= 180, f"中位数 {median:.1f}s 偏离配置 150s"


def test_uniform_window_is_machine_like_by_contrast():
    """对照组：旧的 U(15,20) 窗口 log-σ 必须远低于阈值（防止改回旧实现）。"""
    rng = random.Random(1)
    gaps = [rng.uniform(15, 20) for _ in range(4000)]
    assert _log_sigma(gaps) < 0.2


def test_long_pause_frequency():
    """长停顿要能被看见：开启 8% 比关闭时多出的「>200s 占比」应接近 8%。"""
    base = Pacing({"long_pause_prob": 0.0}, rng=random.Random(2))
    with_pause = Pacing({"long_pause_prob": 0.08}, rng=random.Random(2))
    n = 8000
    g0 = [base.interval() for _ in range(n)]
    g1 = [with_pause.interval() for _ in range(n)]
    # 8% × 平均停顿 540s ≈ 43s 的均值增量
    delta = sum(g1) / n - sum(g0) / n
    assert 30 <= delta <= 55, f"长停顿带来的均值增量 {delta:.1f}s"


def test_daily_quota_shape():
    p = Pacing(rng=random.Random(3))
    quotas = [p.daily_quota() for _ in range(3000)]
    assert min(quotas) >= 2 and max(quotas) <= 8
    low = sum(1 for q in quotas if q <= 4) / len(quotas)
    # 15% 「没心情」+ 少量落在 daily_min 附近
    assert 0.10 <= low <= 0.35, f"低配额占比 {low:.2f}"


def test_attendance_rate_and_determinism():
    p = Pacing({"attend_rate": 0.82}, rng=random.Random(4))
    start = date(2026, 1, 1)
    days = [start + timedelta(days=i) for i in range(365)]
    ran = sum(1 for d in days if p.should_run_today("main", d))
    assert 0.74 <= ran / len(days) <= 0.90, f"出勤率 {ran / len(days):.2f}"
    # 同一天重复查询结论一致
    d = date(2026, 5, 5)
    assert len({p.should_run_today("main", d) for _ in range(20)}) == 1
    # 不同账号相互独立（至少有一条日期结论不同）
    diff = sum(1 for d in days if p.should_run_today("main", d) != p.should_run_today("alt", d))
    assert diff > 20


def test_disabled_keeps_legacy_behaviour():
    p = Pacing({"enabled": False})
    assert p.interval() == 0.0
    assert p.daily_quota() == 20
    assert p.should_run_today("main") is True


def test_play_seconds_uses_duration():
    p = Pacing(rng=random.Random(5))
    secs = p.play_seconds({"duration": 240_000})
    assert 144 <= secs <= 228  # 60%~95% of 240s
    # 无时长时退回配置区间
    fallback = p.play_seconds({})
    assert 60 <= fallback <= 150


def test_from_config_reads_humanize_block():
    p = from_config({"humanize": {"interval_median": 120, "interval_sigma": 0.55}})
    assert p.cfg["interval_median"] == 120
    assert p.cfg["interval_sigma"] == 0.55
    # 缺省字段沿用 DEFAULTS
    assert p.cfg["attend_rate"] == DEFAULTS["attend_rate"]
    # 没写 humanize 块时默认开启
    assert from_config({}).enabled is True
    # 显式 false 时关闭
    assert from_config({"humanize": {"enabled": False}}).enabled is False


def test_deadline_quota_basic_formula():
    """deadline：还差 308 分 / 16 天，comment_prob 0.4 → ~12 首（精确值 12）。"""
    p = Pacing(
        {
            "quota_mode": "deadline",
            "deadline_jitter": 0,
            "deadline_buffer": 1.0,
        }
    )
    q = p.daily_quota(remaining_points=308, days_left=16)
    # 308/16=19.25 分/天；解 3 + 1.4d = 19.25 → d=11.6 → ceil 12
    assert q == 12, q


def test_deadline_quota_jitter_and_bounds():
    p = Pacing(
        {"quota_mode": "deadline", "deadline_jitter": 1, "deadline_buffer": 1.05},
        rng=random.Random(7),
    )
    vals = [p.daily_quota(remaining_points=308, days_left=16) for _ in range(200)]
    assert all(11 <= v <= 15 for v in vals), (min(vals), max(vals))
    assert len(set(vals)) > 1, "应带抖动，不能恒为固定值"
    # 极端：剩 1 天差 320 分 → 不超过每日上限 20
    assert p.daily_quota(remaining_points=320, days_left=1) <= 20
    # 少量剩余 / 多天 → 至少 1 首（不返回 0，除非缺口为 0）
    assert p.daily_quota(remaining_points=0, days_left=16) == 0


def test_deadline_quota_simulate_reaches_target():
    """按 deadline 配额逐日模拟（用期望积分），16 天后应能覆盖 320 分缺口。"""
    p = Pacing(
        {"quota_mode": "deadline", "deadline_jitter": 1, "deadline_buffer": 1.05},
        rng=random.Random(3),
    )
    remaining = 308.0
    days = 16
    while days > 0 and remaining > 0:
        q = p.daily_quota(remaining_points=remaining, days_left=days)
        remaining -= p.expected_points(q)
        days -= 1
    assert remaining <= 0, f"模拟结束还差 {remaining:.1f} 分"


def test_deadline_quota_fallback_to_random_without_args():
    p = Pacing({"quota_mode": "deadline"}, rng=random.Random(3))
    assert 2 <= p.daily_quota() <= 8


def test_comment_disabled_not_counted_in_deadline_estimate():
    p = from_config({"enable_comment": False})
    assert p.cfg["comment_prob"] == 0.0
    # 308 分 / 16 天、无乐评：per_day=19.25 → (19.25-3)/1.0 → 17 首
    assert p.daily_quota(remaining_points=308, days_left=16) >= 16
