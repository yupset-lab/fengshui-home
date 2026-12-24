"""Deterministic chart calculators for 八宅 and 玄空飞星（下卦）.

All charting math lives here (never in the LLM); the model only interprets the
finished chart together with the user's narration and the video observations.
Sources/口径 follow common 沈氏玄空学 / 八宅明镜 practice; simplified where noted.
"""
from __future__ import annotations

import copy

STYLES = {
    "modern": {
        "label": "现代派",
        "long": "形势派 + 现代居住常识",
        "score_label": "居住舒适度参考分",
        "score_short": "舒适度参考",
    },
    "bazhai": {
        "label": "八宅",
        "long": "宅卦四吉四凶方位",
        "score_label": "宅卦契合参考分",
        "score_short": "宅卦参考",
    },
    "feixing": {
        "label": "玄空飞星",
        "long": "三元九运下卦飞星盘",
        "score_label": "星盘格局参考分",
        "score_short": "星盘参考",
    },
}

# ------------------------------------------------------------------ 九宫 basics
# 后天八卦 + 洛书数
PALACES = {
    "巽": {"num": 4, "dir": "东南", "element": "木"},
    "离": {"num": 9, "dir": "南", "element": "火"},
    "坤": {"num": 2, "dir": "西南", "element": "土"},
    "震": {"num": 3, "dir": "东", "element": "木"},
    "中": {"num": 5, "dir": "中", "element": "土"},
    "兑": {"num": 7, "dir": "西", "element": "金"},
    "艮": {"num": 8, "dir": "东北", "element": "土"},
    "坎": {"num": 1, "dir": "北", "element": "水"},
    "乾": {"num": 6, "dir": "西北", "element": "金"},
}
GRID_ORDER = ["巽", "离", "坤", "震", "中", "兑", "艮", "坎", "乾"]
FLIGHT_ORDER = ["中", "乾", "兑", "艮", "离", "坎", "坤", "震", "巽"]
NUM_TO_PALACE = {1: "坎", 2: "坤", 3: "震", 4: "巽", 5: "中", 6: "乾", 7: "兑", 8: "艮", 9: "离"}

# ------------------------------------------------------------------ 24 mountains
# (code, 山名, 所在宫, 元龙, 阴阳, 对宫向名, 方位提示)
_MOUNTAINS_RAW = [
    ("ren", "壬", "坎", "地", "阳", "丙", "坐北偏西"),
    ("zi", "子", "坎", "天", "阴", "午", "坐正北"),
    ("gui", "癸", "坎", "人", "阴", "丁", "坐北偏东"),
    ("chou", "丑", "艮", "地", "阴", "未", "坐东北偏北"),
    ("gen", "艮", "艮", "天", "阳", "坤", "坐东北"),
    ("yin", "寅", "艮", "人", "阳", "申", "坐东北偏东"),
    ("jia", "甲", "震", "地", "阳", "庚", "坐东偏北"),
    ("mao", "卯", "震", "天", "阴", "酉", "坐正东"),
    ("yi", "乙", "震", "人", "阴", "辛", "坐东偏南"),
    ("chen", "辰", "巽", "地", "阴", "戌", "坐东南偏东"),
    ("xun", "巽", "巽", "天", "阳", "乾", "坐东南"),
    ("si", "巳", "巽", "人", "阳", "亥", "坐东南偏南"),
    ("bing", "丙", "离", "地", "阳", "壬", "坐南偏东"),
    ("wu", "午", "离", "天", "阴", "子", "坐正南"),
    ("ding", "丁", "离", "人", "阴", "癸", "坐南偏西"),
    ("wei", "未", "坤", "地", "阴", "丑", "坐西南偏南"),
    ("kun", "坤", "坤", "天", "阳", "艮", "坐西南"),
    ("shen", "申", "坤", "人", "阳", "寅", "坐西南偏西"),
    ("geng", "庚", "兑", "地", "阳", "甲", "坐西偏南"),
    ("you", "酉", "兑", "天", "阴", "卯", "坐正西"),
    ("xin", "辛", "兑", "人", "阴", "乙", "坐西偏北"),
    ("xu", "戌", "乾", "地", "阴", "辰", "坐西北偏西"),
    ("qian", "乾", "乾", "天", "阳", "巽", "坐西北"),
    ("hai", "亥", "乾", "人", "阳", "巳", "坐西北偏北"),
]
MOUNTAINS = [
    {"code": c, "name": n, "palace": p, "dragon": d, "yy": yy, "facing": f, "hint": hint}
    for c, n, p, d, yy, f, hint in _MOUNTAINS_RAW
]
MOUNTAIN_BY_CODE = {m["code"]: m for m in MOUNTAINS}
MOUNTAIN_BY_NAME = {m["name"]: m for m in MOUNTAINS}
MOUNTAIN_BY_PALACE_DRAGON = {(m["palace"], m["dragon"]): m for m in MOUNTAINS}

