import time
import requests
from common import logger, mask_phone
from captcha import decode_img, HAS_CV2
try:
    import cv2, numpy as np
except ImportError:
    cv2 = np = None

def _read_body(pkt, site, phone):
    """从监听包里安全读取响应体，并写日志。"""
    if not pkt:
        logger.info(f'{site}失败：未拿到响应')
        return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'{site}失败：响应体读取失败 {e}')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{body}')
    return body


def aippt(tab, browser, phone, dry_run=True):
    """AI PPT：首页右上角「免费注册」->「切换短信验证码登录」-> 获取验证码。"""
    tab.get('https://www.aippt.cn/?seller=xmp')
    time.sleep(3)
    entry = tab.ele('css=button.btn-register', timeout=8)
    if not entry:
        entry = tab.ele('text=免费注册', timeout=5)
    if not entry:
        logger.info('AI PPT失败：未找到免费注册入口'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)

    sms_tab = None
    for txt in ('切换短信验证码登录', '短信验证码登录', '验证码登录', '手机号注册'):
        e = tab.ele('text=' + txt, timeout=3)
        if e:
            sms_tab = e
            break
    if not sms_tab:
        logger.info('AI PPT失败：未找到短信验证码登录入口'); return None
    try:
        sms_tab.click()
    except Exception:
        sms_tab.click(by_js=True)
    time.sleep(1.5)

    tel = None
    for sel in ('css=input[placeholder*="手机"]', 'css=input[type=tel]', 'css=#custom-validation_account'):
        e = tab.ele(sel, timeout=3)
        if e:
            tel = e
            break
    if not tel:
        logger.info('AI PPT失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AI PPT dry-run 通过'); return None

    btn = None
    for txt in ('获取验证码', '发送验证码'):
        e = tab.ele('text=' + txt, timeout=4)
        if e:
            btn = e
            break
    if not btn:
        logger.info('AI PPT失败：未找到获取验证码按钮'); return None

    tab.listen.start(targets='users/sms/send')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'AI PPT失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('AI PPT失败：未拿到响应'); return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'AI PPT失败：响应体读取失败 {e}'); return None
    if isinstance(body, bytes):
        body = body.decode('utf-8', 'replace')
    body = str(body)
    logger.info(f'----AI PPT{mask_phone(phone)}----：{body[:200]}')
    if '发送成功' not in body and "'code': 0" not in body and '"code":0' not in body:
        logger.info('AI PPT失败：站点返回失败')
        return None
    return body

