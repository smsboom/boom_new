# -*- coding: utf-8 -*-
"""通用滑块验证码求解

适用于"拖动拼图对准缺口"类验证码(阿里云/腾讯fcaptcha/极验等)。
核心: cv2 缺口检测 + 拟人轨迹 + 拖动 + 失败重试。

依赖 cv2/numpy, 用容错 import: 没装也能 import 本模块(不影响其他站点),
调用 solve_slider 时才检查依赖。

用法:
    from captcha import solve_slider
    ok = solve_slider(tab,
                      bg_sel='#aliyunCaptcha-img',        # 背景图选择器
                      handle_sel='.slider-move',          # 滑块按钮选择器
                      captcha_sel='.aliyun-captcha')      # 验证码容器(判定通过+刷新)
"""
import os, re, time, base64, random

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

DEBUG_DIR = 'captcha_debug'
DEFAULT_ATTEMPTS = 5


# ---------- 图像 ----------

def decode_img(s):
    """解码 data: URL 或 http(s) URL 为 cv2 图像(BGRA)"""
    if s.startswith('data:'):
        _, data = s.split(',', 1)
        raw = base64.b64decode(data)
    else:
        import urllib.request
        req = urllib.request.Request(s, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read()
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)


def detect_gap(bg_img, piece_img):
    """缺口定位, 返回 (缺口左边缘x, 拼图形状左偏移x), 均为原生像素.
    主用 alpha 掩码 CCORR_NORMED（实测置信度 0.9+，稳），
    置信度过低时回退 Canny 边缘形状匹配。"""
    bgr = cv2.cvtColor(bg_img, cv2.COLOR_BGRA2BGR) if bg_img.ndim == 3 and bg_img.shape[2] == 4 else bg_img
    alpha = piece_img[:, :, 3]
    x0, y0, x1, y1 = 0, 0, piece_img.shape[1] - 1, piece_img.shape[0] - 1
    # 有些站点的拼图素材是长条 sprite，真正拼图块只占其中一小块；
    # 取最大不透明轮廓的包围盒，避免把整条透明区域当模板。
    solid = (alpha > 128).astype(np.uint8)
    cnts = cv2.findContours(solid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    if cnts:
        c = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(c) > 100:
            bx, by, bw, bh = cv2.boundingRect(c)
            x0, y0, x1, y1 = bx, by, bx + bw - 1, by + bh - 1
    tpl = cv2.cvtColor(piece_img[y0:y1 + 1, x0:x1 + 1], cv2.COLOR_BGRA2BGR)
    mask = (alpha[y0:y1 + 1, x0:x1 + 1] > 128).astype(np.uint8) * 255
    # 主方法：alpha 掩码 CCORR_NORMED
    try:
        res = cv2.matchTemplate(bgr, tpl, cv2.TM_CCORR_NORMED, mask=mask)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score >= 0.5:
            return int(loc[0]), int(x0)
    except Exception:
        pass
    # 回退：Canny 边缘形状匹配
    tpl_edge = cv2.bitwise_and(cv2.Canny(tpl, 100, 200), cv2.Canny(tpl, 100, 200), mask=mask)
    res = cv2.matchTemplate(cv2.Canny(bgr, 100, 200), tpl_edge, cv2.TM_CCOEFF_NORMED)
    _, _, _, ml = cv2.minMaxLoc(res)
    return int(ml[0]), int(x0)


# ---------- 轨迹 ----------

def _ease_out_expo(t):
    return 1 if t == 1 else 1 - pow(2, -10 * t)


def gen_trajectory(distance):
    """拟人拖动轨迹 -> [(dx, dy, duration_sec), ...], 总 dx = distance.
    ease_out_expo 主干 + 每步随机时间 + 收尾过冲回拉抖动."""
    if distance <= 0:
        return [(0, 0, 0.05)]
    count = 30 + int(distance / 2)
    t = random.randint(50, 100)
    _x, abs_track = 0, []
    for i in range(count):
        x = round(_ease_out_expo(i / count) * distance)
        t += random.randint(10, 20)
        if x != _x:
            abs_track.append((x, t))
            _x = x
    pts, prev_x, prev_t = [], 0, 0
    for x, tt in abs_track:
        pts.append((x - prev_x, 0, max((tt - prev_t) / 1000.0, 0.005)))
        prev_x, prev_t = x, tt
    for dx in (5, 2, 3):                        # 过冲
        pts.append((dx, round(random.uniform(1, 3)), 0.1))
    pts.append((0, 0, 0.1))                     # 停顿
    for dx in (-3, -2, -5):                     # 回拉
        pts.append((dx, round(random.uniform(1, 3)), 0.1))
    return pts


# ---------- 内部: DOM 操作 ----------

def _save_debug(tab, tag, bg=None, piece=None):
    """保存调试截图(背景/拼图/全屏)到 DEBUG_DIR"""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        if bg is not None:
            cv2.imwrite(os.path.join(DEBUG_DIR, f'{tag}_bg.png'), bg)
        if piece is not None:
            cv2.imwrite(os.path.join(DEBUG_DIR, f'{tag}_piece.png'), piece)
        tab.get_screenshot(path=DEBUG_DIR, name=f'{tag}_screen.png', full_page=False)
    except Exception:
        pass


def _find_piece(tab):
    """全页搜索拼图块: 窄条(宽30~80,高>80) + alpha透明率>40%(sprite风格).
    用透明率排除关闭按钮/X图标等不透明小图."""
    for im in tab.eles('tag:img'):
        s = im.attr('src') or ''
        if not (s.startswith('data:') or s.startswith('http')):
            continue
        try:
            cand = decode_img(s)
        except Exception:
            continue
        if cand is None or cand.ndim < 3 or cand.shape[2] != 4:
            continue
        h, w = cand.shape[0], cand.shape[1]
        if 30 <= w <= 80 and h > 80 and float(np.mean(cand[:, :, 3] < 10)) > 0.4:
            return cand
    return None


def _find_handle(tab, handle_sel):
    """找滑块按钮. 单个直接取; 多个候选按宽约40筛"""
    el = tab.ele(f'css={handle_sel}', timeout=3)
    if el:
        return el
    for e in tab.eles(f'css={handle_sel}'):
        try:
            sz = e.rect.size
            if sz and 30 < sz[0] < 50:
                return e
        except Exception:
            continue
    return None


def _refresh(tab, captcha_sel):
    """点击刷新按钮换一张验证码"""
    for sel in (f'css={captcha_sel} [class*=refresh]',
                f'css={captcha_sel} [class*=Refresh]',
                f'css={captcha_sel} [class*=Refresh]',
                f'css={captcha_sel} img[class*=refresh]'):
        try:
            e = tab.ele(sel, timeout=1)
            if e:
                e.click(by_js=True)
                time.sleep(1.5)
                return True
        except Exception:
            continue
    return False


def _passed(tab, captcha_sel, success_text, btn_text):
    """通用判定通过(连查5次避免假阳性). 任一即成功:
      - 验证码容器消失
      - 容器出现 success/binding class
      - 页面出现成功文字
      - 触发按钮进入倒计时"""
    for _ in range(5):
        time.sleep(1.0)
        still = False
        cls = ''
        try:
            cap = tab.ele(f'css={captcha_sel}', timeout=0.5)
            if cap:
                still = bool(cap.states.is_displayed)
                cls = cap.attr('class') or ''
        except Exception:
            still = False
        success_cls = any(k in cls.lower() for k in ('success', 'binding', 'hidden'))
        success_txt = False
        try:
            for kw in success_text:
                if tab.ele(f'text:{kw}', timeout=0.3):
                    success_txt = True
                    break
        except Exception:
            pass
        txt = ''
        try:
            b = tab.ele(f'text={btn_text}', timeout=0.5)
            txt = b.text if b else ''
        except Exception:
            pass
        countdown = bool(re.search(r'\d', txt or ''))
        if (not still) or countdown or success_cls or success_txt:
            return True
    return False


def _do_drag(tab, handle, distance, handle_sel=None):
    """执行一次拟人拖动。handle 引用可能因弹窗重渲染失效（NoRectError），
    带 handle_sel 时移动/按住失败会等 0.8s 重新查找元素，最多重试 3 次。"""
    ac = tab.actions
    moved = False
    for _ in range(3):
        try:
            ac.move_to(handle)
            ac.hold(handle)
            moved = True
            break
        except Exception:
            if not handle_sel:
                return False
            time.sleep(0.8)
            handle = _find_handle(tab, handle_sel)
            if not handle:
                return False
    if not moved:
        return False
    time.sleep(random.uniform(0.1, 0.2))
    for dx, dy, dur in gen_trajectory(distance):
        ac.move(dx, dy, duration=dur)
    time.sleep(0.15)
    ac.release()
    return True


# ---------- 通用入口 ----------

def solve_slider(tab, *, bg_sel, handle_sel, captcha_sel,
                 display_w=300, attempts=DEFAULT_ATTEMPTS,
                 success_text=('验证成功', '成功'), btn_text='获取验证码',
                 bias=-4, jitter=4):
    """通用滑块求解. 前提: 滑块弹窗已弹出. 返回 True=通过 / False=失败.

    参数:
        bg_sel       背景图(带缺口)的 CSS 选择器
        handle_sel   滑块按钮的 CSS 选择器
        captcha_sel  验证码容器选择器(用于判定通过 + 刷新)
        display_w    背景图显示宽度(像素), 用于原生坐标→显示坐标换算
        attempts     失败重试次数
        success_text 判定通过的成功文字关键词(元组)
        btn_text     触发验证码的按钮文本(用于检测倒计时)
        bias         拖动距离经验偏移(边缘匹配偶有系统偏差)
        jitter       拖动距离随机抖动范围(±)
    """
    if not HAS_CV2:
        raise RuntimeError('缺少 cv2/numpy 依赖, 请 pip install opencv-python numpy')
    for attempt in range(1, attempts + 1):
        bg_el = tab.ele(f'css={bg_sel}', timeout=5)
        if not bg_el:
            return False
        try:
            bg_img = decode_img(bg_el.attr('src') or '')
        except Exception:
            bg_img = None
        piece_img = _find_piece(tab)
        if bg_img is None or piece_img is None:
            return False
        gap_left, piece_xmin = detect_gap(bg_img, piece_img)
        scale = display_w / bg_img.shape[1]
        distance = (gap_left - piece_xmin) * scale + bias + random.uniform(-jitter, jitter)
        _save_debug(tab, f'att{attempt}', bg_img, piece_img)
        handle = _find_handle(tab, handle_sel)
        if not handle:
            return False
        if not _do_drag(tab, handle, distance, handle_sel=handle_sel):
            return False
        _save_debug(tab, f'att{attempt}_after')
        if _passed(tab, captcha_sel, success_text, btn_text):
            return True
        if attempt < attempts:
            _refresh(tab, captcha_sel)
    return False
