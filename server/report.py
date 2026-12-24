"""Render the mobile-friendly HTML report."""
from __future__ import annotations

import html
import time
from typing import Any

SEV_CLASS = {"建议优先": "sev-high", "值得注意": "sev-mid", "可优化": "sev-low"}


def _e(s: Any) -> str:
    return html.escape(str(s or ""), quote=True)


def _mmss(t: Any) -> str:
    try:
        t = max(0, int(round(float(t))))
    except Exception:
        return ""
    return f"{t // 60}:{t % 60:02d}"


def _source_tag(src: str) -> str:
    s = (src or "").strip()
    mapping = {"画面": "tag-pic", "口述": "tag-voice", "画面+口述": "tag-both", "推测": "tag-guess"}
    cls = mapping.get(s, "tag-plain")
    return f'<span class="tag {cls}">{_e(s)}</span>' if s else ""


def _conf_tag(c: str) -> str:
    c = (c or "").strip()
    if not c:
        return ""
    return f'<span class="tag tag-plain">把握：{_e(c)}</span>'


def _evidence_html(job_id: str, evs: list[dict[str, Any]], img: str | None) -> str:
    if not evs and not img:
        return ""
    chips = []
    for ev in evs or []:
        t = ev.get("t")
        note = ev.get("note", "")
        tstr = _mmss(t) if t is not None else ""
        chips.append(
            '<div class="ev-line">'
            + (f'<span class="ts">{tstr}</span>' if tstr else "")
            + f'<span>{_e(note)}</span></div>'
        )
    img_html = ""
    if img:
        img_html = (
            f'<a class="shot" href="/api/jobs/{_e(job_id)}/evidence/{_e(img)}" target="_blank">'
            f'<img loading="lazy" src="/api/jobs/{_e(job_id)}/evidence/{_e(img)}" alt="画面证据"></a>'
        )
    if not chips and not img_html:
        return ""
    return f'<div class="evidence">{img_html}<div class="ev-lines">{"".join(chips)}</div></div>'



_PHASE_ABBR = {"当旺": "旺", "生气": "生", "退气": "退", "死气": "死", "失运": "失"}


def _feixing_block(chart: dict[str, Any]) -> str:
    period_no = (chart.get("period") or {}).get("number")
    phase_cls = {"当旺": "wang", "生气": "sheng", "退气": "tui", "死气": "si", "失运": "shi"}
    cells = []
    for cell in chart.get("grid") or []:
        sp = cell.get("shan_phase") or ""
        xp = cell.get("xiang_phase") or ""
        has_wang = (cell.get("shan") == period_no) or (cell.get("xiang") == period_no)
        marks = ""
        if cell.get("is_sitting"):
            marks += '<span class="fx-mark sit">坐</span>'
        if cell.get("is_facing"):
            marks += '<span class="fx-mark face">向</span>'
        pal = _e(cell.get("palace")) + ("" if cell.get("is_center") else " · " + _e(cell.get("direction")))
        cells.append(
            f'<div class="fx-cell{" has-wang" if has_wang else ""}">'
            f'<div class="fx-top"><span class="fx-pal">{pal}{marks}</span></div>'
            f'<div class="fx-nums">'
            f'<b class="fx-shan {phase_cls.get(sp, "")}">{_e(cell.get("shan"))}</b>'
            f'<span class="fx-yun">{_e(cell.get("yun"))}</span>'
            f'<b class="fx-xiang {phase_cls.get(xp, "")}">{_e(cell.get("xiang"))}</b></div>'
            f'<div class="fx-roles"><span>山·{_e(_PHASE_ABBR.get(sp, ""))}</span><span>运星</span><span>向·{_e(_PHASE_ABBR.get(xp, ""))}</span></div>'
            f'</div>'
        )
    period = chart.get("period") or {}
    meta = " · ".join([
        f'元运：<b>{_e(period.get("label"))}</b>（{_e(period.get("years"))}）',
        f'坐向：<b>{_e(chart.get("sitting"))}</b>',
        f'格局：<b>{_e(chart.get("pattern"))}</b>',
    ])
    meaning = _e(chart.get("pattern_meaning"))
    prison_notes = (chart.get("in_prison") or {}).get("notes") or []
    prison = ("<br>" + "<br>".join(_e(x) for x in prison_notes)) if prison_notes else ""
    count = chart.get("chart_summary") or chart.get("summary") or ""
    return f'''
  <section>
    <div class="sec-head"><h2 class="serif">玄空飞星盘</h2><span class="en">Flying Stars</span><span class="count">{_e(count)}</span></div>
    <div class="chart-card">
      <div class="chart-meta">{meta}</div>
      <div class="fx-grid">{''.join(cells)}</div>
      <div class="fx-legend">每格：左为<b class="c-shan">山星</b> · 中为<span class="c-yun">运星</span> · 右为<b class="c-xiang">向星</b>；旺＝当旺，生＝生气，退＝退气，死＝死气，失＝失运。朱红＝当旺，金色＝生气，灰色＝其余。</div>
      <div class="chart-note"><b>{_e(chart.get("pattern"))}</b>：{meaning}{prison}</div>
      <div class="chart-fine">正向下卦（未计兼向替卦）· 简化旺衰口径：当运为当旺，下一运为生气，上一运为退气，上二至三运为死气，其余为失运；以整栋坐向与建造／大修年份起盘，上下层共用一盘。</div>
    </div>
  </section>'''