def aihaoji(tab, browser, phone, dry_run=True):
    """Ai好记：首页右上角「注册/登录」->「验证码登录」-> 填手机号 -> 获取验证码 -> 滑块 -> 发码 -> (SMS_CODE) 填码登录。

    全自包含：所有用到的常量和辅助函数都写在函数体内，函数外只传入 tab / browser / phone / dry_run。
    dry_run=True 只走到填手机号，不点获取验证码。
    环境变量 SMS_CODE 可选，填了就在发码后填验证码点登录（必须同一次运行用掉）。
    """
    import base64
    import os
    import random
    import time
    import urllib.request

    # 拼图 PNG 宽 52px，实体从 x=2 开始（左侧 2px 透明留白），拖到位需要减去这个留白。
    PIECE_MARGIN_PX = 2

    # 滑块 鼠标位移(px) -> 拼图相对偏移(px) 的先验表：按 300px 显示宽实测（run21/run22 两次完全一致）。
    # 映射不是 1:1：前段滞后、后段变陡。真实页面上若偏差 >12px 会作废先验表，改分段实测。
    SLIDER_PRIOR_WIDTH = 300.0
    SLIDER_PRIOR_CALIB = [(35.0, 7.0), (70.0, 22.8), (105.0, 47.2), (140.0, 80.3),
                          (175.0, 122.2), (210.0, 172.7), (245.0, 231.9)]

    def log(msg):
        print(msg, flush=True)

    def mask_phone(p):
        p = str(p or "")
        return p[:3] + "****" + p[-4:] if len(p) >= 7 else "***"

    def img_bytes(ele):
        """取验证码图片字节：data:image 直接解码，http 下载失败重试 3 次，最后回退元素截图。"""
        src = ele.attr('src') or ''
        if src.startswith('data:image'):
            return base64.b64decode(src.split(',', 1)[1])
        if src.startswith('http'):
            last_err = None
            for _ in range(3):
                try:
                    req = urllib.request.Request(
                        src, headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        return resp.read()
                except Exception as e:
                    last_err = e
                    time.sleep(0.8)
            try:
                path = ele.get_screenshot(path='captcha_ele.png')
                with open(path, 'rb') as f:
                    return f.read()
            except Exception:
                raise last_err
        path = ele.get_screenshot(path='captcha_ele.png')
        with open(path, 'rb') as f:
            return f.read()

    def locate_gap(bg_bytes, piece_bytes):
        """定位缺口：洞是半透明白叠加，满足 bg = a*拼图 + (1-a)*255 (a 约 0.1~0.4)。
        把拼图条放在每个可能的 x 偏移上拟合 a 并算残差，取残差最小的偏移 s
        （s = 拼图条左边缘在背景原图里的 x）。返回 (s, rms)，失败返回 (None, None)。"""
        try:
            import cv2
            import numpy as np
        except Exception:
            return None, None
        try:
            bg = cv2.imdecode(np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_COLOR)
            pc = cv2.imdecode(np.frombuffer(piece_bytes, np.uint8), cv2.IMREAD_UNCHANGED)
        except Exception:
            return None, None
        if (bg is None or pc is None or getattr(pc, 'ndim', 0) != 3
                or pc.shape[2] != 4 or pc.shape[0] != bg.shape[0]):
            return None, None
        bg = bg.astype(np.float32)
        pc = pc.astype(np.float32)
        alpha = pc[:, :, 3]
        ph, pw = alpha.shape
        W = bg.shape[1]
        inner = cv2.erode((alpha >= 250).astype(np.uint8), np.ones((9, 9), np.uint8))
        inner = inner.astype(bool)
        if int(inner.sum()) < 200:
            return None, None
        ys, xs = np.where(inner)
        P = pc[:, :, :3][inner]
        D = 255.0 - P
        dd = float((D * D).sum())
        if dd <= 1e-3:
            return None, None
        best = None
        for s in range(0, W - pw + 1):
            B = bg[ys, xs + s]
            Y = 255.0 - B
            a = float((D * Y).sum() / dd)
            # 洞的透明度随图变化：常见 0.1~0.4，也遇到过 0.64（run23 图1），放宽到 0.05~0.9
            if a < 0.05 or a > 0.9:
                continue
            rms = float(np.sqrt(((Y - a * D) ** 2).mean()))
            if best is None or rms < best[0]:
                best = (rms, s, a)
        if not best:
            return None, None
        return best[1], best[0]

    def locate_gap_edge(bg_bytes, piece_bytes):
        """边缘形状匹配（参考用户提供的通用方案），返回 (拼图条左边缘偏移 s, 匹配分)。
        仅作对照日志：实测在阿里云低对比照片底图上匹配分只有 0.12~0.32，位置可偏出上百像素。"""
        try:
            import cv2
            import numpy as np
        except Exception:
            return None
        try:
            bg = cv2.imdecode(np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_UNCHANGED)
            pc = cv2.imdecode(np.frombuffer(piece_bytes, np.uint8), cv2.IMREAD_UNCHANGED)
        except Exception:
            return None
        if bg is None or pc is None or getattr(pc, 'ndim', 0) != 3 or pc.shape[2] != 4:
            return None
        if bg.shape[0] != pc.shape[0]:
            return None
        bgr = cv2.cvtColor(bg, cv2.COLOR_BGRA2BGR) if bg.shape[2] == 4 else bg
        alpha = pc[:, :, 3]
        ph, pw = alpha.shape
        x0, y0, x1, y1 = 0, 0, pw - 1, ph - 1
        solid = (alpha > 128).astype(np.uint8)
        cnts = cv2.findContours(solid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
        if cnts:
            c = max(cnts, key=cv2.contourArea)
            if cv2.contourArea(c) > 100:
                bx, by, bw, bh = cv2.boundingRect(c)
                x0, y0, x1, y1 = bx, by, bx + bw - 1, by + bh - 1
        tpl = cv2.cvtColor(pc[y0:y1 + 1, x0:x1 + 1], cv2.COLOR_BGRA2BGR)
        mask = (alpha[y0:y1 + 1, x0:x1 + 1] > 128).astype(np.uint8) * 255
        t = cv2.Canny(tpl, 100, 200)
        tpl_edge = cv2.bitwise_and(t, t, mask=mask)
        res = cv2.matchTemplate(cv2.Canny(bgr, 100, 200), tpl_edge, cv2.TM_CCOEFF_NORMED)
        _, score, _, ml = cv2.minMaxLoc(res)
        return int(ml[0]) - int(x0), float(score)

    def _ease_out_expo(t):
        return 1.0 if t >= 1 else 1 - pow(2, -10 * t)

    def _main_steps(distance):
        """ease_out_expo 主干细步 -> [[dx, dy, dur], ...]，dx 总和严格等于 distance。

        参考用户提供的通用滑块方案：约 30+距离/2 步，每步 10~20ms（事件约 50Hz）。
        """
        if distance <= 0:
            return []
        count = 30 + int(distance / 2)
        t = random.randint(50, 100)
        abs_track, last_x = [], 0
        for i in range(count):
            x = round(_ease_out_expo(i / count) * distance)
            t += random.randint(10, 20)
            if x != last_x:
                abs_track.append((x, t))
                last_x = x
        if not abs_track or abs_track[-1][0] != distance:
            t += random.randint(10, 20)
            abs_track.append((distance, t))
        pts, prev_x, prev_t = [], 0, 0
        for x, tt in abs_track:
            pts.append([x - prev_x, 0, max((tt - prev_t) / 1000.0, 0.005)])
            prev_x, prev_t = x, tt
        return pts

    def gen_trajectory(distance):
        """拟人拖动轨迹：主干细步 + 过冲 (5,2,3) + 停顿 + 回拉 (-3,-2,-5)，净位移严格等于 distance。"""
        if distance <= 0:
            return [[0, 0, 0.05]]
        pts = _main_steps(distance)
        for dx in (5, 2, 3):
            pts.append([dx, round(random.uniform(1, 3)), 0.1])
        pts.append([0, 0, 0.1])
        for dx in (-3, -2, -5):
            pts.append([dx, round(random.uniform(1, 3)), 0.1])
        return pts

    def move_steps(steps, sign=1.0):
        for dx, dy, dur in steps:
            tab.actions.move(offset_x=sign * dx, offset_y=dy, duration=dur)

    def begin_drag(handle):
        """move_to -> 停顿 -> hold -> 停顿；松手由调用方 release()（不能带元素）。"""
        ac = tab.actions
        ac.move_to(handle)
        time.sleep(random.uniform(0.25, 0.45))
        ac.hold(handle)
        time.sleep(random.uniform(0.12, 0.25))

    def drag_like_human(handle, distance):
        """完整拟人轨迹拖动（含过冲回拉），鼠标位移 = distance。"""
        begin_drag(handle)
        sign = 1.0 if distance >= 0 else -1.0
        move_steps(gen_trajectory(abs(distance)), sign)

    def glide(distance):
        """按住状态下追加一段平滑移动（无过冲），用于分段校准与小幅修正。"""
        sign = 1.0 if distance >= 0 else -1.0
        move_steps(_main_steps(abs(distance)), sign)

    def solve_slider(tries=5):
        """阿里云拼图滑块：边拖边量、按局部斜率逼近。

        - 第 1 次：按住后每 35px 拖一小段（细步），停 0.45s 读一次拼图实际 x，建立
          「鼠标位移 -> 拼图位移」校准点；接近目标后按局部斜率把残差压到 3px 内。
        - 后续次数：用累计校准点反查鼠标距离，一次拟人轨迹（含过冲回拉）拖到位；
          残差 >3px 再按局部斜率补拖（最多两轮）。
        - 松手一律 release() 不带参数。
        """
        import ddddocr
        det = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
        calib = []  # [(鼠标累计位移, 拼图相对偏移), ...]，跨尝试累计
        probed = False  # 是否已用分段拖动实测过映射
        prior_ok = True  # 先验表是否还可用

        def js_rect(ele):
            r = tab.run_js(
                'const e=arguments[0]; if(!e) return null;'
                'const r=e.getBoundingClientRect();'
                'return [r.x, r.y, r.width, r.height];', ele)
            return [float(v) for v in r] if r else None

        def rel_x(piece, bg):
            return js_rect(piece)[0] - js_rect(bg)[0]

        def popup_passed():
            """判定滑块是否通过。
            注意：页面 DOM 里即使通过后也残留「拖动滑块完成拼图/请完成安全验证」文本，
            不能因为 body 里有这些字就判失败。
            通过时 SDK 会给 popup/mask 加 window-hidden/mask-hidden 类，或站点开始发短信。
            """
            # 1) 弹窗不可见 = 通过
            try:
                pop = tab.ele('#aliyunCaptcha-window-popup', timeout=1)
            except Exception:
                pop = None
            if pop:
                try:
                    if 'hidden' in (pop.attr('class') or '').lower():
                        return True
                except Exception:
                    pass
                try:
                    if not pop.states.is_displayed:
                        return True
                except Exception:
                    pass
            # 2) 页面出现成功/已发码提示
            try:
                text = tab.ele('css=body', timeout=2).text or ''
            except Exception:
                text = ''
            if '验证成功' in text:
                return True
            if any(k in text for k in ('验证码已发送', '短信已发送', '秒后重新获取',
                                       '重新获取验证码', '短信发送失败', '发送过验证码')):
                return True
            return False

        def predict_mouse(target, table):
            """用给定校准表分段线性反查鼠标位移；表不够用返回 None。"""
            pts = [(0.0, 0.0)] + sorted(table)
            if len(pts) < 3:
                return None
            for (m1, p1), (m2, p2) in zip(pts, pts[1:]):
                if m2 <= m1 + 0.5 or p2 <= p1 + 0.5:
                    continue
                if p1 - 1 <= target <= p2 + 1:
                    r = max(0.0, min(1.0, (target - p1) / (p2 - p1)))
                    return m1 + r * (m2 - m1)
            seg = [(m, p) for m, p in pts if p > 0]
            if len(seg) >= 2:
                (m1, p1), (m2, p2) = seg[-2], seg[-1]
                if m2 > m1 + 2 and p2 > p1 + 1:
                    slope = (p2 - p1) / (m2 - m1)
                    return max(0.0, m2 + (target - p2) / slope)
            return None

        def local_slope(default=1.3):
            pts = [(m, p) for m, p in calib if p > 0]
            if len(pts) >= 2:
                (m1, p1), (m2, p2) = pts[-2], pts[-1]
                if m2 > m1 + 2 and p2 > p1 + 1:
                    s = (p2 - p1) / (m2 - m1)
                    if 0.15 <= s <= 3.0:
                        return s
            return default

        for attempt in range(1, tries + 1):
            bg = piece = btn = None
            try:
                bg = tab.ele('#aliyunCaptcha-img', timeout=5)
                piece = tab.ele('#aliyunCaptcha-puzzle', timeout=5)
                btn = tab.ele('#aliyunCaptcha-sliding-slider', timeout=5)
            except Exception:
                pass
            if not (bg and piece and btn):
                log(f'Ai好记滑块第{attempt}次：元素没找全 '
                    f'bg={bool(bg)} piece={bool(piece)} btn={bool(btn)}')
                return False

            try:
                piece_bytes, bg_bytes = img_bytes(piece), img_bytes(bg)
                with open(f'captcha_bg_{attempt}.png', 'wb') as f:
                    f.write(bg_bytes)
                with open(f'captcha_piece_{attempt}.png', 'wb') as f:
                    f.write(piece_bytes)
            except Exception as e:
                log(f'Ai好记滑块第{attempt}次：验证码图片取不到 {type(e).__name__}: {e}')
                time.sleep(1.5)
                continue

            # 1) 定位缺口：主用叠加模型，ddddocr 只做兜底
            gap_x, rms = locate_gap(bg_bytes, piece_bytes)
            gap_src = 'blend'
            if gap_x is None:
                edge = locate_gap_edge(bg_bytes, piece_bytes)
                if edge:
                    gap_x, _ = edge
                    gap_src = 'edge'
                    rms = -1
            if gap_x is None:
                try:
                    r = det.slide_match(piece_bytes, bg_bytes, simple_target=False)
                    log(f'Ai好记滑块第{attempt}次 ddddocr[normal]：{r}')
                    if r and r.get('target'):
                        gap_x = int(r['target'][0]) - PIECE_MARGIN_PX
                        gap_src = 'ddddocr'
                        rms = -1
                except Exception as e:
                    log(f'Ai好记滑块第{attempt}次 ddddocr 出错 {e}')
            if gap_x is None:
                log(f'Ai好记滑块第{attempt}次：没定位出缺口')
            else:
                edge = locate_gap_edge(bg_bytes, piece_bytes)
                edge_txt = (f' edge_s={edge[0]}(score={edge[1]:.2f})' if edge else '')
                rms_txt = f' rms={rms:.2f}' if rms >= 0 else ''
                log(f'Ai好记滑块第{attempt}次：缺口 {gap_src} s={gap_x}{rms_txt}{edge_txt}')

            # 2) 显示弹窗、量元素坐标
            try:
                tab.run_js(
                    "['aliyunCaptcha-mask','aliyunCaptcha-window-popup']"
                    ".forEach(id=>{const e=document.getElementById(id);"
                    "if(e){e.classList.remove('aliyunCaptcha-hidden');"
                    "e.style.display='block';}})")
                time.sleep(1)
                btn = tab.ele('#aliyunCaptcha-sliding-slider', timeout=5)
                bg = tab.ele('#aliyunCaptcha-img', timeout=5)
                piece = tab.ele('#aliyunCaptcha-puzzle', timeout=5)
            except Exception as e:
                log(f'Ai好记滑块第{attempt}次：显示弹窗失败 {e}')
            try:
                btn.scroll.to_see()
                time.sleep(0.4)
            except Exception:
                pass

            if gap_x is None:
                try:
                    refresh = tab.ele('#aliyunCaptcha-btn-refresh', timeout=3)
                    if refresh and attempt < tries:
                        try:
                            refresh.click()
                        except Exception:
                            refresh.click(by_js=True)
                        time.sleep(2)
                except Exception:
                    pass
                continue

            try:
                bg_r = js_rect(bg)
                pc_r = js_rect(piece)
                btn_r = js_rect(btn)
                natural_w = float(tab.run_js(
                    'return arguments[0].naturalWidth || arguments[0].width', bg) or bg_r[2])
                scale = bg_r[2] / natural_w if natural_w else 1.0
                target_rel = gap_x * scale
                piece_start = pc_r[0] - bg_r[0]
                want_move = target_rel - piece_start
                log(f'Ai好记滑块第{attempt}次：bg={bg_r[2]:.0f}x{bg_r[3]:.0f} '
                    f'naturalW={natural_w:.0f} scale={scale:.4f} '
                    f'piece_start={piece_start:.1f} target_rel={target_rel:.1f} '
                    f'want_move={want_move:.1f}')
            except Exception as e:
                log(f'Ai好记滑块第{attempt}次：坐标读取失败 {type(e).__name__}: {e}')
                target_rel = piece_start = want_move = None

            if target_rel is None:
                try:
                    refresh = tab.ele('#aliyunCaptcha-btn-refresh', timeout=3)
                    if refresh and attempt < tries:
                        refresh.click(by_js=True)
                        time.sleep(2)
                except Exception:
                    pass
                continue

            moved = 0.0
            p_now = piece_start
            try:
                if probed:
                    use_table, table_src = calib, '实测'
                elif prior_ok:
                    k_w = bg_r[2] / SLIDER_PRIOR_WIDTH if bg_r else 1.0
                    use_table = [(m * k_w, p * k_w) for m, p in SLIDER_PRIOR_CALIB]
                    table_src = '先验'
                else:
                    use_table, table_src = [], ''
                m_est = predict_mouse(target_rel, use_table) if use_table else None
                if m_est is not None:
                    # 有校准表：一次拟人轨迹（含过冲回拉）到位
                    m_est = max(8.0, min(m_est, 268.0))
                    drag_like_human(btn, m_est)
                    moved = m_est
                    time.sleep(0.75)
                    p_now = rel_x(piece, bg)
                    resid0 = target_rel - p_now
                    calib.append((moved, p_now - piece_start))
                    log(f'Ai好记滑块第{attempt}次：按{table_src}校准表拖 {m_est:.1f}px -> '
                        f'拼图偏移={p_now - piece_start:.1f} 目标={want_move:.1f} '
                        f'残差={resid0:.1f}')
                    if not probed and abs(resid0) > 12:
                        # 先验表和实际差太多（页面改版/尺寸变了）：作废，下一次改分段实测
                        prior_ok = False
                        calib.clear()
                        log(f'Ai好记滑块第{attempt}次：先验表偏差 {resid0:.1f}px，下次改分段实测')
                    for k in range(2):
                        resid = target_rel - p_now
                        if abs(resid) <= 3.0:
                            break
                        extra = max(-70.0, min(70.0, resid / local_slope()))
                        if abs(extra) < 1.5:
                            break
                        glide(extra)
                        moved += extra
                        time.sleep(0.75)
                        p_now = rel_x(piece, bg)
                        calib.append((moved, p_now - piece_start))
                        log(f'Ai好记滑块第{attempt}次修正{k + 1}：补 {extra:.1f}px -> '
                            f'拼图偏移={p_now - piece_start:.1f} '
                            f'残差={target_rel - p_now:.1f}')
                else:
                    # 没有可用校准表：分段拖，每段停 0.45s 读数，实测映射
                    probed = True
                    prior_ok = False
                    begin_drag(btn)
                    while moved < 275:
                        chunk = 35.0
                        glide(chunk)
                        moved += chunk
                        time.sleep(0.45)
                        p_now = rel_x(piece, bg)
                        rel = p_now - piece_start
                        calib.append((moved, rel))
                        log(f'Ai好记滑块第{attempt}次校准：鼠标={moved:.1f} '
                            f'拼图偏移={rel:.1f} 目标={want_move:.1f}')
                        if rel >= target_rel - 5.0:
                            break
                        if len(calib) >= 2 and rel - calib[-2][1] < 1.5 and moved > 60:
                            log(f'Ai好记滑块第{attempt}次：拼图到顶，停止分段')
                            break
                    for k in range(3):
                        resid = target_rel - p_now
                        if abs(resid) <= 3.0:
                            break
                        extra = max(-60.0, min(60.0, resid / local_slope()))
                        if abs(extra) < 1.5:
                            break
                        glide(extra)
                        moved += extra
                        time.sleep(0.65)
                        p_now = rel_x(piece, bg)
                        calib.append((moved, p_now - piece_start))
                        log(f'Ai好记滑块第{attempt}次逼近{k + 1}：补 {extra:.1f}px -> '
                            f'拼图偏移={p_now - piece_start:.1f} '
                            f'残差={target_rel - p_now:.1f}')

                time.sleep(random.uniform(0.2, 0.4))
                log(f'Ai好记滑块第{attempt}次松手前：拼图偏移={p_now - piece_start:.1f} '
                    f'目标={want_move:.1f} 残差={target_rel - p_now:.1f}')
                # 关键：release() 不带参数！带元素会先 move_to 回来，滑块就弹回起点了。
                tab.actions.release()
            except Exception as e:
                log(f'Ai好记滑块第{attempt}次拖动出错 {type(e).__name__}: {e}')
                try:
                    tab.actions.release()
                except Exception:
                    pass
            time.sleep(random.uniform(2.5, 3.5))
            if popup_passed():
                log('Ai好记滑块：验证通过（拼图提示已消失）')
                return True
            log('Ai好记滑块：拖完拼图提示还在，判定未通过')

            # 失败：点刷新换一张，等新图加载
            try:
                refresh = tab.ele('#aliyunCaptcha-btn-refresh', timeout=3)
                if refresh and attempt < tries:
                    try:
                        refresh.click()
                    except Exception:
                        refresh.click(by_js=True)
                    time.sleep(2)
            except Exception as e:
                log(f'Ai好记滑块第{attempt}次刷新失败 {e}')
        return False

    sms_code = (os.environ.get('SMS_CODE') or '').strip() or None

    def find_first(selectors, timeout=5):
        for sel in selectors:
            try:
                ele = tab.ele(sel, timeout=timeout)
            except Exception:
                ele = None
            if ele:
                return ele, sel
        return None, None

    def click_safe(ele):
        try:
            ele.click()
        except Exception:
            ele.click(by_js=True)

    # ---- 主流程 ----
    tab.get('https://aihaoji.com/')
    time.sleep(2)

    entry, sel = find_first(('text=注册/登录', 'text=登录'), timeout=8)
    if not entry:
        log('Ai好记失败：未找到注册/登录入口')
        return None
    log(f'Ai好记：找到入口（{sel}），点击打开登录弹窗')
    click_safe(entry)
    time.sleep(2)

    sms_tab, sel = find_first(('text=验证码登录', 'text=短信验证码登录', 'text=手机号登录'), timeout=5)
    if not sms_tab:
        log('Ai好记失败：未找到验证码登录入口（弹窗可能没打开）')
        return None
    log(f'Ai好记：切换到验证码登录（{sel}）')
    click_safe(sms_tab)
    time.sleep(1.5)

    tel, sel = find_first(('css=input[placeholder*="手机号"]', 'css=input[placeholder*="手机"]',
                           'css=input[type=tel]'), timeout=5)
    if not tel:
        log('Ai好记失败：未找到手机号输入框')
        return None
    tel.input(phone)
    time.sleep(0.5)
    try:
        filled = tel.attr('value') or ''
    except Exception:
        filled = ''
    log(f'Ai好记：手机号已填入 {mask_phone(phone)}'
        f'（输入框回读长度 {len(filled)}）')
    if dry_run:
        log('Ai好记 dry-run 通过：入口、切换、填手机号三步都通，'
            '未点获取验证码')
        return 'dry-run-ok'

    # 每轮：点「获取验证码」-> 过滑块 -> 等 send_sms。
    # 实测（云端 run 50789104698）第一轮滑块过了但站点拿旧 token 发码，
    # send_sms 回 `{'code': 10310, 'message': '验证码选择不正确'}`；
    # 站点随后自动刷新验证码，再点一次就能拿到 `code: 0`。
    # 所以必须按「send_sms 里出现 code 0」判定成功，并把成功那一包返回，
    # 不能像以前那样直接返回第一包（会把 10310 记成结果）。
    sms_bodies = []
    ok_body = None
    for rnd in range(1, 4):
        btn, sel = find_first(('text=获取验证码', 'text=发送验证码', 'text=获取短信验证码'),
                              timeout=5)
        if not btn:
            log('Ai好记失败：未找到获取验证码按钮')
            break
        tab.listen.start(targets=True, method='POST')
        click_safe(btn)

        # 滑块弹窗加载慢，轮询等它出现。
        captcha_seen = False
        waited = 0
        for waited in range(1, 21):
            time.sleep(1)
            try:
                text = tab.ele('css=body', timeout=2).text or ''
            except Exception:
                text = ''
            if '拖动滑块完成拼图' in text or '请完成安全验证' in text:
                captcha_seen = True
                break
            if tab.ele('#aliyunCaptcha-img', timeout=0.5):
                captcha_seen = True
                break
        log(f'Ai好记第{rnd}轮：点击后等了 {waited} 秒，'
            f'滑块弹窗{"已出现" if captcha_seen else "未出现"}')
        if captcha_seen:
            log('Ai好记：弹出阿里云拼图滑块，开始求解')
            solve_slider()

        try:
            packets = tab.listen.wait(count=20, timeout=15, fit_count=False)
        except Exception as e:
            log(f'Ai好记失败：监听出错 {type(e).__name__}: {e}')
            packets = None
        finally:
            try:
                tab.listen.stop()
            except Exception:
                pass
        if packets is None:
            packets = []
        if not isinstance(packets, list):
            packets = [packets]

        for pkt in packets:
            if not pkt or isinstance(pkt, bool):
                continue
            try:
                url = str(getattr(pkt, 'url', '')).split('?')[0]
                body = pkt.response.body
            except Exception as e:
                log(f'Ai好记：一个响应包读取失败 {e}')
                continue
            if isinstance(body, bytes):
                body = body.decode('utf-8', 'replace')
            body = str(body).replace(str(phone), mask_phone(phone))
            log(f'----Ai好记{mask_phone(phone)}---- 接口 {url}：{body[:200]}')
            low = url.lower()
            if 'captcha' in low:
                log('Ai好记：上面这个是人机验证接口，不是发短信接口')
            elif any(k in low for k in ('sms', 'send', 'message', 'code')):
                sms_bodies.append(body)
                if 'send_sms' in low and ("'code': 0" in body or '"code":0' in body):
                    ok_body = body
        if ok_body:
            log(f'Ai好记第{rnd}轮：send_sms 返回 code 0，发码成功')
            break
        log(f'Ai好记第{rnd}轮：没拿到 code 0，重开一次验证码再试')
        time.sleep(2)
    time.sleep(2)

    try:
        page_text = tab.ele('css=body', timeout=3).text or ''
    except Exception:
        page_text = ''
    page_text = page_text.replace(str(phone), mask_phone(phone))
    for line in page_text.splitlines():
        line = line.strip()
        if line and any(k in line for k in ('验证', '滑块', '滑动', '安全', '失败', '频繁',
                                            '稍后', '已发送', '重新获取', '秒')):
            log(f'Ai好记页面提示：{line[:120]}')
    try:
        dom_info = tab.run_js(
            "return Array.from(document.querySelectorAll("
            "'[id*=captcha i],[class*=captcha i],[id*=nc_ i],[class*=nc- i],"
            "[id*=aliyun i],[class*=slider i],iframe'))"
            ".slice(0,20).map(e=>e.tagName+'#'+(e.id||'')+'.'"
            "+String(e.className||'').slice(0,80)).join(' | ')")
        log(f'Ai好记验证码相关元素：{dom_info or "无"}')
    except Exception as e:
        log(f'Ai好记：DOM 诊断失败 {type(e).__name__}: {e}')

    # 截图留证前先把手机号框打码，公开库的 artifact 谁都能下。
    try:
        tab.run_js("document.querySelectorAll('input').forEach("
                   "i=>{if(i.value&&i.value.length>=7)i.value='***'})")
        tab.get_screenshot(path='aihaoji-after-click.png')
        log('Ai好记：已保存截图 aihaoji-after-click.png（手机号已打码）')
    except Exception as e:
        log(f'Ai好记：截图失败 {type(e).__name__}: {e}')

    body_ok = any(('发送成功' in b or '"code":0' in b or "'code': 0" in b or '"code":200' in b)
                  for b in sms_bodies)
    page_ok = ('验证码已发送' in page_text or '短信已发送' in page_text
               or '秒后重新获取' in page_text or '重新获取验证码' in page_text)
    if ok_body is None and not page_ok:
        log('Ai好记失败：短信没有发出去，'
            '看上面的接口和页面提示卡在哪一步')
        return None
    log(f'Ai好记：验证码已发送到 {mask_phone(phone)}')
    if not sms_code:
        log('Ai好记：本次只发码，未提供 SMS_CODE，不做登录')
        return ok_body or (sms_bodies[-1] if sms_bodies else 'sent')

    code_input, sel = find_first(('css=input[placeholder*="验证码"]', 'css=input[placeholder*="短信"]'),
                                 timeout=5)
    if not code_input:
        log('Ai好记失败：发码后未找到验证码输入框')
        return None
    code_input.input(sms_code)
    login_btn, sel = find_first(('text=登录/注册', 'text=立即登录', 'text=登录'), timeout=5)
    if not login_btn:
        log('Ai好记失败：未找到登录按钮')
        return None
    click_safe(login_btn)
    time.sleep(3)
    try:
        page_text = tab.ele('css=body', timeout=3).text or ''
    except Exception:
        page_text = ''
    if '注册/登录' in page_text:
        log('Ai好记失败：点了登录但页面还有注册/登录按钮，'
            '可能验证码不对或过期')
        return None
    log('Ai好记：登录成功（页面已无注册/登录按钮）')
    return 'login-ok'


def create_browser():
    from DrissionPage import Chromium, ChromiumOptions
    co = ChromiumOptions().auto_port()
    co.headless(True)
    co.set_argument('--no-sandbox')
    co.set_argument('--disable-dev-shm-usage')
    co.set_argument('--headless=new')
    co.set_argument('--window-size=1400,1000')
    path = (os.environ.get('BROWSER_PATH') or shutil.which('google-chrome')
            or shutil.which('chromium') or shutil.which('chromium-browser')
            or '/usr/bin/google-chrome')
    if path and os.path.exists(path):
        co.set_paths(browser_path=path)
    logger.info(f'[浏览器] 使用 {path}')
    return Chromium(addr_or_opts=co)

def wanxing(tab, browser, phone, dry_run=True):
    """万兴喵影：账号中心登录页 -> 验证码登录 -> 勾协议 -> 发送验证码。
    登录页 accounts.wondershare.cn/web/login_cn 默认就是「验证码登录」。
    发码前会过腾讯防水墙（appid 194252129），正常环境是无感验证自动通过；
    云端出口 IP 若被判风险则会弹拼图，届时拿不到 mobile/captcha 响应。"""
    tab.get('https://accounts.wondershare.cn/web/login_cn')
    time.sleep(4)

    tel = tab.ele('css=input[name="mobile"]', timeout=10)
    if not tel:
        tab.get('https://accounts.wondershare.cn/')
        time.sleep(4)
        tel = tab.ele('css=input[name="mobile"]', timeout=8)
    if not tel:
        logger.info('万兴失败：未找到手机号输入框'); return None
    tel.click()
    time.sleep(0.3)
    tel.input(phone)
    time.sleep(0.6)

    # 勾选「我已阅读并同意…」：图标容器是 .checkou-box-container（站点自身拼写）
    box = tab.ele('css=.el-form-item.policy-select .checkou-box-container .icon-width', timeout=4)
    if not box:
        box = tab.ele('css=.el-form-item.policy-select .checkou-box-container', timeout=2)
    if box:
        try:
            box.click()
        except Exception:
            box.click(by_js=True)
        time.sleep(0.8)
    if not tab.run_js("return !!document.querySelector('.icon-svg_checkout-on')"):
        logger.info('万兴失败：用户协议未勾选'); return None

    if dry_run:
        logger.info('万兴 dry-run 通过'); return None

    tab.listen.start(targets='api/v3/mobile/captcha')
    try:
        btn = tab.ele('xpath=//span[normalize-space(text())="发送验证码"]', timeout=5)
        if not btn:
            logger.info('万兴失败：未找到发送验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=18)
    except Exception as e:
        logger.info(f'万兴失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '万兴', phone)

def jiuyou(tab, browser, phone, dry_run=True):
    """九游：登录页短信登录 -> 获取验证码 -> 弹协议点「同意」才真正发码。
    成功判据看 sendsmscode 接口返回的 SUCCESS，不再靠倒计时文案（会误判）。"""
    tab.get('https://member.9game.cn/pages/login/pc?bizId=jiuyou&appCode=JIUYOU_PC')
    time.sleep(3)

    tel = tab.ele('css=input[placeholder="请输入手机号"]', timeout=8)
    if not tel:
        logger.info('九游失败：未找到手机号输入框'); return None
    tel.click()
    time.sleep(0.3)
    tel.input(phone)
    time.sleep(0.5)
    if dry_run:
        logger.info('九游 dry-run 通过'); return None

    tab.listen.start(targets='sendsmscode')
    try:
        btn = tab.ele('xpath=//div[normalize-space(text())="获取验证码"]', timeout=6)
        if not btn:
            logger.info('九游失败：未找到获取验证码按钮'); return None
        btn.click()
        time.sleep(1)

        # 第一次点会弹「服务协议及隐私保护」，必须点「同意」才发短信
        agree = tab.ele('xpath=//div[normalize-space(text())="同意"]', timeout=4)
        if agree:
            try:
                agree.click()
            except Exception:
                tab.run_js("""
                const e=Array.from(document.querySelectorAll('div')).find(x=>(x.innerText||'').trim()==='同意');
                if(e)e.click();
                """)
        else:
            # 已经同意过则不会再弹窗，补点一次获取验证码
            btn2 = tab.ele('xpath=//div[normalize-space(text())="获取验证码"]', timeout=3)
            if btn2:
                btn2.click()

        pkt = tab.listen.wait(timeout=18)
    except Exception as e:
        logger.info(f'九游失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()

    body = _read_body(pkt, '九游', phone)
    if not body:
        return None
    # 注意 ret 里的 'SUCCESS::调用成功' 只表示 API 通了，真正结果在 data.code；
    # 频控时 data.code 会是 SEND_SMS_CODE_EXCEED_INTERVAL，不能算成功。
    code = body.get('data', {}).get('code') if isinstance(body, dict) else None
    if code != 'SUCCESS':
        logger.info(f'九游失败：发码接口返回 {code}')
        return None
    return body


def youtang(tab, browser, phone, dry_run=True):
    logger.info('youtang已跳过：站点失效/无入口，直接返回失败'); return None
    """右糖：首页登录 -> 关停告知弹窗/ Cookie -> 「使用其他方式登录」-> 手机号 -> 获取验证码。
    新版默认弹窗只有微信扫码，必须先点「使用其他方式登录」才出现手机号表单。"""
    tab.get('https://lightmv.cn/')
    time.sleep(4)

    # 首页有「服务关停告知」弹窗和 Cookie 提示，不关掉会挡住登录按钮
    tab.run_js("""
    (() => {
      const close = document.querySelector('.lightmv-shutdown-notice-dialog [class*=close]');
      if (close) close.click();
      const accept = Array.from(document.querySelectorAll('button')).find(x => {
        const t = (x.innerText || '').trim();
        const r = x.getBoundingClientRect();
        return r.width > 0 && (t === '全部接受' || t === '同意');
      });
      if (accept) accept.click();
    })()
    """)
    time.sleep(1)

    entry = tab.ele('css=button.login-btn', timeout=8)
    if not entry:
        logger.info('右糖失败：未找到登录按钮'); return None
    entry.click()
    time.sleep(2)

    # 微信扫码弹窗 -> 切到手机号/验证码
    sw = tab.ele('css=.lightmv-account__login-switch', timeout=5)
    if sw:
        sw.click()
        time.sleep(2)

    tel = tab.ele('css=input[placeholder="手机号/邮箱"]', timeout=6)
    if not tel:
        logger.info('右糖失败：未找到手机号输入框'); return None
    tel.click()
    time.sleep(0.3)
    tel.input(phone)
    time.sleep(0.5)
    if dry_run:
        logger.info('右糖 dry-run 通过'); return None

    tab.listen.start(targets='aw.aoscdn.com')
    try:
        btn = tab.ele('css=button.send-btn', timeout=5)
        if not btn:
            logger.info('右糖失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=18)
    except Exception as e:
        logger.info(f'右糖失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()

    body = _read_body(pkt, '右糖', phone)
    if not body:
        return None
    if isinstance(body, dict):
        if body.get('status') != 200 and 'success' not in str(body.get('message', '')).lower():
            logger.info('右糖失败：发码接口未返回成功')
            return None
    return body
    logger.info('右糖失败：未拿到短信接口响应')
    return None

def dmxm(tab, browser, phone, dry_run=True):
    """大米小米：直接请求 data.mijiaoyu.cn/service/sms/send"""
    if dry_run:
        logger.info('大米小米 dry-run 通过'); return None
    headers = {
        'accept': 'application/json, text/plain, */*',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'origin': 'https://www.dmhxm.com',
        'referer': 'https://www.dmhxm.com/',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'cross-site',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
    }
    try:
        response = requests.get('https://data.mijiaoyu.cn/service/sms/send',
                                params={'mobile': phone, 'type': '2'}, headers=headers, timeout=12)
        res = response.json()
    except Exception as e:
        logger.info(f'大米小米失败：{type(e).__name__}: {e}')
        return None
    logger.info(f'----大米小米{mask_phone(phone)}----：{res}')
    return res


def sina(tab, browser, phone, dry_run=True):
    """手机新浪：注册页跳转到微博 SSO -> 验证码登录 -> 获取验证码"""
    tab.get('https://login.sina.com.cn/signup/signup?entry=blog&srcuid=2037345837&src=blogicp')
    time.sleep(3)
    sms = tab.ele('text=验证码登录', timeout=5)
    if sms:
        try: sms.click()
        except Exception: pass
        time.sleep(1)
    tel = None
    for sel in ('css=input[placeholder="手机号"]', 'css=input[placeholder*="手机"]'):
        tel = tab.ele(sel, timeout=5)
        if tel:
            break
    if not tel:
        logger.info('手机新浪失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('手机新浪 dry-run 通过'); return None

    tab.listen.start()
    try:
        btn = tab.ele('text=获取验证码', timeout=6)
        if not btn:
            logger.info('手机新浪失败：未找到获取验证码按钮'); return None
        btn.click()
        for p in tab.listen.steps(timeout=8, gap=1):
            url = str(getattr(p, 'url', ''))
            if any(k in url.lower() for k in ('sms', 'code', 'mobile', 'send')):
                try:
                    body = p.response.body
                except Exception:
                    continue
                logger.info(f'----手机新浪{mask_phone(phone)}----：{body}')
                if 'need mfa' in str(body).lower() or "'mfa_id'" in str(body):
                    logger.info('手机新浪失败：需要 MFA 验证，未触发短信')
                    return None
                return body
    except Exception as e:
        logger.info(f'手机新浪失败：{type(e).__name__}: {e}')
    finally:
        tab.listen.stop()
    logger.info('手机新浪失败：未拿到短信接口响应')
    return None

def hikvision(tab, browser, phone, dry_run=True):
    logger.info('hikvision已跳过：站点失效/无入口，直接返回失败'); return None
    """海康威视：项目咨询页在云端为空白页，无法获取表单，保留原逻辑备用。"""
    logger.info('海康威视失败：项目咨询页云端返回空白页，无法获取表单，已放弃'); return None
    tab.get('https://www.hikvision.com/cn/all-forms/Project-consultation/')
    time.sleep(2)
    tel = tab.ele('css=#txtContactPhone', timeout=8)
    if not tel:
        logger.info('海康威视失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('海康威视 dry-run 通过'); return None

    tab.listen.start(targets='PhoneValidate&phoneNumber')
    try:
        btn = tab.ele('css=#enquiry-form > article > article > div:nth-child(4) > div > a', timeout=6)
        if not btn:
            logger.info('海康威视失败：未找到提交按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'海康威视失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '海康威视', phone)

def wysz(tab, browser, phone, dry_run=True):
    """网易数字：免费试用页填手机号 -> /sendCode"""
    tab.get('https://grow.163.com/free-try?business=%E6%95%B0%E6%99%BA&title=general')
    time.sleep(2)
    tel = tab.ele('css=#phone', timeout=8)
    if not tel:
        logger.info('网易数字失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('网易数字 dry-run 通过'); return None

    tab.listen.start(targets='/sendCode')
    try:
        btn = tab.ele(
            'css=#app-react-container > div > div > div > div > div.right-content > form > div:nth-child(4) > div > div > span > div > div.fishd-col-8 > button',
            timeout=6)
        if not btn:
            logger.info('网易数字失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'网易数字失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '网易数字', phone)


def amishow(tab, browser, phone, dry_run=True):
    logger.info('amishow已跳过：站点失效/无入口，直接返回失败'); return None
    """跨境：www.amishow.com 触发 Cloudflare Error 1000（DNS 配置错误），保留原逻辑备用。"""
    logger.info('跨境失败：站点 Cloudflare Error 1000（DNS points to prohibited IP），页面打不开，已放弃'); return None
    tab.get('https://www.amishow.com/register')
    time.sleep(2)
    tel = tab.ele('css=body > div.content.clearfix > div > div > div > form > div:nth-child(3) > input', timeout=8)
    if not tel:
        logger.info('跨境失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('跨境 dry-run 通过'); return None

    tab.listen.start(targets='https://www.amishow.com/register_verify')
    try:
        btn = tab.ele('css=body > div.content.clearfix > div > div > div > form > div:nth-child(4) > button:nth-child(3)', timeout=6)
        if not btn:
            logger.info('跨境失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'跨境失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '跨境', phone)
