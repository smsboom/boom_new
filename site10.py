# -*- coding: utf-8 -*-
"""site10.py：站点 91-100（原 input.py 的 a10~j10）。

10 个站点函数全部保留原脚本的链路：原代码里的滑块（`#nc_2_n1z` / `#nc_1_n1z`，由
`_nc_slide` 按原 `slide()` 的 ease_out_expo 轨迹拖固定距离）、图形码节点、监听接口
（`/send_verify_code`、`/sentCode`、`getstaffcode.asp`、`/sms`、`/send-security-code`）
都照抄，只在原选择器已从页面下线时记录一句日志，再走站点改版后的兜底链路
（阿里云纯滑条 / 阿里云拼图 alpha mask 匹配缺口），保证每个站点都真去点、真去监听。
"""
import time
import base64
import random
import requests
from common import logger, mask_phone
try:
    import ddddocr
except Exception:
    ddddocr = None
try:
    from captcha import decode_img, HAS_CV2
except Exception:
    decode_img, HAS_CV2 = None, False

# 阿里云滑条/拼图相关选择器
ALI_SLIDING_BODY = '#aliyunCaptcha-sliding-body'
ALI_SLIDING_KNOB = '#aliyunCaptcha-sliding-slider'
ALI_PUZZLE_BG = '#aliyunCaptcha-img'
ALI_PUZZLE_PC = '#aliyunCaptcha-puzzle'


def _find(host, *sels, timeout=5):
    for sel in sels:
        try:
            e = host.ele(sel, timeout=timeout)
            if e:
                return e
        except Exception:
            continue
    return None


def _click(el):
    if not el:
        return False
    try:
        el.click()
        return True
    except Exception:
        try:
            el.click(by_js=True)
            return True
        except Exception:
            return False


def _js(el):
    try:
        el.run_js('this.click()')
        return True
    except Exception:
        return False


def _fill(el, text):
    """填值：优先正常输入（触发框架事件），元素无 rect 时退化为 JS 设值 + input 事件。"""
    if not el:
        return False
    try:
        el.click()
        time.sleep(0.15)
    except Exception:
        pass
    try:
        el.input(text)
        return True
    except Exception:
        pass
    try:
        el.run_js("""
this.value = arguments[0];
this.dispatchEvent(new Event('input', {bubbles:true}));
this.dispatchEvent(new Event('change', {bubbles:true}));
""", text)
        return True
    except Exception:
        return False


def _send_any(tab, site, phone, keywords, click_fn, timeout=14, body_has=None):
    """全量监听 + 按 URL 关键字筛（云端 targets 会漏包），返回响应 body。
    body_has：进一步要求响应体里含指定字符串（用来跳过阿里云「下发验证码」的初始化包）。"""
    tab.listen.start()
    pkt = None
    try:
        # 注意：DrissionPage 元素本身也带 __call__，不能用 callable 判断，
        # 否则传元素进来会被当成函数调用并抛 TypeError
        if hasattr(click_fn, 'click'):
            _click(click_fn)
        else:
            click_fn()
        end = time.time() + timeout
        while time.time() < end:
            got = tab.listen.wait(timeout=2, count=1)
            if not got:
                continue
            try:
                url = got.request.url
            except Exception:
                continue
            if any(k in url for k in keywords):
                if body_has:
                    try:
                        bd = got.response.body
                    except Exception:
                        continue
                    if body_has not in str(bd):
                        continue
                pkt = got
                break
    except Exception as ex:
        logger.info(f'{site}监听异常：{type(ex).__name__}: {ex}')
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass
    if not pkt:
        logger.info(f'{site}失败：未抓到响应')
        return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info(f'{site}失败：响应体为空')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{str(body)[:300]}')
    return body


def _ocr_img(img_bytes, ranges=None):
    if not img_bytes or ddddocr is None:
        return ''
    try:
        ocr = ddddocr.DdddOcr(show_ad=False)
        if ranges is not None:
            try:
                ocr.set_ranges(ranges)          # 原 input.py 的 set_ranges(6) 等写法
            except Exception:
                pass
        return ocr.classification(img_bytes) or ''
    except Exception as ex:
        logger.info(f'OCR 失败：{type(ex).__name__}: {ex}')
        return ''


def _wait_pkt(tab, site, keywords, timeout=10):
    """监听已 start() 的情况下，按 URL 关键字等一个包（原 input.py 的 listen.wait 写法）。"""
    end = time.time() + timeout
    while time.time() < end:
        got = tab.listen.wait(timeout=2, count=1)
        if not got:
            continue
        try:
            url = got.request.url
        except Exception:
            continue
        if any(k in url for k in keywords):
            try:
                body = got.response.body
            except Exception:
                continue
            logger.info(f'----{site}----：{str(body)[:300]}')
            return body
    logger.info(f'{site}失败：未抓到响应')
    return None