def _bazhai_block(chart: dict[str, Any]) -> str:
    cells = []
    for cell in chart.get("grid") or []:
        if cell.get("is_center"):
            cells.append('<div class="bz-cell center">中宫</div>')
            continue
        good = cell.get("luck") == "吉"
        zhai_tag = '<span class="bz-zhai">宅</span>' if cell.get("is_zhai") else ""
        cells.append(
            f'<div class="bz-cell {"good" if good else "bad"}">'
            f'<div class="bz-top"><span class="bz-palace">{_e(cell.get("palace"))} · {_e(cell.get("direction"))}</span>'
            f'<span class="bz-luck">{_e(cell.get("luck"))}</span></div>'
            f'<div class="bz-star">{_e(cell.get("star"))}{zhai_tag}</div>'
            f'<div class="bz-sub">{_e(cell.get("star_alias"))} · {_e(cell.get("element"))} · {_e(cell.get("level"))}</div>'
            f'</div>'
        )
    good_list = " · ".join(
        f"{g.get('star')} {g.get('palace')}（{g.get('direction')}）" for g in (chart.get("auspicious") or [])
    )
    bad_list = " · ".join(
        f"{g.get('star')} {g.get('palace')}（{g.get('direction')}）" for g in (chart.get("inauspicious") or [])
    )
    sitting_short = str(chart.get("sitting") or "").split("（")[0]
    meta = (f'宅卦：<b>{_e(chart.get("zhai_label"))}</b>（{_e(sitting_short)}） · {_e(chart.get("group"))}'
            f' · 大游年歌「{_e(chart.get("song"))}」')
    count = chart.get("chart_summary") or chart.get("summary") or ""
    notes = "以整栋坐山定宅卦，上下层共用同一宅卦；本版未纳入个人命卦（出生年份/性别）。"
    return f'''
  <section>
    <div class="sec-head"><h2 class="serif">八宅排盘</h2><span class="en">Ba Zhai</span><span class="count">{_e(count)}</span></div>
    <div class="chart-card">
      <div class="chart-meta">{meta}</div>
      <div class="bz-grid">{''.join(cells)}</div>
      <div class="chart-key"><b class="c-good">四吉方</b>：{_e(good_list)}<br><b class="c-bad">四凶方</b>：{_e(bad_list)}<br>{_e(notes)}</div>
    </div>
  </section>'''


def _chart_block(report: dict[str, Any]) -> str:
    chart = report.get("chart")
    if not isinstance(chart, dict):
        return ""
    try:
        if chart.get("type") == "bazhai":
            return _bazhai_block(chart)
        if chart.get("type") == "feixing":
            return _feixing_block(chart)
    except Exception:
        return ""
    return ""