PERIODS = {
    1: ("一运", "1864–1883"),
    2: ("二运", "1884–1903"),
    3: ("三运", "1904–1923"),
    4: ("四运", "1924–1943"),
    5: ("五运", "1944–1963"),
    6: ("六运", "1964–1983"),
    7: ("七运", "1984–2003"),
    8: ("八运", "2004–2023"),
    9: ("九运", "2024–2043"),
}

STAR_INFO = {
    1: {"name": "一白贪狼", "element": "水", "note": "人缘、交流、智慧；宜保持干净明亮、可放饮水或水景（勿积水）"},
    2: {"name": "二黑巨门", "element": "土", "note": "休养、肠胃、潮湿；宜安静、干燥、少堆杂物"},
    3: {"name": "三碧禄存", "element": "木", "note": "口舌、争执、躁动；宜减少噪音与杂乱金属物"},
    4: {"name": "四绿文曲", "element": "木", "note": "文昌、学业、思考；宜书房、书桌、绿植"},
    5: {"name": "五黄廉贞", "element": "土", "note": "压力、变动；宜安静整洁、少动土与重压"},
    6: {"name": "六白武曲", "element": "金", "note": "事业、权威、贵人；宜整齐、金属饰面或常活动区"},
    7: {"name": "七赤破军", "element": "金", "note": "损耗、口舌、破旧；宜修缮更新、少堆破损物"},
    8: {"name": "八白左辅", "element": "土", "note": "财星、稳定、积累；宜安静稳固、可作储物/财位"},
    9: {"name": "九紫右弼", "element": "火", "note": "喜庆、名声、明亮；宜公共活动区、采光与灯光充足"},
}

PHASE_RULE = "简化旺衰口径：当运星为当旺，下一运为生气，上一运为退气，上二至三运为死气，其余为失运；不做精细的生克旺衰推断。"


def _fly(base: int, forward: bool) -> dict[str, int]:
    step = 1 if forward else -1
    return {p: ((base - 1 + step * i) % 9) + 1 for i, p in enumerate(FLIGHT_ORDER)}


def _phase(star: int, period: int) -> str:
    d = (star - period) % 9
    if d == 0:
        return "当旺"
    if d == 1:
        return "生气"
    if d == 8:
        return "退气"
    if d in (6, 7):
        return "死气"
    return "失运"


def _where(pan: dict[str, int], star: int) -> str:
    for p, v in pan.items():
        if v == star:
            return p
    raise ValueError("star not found")


def _palace_ref(p: str) -> str:
    return f"{p}（{PALACES[p]['dir']}）"


# ------------------------------------------------------------------ 玄空飞星（下卦）
_PATTERN_MEANING = {
    "旺山旺向": "当旺山星飞临坐山、当旺向星飞临向首，传统视为最理想的格局之一：坐后有靠、向首开阔。",
    "双星到向": "当旺山星与向星同聚向首，旺气集中在向首；传统上宜向首开阔明亮，但坐后靠山相对弱，可加强坐方实墙、柜体或高背家具。",
    "双星到坐": "当旺山星与向星同聚坐山，旺气集中在坐后；传统上坐后宜实，向首不宜过度堆塞，可保持向首明亮通风。",
    "上山下水": "山星到向、向星到坐，与“山管人丁、水管财”的常位相反，传统视为格局颠倒；不必紧张，可从实际采光、靠山与动线入手调整。",
    "其他格局": "未落入四类典型格局，需逐宫看山星、向星与当运旺星的关系。",
}