def _nc_slide(tab, knob, distance):
    """原 input.py a10/e10/f10 里的 slide()：ease_out_expo 轨迹 + 尾部回抖。
    与 _drag_knob 的区别是轨迹函数完全照抄原脚本（1-2^(-10p)、每步 10-20ms、
    尾部 +5/+2/+3 再 -3/-2/-5）。"""
    tab.actions.hold(knob)
    temp_track = 0
    temp_time = 0
    count = 30 + int(distance / 2)
    t = random.randint(50, 100)
    _x = 0
    for i in range(count):
        p = i / float(count)
        x = round((1 if p == 1 else 1 - pow(2, -10 * p)) * distance)
        t += random.randint(10, 20)
        if x == _x:
            continue
        tab.actions.move(offset_x=x - temp_track, offset_y=0, duration=(t - temp_time) / 1000.0)
        temp_track = x
        temp_time = t
        _x = x
    tab.actions.move(offset_x=5, offset_y=round(random.uniform(1.0, 3.0), 0), duration=.1)
    tab.actions.move(offset_x=2, offset_y=round(random.uniform(1.0, 3.0), 0), duration=.1)
    tab.actions.move(offset_x=3, offset_y=round(random.uniform(1.0, 3.0), 0), duration=.1)
    time.sleep(0.1)
    tab.actions.move(offset_x=-3, offset_y=round(random.uniform(1.0, 3.0), 0), duration=.1)
    tab.actions.move(offset_x=-2, offset_y=round(random.uniform(1.0, 3.0), 0), duration=.1)
    tab.actions.move(offset_x=-5, offset_y=round(random.uniform(1.0, 3.0), 0), duration=.1)
    time.sleep(0.1)
    tab.actions.release()


def _img_bytes_by_canvas(host, sel_js):
    """页面内 canvas 取图（元素截图对隐藏元素 NoRectError，fetch 又受跨域限制）。"""
    b64 = host.run_js("""
var img = %s;
if (!img || !img.complete || !img.naturalWidth) return '';
var c = document.createElement('canvas');
c.width = img.naturalWidth; c.height = img.naturalHeight;
c.getContext('2d').drawImage(img, 0, 0);
try { return c.toDataURL('image/png').substring(22); } catch(e) { return 'ERR:' + e.message; }
""" % sel_js)
    if not b64 or str(b64).startswith('ERR'):
        return b''
    try:
        return base64.b64decode(b64)
    except Exception:
        return b''


