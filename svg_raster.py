# -*- coding: utf-8 -*-
"""轻量 SVG 光栅化，专给 Authing 图形验证码用（150x50，纯 <path> 矢量字形）。

为什么需要它：
    站点 `/api/v2/security/captcha` 返回的是 **SVG**（不是 PNG），而且字形是
    一段段 `<path d="...">` 轮廓，没有 <text>，所以既不能直接读文字，也不能
    直接喂 ddddocr。这里把 path 自己光栅化：

      1. 解析 M/L/H/V/C/S/Q/T/Z（含相对指令），贝塞尔按固定步长折线化；
      2. 每个 `<path>` 的多个子路径合起来按 **非零环绕** 规则填充
         （字的镂空靠子路径反向实现，偶数规则会把洞涂黑）；
      3. 4x 超采样后取均值降采样，得到抗锯齿灰度图——比直接 1x 二值化干净，
         ddddocr 识别率明显更高。

不需要 cairo / cairosvg 之类的原生依赖，只要 numpy + Pillow。
"""
import io
import re

import numpy as np


def _tokens(d):
    """把 path 的 d 属性拆成 [(命令, [数字...]), ...]。"""
    out = []
    for m in re.finditer(r'([MmLlHhVvCcSsQqTtAaZz])|(-?\d*\.?\d+(?:[eE][-+]?\d+)?)', d):
        if m.group(1):
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(float(m.group(2)))
    return out


def _flatten_quad(p0, p1, p2, steps):
    t = np.linspace(0, 1, steps)[:, None]
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2


def _flatten_cubic(p0, p1, p2, p3, steps):
    t = np.linspace(0, 1, steps)[:, None]
    return ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1
            + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3)


def _reflect(prev, cur):
    return 2 * cur - prev


def _subpaths(d, steps=10):
    """把 d 拆成若干闭合多边形（每项 Nx2 ndarray）。"""
    polys = []
    cur = np.zeros(2)
    start = np.zeros(2)
    last_ctrl = None
    pts = []

    def flush():
        if len(pts) > 2:
            polys.append(np.array(pts, dtype=float))
        del pts[:]

    toks = _tokens(d)
    i = 0
    while i < len(toks):
        cmd, nums = toks[i]
        i += 1
        rel = cmd.islower()
        c = cmd.upper()
        if c == 'Z':
            if len(pts) > 2:
                pts.append(pts[0])
            flush()
            cur = start.copy()
            last_ctrl = None
            continue
        j = 0
        first = True
        while j < len(nums):
            if c == 'M':
                x, y = nums[j], nums[j + 1]
                j += 2
                p = cur + (x, y) if rel else np.array([x, y])
                if first:
                    flush()
                    start = p.copy()
                    first = False
                pts.append(tuple(p))
                cur = p
                last_ctrl = None
            elif c == 'L':
                x, y = nums[j], nums[j + 1]
                j += 2
                p = cur + (x, y) if rel else np.array([x, y])
                pts.append(tuple(p))
                cur = p
                last_ctrl = None
            elif c == 'H':
                x = nums[j]
                j += 1
                p = cur + (x, 0) if rel else np.array([x, cur[1]])
                pts.append(tuple(p))
                cur = p
                last_ctrl = None
            elif c == 'V':
                y = nums[j]
                j += 1
                p = cur + (0, y) if rel else np.array([cur[0], y])
                pts.append(tuple(p))
                cur = p
                last_ctrl = None
            elif c == 'C':
                x1, y1, x2, y2, x, y = nums[j:j + 6]
                j += 6
                p1 = cur + (x1, y1) if rel else np.array([x1, y1])
                p2 = cur + (x2, y2) if rel else np.array([x2, y2])
                p3 = cur + (x, y) if rel else np.array([x, y])
                for q in _flatten_cubic(cur, p1, p2, p3, steps)[1:]:
                    pts.append(tuple(q))
                cur, last_ctrl = p3, p2
            elif c == 'S':
                x2, y2, x, y = nums[j:j + 4]
                j += 4
                p2 = cur + (x2, y2) if rel else np.array([x2, y2])
                p3 = cur + (x, y) if rel else np.array([x, y])
                p1 = _reflect(last_ctrl, cur) if last_ctrl is not None else cur
                for q in _flatten_cubic(cur, p1, p2, p3, steps)[1:]:
                    pts.append(tuple(q))
                cur, last_ctrl = p3, p2
            elif c == 'Q':
                x1, y1, x, y = nums[j:j + 4]
                j += 4
                p1 = cur + (x1, y1) if rel else np.array([x1, y1])
                p2 = cur + (x, y) if rel else np.array([x, y])
                for q in _flatten_quad(cur, p1, p2, steps)[1:]:
                    pts.append(tuple(q))
                cur, last_ctrl = p2, p1
            elif c == 'T':
                x, y = nums[j], nums[j + 1]
                j += 2
                p2 = cur + (x, y) if rel else np.array([x, y])
                p1 = _reflect(last_ctrl, cur) if last_ctrl is not None else cur
                for q in _flatten_quad(cur, p1, p2, steps)[1:]:
                    pts.append(tuple(q))
                cur, last_ctrl = p2, p1
            else:                      # A 及未支持指令：整组跳过，别把坐标吃错
                j = len(nums)
    flush()
    return polys


