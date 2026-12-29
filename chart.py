"""Draw the per-shift capacity bound from the audited default run."""

from shiftcheck import Counts, total


def capacity_chart(rows: dict[int, Counts], budget: int) -> str:
    overall = total(rows)
    reachable = overall.defects - overall.minimum_misses
    spare = overall.inspected - reachable
    colors = ("#08786B", "#D84E28", "#C7D2D9")
    x0, width, bottom, step = 60, 804, 387, 13
    pitch = width / len(rows)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="454" viewBox="0 0 960 454" role="img" aria-labelledby="title description">',
        f'<title id="title">Even perfect ordering misses {overall.minimum_misses} defective parts</title>',
        f'<desc id="description">{len(rows)} shifts, each with {budget} inspections. '
        f'{reachable} defects fit under the limit, {overall.minimum_misses} exceed it, '
        f'and {spare} inspection slots cannot transfer to other shifts.</desc>',
        '<rect width="960" height="454" rx="16" fill="#F8FAFB"/>',
        '<g font-family="Segoe UI,DejaVu Sans,sans-serif" fill="#142D39">',
    ]

    def text(x, y, value, size=14, weight=400, anchor="start", color="#142D39"):
        svg.append(f'<text x="{x:.1f}" y="{y}" text-anchor="{anchor}" fill="{color}" '
                   f'font-size="{size}" font-weight="{weight}">{value}</text>')

    text(32, 35, "SHIFTCHECK    /    SIMULATED CAPACITY", 13, 700, color="#516B78")
    text(926, 35, f"{overall.defects} defects    /    {overall.inspected} checks", 14, 600, "end")
    text(32, 78, f"Even perfect ordering misses {overall.minimum_misses} defective parts", 29, 700)
    for x, color, label in [
        (33, colors[0], f"{reachable} within the limit"),
        (305, colors[1], f"{overall.minimum_misses} over the limit"),
        (562, colors[2], f"{spare} slots with no defects left"),
    ]:
        svg.append(f'<rect x="{x}" y="101" width="17" height="12" rx="2" fill="{color}"/>')
        text(x + 25, 113, label, 16, 600)

    for level in range(0, 19, 4):
        y = bottom - step * level
        svg.append(f'<path d="M{x0} {y}h{width}" stroke="#DFE6EA"/>')
        text(47, y + 4, level, 12, 500, "end", "#546B78")
    for col, (shift, row) in enumerate(rows.items()):
        x = x0 + (col + 0.5) * pitch
        for i in range(max(row.defects, row.inspected)):
            color = colors[2] if i >= row.defects else colors[1] if i >= row.inspected else colors[0]
            y = bottom - step * (i + 1) + 1.5
            svg.append(f'<rect x="{x - 12:.1f}" y="{y}" width="24" height="10" rx="2" fill="{color}"/>')
        text(x, bottom + 21, shift, 13, 500, "middle")
    y = bottom - budget * step
    svg.append(f'<path d="M{x0} {y}h{width + 8}" stroke="#172E3A" stroke-width="1.6"/>')
    text(883, y + 5, f"K = {budget}", 15, 700)
    text(60, 436, "Shift number", 13, 600, color="#516B78")
    text(927, 436, "One block per defective part or spare slot", 13, 400, "end", "#516B78")
    svg.extend(["</g>", "</svg>"])
    return "\n".join(svg) + "\n"