def feixing_chart(sitting_code: str, period: int | str) -> dict:
    if sitting_code not in MOUNTAIN_BY_CODE:
        raise ValueError(f"unknown sitting mountain: {sitting_code}")
    try:
        period = int(period)
    except Exception:
        raise ValueError("period must be 1..9")
    if period not in PERIODS:
        raise ValueError("period must be 1..9")
    sit = MOUNTAIN_BY_CODE[sitting_code]
    face = MOUNTAIN_BY_NAME[sit["facing"]]
    sit_palace = sit["palace"]
    face_palace = face["palace"]

    yunpan = _fly(period, True)

    def star_pan(palace: str, dragon: str, own_yy: str) -> tuple[int, bool, dict[str, int]]:
        base = yunpan[palace]
        if base == 5:
            # 五黄无卦，以本山/本向之阴阳定顺逆
            forward = own_yy == "阳"
        else:
            ref = MOUNTAIN_BY_PALACE_DRAGON[(NUM_TO_PALACE[base], dragon)]
            forward = ref["yy"] == "阳"
        return base, forward, _fly(base, forward)

    shan_base, shan_fwd, shanpan = star_pan(sit_palace, sit["dragon"], sit["yy"])
    xiang_base, xiang_fwd, xiangpan = star_pan(face_palace, face["dragon"], face["yy"])

    s_wang_p = _where(shanpan, period)
    x_wang_p = _where(xiangpan, period)
    if s_wang_p == sit_palace and x_wang_p == face_palace:
        pattern = "旺山旺向"
    elif s_wang_p == face_palace and x_wang_p == face_palace:
        pattern = "双星到向"
    elif s_wang_p == sit_palace and x_wang_p == sit_palace:
        pattern = "双星到坐"
    elif s_wang_p == face_palace and x_wang_p == sit_palace:
        pattern = "上山下水"
    else:
        pattern = "其他格局"

    grid = []
    for p in GRID_ORDER:
        grid.append({
            "palace": p,
            "direction": PALACES[p]["dir"],
            "is_center": p == "中",
            "is_sitting": p == sit_palace,
            "is_facing": p == face_palace,
            "yun": yunpan[p],
            "shan": shanpan[p],
            "xiang": xiangpan[p],
            "shan_phase": _phase(shanpan[p], period),
            "xiang_phase": _phase(xiangpan[p], period),
        })

    shan_in_prison = shanpan["中"] == period
    xiang_in_prison = xiangpan["中"] == period
    prison_notes = []
    if shan_in_prison:
        prison_notes.append("当旺山星入中宫（山星入囚），传统上认为坐后靠山的力量受困，中宫宜保持通透整洁、避免重压堆积。")
    if xiang_in_prison:
        prison_notes.append("当旺向星入中宫（向星入囚），传统上认为向首纳气之力受限，宜保持向首与中宫明亮通畅。")

    period_label, years = PERIODS[period]
    sit_name = f"{sit['name']}山{face['name']}向"
    summary = f"{period_label} · {sit_name} · {pattern}"
    chart = {
        "type": "feixing",
        "style": "feixing",
        "style_label": "玄空飞星",
        "method": "正向下卦（未计兼向替卦）",
        "inputs": {
            "sitting": sit["code"], "sitting_name": sit["name"], "facing_name": face["name"],
            "sitting_hint": sit["hint"], "sitting_palace": sit_palace, "facing_palace": face_palace,
            "sitting_dragon": sit["dragon"], "sitting_yy": sit["yy"],
            "facing_dragon": face["dragon"], "facing_yy": face["yy"],
            "period": period, "period_label": period_label, "period_years": years,
        },
        "period": {"number": period, "label": period_label, "years": years},
        "sitting": f"{sit_name}（{sit['hint']}）",
        "sitting_palace": sit_palace,
        "facing_palace": face_palace,
        "summary": summary,
        "chart_summary": f"{period_label}·{sit_name}·{pattern}",
        "grid": grid,
        "center": {"yun": yunpan["中"], "shan": shanpan["中"], "xiang": xiangpan["中"]},
        "wang": {
            "star": period,
            "shan_palace": s_wang_p, "shan_direction": PALACES[s_wang_p]["dir"],
            "xiang_palace": x_wang_p, "xiang_direction": PALACES[x_wang_p]["dir"],
        },
        "pattern": pattern,
        "pattern_meaning": _PATTERN_MEANING[pattern],
        "in_prison": {"shan": shan_in_prison, "xiang": xiang_in_prison, "notes": prison_notes},
        "flying": {
            "yun": {"base": period, "forward": True},
            "shan": {"base": shan_base, "forward": shan_fwd},
            "xiang": {"base": xiang_base, "forward": xiang_fwd},
        },
        "phase_rule": PHASE_RULE,
        "star_legend": {str(k): v for k, v in STAR_INFO.items()},
        "notes": [
            "以整栋房屋的坐向与建造（或整体大修、换运装修）年份起盘；同一栋楼的上下层共用同一盘。",
            "按正向下卦排盘，未计兼向替卦；坐向以罗盘或户型图核对为准。",
            "山星管人丁、健康、靠山与静区；向星管纳气、事业、财禄与动区。",
        ],
    }
    return chart