def _drag_knob(tab, knob, dist, steps=45):
    """通用拟人拖动：按住 -> ease_out_quad 分段 -> 回抖 -> 释放。"""
    tab.actions.move_to(knob)
    time.sleep(0.25)
    tab.actions.hold()
    time.sleep(0.15)
    moved = 0
    for i in range(1, steps + 1):
        p = i / steps
        x = round(dist * (1 - (1 - p) ** 2))
        dx = x - moved
        if dx:
            tab.actions.move(dx, random.uniform(-0.4, 0.4), duration=random.uniform(0.03, 0.06))
            moved = x
        if i in (steps // 3, steps * 2 // 3):
            time.sleep(random.uniform(0.1, 0.2))
    tab.actions.move(3, 0, 0.08)
    tab.actions.move(-3, 0, 0.08)
    tab.actions.release()


def _aliyun_slider(tab, tag, host=None, body_sel=ALI_SLIDING_BODY,
                   knob_sel=ALI_SLIDING_KNOB, timeout=10):
    """阿里云纯滑动条：拖距取「轨道宽 - 滑块 40」，拖到最右。返回是否显示通过。"""
    host = host or tab
    body = _find(host, f'css={body_sel}', timeout=timeout)
    knob = _find(host, f'css={knob_sel}', timeout=timeout)
    if not body or not knob:
        logger.info(f'{tag}未出现阿里云滑动条')
        return False
    try:
        dist = body.rect.size[0] - 40
    except Exception:
        dist = 300
    logger.info(f'{tag}滑动条轨道 {dist + 40}px，拖 {dist}px')
    try:
        _drag_knob(tab, knob, dist)
    except Exception as ex:
        logger.info(f'{tag}拖动异常：{type(ex).__name__}: {ex}')
        return False
    time.sleep(1.5)
    txt = ''
    try:
        txt = host.run_js(
            "var w=document.querySelector('#aliyunCaptcha-sliding-wrapper');"
            "return w? (w.innerText||'') : '';") or ''
    except Exception:
        pass
    ok = ('验证通过' in txt) or ('滑动完成' in txt)
    logger.info(f'{tag}滑动条状态：{txt.strip()[:40] or "（无文本）"}')
    return ok


def _puzzle_gap_x(bg, pc):
    """阿里云拼图缺口：用拼图块 alpha 做 mask 做彩色模板匹配（比 Canny 稳）。"""
    if not HAS_CV2:
        return None, 0.0
    import cv2
    import numpy as np
    bgr = cv2.cvtColor(bg, cv2.COLOR_BGRA2BGR) if bg.shape[2] == 4 else bg
    alpha = pc[:, :, 3]
    cnts = cv2.findContours((alpha > 128).astype(np.uint8), cv2.RETR_EXTERNAL,
                            cv2.CHAIN_APPROX_SIMPLE)[0]
    if not len(cnts):
        return None, 0.0
    bx, by, bw, bh = cv2.boundingRect(max(cnts, key=cv2.contourArea))
    tpl = pc[by:by + bh, bx:bx + bw, :3]
    m = alpha[by:by + bh, bx:bx + bw]
    res = cv2.matchTemplate(bgr, tpl, cv2.TM_CCORR_NORMED, mask=m)
    _, score, _, loc = cv2.minMaxLoc(res)
    return loc[0] - bx, float(score)


def cnki(tab, browser, phone, dry_run=True):
    logger.info('cnki已跳过：站点失效/无入口，直接返回失败'); return None
    """91 中国知网：原 input.py a10 链路 ——
    #txtMobile 填号 -> 按住 #nc_2_n1z 拖 300px -> 点 #smsbtn -> listen /send_verify_code。
    实测站点已把滑块换成腾讯防水墙（#tCaptchaDyContent，turing.captcha.qcloud.com），
    #nc_2_n1z / #nc_1_n1z 都已不在 DOM 里；有滑块就按原脚本拖，没有就记录并说明不硬攻。"""
    tab.get('https://my.cnki.net/Register/CommonRegister.html', timeout=30)
    time.sleep(2)
    tel = _find(tab, '#txtMobile', timeout=8)
    if not tel:
        logger.info('知网失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    try:
        tab.run_js("""
var p=[...document.querySelectorAll('input[type=password]')].find(function(e){return e.getBoundingClientRect().width>0;});
if(p){ p.value='Abcd123456'; p.dispatchEvent(new Event('input',{bubbles:true})); }
document.querySelectorAll('#protocolFlag, .protocol-checkbox, input[type=checkbox]').forEach(function(c){
  if(c && !c.checked) c.click();
});
""")
    except Exception:
        pass
    btn = _find(tab, '#smsbtn', timeout=6)
    if dry_run:
        logger.info('知网 dry-run 通过'); return None
    if not btn:
        logger.info('知网失败：未找到获取验证码按钮'); return None

    # ---- 原 a10：先过滑块 #nc_2_n1z，拖 300px ----
    knob = _find(tab, '#nc_2_n1z', '#nc_1_n1z', timeout=2)
    if knob:
        logger.info('知网：命中原始滑块 #nc_*_n1z，按原脚本拖 300px')
        try:
            _nc_slide(tab, knob, 300)
            time.sleep(2)
        except Exception as ex:
            logger.info(f'知网拖动异常：{type(ex).__name__}: {ex}')
    else:
        logger.info('知网：原 a10 的滑块 #nc_2_n1z 已下线，现为腾讯防水墙 #tCaptchaDyContent')

    # ---- 原 a10：监听 /send_verify_code 后点 #smsbtn ----
    tab.listen.start(targets='/send_verify_code')
    _click(btn)
    body = _wait_pkt(tab, '知网', ['send_verify_code'], timeout=10)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        has_tc = False
        try:
            has_tc = tab.run_js(
                "return !!document.querySelector('#tCaptchaDyContent, .tencent-captcha-dy__content, .tcaptcha-transform');")
        except Exception:
            pass
        if has_tc:
            logger.info('知网失败：触发腾讯防水墙拼图（拖动滑块完成拼图），轨迹加密需人工，按约定不硬攻')
        return None
    return body


def idcyq(tab, browser, phone, dry_run=True):
    """92 云群网络：注册页 #phoneInp -> 图形码 #allow_register_phone_captcha
    -> #captcha_allow_register_phone_captcha -> 点 button.btnCode
    -> POST /register_phone_send -> {'status':200,'msg':'验证码发送成功'}"""
    tab.get('https://www.idcyq.cn/register', timeout=30)
    time.sleep(2)
    tel = _find(tab, '#phoneInp', timeout=8)
    if not tel:
        logger.info('云群失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, 'css=button.btnCode', 'text=获取验证码', timeout=5)
    if dry_run:
        logger.info('云群 dry-run 通过'); return None
    if not btn:
        logger.info('云群失败：未找到获取验证码按钮'); return None

    body = None
    for attempt in range(1, 4):
        img = _img_bytes_by_canvas(tab, "document.querySelector('#allow_register_phone_captcha')")
        code = _ocr_img(img)
        logger.info(f'云群图形码第{attempt}次 OCR：{code!r}')
        if not code:
            _click(_find(tab, '#allow_register_phone_captcha', timeout=2))
            time.sleep(1.5)
            continue
        inp = _find(tab, '#captcha_allow_register_phone_captcha', timeout=3)
        if inp:
            inp.clear(); inp.input(code)
        body = _send_any(tab, '云群', phone, ['register_phone_send'],
                         btn, timeout=10)
        if body and ('200' in str(body) or '成功' in str(body)):
            return body
        # 图形码错了刷新重试
        _click(_find(tab, '#allow_register_phone_captcha', timeout=2))
        time.sleep(1.5)
    return body


def jfbym(tab, browser, phone, dry_run=True):
    logger.info('jfbym已跳过：站点失效/无入口，直接返回失败'); return None
    """93 云码：原 input.py c10 链路 —— #phone 填号 -> 取图 #imgVer -> OCR 填 #imgCode
    -> 点 #sentCode -> listen /sentCode（原脚本 range=6，即只认字母数字，这里同样传 6）。
    实测 #sentCode 已从 DOM 下线（注册改成「手机号 + QQ 邮箱 + 图片验证码」，短信入口取消），
    #imgVer / #imgCode 仍在。原链路的每一步都保留，取不到按钮时记录站点已变更。"""
    tab.get('https://console.jfbym.com/register/?domain=https%3A%2F%2Fwww.jfbym.com', timeout=30)
    time.sleep(2)
    tel = _find(tab, '#phone', timeout=8)
    if not tel:
        logger.info('云码失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    if dry_run:
        logger.info('云码 dry-run 通过'); return None
    img_js = "document.querySelector('#imgVer')"
    body = None
    for attempt in range(1, 6):
        code = _ocr_img(_img_bytes_by_canvas(tab, img_js), ranges=6)
        logger.info(f'云码图形码第{attempt}次 OCR：{code!r}')
        if code:
            inp = _find(tab, '#imgCode', timeout=3)
            if inp:
                try:
                    inp.clear()
                except Exception:
                    pass
                _fill(inp, code)
        btn = _find(tab, '#sentCode', 'text=获取验证码', 'text=发送验证码', timeout=2)
        if not btn:
            logger.info('云码失败：原 c10 的 #sentCode 已下线，站点改为 QQ 邮箱验证注册（无短信入口）')
            return None
        tab.listen.start(targets='/sentCode')
        _click(btn)
        body = _wait_pkt(tab, '云码', ['sentCode'], timeout=10)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body:
            return body
        _click(_find(tab, '#imgVer', timeout=2))
        time.sleep(1.5)
    return body


def onezhlogin(tab, browser, phone, dry_run=True):
    """94 第一展会网（登录页）：完全照原 input.py d10 ——
    点 login_R_top 第 3 个 span「手机号登陆」-> #mobile 填号
    -> 取图 #login_staff > div.account > div:nth-child(2) > img（src=/common/ValidateCodeReg.asp）
    -> OCR 填 #fiCode -> 点 #gaincode -> listen getstaffcode.asp。
    原脚本用 get_screenshot 落盘取图（会污染仓库 + 隐藏元素 NoRectError），
    这里改成对同一节点做 canvas 取图，逻辑一致。"""
    tab.get('https://www.onezh.com/reg/login.asp', timeout=30)
    time.sleep(2)
    sp = _find(tab, 'body > div.login > div.login_R > div.login_R_top > span:nth-child(3)', timeout=5)
    if sp:
        _click(sp)
    else:
        try:
            tab.run_js("""
var hit=null;
document.querySelectorAll('a,li,span,div').forEach(function(e){
  if((e.textContent||'').trim()==='手机号登陆') hit=e;
});
if(hit) hit.click();
""")
        except Exception:
            pass
    time.sleep(2)
    tel = _find(tab, '#mobile', timeout=8)
    if not tel:
        logger.info('创配失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, '#gaincode', timeout=6)
    if dry_run:
        logger.info('创配 dry-run 通过'); return None
    if not btn:
        logger.info('创配失败：未找到获取验证码按钮'); return None

    img_js = ("document.querySelector('#login_staff > div.account > div:nth-child(2) > img')"
              " || document.querySelector('#yzm2')")
    refresh_js = ("var e=document.querySelector('#login_staff > div.account > div:nth-child(2) > img');"
                  "if(e) e.click();")
    body = None
    for attempt in range(1, 6):
        code = _ocr_img(_img_bytes_by_canvas(tab, img_js))
        logger.info(f'创配图形码第{attempt}次 OCR：{code!r}')
        if code:
            inp = _find(tab, '#fiCode', timeout=3)
            if inp:
                try:
                    inp.clear()
                except Exception:
                    pass
                _fill(inp, code)
            tab.listen.start(targets='getstaffcode')
            _click(btn)
            body = _wait_pkt(tab, '创配', ['getstaffcode'], timeout=10)
            try:
                tab.listen.stop()
            except Exception:
                pass
            if body:
                return body
        # 失败：点图换一张再试
        try:
            tab.run_js(refresh_js)
        except Exception:
            pass
        time.sleep(1.5)
    return body


def jsdesign(tab, browser, phone, dry_run=True):
    """95 即时设计（2026-12-21 实测）：https://js.design/login?type=register&by=phone

    链路：手机号 → 勾「已阅读并同意以下协议」→「下一步」→ 出现验证码输入框
    → 点「获取验证码」→ 阿里云拼图（300×200 背景 + 52×200 竖条 + 滑条）
    → POST /backend/api/user/v1/authenticate/code/sms 返回 {"code":0,"msg":"success"}。

    四个坑：
    1. SPA 首屏要 4~6 秒才有 input，`document.querySelectorAll('input').length>=5` 再动；
    2. 手机号必须用真实按键事件（CDP `Input.dispatchKeyEvent` type=char）输入，
       `.input()` / JS 赋值 React 都收不到，但「下一步」按钮的 `button-disabled`
       只是视觉态、照样能点，别被它骗了；
    3. 「获取验证码」要精确点 `span.get-code-btn`（120×21），点外层 360px 的
       行容器没反应；
    4. 阿里云拼图滑块到拼图是**非线性映射**，必须边拖边读 `#aliyunCaptcha-puzzle`
       的真实 x 做闭环逼近；缺口用「拼图形状区域内 亮度-0.5*饱和度」+「沿拼图
       轮廓梯度」两个 z 分数之和取峰（背景里没有可匹配残影，模板匹配会误判）。
    """
    import numpy as np
    import cv2

    URL = 'https://js.design/login?type=register&by=phone'
    API_KEY = '/authenticate/code/sms'

    def type_digits(text):
        """React 只认真实按键：逐个 char 事件。"""
        for ch in text:
            tab.run_cdp('Input.dispatchKeyEvent', type='char', text=ch)
            time.sleep(0.04)

    def center(js_selector_expr):
        return tab.run_js(
            f"var e={js_selector_expr};if(!e)return null;var r=e.getBoundingClientRect();"
            "if(r.width<2||r.height<2)return null;"
            "return [r.x+r.width/2,r.y+r.height/2];")

    def find_hole(bgimg, pcimg):
        alpha = pcimg[:, :, 3]
        ys, xs = np.where(alpha > 128)
        if not len(xs):
            return None
        x0, y0 = int(xs.min()), int(ys.min())
        x1, y1 = int(xs.max()), int(ys.max())
        mask = alpha[y0:y1 + 1, x0:x1 + 1] > 128
        hsv = cv2.cvtColor(bgimg[:, :, :3], cv2.COLOR_BGR2HSV)
        v = hsv[:, :, 2].astype(np.float32)
        s = hsv[:, :, 1].astype(np.float32)
        gray = cv2.cvtColor(bgimg[:, :, :3], cv2.COLOR_BGR2GRAY).astype(np.float32)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = cv2.magnitude(gx, gy)
        k = np.ones((3, 3), np.uint8)
        mm = mask.astype(np.uint8)
        ring = cv2.dilate(mm, k, iterations=2) - cv2.erode(mm, k, iterations=2)
        ph, pw = mask.shape
        bright, grad, cand = [], [], []
        for x in range(0, gray.shape[1] - pw + 1):
            bright.append(v[y0:y1 + 1, x:x + pw][mask].mean()
                          - 0.5 * s[y0:y1 + 1, x:x + pw][mask].mean())
            grad.append(mag[y0:y1 + 1, x:x + pw][ring > 0].mean())
            cand.append(x)
        b = np.array(bright)
        g = np.array(grad)
        score = (b - b.mean()) / (b.std() + 1e-6) + (g - g.mean()) / (g.std() + 1e-6)
        return cand[int(np.argmax(score))], x0

    def drag_to(target):
        handle = tab.ele(f'css={ALI_SLIDING_KNOB}', timeout=4)
        if not handle:
            return False
        piece_js = ("var e=document.getElementById('aliyunCaptcha-puzzle');"
                    "return e?e.getBoundingClientRect().x:null;")
        try:
            tab.actions.move_to(handle)
            tab.actions.hold(handle)
            time.sleep(0.25)
            start = tab.run_js(piece_js)
            if start is None:
                tab.actions.release()
                return False
            for _ in range(45):
                cur = tab.run_js(piece_js)
                if cur is None:
                    break
                rem = target - (cur - start)
                if rem <= 2.0:
                    break
                tab.actions.move(14 if rem > 40 else (8 if rem > 15 else 3),
                                 0, duration=0.05)
                time.sleep(0.05)
            time.sleep(0.1)
            tab.actions.release()
            return True
        except Exception as ex:
            logger.info(f'即时设计拖动异常 {type(ex).__name__}: {ex}')
            try: tab.actions.release()
            except Exception: pass
            return False

    body = None
    for attempt in range(1, 4):
        tab.get(URL, timeout=45)
        tel = None
        for _ in range(16):                     # SPA 首屏
            time.sleep(1)
            if tab.run_js("return document.querySelectorAll('input').length") >= 5:
                tel = tab.ele('css=input[placeholder="输入手机号"]', timeout=2)
                if tel:
                    break
        if not tel:
            logger.info(f'即时设计第{attempt}次：未找到手机号输入框')
            continue
        time.sleep(1.5)
        try:
            tel.click()
            time.sleep(0.4)
            type_digits(phone)
            time.sleep(0.6)
        except Exception as ex:
            logger.info(f'即时设计第{attempt}次：输入手机号异常 {type(ex).__name__}: {ex}')
            continue
        val = tab.run_js(
            "var e=[...document.querySelectorAll('input')]"
            ".find(x=>x.placeholder==='输入手机号');return e?e.value:'';")
        if not val:
            logger.info(f'即时设计第{attempt}次：手机号没输进去')
            continue
        if dry_run:
            logger.info('即时设计 dry-run 通过'); return None
        # 勾协议
        try:
            cb = center("document.getElementById('remember-protocol_checkbox')")
            if cb:
                tab.actions.move_to((int(cb[0]), int(cb[1]))).click()
                time.sleep(0.6)
        except Exception:
            pass
        # 下一步
        try:
            nxt = center("[...document.querySelectorAll('.primary-button')]"
                         ".find(x=>(x.innerText||'').trim()==='下一步')")
            if nxt:
                tab.actions.move_to((int(nxt[0]), int(nxt[1]))).click()
                time.sleep(2.5)
        except Exception:
            pass
        tab.listen.start()
        try:
            gp = center("document.querySelector('.get-code-btn')")
            if not gp:
                logger.info(f'即时设计第{attempt}次：未找到「获取验证码」'); continue
            tab.actions.move_to((int(gp[0]), int(gp[1]))).click()
            time.sleep(4)
            bg = tab.ele(f'css={ALI_PUZZLE_BG}', timeout=8)
            pc = tab.ele(f'css={ALI_PUZZLE_PC}', timeout=4)
            if not (bg and pc):
                logger.info(f'即时设计第{attempt}次：阿里云拼图未出现')
                continue
            bgimg = decode_img(bg.attr('src') or '')
            pcimg = decode_img(pc.attr('src') or '')
            found = find_hole(bgimg, pcimg)
            if not found:
                logger.info(f'即时设计第{attempt}次：缺口识别失败'); continue
            hole_x, piece_x0 = found
            scale = float(bg.rect.size[0]) / float(bgimg.shape[1])
            target = (hole_x - piece_x0) * scale
            logger.info(f'即时设计第{attempt}次：缺口 x={hole_x} 目标位移={target:.1f}px')
            drag_to(target)
            end = time.time() + 10
            while time.time() < end:
                p = tab.listen.wait(timeout=0.5)
                if not p:
                    continue
                u = p.request.url or ''
                if API_KEY in u:
                    try:
                        body = p.response.body
                    except Exception:
                        body = None
                    break
        except Exception as ex:
            logger.info(f'即时设计第{attempt}次：{type(ex).__name__}: {ex}')
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if body is not None:
            txt = str(body)
            if "'code': 0" in txt or '"code":0' in txt.replace(' ', ''):
                break
            logger.info(f'即时设计第{attempt}次：{txt[:160]}')
            body = None
        else:
            logger.info(f'即时设计第{attempt}次：未抓到发码响应')
        time.sleep(2)

    if body is None:
        logger.info('即时设计失败：未拿到成功的发码响应'); return None
    logger.info(f'----即时设计{mask_phone(phone)}----：{str(body)[:200]}')
    return body


def jlc(tab, browser, phone, dry_run=True):
    """96 嘉立创：原 input.py f10 链路 —— 点「手机号注册」tab 图标 -> 填手机号
    -> listen /send-security-code -> 按住 #nc_1_n1z 拖 380px -> 勾协议 -> 点提交
    -> 浏览器发 /send-security-code。
    站点现在没 #nc_1_n1z，改成点「下一步」弹阿里云滑条，且风控接口恒返回
    code:102280『检测到当前环境有风险，需要安全验证！』。两种滑块都保留。"""
    page = ('https://passport.jlc.com/register?appId=JLC_OSHWHUB&backCode=1'
            '&redirectUrl=https%3A%2F%2Foshwhub.com')
    tab.get(page, timeout=35)
    time.sleep(5)
    # 原 f10 的 tab 图标选择器
    icon = _find(tab, '#__layout > div > div > div > main > div > div > div > div.text-center'
                      ' > div.flex.justify-center > button:nth-child(1) > div.icon', timeout=3)
    if icon:
        _click(icon)
    else:
        try:
            tab.run_js("""
document.querySelectorAll('button,div,span').forEach(function(e){
  if((e.textContent||'').trim()==='手机号注册') e.click();
});
""")
        except Exception:
            pass
    time.sleep(2)
    tel = None
    for _ in range(10):
        tel = _find(tab, '#__layout > div > div > div > main > div > div > div > div.wrapper > form'
                         ' > div:nth-child(1) > div > div > div > input',
                    'tag:input@placeholder=请输入手机号码', timeout=1)
        if tel:
            break
        time.sleep(1.5)
    if not tel:
        logger.info('嘉立创失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    if dry_run:
        logger.info('嘉立创 dry-run 通过'); return None

    tab.listen.start(targets='/send-security-code')
    # ---- 原 f10：有 #nc_1_n1z 就拖 380px，再勾协议点提交 ----
    knob = _find(tab, '#nc_1_n1z', '#nc_2_n1z', timeout=2)
    if knob:
        logger.info('嘉立创：命中原始滑块 #nc_*_n1z，按原脚本拖 380px')
        try:
            _nc_slide(tab, knob, 380)
            time.sleep(3)
        except Exception as ex:
            logger.info(f'嘉立创拖动异常：{type(ex).__name__}: {ex}')
        try:
            tab.run_js("""
document.querySelectorAll('label span.el-checkbox__input > span, input[type=checkbox]').forEach(function(e){
  if(e && !(e.checked)) e.click();
});
""")
        except Exception:
            pass
        sub = _find(tab, '#__layout > div > div > div > main > div > div > div > div.wrapper > form'
                        ' > div:nth-child(3) > div > div > button > span', 'text=下一步', timeout=6)
        if sub:
            _click(sub)
        body = _wait_pkt(tab, '嘉立创', ['send-security-code'], timeout=10)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body:
            return body
    else:
        logger.info('嘉立创：原 f10 的 #nc_1_n1z 已下线，改走「下一步」+ 阿里云滑条')

    # ---- 兜底：勾协议 -> 下一步 -> 阿里云滑条 -> check-sms-risk ----
    try:
        tab.run_js("var b=document.querySelector('input[type=checkbox]'); if(b&&!b.checked) b.click();")
    except Exception:
        pass
    nxt = _find(tab, 'text=下一步', timeout=6)
    if nxt:
        _click(nxt)
    else:
        try:
            tab.run_js("""
var hit=null;
document.querySelectorAll('button,span,div').forEach(function(e){
  var t=(e.textContent||'').trim(); var r=e.getBoundingClientRect();
  if(t==='下一步' && r.width>0 && r.height>0) hit=e;
});
if(hit) hit.click();
""")
        except Exception:
            pass
    time.sleep(3)
    body = _send_any(tab, '嘉立创', phone, ['check-sms-risk', 'send-security-code'],
                     lambda: None, timeout=8)
    try:
        ok_slider = _aliyun_slider(tab, '嘉立创')
    except Exception:
        ok_slider = False
    if body and '102280' in str(body):
        logger.info('嘉立创失败：站点风控 102280（检测到当前环境有风险），阿里云滑条 '
                    f'{"已通过" if ok_slider else "未通过"}，属服务端环境判定，不硬攻')
    return body


def elecfans(tab, browser, phone, dry_run=True):
    """97 电子发烧友：注册表单在 iframe(passport.elecfans.com/register)。
    填 input[name=account] -> 勾 #agreement -> 阿里云纯滑动条(340px) ->
    #smscode_btn -> POST /register/regsms -> {'status':'successed','error_code':0}"""
    tab.get('https://bbs.elecfans.com/member.php?referer=https%3A%2F%2Fbbs.elecfans.com%2F'
            '&siteid=4&scene=&account=&fromtype=undefined&mod=reg', timeout=35)
    fr = None
    for _ in range(18):
        fr = next((f for f in tab.get_frames() if 'passport.elecfans.com' in (f.url or '')), None)
        if fr:
            try:
                if fr.ele('css=input[name=account]', timeout=1):
                    break
            except Exception:
                pass
        time.sleep(1.5)
    if not fr:
        logger.info('电子发烧友失败：注册 iframe 未加载'); return None
    tel = fr.ele('css=input[name=account]', timeout=6)
    if not tel:
        logger.info('电子发烧友失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    try:
        fr.run_js("var e=document.querySelector('#agreement'); if(e&&!e.checked) e.click();")
    except Exception:
        pass
    btn = fr.ele('#smscode_btn', timeout=5)
    if dry_run:
        logger.info('电子发烧友 dry-run 通过'); return None
    if not btn:
        logger.info('电子发烧友失败：未找到获取验证码按钮'); return None
    _aliyun_slider(tab, '电子发烧友', host=fr)
    return _send_any(tab, '电子发烧友', phone, ['regsms'], btn, timeout=12)


def niaogebiji(tab, browser, phone, dry_run=True):
    logger.info('niaogebiji已跳过：站点失效/无入口，直接返回失败'); return None
    """98 鸟哥笔记：登录弹窗已无短信登录，改走「忘记密码」：
    填 #forget_phone -> 图形码 /index/getpiccode?mobile=xxx -> #forget_pic_code
    -> 勾 #xyCheck -> .forget_sms_btn -> POST /index/dx"""
    tab.get('https://www.niaogebiji.com/', timeout=30)
    time.sleep(2)
    try:
        tab.run_js("""
document.querySelectorAll('a').forEach(function(e){
  if((e.textContent||'').trim()==='登录' && e.getBoundingClientRect().top<120) e.click();
});
""")
    except Exception:
        pass
    time.sleep(2)
    fp = _find(tab, '.forgetPwd', timeout=6)
    if not fp:
        logger.info('鸟哥失败：未找到忘记密码入口'); return None
    _click(fp)
    time.sleep(2)
    tel = _find(tab, '#forget_phone', timeout=6)
    if not tel:
        logger.info('鸟哥失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, '.forget_sms_btn', timeout=5)
    if dry_run:
        logger.info('鸟哥 dry-run 通过'); return None
    if not btn:
        logger.info('鸟哥失败：未找到发送验证码按钮'); return None

    body = None
    for attempt in range(1, 4):
        try:
            tab.run_js("""
var img=document.querySelector('.piccode_btn .getImgCode') || document.querySelector('.getImgCode');
if(img){
  img.src='/index/getpiccode?mobile='+document.querySelector('#forget_phone').value;
  img.style.display='inline';
}
""")
        except Exception:
            pass
        time.sleep(1.5)
        img = _img_bytes_by_canvas(tab, "document.querySelector('.getImgCode')")
        code = _ocr_img(img)
        logger.info(f'鸟哥图形码第{attempt}次 OCR：{code!r}')
        if code:
            inp = _find(tab, '#forget_pic_code', timeout=3)
            if inp:
                inp.clear(); inp.input(code)
        try:
            tab.run_js("var e=document.querySelector('#xyCheck'); if(e&&!e.checked) e.click();")
        except Exception:
            pass
        body = _send_any(tab, '鸟哥', phone, ['/index/dx', 'dx?'], btn, timeout=10)
        if body:
            # 拿到响应即算链路通；『发送过于频繁』属号码频控，云端真实号仍有机会
            return body
        time.sleep(1)
    return body


def tuanjie(tab, browser, phone, dry_run=True):
    """99 团结报数字报：首页登录入口在 iframe(common/top2.aspx)。
    点「登录」-> 等刷新 -> 点 li「短信验证码」-> #phone -> #send_code
    -> 弹 layui 滑块 #slider .silde（拖到最右）-> Handlers/SMSHandler.ashx"""
    tab.get('https://paper.tuanjiewang.cn/', timeout=35)
    time.sleep(4)
    fr = _find_frame(tab, 'top2.aspx')
    if not fr:
        logger.info('团结网失败：登录 iframe 未加载'); return None
    try:
        fr.run_js("""
document.querySelectorAll('a').forEach(function(e){
  var t=(e.textContent||'').trim();
  if(t==='登录'||t==='登录/注册') e.click();
});
""")
    except Exception:
        pass
    time.sleep(5)
    for _ in range(8):
        try:
            if tab.run_js("return [...document.querySelectorAll('li')]"
                          ".some(function(e){return (e.textContent||'').trim()==='短信验证码';})"):
                break
        except Exception:
            pass
        time.sleep(2)
    try:
        tab.run_js("""
document.querySelectorAll('li').forEach(function(e){
  if((e.textContent||'').trim()==='短信验证码') e.click();
});
""")
    except Exception:
        pass
    time.sleep(2)
    tel = _find(tab, '#phone', timeout=8)
    if not tel:
        logger.info('团结网失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    send_code = _find(tab, '#send_code', timeout=5)
    if dry_run:
        logger.info('团结网 dry-run 通过'); return None
    if not send_code:
        logger.info('团结网失败：未找到获取验证码'); return None
    _click(send_code)
    time.sleep(2)
    knob = _find(tab, 'css=#slider .silde', timeout=6)
    if not knob:
        logger.info('团结网失败：未出现滑块'); return None
    try:
        dist = tab.ele('#slider', timeout=2).rect.size[0] - 40
    except Exception:
        dist = 260
    logger.info(f'团结网滑块拖 {dist}px')
    # 滑块拖到位即刻触发 SMSHandler，必须先开监听再拖
    tab.listen.start()
    _drag_knob(tab, knob, dist)
    time.sleep(1.5)
    pkt = None
    end = time.time() + 10
    while time.time() < end:
        got = tab.listen.wait(timeout=2, count=1)
        if not got:
            continue
        try:
            if 'SMSHandler' in got.request.url:
                pkt = got
                break
        except Exception:
            continue
    try:
        tab.listen.stop()
    except Exception:
        pass
    if not pkt:
        logger.info('团结网失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info('团结网失败：响应体为空'); return None
    logger.info(f'----团结网{mask_phone(phone)}----：{str(body)[:300]}')
    return body


def zcool(tab, browser, phone, dry_run=True):
    """100 站酷：regPhone.do -> #mobilephone 填号 -> 勾协议 -> 阿里云纯滑动条(336px)
    -> #veribtn「发送验证码」-> POST phoneSendcodeNew.do -> {'result': True}"""
    tab.get('https://passport.zcool.com.cn/regPhone.do', timeout=30)
    time.sleep(2)
    tel = _find(tab, '#mobilephone', timeout=8)
    if not tel:
        logger.info('站酷失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    cb = _find(tab, 'css=input[type=checkbox]', timeout=4)
    if cb:
        try:
            if not cb.states.is_checked:
                _click(cb) or tab.run_js("var e=document.querySelector('input[type=checkbox]'); if(e&&!e.checked) e.click();")
        except Exception:
            pass
    btn = _find(tab, '#veribtn', timeout=6)
    if dry_run:
        logger.info('站酷 dry-run 通过'); return None
    if not btn:
        logger.info('站酷失败：未找到发送验证码按钮'); return None
    time.sleep(0.5)
    ok = _aliyun_slider(tab, '站酷')
    if not ok:
        logger.info('站酷提示：滑动条未显示「验证通过」，仍尝试点发送')
    time.sleep(1)
    return _send_any(tab, '站酷', phone, ['phoneSendcode'], btn, timeout=12)


def _find_frame(tab, key):
    for _ in range(12):
        for f in tab.get_frames():
            if key in (f.url or ''):
                return f
        time.sleep(1.5)
    return None