def render_report_html(job: dict[str, Any], report: dict[str, Any], transcript: dict[str, Any] | None = None) -> str:
    job_id = job.get("id", "")
    dur = float(job.get("duration") or 0)
    created = job.get("created_at") or time.time()
    date_str = time.strftime("%Y年%m月%d日 %H:%M", time.localtime(created))
    score = report.get("comfort_score", 70)
    try:
        score = int(score)
    except Exception:
        score = 70

    positives = report.get("positives") or []
    issues = report.get("issues") or []
    rooms = report.get("room_notes") or []
    missing = report.get("missing_info") or []
    steps = report.get("next_steps") or []

    pos_html = []
    for i, p in enumerate(positives):
        pos_html.append(
            f"""<article class="card good">
  <div class="card-head"><span class="num">{i+1:02d}</span><h3>{_e(p.get('title'))}</h3></div>
  <div class="meta">{('<span class="room">'+_e(p.get('room'))+'</span>') if p.get('room') else ''}{_source_tag(p.get('source'))}{_conf_tag(p.get('confidence'))}</div>
  <p class="detail">{_e(p.get('detail'))}</p>
  {_evidence_html(job_id, p.get('evidence') or [], p.get('img'))}
</article>"""
        )
    if not pos_html:
        pos_html.append('<p class="muted">这次没有形成足够清晰的亮点，可以下次多拍一些采光好的公共空间。</p>')

    issue_html = []
    for i, it in enumerate(issues):
        sev = it.get("severity", "可优化")
        cls = SEV_CLASS.get(sev, "sev-low")
        issue_html.append(
            f"""<article class="card issue">
  <div class="card-head"><span class="num">{i+1:02d}</span><h3>{_e(it.get('title'))}</h3></div>
  <div class="meta"><span class="sev {cls}">{_e(sev)}</span>{('<span class="room">'+_e(it.get('room'))+'</span>') if it.get('room') else ''}{('<span class="tag tag-plain">'+_e(it.get('basis'))+'</span>') if it.get('basis') else ''}{_source_tag(it.get('source'))}{_conf_tag(it.get('confidence'))}</div>
  <p class="detail">{_e(it.get('detail'))}</p>
  {_evidence_html(job_id, it.get('evidence') or [], it.get('img'))}
  <div class="advice"><div class="advice-label">可以这样调</div><p>{_e(it.get('suggestion'))}</p></div>
</article>"""
        )
    if not issue_html:
        issue_html.append('<p class="muted">没有发现需要特别留意的点。</p>')

    room_html = "".join(
        f'<div class="room-item"><div class="room-name">{_e(r.get("room") or "其他")}</div><div class="room-note">{_e(r.get("note"))}</div></div>'
        for r in rooms if r.get("note")
    )

    missing_html = "".join(f"<li>{_e(x)}</li>" for x in missing)
    steps_html = "".join(f"<li>{_e(x)}</li>" for x in steps)

    transcript_html = ""
    if transcript and transcript.get("segments"):
        rows = "".join(
            f'<div class="tr-row"><span class="ts">{_mmss(s.get("start"))}</span><span>{_e(s.get("text"))}</span></div>'
            for s in transcript["segments"]
        )
        transcript_html = f"""<details class="fold"><summary>查看语音转写原文（{len(transcript['segments'])} 段）</summary><div class="tr-list">{rows}</div></details>"""
    elif transcript is not None:
        transcript_html = '<details class="fold"><summary>语音转写</summary><div class="tr-list"><p class="muted">没有识别到清晰的语音内容。</p></div></details>'

    title = report.get("title") or "陪你看宅报告"
    score_note = report.get("score_note") or ""
    dur_txt = f"{int(dur // 60)} 分 {int(round(dur % 60)):02d} 秒" if dur >= 60 else f"{int(round(dur))} 秒"
    style = report.get("style") or job.get("style") or "modern"
    style_label = report.get("style_label") or job.get("style_label") or {"modern": "现代派", "bazhai": "八宅", "feixing": "玄空飞星"}.get(style, "现代派")
    style_long = report.get("style_long") or job.get("style_long") or ""
    chart = report.get("chart") if isinstance(report.get("chart"), dict) else None
    chart_summary = (chart or {}).get("chart_summary") or ""
    if style == "modern":
        style_desc = f"{style_label} · {style_long or '形势派 + 现代居住常识'}"
    else:
        style_desc = f"{style_label} · {chart_summary or style_long}"
    score_label = report.get("score_label") or {"modern": "居住舒适度参考分", "bazhai": "宅卦契合参考分", "feixing": "星盘格局参考分"}.get(style, "居住舒适度参考分")
    score_short = report.get("score_short") or {"modern": "舒适度参考", "bazhai": "宅卦契合", "feixing": "星盘参考"}.get(style, "舒适度参考")
    score_fallback = {
        "modern": "综合采光、通风、动线、格局、整洁与安全给出，不是吉凶打分。",
        "bazhai": "综合宅卦四吉四凶与实际功能布局的契合度，以及采光、通风、动线等居住因素，不是吉凶打分。",
        "feixing": "综合盘面旺星落宫与实际功能、采光、通风、动线的匹配度，不是命运预测。",
    }.get(style, "不是吉凶打分。")
    chart_html = _chart_block(report)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light">