# ------------------------------------------------------------------ 八宅（大游年）
BAZHAI_SITTING = {
    "N": {"palace": "坎", "label": "坐北朝南（坎宅）"},
    "NE": {"palace": "艮", "label": "坐东北朝西南（艮宅）"},
    "E": {"palace": "震", "label": "坐东朝西（震宅）"},
    "SE": {"palace": "巽", "label": "坐东南朝西北（巽宅）"},
    "S": {"palace": "离", "label": "坐南朝北（离宅）"},
    "SW": {"palace": "坤", "label": "坐西南朝东北（坤宅）"},
    "W": {"palace": "兑", "label": "坐西朝东（兑宅）"},
    "NW": {"palace": "乾", "label": "坐西北朝东南（乾宅）"},
}
BAZHAI_ORDER = ["坎", "艮", "震", "巽", "离", "坤", "兑", "乾"]  # clockwise from north
EAST_FOUR = {"坎", "离", "震", "巽"}
BAZHAI_SONGS = {
    "坎": "五天生延绝祸六",
    "艮": "六绝祸生延天五",
    "震": "延生祸绝五天六",
    "巽": "天五六祸生绝延",
    "离": "六五绝延祸生天",
    "坤": "天延绝生祸五六",
    "兑": "生祸延绝六五天",
    "乾": "六天五祸绝延生",
}
_CHAR_TO_STAR = {"生": "生气", "天": "天医", "延": "延年", "绝": "绝命", "五": "五鬼", "六": "六煞", "祸": "祸害"}
BAZHAI_STAR_INFO = {
    "伏位": {"star": "辅弼", "element": "木", "luck": "吉", "level": "小吉", "tendency": "平稳、守成、安静"},
    "生气": {"star": "贪狼", "element": "木", "luck": "吉", "level": "大吉", "tendency": "活力、人缘、进取、事业"},
    "天医": {"star": "巨门", "element": "土", "luck": "吉", "level": "吉", "tendency": "健康、休养、稳定"},
    "延年": {"star": "武曲", "element": "金", "luck": "吉", "level": "吉", "tendency": "长久、关系、贵人、稳定"},
    "绝命": {"star": "破军", "element": "金", "luck": "凶", "level": "大凶", "tendency": "变动、刚烈；传统上宜静，作储物或卫浴"},
    "五鬼": {"star": "廉贞", "element": "火", "luck": "凶", "level": "凶", "tendency": "多变、火气；传统上宜静，作储物或卫浴"},
    "六煞": {"star": "文曲", "element": "水", "luck": "凶", "level": "次凶", "tendency": "情绪、人际波动；传统上宜作卫浴或储物"},
    "祸害": {"star": "禄存", "element": "土", "luck": "凶", "level": "小凶", "tendency": "口舌、消耗；传统上宜作储物或卫浴"},
}