def _winding(polys, xs, ys):
    """非零环绕填充：返回布尔掩码（True = 在字形内部）。"""
    w = np.zeros(xs.shape, dtype=np.int16)
    for poly in polys:
        if len(poly) < 3:
            continue
        p = poly if np.allclose(poly[0], poly[-1]) else np.vstack([poly, poly[:1]])
        x1, y1 = p[:-1, 0][:, None, None], p[:-1, 1][:, None, None]
        x2, y2 = p[1:, 0][:, None, None], p[1:, 1][:, None, None]
        yc, xc = ys[None, :, :], xs[None, :, :]
        up = (y1 <= yc) & (yc < y2)        # 屏幕坐标 y 向下
        down = (y2 <= yc) & (yc < y1)
        with np.errstate(divide='ignore', invalid='ignore'):
            xint = x1 + (yc - y1) * (x2 - x1) / (y2 - y1)
        left = xc < xint
        w += (up & left).sum(axis=0)
        w -= (down & left).sum(axis=0)
    return w != 0


def svg_to_gray(svg, width=None, height=None, scale=4, steps=10):
    """SVG 图形码 -> np.uint8 灰度图（白底黑字，已抗锯齿）。"""
    if isinstance(svg, (bytes, bytearray)):
        svg = svg.decode('utf-8', 'ignore')
    m = re.search(r'width="(\d+(?:\.\d+)?)"[^>]*height="(\d+(?:\.\d+)?)"', svg or '')
    if m:
        width = width or int(float(m.group(1)))
        height = height or int(float(m.group(2)))
    width, height = width or 150, height or 50

    W, H = width * scale, height * scale
    xs, ys = np.meshgrid((np.arange(W) + 0.5) / scale, (np.arange(H) + 0.5) / scale)

    cov = np.zeros((H, W), dtype=bool)
    for attrs in re.findall(r'<path([^>]*)>', svg):
        fill = re.search(r'fill="([^"]+)"', attrs)
        if fill and fill.group(1).strip().lower() == 'none':
            continue                       # 装饰用的斜线只描边，不填充
        d = re.search(r'\sd="([^"]+)"', attrs)
        if not d:
            continue
        polys = _subpaths(d.group(1), steps=steps)
        if polys:
            cov |= _winding(polys, xs, ys)
    a = cov.reshape(height, scale, width, scale).mean(axis=(1, 3))
    return (255 * (1 - a)).astype(np.uint8)


def svg_to_png(svg, **kw):
    """SVG 图形码 -> PNG bytes（给 ddddocr 用）。"""
    from PIL import Image
    gray = svg_to_gray(svg, **kw)
    buf = io.BytesIO()
    Image.fromarray(gray).convert('RGB').save(buf, format='PNG')
    return buf.getvalue()