<title>{_e(title)} · AI 陪你看宅</title>
<style>
  :root {{
    --paper:#f6efe2; --paper2:#fbf7ee; --ink:#2a241d; --ink2:#5d5246; --line:#e4d8c3;
    --red:#b8432a; --red-soft:#f6e2da; --jade:#3f7259; --jade-soft:#e2efe7;
    --gold:#a77d3f; --gold-soft:#f3e8d4; --blue:#3d5f7a; --blue-soft:#e3edf4;
  }}
  * {{ box-sizing:border-box; -webkit-tap-highlight-color:transparent; }}
  html,body {{ margin:0; padding:0; background:var(--paper); color:var(--ink); }}
  body {{
    font-family:-apple-system,"HarmonyOS Sans SC","PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif;
    font-size:15px; line-height:1.7; letter-spacing:.01em;
    background-image:radial-gradient(circle at 12% 0%, rgba(255,255,255,.9), transparent 42%), radial-gradient(circle at 100% 18%, rgba(214,190,150,.28), transparent 38%);
    background-attachment:fixed; padding-bottom:36px;
  }}
  .wrap {{ max-width:720px; margin:0 auto; padding:22px 16px 0; }}
  .serif {{ font-family:"Noto Serif CJK SC","Source Han Serif SC","Songti SC","STSong",serif; }}
  /* header */
  .hero {{ position:relative; padding:8px 4px 18px; border-bottom:1px solid var(--line); }}
  .brandline {{ display:flex; align-items:center; gap:8px; color:var(--red); font-size:12px; letter-spacing:.18em; font-weight:600; }}
  .brandline::before {{ content:""; width:22px; height:1.5px; background:var(--red); display:inline-block; }}
  h1.title {{ font-size:27px; line-height:1.3; margin:12px 0 8px; font-weight:700; }}
  .submeta {{ color:var(--ink2); font-size:12.5px; }}
  .score-row {{ display:flex; align-items:center; gap:16px; margin-top:18px; }}
  .ring {{ width:88px; height:88px; border-radius:50%; flex:none; display:grid; place-items:center; position:relative;
    background:conic-gradient(var(--red) calc({score} * 1%), #e9dcc6 0); }}
  .ring::before {{ content:""; position:absolute; inset:6px; border-radius:50%; background:var(--paper2); }}
  .ring-in {{ position:relative; text-align:center; line-height:1.1; }}
  .ring-in b {{ font-size:26px; font-family:Georgia,"Times New Roman",serif; color:var(--ink); }}
  .ring-in span {{ display:block; font-size:10px; color:var(--ink2); margin-top:2px; letter-spacing:.08em; }}
  .score-text {{ min-width:0; }}
  .score-text .lab {{ font-weight:700; font-size:15px; }}
  .score-text p {{ margin:4px 0 0; color:var(--ink2); font-size:13px; line-height:1.55; }}
  .summary {{ margin-top:16px; background:var(--paper2); border:1px solid var(--line); border-radius:14px; padding:14px 16px; font-size:15px; line-height:1.8; }}
  /* chart */
  .chart-card {{ background:var(--paper2); border:1px solid var(--line); border-radius:14px; padding:13px 12px 12px; }}
  .chart-meta {{ font-size:12.5px; color:var(--ink2); line-height:1.65; margin:0 2px 10px; }}
  .chart-meta b {{ color:var(--ink); font-weight:700; }}
  .bz-grid, .fx-grid {{ display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:6px; }}
  .bz-cell, .fx-cell {{ min-width:0; }}
  .bz-cell {{ border-radius:10px; padding:8px 8px 7px; border:1px solid var(--line); background:#f1eadc; min-height:84px; display:flex; flex-direction:column; }}
  .bz-cell.good {{ background:#e8f1e8; border-color:#c4d9c8; }}
  .bz-cell.bad {{ background:#f7e8e1; border-color:#e6c4b6; }}
  .bz-cell.center {{ align-items:center; justify-content:center; color:var(--ink2); font-size:12px; letter-spacing:.1em; }}
  .bz-top {{ display:flex; justify-content:space-between; align-items:center; font-size:10.5px; color:var(--ink2); }}
  .bz-palace {{ font-weight:600; }}
  .bz-luck {{ font-size:10px; }}
  .bz-cell.good .bz-luck {{ color:#2f5a42; }}
  .bz-cell.bad .bz-luck {{ color:#9a3f27; }}
  .bz-star {{ font-family:"Noto Serif CJK SC","Songti SC",serif; font-size:19px; font-weight:700; margin-top:4px; line-height:1.25; }}
  .bz-cell.good .bz-star {{ color:#2f5a42; }}
  .bz-cell.bad .bz-star {{ color:#9a3f27; }}
  .bz-sub {{ font-size:10.5px; color:var(--ink2); margin-top:3px; line-height:1.45; }}
  .bz-zhai {{ display:inline-block; vertical-align:2px; margin-left:5px; font-family:sans-serif; font-size:9.5px; font-weight:600; background:#3f7259; color:#fff; border-radius:4px; padding:0 4px; line-height:15px; }}
  .chart-key, .fx-legend, .chart-fine {{ font-size:11.5px; color:var(--ink2); line-height:1.7; margin-top:10px; }}
  .chart-fine {{ font-size:10.5px; margin-top:6px; color:#8a7c68; }}
  .chart-note {{ font-size:12.5px; color:var(--ink2); line-height:1.65; margin-top:8px; }}
  .chart-note b {{ color:var(--ink); }}
  .c-good, .c-shan {{ color:#2f5a42; }}
  .c-bad, .c-xiang {{ color:#9a3f27; }}
  .c-yun {{ color:#8a7c68; }}
  .fx-cell {{ border-radius:10px; padding:7px 7px 5px; border:1px solid var(--line); background:#f4eedf; min-height:92px; display:flex; flex-direction:column; justify-content:space-between; overflow:hidden; }}
  .fx-cell.has-wang {{ background:#fbf2e3; border-color:#dfc38d; box-shadow:inset 0 0 0 1px rgba(168,125,63,.18); }}
  .fx-top {{ display:flex; justify-content:space-between; align-items:center; gap:2px; font-size:10.5px; color:var(--ink2); white-space:nowrap; }}
  .fx-pal {{ font-weight:600; overflow:hidden; text-overflow:ellipsis; }}
  .fx-phase {{ font-size:9.5px; }}
  .fx-phase.wang {{ color:var(--red); font-weight:700; }}
  .fx-phase.sheng {{ color:#a77d3f; font-weight:600; }}
  .fx-mark {{ display:inline-block; font-size:9px; border-radius:3px; padding:0 3px; line-height:14px; margin-left:3px; color:#fff; font-weight:600; }}
  .fx-mark.sit {{ background:#3f7259; }}
  .fx-mark.face {{ background:#b8432a; }}
  .fx-nums {{ display:flex; align-items:baseline; justify-content:space-between; margin:3px 1px 1px; }}
  .fx-nums b {{ font-family:Georgia,"Times New Roman",serif; font-size:21px; line-height:1.1; font-weight:700; }}
  .fx-yun {{ font-family:Georgia,"Times New Roman",serif; font-size:13px; color:#96856e; }}
  .fx-nums .fx-shan {{ color:#2f5a42; }}
  .fx-nums .fx-xiang {{ color:#9a3f27; }}
  .fx-nums .wang {{ color:var(--red) !important; }}
  .fx-nums .sheng {{ color:#b07f3a !important; }}
  .fx-nums .tui, .fx-nums .si, .fx-nums .shi {{ color:#8f8474 !important; opacity:.78; }}
  .fx-roles {{ display:flex; justify-content:space-between; gap:2px; font-size:9px; color:var(--ink2); line-height:1.35; white-space:nowrap; }}
  .fx-roles span {{ overflow:hidden; text-overflow:ellipsis; }}
  /* section */
  section {{ margin-top:26px; }}
  .sec-head {{ display:flex; align-items:baseline; gap:10px; margin:0 2px 12px; }}
  .sec-head h2 {{ font-size:20px; margin:0; font-weight:700; }}
  .sec-head .en {{ font-size:10.5px; color:var(--gold); letter-spacing:.2em; text-transform:uppercase; font-weight:600; }}
  .sec-head .count {{ margin-left:auto; font-size:12px; color:var(--ink2); background:#efe4d1; padding:1px 9px; border-radius:99px; }}
  /* cards */
  .card {{ background:var(--paper2); border:1px solid var(--line); border-radius:14px; padding:14px 15px 13px; margin-bottom:12px; position:relative; overflow:hidden; }}
  .card::before {{ content:""; position:absolute; left:0; top:14px; bottom:14px; width:3px; border-radius:0 3px 3px 0; background:var(--jade); }}
  .card.issue::before {{ background:var(--red); }}
  .card.issue.sev-mid::before {{ background:var(--gold); }}
  .card.issue.sev-low::before {{ background:#9a8f7e; }}
  .card-head {{ display:flex; gap:8px; align-items:baseline; }}
  .num {{ font-family:Georgia,serif; color:var(--gold); font-size:12px; flex:none; letter-spacing:.05em; }}
  .card h3 {{ margin:0; font-size:17px; font-weight:700; line-height:1.4; }}
  .meta {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:7px; }}
  .room {{ font-size:11.5px; background:#efe4d1; color:var(--ink2); padding:1px 8px; border-radius:6px; }}
  .tag {{ font-size:11px; padding:1px 8px; border-radius:99px; border:1px solid transparent; }}
  .tag-pic {{ background:var(--blue-soft); color:var(--blue); }}
  .tag-voice {{ background:var(--gold-soft); color:var(--gold); }}
  .tag-both {{ background:var(--jade-soft); color:var(--jade); }}
  .tag-guess {{ background:#eee9df; color:#8a7f70; border:1px dashed #c8bda9; }}
  .tag-plain {{ background:#f1eadc; color:var(--ink2); }}
  .sev {{ font-size:11px; padding:1px 9px; border-radius:99px; font-weight:600; }}
  .sev-high {{ background:var(--red); color:#fff; }}
  .sev-mid {{ background:#f0dcae; color:#6c4a12; }}
  .sev-low {{ background:#e9e1d3; color:#6d6253; }}
  .detail {{ margin:9px 0 0; font-size:14.5px; }}
  .evidence {{ display:flex; gap:10px; margin-top:11px; align-items:flex-start; }}
  .shot {{ flex:none; width:108px; height:78px; border-radius:9px; overflow:hidden; border:1px solid var(--line); background:#e9dfcd; display:block; }}
  .shot img {{ width:100%; height:100%; object-fit:cover; display:block; }}
  .ev-lines {{ min-width:0; flex:1; display:flex; flex-direction:column; gap:4px; }}
  .ev-line {{ font-size:12.5px; color:var(--ink2); line-height:1.5; display:flex; gap:6px; }}
  .ts {{ flex:none; font-family:Georgia,"Times New Roman",serif; font-size:11.5px; color:var(--red); background:var(--red-soft); border-radius:5px; padding:0 5px; height:19px; line-height:19px; }}
  .advice {{ margin-top:12px; background:#f4ecdc; border-radius:10px; padding:9px 12px 10px; }}
  .advice-label {{ font-size:11px; font-weight:700; letter-spacing:.12em; color:var(--red); margin-bottom:2px; }}
  .advice p {{ margin:0; font-size:14px; line-height:1.7; }}
  .muted {{ color:var(--ink2); font-size:13.5px; }}
  /* rooms */
  .rooms {{ display:grid; grid-template-columns:1fr; gap:8px; }}
  .room-item {{ background:var(--paper2); border:1px solid var(--line); border-radius:12px; padding:10px 13px; display:flex; gap:12px; align-items:flex-start; }}
  .room-name {{ flex:none; font-weight:700; font-size:13.5px; color:var(--jade); min-width:44px; padding-top:1px; }}
  .room-note {{ font-size:13.5px; line-height:1.65; }}
  /* lists */
  .panel {{ background:var(--paper2); border:1px solid var(--line); border-radius:14px; padding:12px 16px 12px; }}
  .panel ul {{ margin:0; padding:0; list-style:none; }}
  .panel li {{ position:relative; padding:6px 0 6px 16px; font-size:14px; line-height:1.65; border-bottom:1px dashed var(--line); }}
  .panel li:last-child {{ border-bottom:0; }}
  .panel li::before {{ content:""; position:absolute; left:2px; top:15px; width:5px; height:5px; border-radius:50%; background:var(--gold); }}
  /* transcript */
  details.fold {{ margin-top:12px; background:var(--paper2); border:1px solid var(--line); border-radius:12px; padding:0 14px; }}
  details.fold summary {{ cursor:pointer; padding:11px 0; font-size:13.5px; color:var(--ink2); font-weight:600; }}
  .tr-list {{ border-top:1px solid var(--line); padding:8px 0 4px; max-height:340px; overflow:auto; }}
  .tr-row {{ display:flex; gap:8px; font-size:13px; padding:4px 0; line-height:1.6; }}
  /* footer */
  .disclaimer {{ margin-top:26px; padding:13px 15px; border-radius:12px; background:#efe6d6; color:var(--ink2); font-size:12px; line-height:1.7; }}
  .foot {{ text-align:center; color:#9b8d79; font-size:11px; letter-spacing:.08em; margin-top:20px; line-height:1.9; }}
  .seal {{ display:inline-block; border:1px solid #c9b089; color:#a77d3f; border-radius:5px; padding:1px 6px; font-size:10.5px; letter-spacing:.12em; margin-right:6px; }}
  @media (min-width:560px) {{ .rooms {{ grid-template-columns:1fr 1fr; }} h1.title {{ font-size:31px; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div class="brandline">AI 陪你看宅 · 看宅报告</div>
    <h1 class="title serif">{_e(title)}</h1>
    <div class="submeta">{_e(date_str)} · 走拍时长 {dur_txt} · {_e(style_desc)}</div>
    <div class="score-row">
      <div class="ring"><div class="ring-in"><b>{score}</b><span>{_e(score_short)}</span></div></div>
      <div class="score-text"><div class="lab">{_e(score_label)}</div><p>{_e(score_note) or _e(score_fallback)}</p></div>
    </div>
    <div class="summary">{_e(report.get('summary'))}</div>
  </div>
{chart_html}

  <section>
    <div class="sec-head"><h2 class="serif">先看好的地方</h2><span class="en">Highlights</span><span class="count">{len(positives)} 条</span></div>
    {''.join(pos_html)}
  </section>

  <section>
    <div class="sec-head"><h2 class="serif">可以留意的地方</h2><span class="en">To Notice</span><span class="count">{len(issues)} 条</span></div>
    {''.join(issue_html)}
  </section>

  {('<section><div class="sec-head"><h2 class="serif">房间笔记</h2><span class="en">Room Notes</span></div><div class="rooms">' + room_html + '</div></section>') if room_html else ''}

  {('<section><div class="sec-head"><h2 class="serif">下次可以补看</h2><span class="en">Next Time</span></div><div class="panel"><ul>' + missing_html + '</ul></div></section>') if missing_html else ''}

  {('<section><div class="sec-head"><h2 class="serif">今天就能做的小事</h2><span class="en">Small Steps</span></div><div class="panel"><ul>' + steps_html + '</ul></div></section>') if steps_html else ''}

  {('<section>' + transcript_html + '</section>') if transcript_html else ''}

  <div class="disclaimer"><span class="seal">说明</span>{_e(report.get('disclaimer'))}</div>
  <div class="foot">AI 陪你看宅 · {_e(style_label)}风格 · 模型 deepseek-v4.1-flash<br>本页由本机服务生成，视频与语音只保存在你的电脑上</div>
</div>
</body>
</html>"""