def bazhai_chart(sitting_code: str) -> dict:
    if sitting_code not in BAZHAI_SITTING:
        raise ValueError(f"unknown sitting: {sitting_code}")
    zhai = BAZHAI_SITTING[sitting_code]["palace"]
    idx = BAZHAI_ORDER.index(zhai)
    song = BAZHAI_SONGS[zhai]
    seq = ["伏位"] + [_CHAR_TO_STAR[c] for c in song]
    star_by_palace = {BAZHAI_ORDER[(idx + k) % 8]: seq[k] for k in range(8)}

    grid = []
    for p in GRID_ORDER:
        if p == "中":
            grid.append({"palace": "中", "direction": "中", "is_center": True, "is_zhai": False})
            continue
        star = star_by_palace[p]
        info = BAZHAI_STAR_INFO[star]
        grid.append({
            "palace": p, "direction": PALACES[p]["dir"], "is_center": False,
            "is_zhai": p == zhai, "star": star, "star_alias": info["star"],
            "element": info["element"], "luck": info["luck"], "level": info["level"],
            "tendency": info["tendency"],
        })
    good = [g for g in grid if not g["is_center"] and g["luck"] == "吉"]
    bad = [g for g in grid if not g["is_center"] and g["luck"] == "凶"]
    group = "东四宅" if zhai in EAST_FOUR else "西四宅"
    summary = f"{zhai}宅（{BAZHAI_SITTING[sitting_code]['label'].split('（')[0]}）· {group}"
    chart = {
        "type": "bazhai",
        "style": "bazhai",
        "style_label": "八宅",
        "method": "大游年歌（宅卦为主，未纳入个人命卦）",
        "inputs": {"sitting": sitting_code, "sitting_label": BAZHAI_SITTING[sitting_code]["label"], "zhai": zhai},
        "sitting": BAZHAI_SITTING[sitting_code]["label"],
        "zhai": zhai,
        "zhai_label": f"{zhai}宅",
        "group": group,
        "song": f"{zhai}宅：伏位 + {song}（伏、生、天、延为吉；绝、五、六、祸为凶）",
        "summary": summary,
        "chart_summary": summary,
        "grid": grid,
        "auspicious": [{"star": g["star"], "palace": g["palace"], "direction": g["direction"], "level": g["level"]} for g in good],
        "inauspicious": [{"star": g["star"], "palace": g["palace"], "direction": g["direction"], "level": g["level"]} for g in bad],
        "notes": [
            "宅卦以整栋房屋的坐山为准（坐北=坎宅、坐南=离宅、坐东=震宅、坐西=兑宅、坐东南=巽宅、坐西北=乾宅、坐东北=艮宅、坐西南=坤宅）。",
            "同一栋房屋的上下层共用同一宅卦；各房间按所在楼层实际方位落宫。",
            "本版只按宅卦分析，未纳入个人命卦（出生年份、性别）与命宅配合。",
            "传统取向：四吉方宜门、主卧、客厅、书房、厨房等常用活动区；四凶方传统上宜作卫生间、储物、衣柜等安静少动之处。实际居住仍以采光、通风、动线与安全为先。",
        ],
    }
    return chart


# ------------------------------------------------------------------ public helpers
def build_chart(style: str, params: dict | None) -> dict | None:
    """Return a chart dict for bazhai/feixing, or None for modern."""
    params = params or {}
    if style in ("modern", None, ""):
        return None
    if style == "bazhai":
        return bazhai_chart(str(params.get("sitting") or ""))
    if style == "feixing":
        return feixing_chart(str(params.get("sitting") or ""), params.get("period"))
    raise ValueError(f"unknown style: {style}")


def validate_params(style: str, params: dict | None) -> dict:
    """Validate and normalize request params; raises ValueError with a user-facing message."""
    params = params or {}
    if style not in STYLES:
        raise ValueError("未知的报告风格")
    if style == "modern":
        return {}
    if style == "bazhai":
        sitting = str(params.get("sitting") or "")
        if sitting not in BAZHAI_SITTING:
            raise ValueError("八宅风格需要选择房屋坐向")
        return {"sitting": sitting}
    if style == "feixing":
        sitting = str(params.get("sitting") or "")
        if sitting not in MOUNTAIN_BY_CODE:
            raise ValueError("玄空飞星风格需要选择 24 山坐向")
        try:
            period = int(params.get("period"))
        except Exception:
            raise ValueError("玄空飞星风格需要选择元运（1–9 运）")
        if period not in PERIODS:
            raise ValueError("元运必须是 1–9")
        return {"sitting": sitting, "period": period}
    raise ValueError("未知的报告风格")


def style_info(style: str) -> dict:
    return STYLES.get(style or "modern", STYLES["modern"])
