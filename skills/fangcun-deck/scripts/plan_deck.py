"""Turn a competition brief into a timed, evidence-aware drawing plan."""
import argparse
import json
from pathlib import Path

# The first field describes the silhouette, not the domain or the color scheme.
LAYOUTS = {
    "整机": [
        ("环绕", "整机穿过缺口环，沿外轮廓引出局部放大窗"),
        ("斜轴", "按装配长轴斜排整机，沿轴线拆出关键部件"),
        ("实景", "把整机放回工作场景，从操作位置引出改动"),
    ],
    "原理": [
        ("剖面", "放大受限界面，叠加初始轮廓和动作弧"),
        ("斜轴", "沿传力或信号方向展开零件，标出前后依赖"),
        ("环绕", "让关键部件居中，沿外圈依次标出触发和响应"),
    ],
    "系统": [
        ("回路", "围绕被控对象画闭环，标注每条线的方向和信号"),
        ("实景", "沿现场空间定位采集点和执行器，画出回传路径"),
        ("剖面", "按接口切开系统层次，用贯穿线标出信息流"),
    ],
    "验证": [
        ("对照", "固定观察角度，对齐基线和改进方案的观察位置"),
        ("时序", "沿时间轴标出触发、观察动作和判定的时刻"),
        ("实景", "把测点落到装置上，标出控制条件和判据"),
    ],
    "边界": [
        ("局部", "放大失效条件涉及的局部，标出仍需验证的部位"),
        ("对照", "用同一视角标出已覆盖条件和待测条件"),
        ("环绕", "以整机轮廓为中心，沿边缘定位适用范围"),
    ],
}

LIMITS = {
    "构想": "画原理示意或实验方案。结论用待验证的问题表达，禁填性能数字。",
    "视频": "只描述可见动作。保留帧序和遮挡，不从画面推断力或成功率。",
    "仿真": "标明模型假设和仿真条件。结果只适用于该模型。",
    "实测": "给出样本、单位和测量条件。比较改进幅度前先核对基线。",
}
DETAIL = {
    "克制": "保留主体、关键引线和方向标记，弱化底纹。",
    "竞赛": "用局部放大、运动轨迹和分组刻线突出动作，避开文字。",
    "强化": "增加剖面、残影与切角光带，沿主体重复细节，装饰可整组隐藏。",
}


def positive(value, label, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} 需要不小于 {minimum} 的整数")
    return value


def field(page, key, index):
    value = page.get(key)
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) > 1:
        raise ValueError(f"第 {index} 页的 {key} 应为单行非空文字")
    return value.strip()


def allocate(seconds, weights):
    """Give each page one second, then use largest remainders (stable ties)."""
    remaining = seconds - len(weights)
    if remaining < 0:
        raise ValueError("扣除预留时间后，每页至少需要一秒")
    total = sum(weights)
    parts = [divmod(remaining * w, total) for w in weights]
    result = [q + 1 for q, _ in parts]
    order = sorted(range(len(parts)), key=lambda i: -parts[i][1])
    for i in order[:seconds - sum(result)]:
        result[i] += 1
    return result


def plan(brief):
    if not isinstance(brief, dict) or set(brief) - {"seconds", "reserve", "detail", "pages"}:
        raise ValueError("顶层仅支持 seconds、reserve、detail、pages")
    seconds = positive(brief.get("seconds"), "seconds")
    reserve = positive(brief.get("reserve", 0), "reserve", 0)
    density = brief.get("detail", "竞赛")
    if not isinstance(density, str) or density not in DETAIL:
        raise ValueError("detail 请选择克制、竞赛或强化")
    pages = brief.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("pages 应为非空数组")
    planned, weights, recent = [], [], []
    for i, page in enumerate(pages, 1):
        if not isinstance(page, dict) or set(page) - {
            "task", "subject", "question", "evidence", "source", "weight"
        }:
            raise ValueError(f"第 {i} 页格式或字段名无效")
        task = field(page, "task", i)
        level = field(page, "evidence", i)
        if task not in LAYOUTS or level not in LIMITS:
            raise ValueError(f"第 {i} 页的 task 或 evidence 不在支持范围")
        source = field(page, "source", i) if level != "构想" or "source" in page else "待取证"
        weights.append(positive(page.get("weight", 1), f"第 {i} 页 weight"))
        # Prefer an unused silhouette, then whichever was seen least recently.
        choices = sorted(LAYOUTS[task], key=lambda pair:
                         recent.index(pair[0]) if pair[0] in recent else -1)
        layout, action = choices[0]
        if layout in recent:
            recent.remove(layout)
        recent.append(layout)
        planned.append(dict(slide=i, task=task, subject=field(page, "subject", i),
                            question=field(page, "question", i), evidence=level,
                            source=source, limit=LIMITS[level], layout=layout,
                            draw=action, alternative=choices[1][1]))
    for page, duration in zip(planned, allocate(seconds - reserve, weights)):
        page["seconds"] = duration
    return dict(seconds=seconds, reserve=reserve, detail=density,
                direction=DETAIL[density], pages=planned)


def render(result):
    lines = [f"总时长 {result['seconds']} 秒，预留 {result['reserve']} 秒。",
             f"{result['detail']}密度。{result['direction']}",
             "问题留在讲稿里。按材料选择构图，先画主体，再安排文字。"]
    for page in result["pages"]:
        lines.extend(["", "第 {slide} 页　{subject}（{seconds} 秒）".format(**page),
                      "评委关心　{question}".format(**page),
                      "首选　{layout}。{draw}".format(**page),
                      "备选　{alternative}".format(**page),
                      "{evidence}　{source}。{limit}".format(**page)])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = plan(json.loads(args.brief.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))


if __name__ == "__main__":
    main()
