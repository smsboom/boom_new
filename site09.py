# -*- coding: utf-8 -*-
"""site09.py：站点 81-90（原 input.py 的 a9~j9）。
2026-12-10 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
验证码站点用 a8 框架（点图刷新->OCR->by_js 发送），滑块/不可达站点保留结构并日志说明原因。"""
import time
import base64
import random
import requests
from common import logger, mask_phone
from captcha import decode_img  # _sspai_puzzle 用，原漏导入
try:
    import ddddocr
except Exception:
    ddddocr = None
try:
    from captcha import solve_slider, HAS_CV2
except Exception:
    solve_slider, HAS_CV2 = None, False


def _find(tab, *sels, timeout=5):
    for sel in sels:
        try:
            e = tab.ele(sel, timeout=timeout)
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


def _send(tab, site, phone, target, click_fn, timeout=14):
    """监听 target -> 点击 -> 读响应 body，统一日志。target 可字符串或列表。"""
    tab.listen.start(targets=target)
    pkt = None
    try:
        if callable(click_fn):
            click_fn()
        else:
            _click(click_fn)
        pkt = tab.listen.wait(timeout=timeout)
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


def _img_bytes(tab, img):
    """隐藏验证码图取图：页面内 fetch src 转 base64（同源带 cookie），失败再试元素截图。"""
    if not img:
        return None
    src = img.attr('src') or ''
    if src.startswith('data:image'):
        try:
            return base64.b64decode(src.split(',', 1)[1])
        except Exception:
            pass
    if src:
        js = r"""const s=arguments[0];return new Promise(res=>{const i=new Image();i.onload=()=>{try{const c=document.createElement('canvas');c.width=i.width;c.height=i.height;c.getContext('2d').drawImage(i,0,0);res(c.toDataURL('image/png').split(',')[1]);}catch(e){res('')}};i.onerror=()=>res('');i.src=s;});"""
        try:
            b64 = tab.run_js(js, src)
            if b64:
                return base64.b64decode(b64)
        except Exception:
            pass
    try:
        raw = img.get_screenshot()
        return open(raw, 'rb').read() if isinstance(raw, str) else raw
    except Exception:
        return None


def _ocr(raw, ranges=6):
    if not ddddocr or not raw:
        return ''
    try:
        o = ddddocr.DdddOcr(show_ad=False)
        if ranges:
            o.set_ranges(ranges)
        r = o.classification(raw, probability=True)
        if isinstance(r, dict):
            return ''.join(r['charsets'][i.index(max(i))] for i in r['probability'])
        return str(r)
    except Exception as ex:
        logger.info(f'OCR失败：{type(ex).__name__}: {ex}')
        return ''


def _refresh_cap(img):
    if not img:
        return
    try:
        img.click()
    except Exception:
        try:
            img.click(by_js=True)
        except Exception:
            pass
    time.sleep(1)


def _solve_char(tab, img, cap, btn, site, phone, target, *, ranges=6,
                timeout=12, attempts=5, ok=None, btn_js=True, img_sel=None):
    """a8 通用字符验证码框架：点图刷新 -> 取图 -> OCR -> 填入 -> by_js 点发送 -> 监听。"""
    for _ in range(attempts):
        _refresh_cap(img)
        if img_sel:
            img = _find(tab, img_sel, timeout=3) or img
        raw = _img_bytes(tab, img)
        code = _ocr(raw, ranges)
        if not code:
            continue
        try:
            cap.clear()
        except Exception:
            pass
        cap.input(code)
        clicker = (lambda: btn.click(by_js=True)) if btn_js else (lambda: _click(btn))
        body = _send(tab, site, phone, target, clicker, timeout=timeout)
        if body:
            if ok is None:
                return body
            try:
                if ok(body):
                    return body
            except Exception:
                pass
        time.sleep(2)
    return None


# ---------- 81-90 ----------

def onezh(tab, browser, phone, dry_run=True):
    """81 第一展会网：注册页填登录名/密码/手机号 -> 图片验证码 #verifyCode
    -> #btn 获取验证码，接口 POST reg/registerCode.asp 返回 states:ok 成功。"""
    tab.get('https://www.onezh.com/reg/reg.asp', timeout=25)
    time.sleep(2)
    if not _find(tab, '#mobile', timeout=5):
        logger.info('第一展会失败：未找到注册表单（页面改版）'); return None
    _find(tab, '#loginname').input('testuser8823')
    _find(tab, '#password1').input('abc123456')
    _find(tab, '#password2').input('abc123456')
    _find(tab, '#mobile').input(phone)
    img = _find(tab, 'css=img[src*=ValidateCode]', timeout=4)
    cap = _find(tab, '#verifyCode', timeout=4)
    btn = _find(tab, '#btn', timeout=4)
    if not (img and cap and btn):
        logger.info('第一展会失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('第一展会 dry-run 通过'); return None
    return _solve_char(tab, img, cap, btn, '第一展会', phone, 'registerCode.asp',
                       ranges=0, timeout=12, attempts=5,
                       # 响应是 Python dict 单引号格式 {'states': 'ok', 'message': '发送成功!'}，
                       # 不能只匹配 JSON 双引号；用 states:ok 或「发送成功」判定，且排除 err
                       ok=lambda b: ('发送成功' in str(b) or "'states': 'ok'" in str(b) or '"states":"ok"' in str(b).replace(' ', ''))
                                    and 'err' not in str(b).lower())


def sony(tab, browser, phone, dry_run=True):
    """82 索尼中国（2026-12 改版）：新 IDaaS 注册页
    https://login.sonystyle.com.cn/selfcare/register.html

    链路：手机号 + 勾「同意如下所有条款」-> 获取验证码 -> 阿里云拼图滑块
    -> POST /api/portal/user/sms/send 返回 {"code":"200","msg":"操作成功"}。

    实测要点：
    - 老的 sonystyle.com.cn/sonyclub 弹层已废弃（`_api.HybrisAPI.sendOTP()` 返回空串，
      header 的「登入/注册」点击处理被 `return` 掉了），必须走 login.sonystyle.com.cn；
    - 直连 www.sonystyle.com.cn 在无头浏览器里返回 403，要先伪装桌面 UA；
    - 注册页是 React SPA，手机号必须用真实键盘输入（直接写 value 不会触发 onChange）；
    - 阿里云拼图 `#aliyunCaptcha-img`(296x200 → 显示 300) + `#aliyunCaptcha-puzzle`
      (竖条 52x200，拼图块在 alpha 包围盒内)；缺口判定用
      「拼图形状区域的亮度-饱和度」+「拼图轮廓处梯度」两个分量的 z 分数之和取峰；
    - 关键：滑块到拼图是**非线性映射**（鼠标 40/80/120/160px 时拼图只移动
      8.75/28.9/60.3/103.2px），按 1:1 拖一定过不了，必须边拖边读
      `#aliyunCaptcha-puzzle` 的真实 x 做闭环逼近。
    """
    try:
        import numpy as np
        import cv2
    except Exception as ex:
        logger.info(f'索尼中国失败：缺少 cv2/numpy {ex}'); return None
    try:
        tab.set.user_agent(
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0')
    except Exception:
        pass
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://login.sonystyle.com.cn/selfcare/register.html', timeout=40)
    time.sleep(5)
    tel = None
    for e in tab.eles('tag:input'):
        try:
            if (e.attr('type') or 'text') == 'text' and e.rect.size[0] > 50:
                tel = e
                break
        except Exception:
            continue
    if not tel:
        logger.info('索尼中国失败：未找到手机号输入框'); return None
    try:
        tab.actions.move_to(tel)
        tab.actions.click()
        time.sleep(0.2)
        tab.actions.type(phone)
    except Exception as ex:
        logger.info(f'索尼中国失败：手机号输入异常 {type(ex).__name__}: {ex}'); return None
    time.sleep(0.4)
    # 勾选协议（自定义复选框，点内层小方块才生效）
    try:
        box = tab.run_js(
            "var e=document.querySelector('.paraui-v3-checkbox .checkbox-box-inner');"
            "if(!e)return null;var r=e.getBoundingClientRect();"
            "return [r.x+r.width/2,r.y+r.height/2];")
        if box:
            tab.actions.move_to((int(box[0]), int(box[1]))).click()
            time.sleep(0.6)
    except Exception:
        pass
    if dry_run:
        logger.info('索尼中国 dry-run 通过'); return None

    def click_get_code():
        pos = tab.run_js(
            "var es=[...document.querySelectorAll('div,span,button')].filter(e=>"
            "/get-check-code/.test(e.className||'')&&e.getBoundingClientRect().width>0);"
            "if(!es.length)return null;var r=es[0].getBoundingClientRect();"
            "return [r.x+r.width/2,r.y+r.height/2];")
        if not pos:
            return False
        try:
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
            return True
        except Exception:
            return False

    def find_hole(bgimg, pcimg):
        """拼图块形状区域内：亮度-0.5*饱和度 越高越像"被涂白的缺口"，
        再叠加「沿拼图轮廓的梯度」分量，两个 z 分数相加取峰。"""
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
        """闭环拖动：边移动鼠标边读拼图实际 x（滑块→拼图是非线性映射）。"""
        handle = tab.ele('#aliyunCaptcha-sliding-slider', timeout=4)
        if not handle:
            return False
        piece_x = ("var e=document.getElementById('aliyunCaptcha-puzzle');"
                   "return e?e.getBoundingClientRect().x:null;")
        try:
            tab.actions.move_to(handle)
            tab.actions.hold(handle)
            time.sleep(0.25)
            start = tab.run_js(piece_x)
            if start is None:
                tab.actions.release()
                return False
            for _ in range(45):
                cur = tab.run_js(piece_x)
                if cur is None:
                    break
                rem = target - (cur - start)
                if rem <= 2.0:
                    break
                step = 14 if rem > 40 else (8 if rem > 15 else 3)
                tab.actions.move(step, 0, duration=0.05)
                time.sleep(0.05)
            time.sleep(0.1)
            tab.actions.release()
            return True
        except Exception as ex:
            logger.info(f'索尼中国拖动异常 {type(ex).__name__}: {ex}')
            try: tab.actions.release()
            except Exception: pass
            return False

    tab.listen.start(targets='')
    try:
        if not click_get_code():
            logger.info('索尼中国失败：未找到「获取验证码」'); return None
        sms_body = None
        for attempt in range(1, 6):
            bg = None
            for _ in range(20):
                bg = tab.ele('#aliyunCaptcha-img', timeout=1)
                if bg:
                    break
                time.sleep(0.4)
            if not bg:
                logger.info(f'索尼中国第{attempt}次：验证码弹层未出现'); break
            pc = tab.ele('#aliyunCaptcha-puzzle', timeout=4)
            try:
                import base64
                def _raw(el):
                    src = el.attr('src') or ''
                    if not src.startswith('data:'):
                        return None
                    return base64.b64decode(src.split(',', 1)[1])
                bgraw, pcraw = _raw(bg), _raw(pc) if pc else None
                if not bgraw or not pcraw:
                    raise ValueError('图片不是 data URL')
                bgimg = cv2.imdecode(np.frombuffer(bgraw, np.uint8), cv2.IMREAD_UNCHANGED)
                pcimg = cv2.imdecode(np.frombuffer(pcraw, np.uint8), cv2.IMREAD_UNCHANGED)
                found = find_hole(bgimg, pcimg)
                if not found:
                    raise ValueError('缺口定位失败')
                hole_x, piece_x0 = found
                scale = float(bg.rect.size[0]) / float(bgimg.shape[1])
                target = (hole_x - piece_x0) * scale
                logger.info(f'索尼中国第{attempt}次：缺口 x={hole_x} 目标位移={target:.1f}px')
            except Exception as ex:
                logger.info(f'索尼中国第{attempt}次：{type(ex).__name__}: {ex}')
                click_get_code(); time.sleep(3); continue
            drag_to(target)
            # 等发码请求
            end = time.time() + 8
            while time.time() < end:
                p = tab.listen.wait(timeout=0.5)
                if not p:
                    continue
                u = p.request.url or ''
                if '/api/portal/user/sms/send' in u:
                    try:
                        sms_body = p.response.body
                    except Exception:
                        sms_body = None
                    break
            if sms_body is not None:
                break
            logger.info(f'索尼中国第{attempt}次：验证未通过，换一张')
            time.sleep(1.2)
            # 换一张：点弹层刷新，不行就重新点「获取验证码」
            try:
                tab.run_js("var e=document.querySelector('.aliyun-captcha [class*=refresh]');"
                           "if(e)e.click();")
            except Exception:
                pass
            time.sleep(1.5)
            if not tab.ele('#aliyunCaptcha-img', timeout=1):
                click_get_code()
                time.sleep(3)
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if sms_body is None:
        logger.info('索尼中国失败：未拿到发码响应'); return None
    txt = str(sms_body)
    if "'code': '200'" in txt or '"code":"200"' in txt.replace(' ', ''):
        logger.info(f'----索尼中国{mask_phone(phone)}----：{txt[:300]}')
        return sms_body
    logger.info(f'索尼中国失败：{txt[:200]}')
    return None


def alo7(tab, browser, phone, dry_run=True):
    """Alo7 / 爱乐奇老师端：注册老师账号（图片验证码 ddddocr 自动识别）。

    面板 SPA 改版后的真实链路（2026-12 实测）：
      打开 /#/teacher -> 点右下角「立即注册」-> 填手机号 ->
      图片验证码（img.noisy-code, GET /uniform_account/register/captcha）->
      POST /uniform_account/register/sms_verify_code 发激活码短信 ->
      （SMS_CODE 环境变量给了就继续）填激活码+密码 -> 勾协议 ->
      POST /uniform_account/register 完成注册。

    全自包含：所有用到的常量和辅助函数都写在函数体内，函数外只传入 tab / browser / phone / dry_run。
    dry_run=True 只打开注册面板 + 识别一张图片验证码，不发短信。
    环境变量 SMS_CODE 填了激活码就继续完成注册（同一次运行里要用掉）。
    """
    import base64
    import json
    import os
    import random
    import re
    import string
    import time

    BASE = 'https://login.alo7.com'
    PAGE_URL = BASE + '/#/teacher'
    ROLE = 'teacher'
    CAPTCHA_TRIES = 5
    SMS_TRIES = 6

    # 服务端 400 时返回 {"fail_reason": "..."} 的中文对照
    FAIL_MSG = {
        'invalid_captcha': '图片验证码错误',
        'invalid_mobile_phone': '手机号无效',
        'unused_mobile_phone': '该手机号尚未注册',
        'mobile_phone_registered': '该手机号已注册（走登录流程）',
        'sms_verify_code_retry_times_max': '短信验证码错误次数过多，需重新获取',
        'sms_delivery_unknown': '短信发送状态未知（手机号无效或短信通道异常）',
        'sms_delivery_fail': '短信发送失败',
        'invalid_sms_verify_code': '激活码无效',
        'wrong_sms_verify_code': '激活码错误',
        'expired_sms_verify_code': '激活码已过期',
        'invalid_password': '密码不符合规则',
    }

    def log(msg):
        print(msg, flush=True)

    def mask_phone(p):
        p = str(p or '')
        return p[:3] + '****' + p[-4:] if len(p) >= 7 else '***'

    _ocr_box = {}

    def get_ocr():
        if 'o' not in _ocr_box:
            import ddddocr
            _ocr_box['o'] = ddddocr.DdddOcr(show_ad=False)
        return _ocr_box['o']

    def page_get_captcha_bytes():
        """在 login.alo7.com 页面里用同步 XHR 取注册图片验证码（Cookie 由浏览器自动带上）。"""
        js = (
            "var x = new XMLHttpRequest();"
            "x.open('GET', arguments[0], false);"
            "x.overrideMimeType('text/plain; charset=x-user-defined');"
            "x.send();"
            "if (x.status !== 200) { return 'ERR|' + x.status; }"
            "var t = x.responseText || '';"
            "var s = '';"
            "for (var i = 0; i < t.length; i++) { s += String.fromCharCode(t.charCodeAt(i) & 255); }"
            "return 'OK|' + btoa(s);"
        )
        url = '/uniform_account/register/captcha?' + str(int(time.time() * 1000))
        r = tab.run_js(js, url) or ''
        if not r.startswith('OK|'):
            raise RuntimeError('GET captcha 失败: %s' % r[:200])
        return base64.b64decode(r[3:])

    def page_post(path, payload):
        """在页面里用同步 XHR POST JSON，返回 (status, data_or_{}, raw_text)。"""
        js = (
            "var x = new XMLHttpRequest();"
            "x.open('POST', arguments[0], false);"
            "x.setRequestHeader('Content-Type', 'application/json');"
            "x.send(arguments[1]);"
            "return x.status + '|' + (x.responseText || '');"
        )
        raw = tab.run_js(js, path, json.dumps(payload)) or ''
        status_s, _, text = raw.partition('|')
        try:
            status = int(status_s)
        except ValueError:
            status = 0
        try:
            data = json.loads(text) if text else {}
            if not isinstance(data, dict):
                data = {}
        except ValueError:
            data = {}
        return status, data, text

    def recognize_captcha():
        ocr = get_ocr()
        last = ''
        for i in range(1, CAPTCHA_TRIES + 1):
            try:
                img = page_get_captcha_bytes()
            except Exception as e:
                last = '%s: %s' % (type(e).__name__, e)
                log('爱乐奇：第%d次取图片验证码失败 %s，重试' % (i, last))
                time.sleep(0.5)
                continue
            text = (ocr.classification(img) or '').strip()
            if re.fullmatch(r'\d{4}', text):
                return text
            last = repr(text)
            log('爱乐奇：第%d次图片验证码识别异常 %s，换一张重试' % (i, last))
            time.sleep(0.4)
        raise RuntimeError('图片验证码识别失败（最后 %s）' % last)

    def send_register_sms():
        for attempt in range(1, SMS_TRIES + 1):
            text = recognize_captcha()
            status, data, raw = page_post(
                '/uniform_account/register/sms_verify_code',
                {'mobile_phone': phone, 'captcha': text, 'role': ROLE})
            if status == 200 and not data.get('fail_reason'):
                log('爱乐奇：第%d次图片验证码 %s 通过，激活码短信已发送到 %s'
                    % (attempt, text, mask_phone(phone)))
                return True
            reason = data.get('fail_reason') or ('http_%s' % status)
            if reason == 'invalid_captcha':
                log('爱乐奇：第%d次识别为 %s，图片验证码未通过，换一张重试' % (attempt, text))
                time.sleep(0.4)
                continue
            log('爱乐奇失败：发送激活码失败 %s（%s）%s'
                % (reason, FAIL_MSG.get(reason, ''), (' ' + raw[:200]) if raw else ''))
            return False
        log('爱乐奇失败：图片验证码连续 %d 次未通过，放弃发送激活码' % SMS_TRIES)
        return False

    def submit_register(sms_code, password):
        status, data, raw = page_post('/uniform_account/register', {
            'mobile_phone': phone,
            'password': password,
            'sms_verify_code': sms_code,
            'role': ROLE,
        })
        if status == 200 and not data.get('fail_reason'):
            return True, data, raw
        reason = data.get('fail_reason') or ('http_%s' % status)
        return False, reason, raw

    def gen_password():
        # 字母+数字混排，满足站点密码规则；日志里告知用户
        body = ''.join(random.choice(string.ascii_letters + string.digits)
                       for _ in range(10))
        return 'Aa1' + body

    sms_code = (os.environ.get('SMS_CODE') or '').strip() or None

    # ---- 主流程 ----
    log('爱乐奇：打开老师登录页 %s' % PAGE_URL)
    try:
        tab.get(PAGE_URL)
    except Exception as e:
        log('爱乐奇失败：打开页面出错 %s: %s' % (type(e).__name__, e))
        return None
    time.sleep(1.5)

    # 点右下角「立即注册」切到注册面板
    try:
        reg_btn = tab.ele('xpath://span[contains(text(),"立即注册")]', timeout=6)
        if reg_btn:
            reg_btn.click()
            log('爱乐奇：已点击「立即注册」')
        else:
            log('爱乐奇失败：未找到「立即注册」入口（页面可能又改版）')
            return None
    except Exception as e:
        log('爱乐奇失败：点击「立即注册」出错 %s: %s' % (type(e).__name__, e))
        return None
    time.sleep(1.5)

    # 填手机号
    try:
        tel = tab.ele('css=input.tel-num', timeout=6)
        if not tel:
            log('爱乐奇失败：注册面板未找到手机号输入框')
            return None
        tel.input(phone)
    except Exception as e:
        log('爱乐奇失败：填手机号出错 %s: %s' % (type(e).__name__, e))
        return None

    # 图片验证码（dry_run 也做：验证取图接口 + ddddocr 可用）
    try:
        sample = recognize_captcha()
        cap_input = tab.ele('css=input.code-img', timeout=4)
        if cap_input:
            cap_input.input(sample)
    except Exception as e:
        log('爱乐奇失败：%s: %s' % (type(e).__name__, e))
        return None
    log('爱乐奇：图片验证码识别成功（示例 %s，ddddocr 可用）' % sample)

    if dry_run:
        log('爱乐奇 dry-run 通过：注册面板打开 + 图片验证码识别成功，未发短信')
        return 'dry-run-ok'

    if not sms_code:
        if not send_register_sms():
            return None
        log('爱乐奇：激活码短信已发送到 %s；本次未提供 SMS_CODE，只发码不注册' % mask_phone(phone))
        return 'sent'

    log('爱乐奇：提供 SMS_CODE=%s，继续完成注册 ...' % mask_phone(sms_code))
    password = gen_password()
    log('爱乐奇：本次注册密码为 %s（请自行记录）' % password)
    try:
        tab.ele('css=input.validation', timeout=4).input(sms_code)
        tab.ele('css=input.password', timeout=4).input(password)
        tab.ele('css=input.pwcpy', timeout=4).input(password)
        tab.run_js("var e=document.querySelector('#agreement');"
                   "if(e&&!e.checked) e.click();")
    except Exception as e:
        log('爱乐奇失败：填注册表单出错 %s: %s' % (type(e).__name__, e))
        return None
    time.sleep(0.5)

    ok, info, raw = submit_register(sms_code, password)
    if not ok:
        log('爱乐奇失败：注册失败 %s（%s）%s'
            % (info, FAIL_MSG.get(info, ''), (' ' + str(raw)[:200]) if raw else ''))
        return None
    log('爱乐奇：注册成功')
    try:
        tab.get_screenshot(path='aileqi-register-ok.png')
        log('爱乐奇：已保存截图 aileqi-register-ok.png')
    except Exception as e:
        log('爱乐奇：截图出错 %s: %s' % (type(e).__name__, e))
    return 'register-ok'


def hstong(tab, browser, phone, dry_run=True):
    """84 华盛通：登录页勾协议 -> 手机号 + 字符验证码 -> POST /passport/rest/login/sms/code
    返回 success:True 成功（本地实测通过）。"""
    tab.get('https://www.hstong.com/passport/login', timeout=25)
    time.sleep(3)
    tel = _find(tab, 'css=input[type=tel]', timeout=5)
    if not tel:
        logger.info('华盛通失败：未找到手机号输入框'); return None
    tab.run_js("const e=document.querySelector('#js-login-sms-agreements');if(e&&!e.checked)e.click();")
    tel.input(phone)
    img = _find(tab, 'css=img[src*=captcha]', timeout=4)
    cap = _find(tab, 'css=input[placeholder*=字符]', timeout=4)
    btn = _find(tab, 'text=获取短信验证码', 'text=获取验证码', 'css=a.get-code', timeout=4)
    if not (img and cap and btn):
        logger.info('华盛通失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('华盛通 dry-run 通过'); return None
    return _solve_char(tab, img, cap, btn, '华盛通', phone, 'rest/login/sms/code',
                       ranges=6, timeout=12, attempts=5,
                       ok=lambda b: 'success' in str(b).lower() and ('true' in str(b).lower() or "'00000'" in str(b)))


def ibaotu(tab, browser, phone, dry_run=True):
    """85 包图网：登录弹窗切手机登录 -> #refactor-phone-input -> 点 #refactor-code-click
    弹出**阿里云纯滑动条** #aliyunCaptcha-sliding-slider（不是网易易盾），拖到最右
    出现「验证通过!」后再点发送 -> sendOutCodeNew 返回 {'status': 1}。"""
    tab.get('https://ibaotu.com/sy/?spm=xmpdh&ref=pidoutv.com', timeout=25)
    time.sleep(3)
    entry = _find(tab, 'text=登录', 'css=.login-type-icon', timeout=5)
    if entry:
        try:
            entry.click()
        except Exception:
            entry.click(by_js=True)
        time.sleep(1)
    phone_tab = _find(tab, 'css=.phone-login-sub', 'text=手机登录', timeout=4)
    if phone_tab:
        _click(phone_tab)
        time.sleep(1)
    tel = _find(tab, '#refactor-phone-input', timeout=5)
    if not tel:
        logger.info('包图失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, '#refactor-code-click', timeout=4)
    if dry_run:
        logger.info('包图 dry-run 通过'); return None
    if not btn:
        logger.info('包图失败：未找到发送按钮'); return None
    # 第一次点发送 -> 弹阿里云滑动条（无感/拼图都不做，纯 412px 滑动条拖到底）
    _click(btn)
    time.sleep(3)
    slider = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=5)
    if slider:
        try:
            bw = tab.run_js(
                "const e=document.querySelector('#aliyunCaptcha-sliding-body');"
                "return e?e.getBoundingClientRect().width:0") or 412
            dist = float(bw) - 40
            tab.actions.move_to(slider)
            tab.actions.hold()
            cur = 0.0
            for i in range(1, 41):
                t = i / 40.0
                dx = (dist * t - cur) + random.uniform(-0.5, 0.5)
                tab.actions.move(dx, random.uniform(-0.4, 0.4), duration=0.04)
                cur += dx
                time.sleep(0.02)
            time.sleep(0.4)
            tab.actions.release()
            time.sleep(2.5)
            txt = tab.run_js(
                "const e=document.querySelector('#aliyunCaptcha-sliding-wrapper');"
                "return e?e.innerText:''") or ''
            logger.info(f'包图滑动条：{txt.strip()!r}')
        except Exception as ex:
            logger.info(f'包图滑块异常：{type(ex).__name__}: {ex}')
    else:
        logger.info('包图未弹出滑动条，直接尝试发送')
    time.sleep(0.5)
    return _send(tab, '包图', phone, 'sendOutCodeNew', lambda: _click(btn), timeout=14)




def mockplus(tab, browser, phone, dry_run=True):
    """87 慕客 mockplus：注册页 #captcha-phone -> #phone-register-first-button
    -> 阿里云「纯滑动条」(#aliyunCaptcha-sliding-body 宽 360，滑块 40，需拖 320)
    -> POST /alismsVerify，返回 payload.captchaVerifyResult=True 才算发码成功。

    手势要点（2026-12-22 调整）：
      - 用 **原始 CDP Input.dispatchMouseEvent** 发事件，mousemove 必须带 buttons=1
        （DrissionPage 的 actions.move 组合在部分站点会被识别成"未按住"，轨迹作废）；
      - 轨迹：按下前先小幅晃动 -> 按住停顿 150~280ms -> 先慢后快再减速，
        步长/间隔随机，中途两次微停顿，末段轻微过冲再回正 -> 松开；
      - 拖距必须用 body 宽 - 滑块宽（320），不能用滑块自身宽度。

    服务端可能返回 captchaVerifyResult=False（客户端滑块已通过、阿里云 CertifyId 也 Success），
    常见两种：error 里有「请稍后再请求新的手机验证码」= 号码/频率限制；
    只有 False 没有 error = 站点侧验签未通过（账号/额度问题），换手势也未必有用。
    """
    tab.get('https://user.mockplus.cn/signup', timeout=30)
    time.sleep(3)
    tel = _find(tab, '#captcha-phone', timeout=6)
    if not tel:
        logger.info('慕客失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, '#phone-register-first-button', timeout=4)
    if dry_run:
        logger.info('慕客 dry-run 通过'); return None
    if not btn:
        logger.info('慕客失败：未找到下一步按钮'); return None

    def _mouse(kind, x, y, buttons=1):
        tab.run_cdp('Input.dispatchMouseEvent', type=kind, x=float(x), y=float(y),
                    button='left', buttons=int(buttons), clickCount=1)

    def _drag(slider, body_el):
        sw, sh = slider.rect.size
        sx, sy = slider.rect.location
        bw = float(body_el.rect.size[0])
        dist = bw - float(sw)
        cx, cy = sx + sw / 2.0, sy + sh / 2.0
        # 按下前晃两下
        for _ in range(3):
            _mouse('mouseMoved', cx + random.uniform(-6, 6), cy + random.uniform(-4, 4), 0)
            time.sleep(random.uniform(0.06, 0.16))
        _mouse('mouseMoved', cx, cy, 0)
        time.sleep(random.uniform(0.10, 0.20))
        _mouse('mousePressed', cx, cy, 1)
        time.sleep(random.uniform(0.15, 0.28))
        n = random.randint(34, 46)
        total = random.uniform(0.9, 1.5)
        cur = 0.0
        for i in range(1, n + 1):
            p = i / float(n)
            if p < 0.2:
                e = 0.1 * (p / 0.2) ** 2
            elif p < 0.8:
                e = 0.1 + (p - 0.2) * 1.2
            else:
                e = 0.82 + 0.22 * (1 - ((1 - p) / 0.2) ** 2)
            target = dist * min(1.03, e)
            dx = target - cur
            _mouse('mouseMoved', cx + cur + dx,
                   cy + (random.uniform(-0.8, 0.8) if i % 3 else 0), 1)
            cur += dx
            time.sleep(total / n * random.uniform(0.6, 1.5))
            if i in (5, 9):
                time.sleep(random.uniform(0.06, 0.14))
        _mouse('mouseMoved', cx + dist, cy + 0.5, 1)
        time.sleep(random.uniform(0.10, 0.20))
        _mouse('mouseReleased', cx + dist, cy + 0.5, 0)
        return dist

    for attempt in range(1, 4):
        tab.listen.start(targets='alismsVerify')
        _click(btn)
        slider = None
        for _ in range(20):
            time.sleep(0.5)
            slider = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=1)
            if slider:
                break
        body_el = _find(tab, '#aliyunCaptcha-sliding-body', timeout=2) if slider else None
        if not (slider and body_el):
            logger.info(f'慕客第{attempt}次：滑动条未出现')
            try:
                tab.listen.stop()
            except Exception:
                pass
            time.sleep(1)
            continue
        try:
            dist = _drag(slider, body_el)
            logger.info(f'慕客第{attempt}次：已拖动 {dist:.0f}px')
        except Exception as ex:
            logger.info(f'慕客第{attempt}次：拖拽异常 {type(ex).__name__}: {ex}')
            try:
                tab.listen.stop()
            except Exception:
                pass
            continue

        body = None
        end = time.time() + 15
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=1)
            except Exception:
                continue
            if pkt:
                try:
                    body = pkt.response.body
                except Exception:
                    body = None
                if body is not None:
                    break
        try:
            tab.listen.stop()
        except Exception:
            pass
        logger.info(f'----慕客{mask_phone(phone)}----：{str(body)[:300]}')
        if body is None:
            time.sleep(1.5)
            continue
        s = str(body)
        if "'captchaVerifyResult': True" in s or '"captchaVerifyResult": true' in s.replace(' ', ''):
            return body
        if '请稍后' in s:
            logger.info('慕客失败：站点限流（稍后再请求），不是手势问题')
            return None
        if '无法发送验证码' in s:
            logger.info('慕客失败：站点侧短信通道/验签未通过（客户端滑块已过），非手势问题')
            return None
        # 只有 captchaVerifyResult=False、没有 error：站点侧验签没过，换个新页面再来一次
        logger.info(f'慕客第{attempt}次：验签返回 False，重开页面重试')
        try:
            tab.get('https://user.mockplus.cn/signup', timeout=30)
            time.sleep(3)
            tel2 = _find(tab, '#captcha-phone', timeout=6)
            if tel2:
                tel2.input(phone)
            btn = _find(tab, '#phone-register-first-button', timeout=4) or btn
        except Exception:
            pass
        time.sleep(1.5)
    logger.info('慕客失败：多次尝试未发码')
    return None

def madmen(tab, browser, phone, dry_run=True):
    """88 广告狂人 mad-men.com：站点当前返回错误页，页面不可达，保留结构记失败原因。"""
    tab.get('https://www.mad-men.com/', timeout=25)
    time.sleep(3)
    entry = _find(tab, 'text=登录', 'text=注册', timeout=5)
    if not entry:
        logger.info('广告狂人失败：站点不可达/错误页'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    tel = _find(tab, 'css=input[type=text]', 'css=input[placeholder*=手机]', timeout=5)
    if not tel:
        logger.info('广告狂人失败：未找到手机号输入框'); return None
    tel.input(phone)
    img = _find(tab, 'css=form img', timeout=4)
    cap = _find(tab, 'css=form input[type=text]', timeout=4)
    btn = _find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)
    if dry_run:
        logger.info('广告狂人 dry-run 通过'); return None
    if not (img and cap and btn):
        logger.info('广告狂人失败：未找到验证码/发送按钮'); return None
    return _solve_char(tab, img, cap, btn, '广告狂人', phone, 'sendRegisterCode',
                       ranges=6, timeout=12, attempts=4,
                       ok=lambda b: '10000' in str(b))




def sspai(tab, browser, phone, dry_run=True):
    """90 少数派 sspai：登录页 input.phone__input 填号 -> 点「登录 / 注册」
    -> 弹阿里云验证码 2.0 的「点击验证」复选框（#aliyunCaptcha-checkbox-icon，
    不是滑块，也不是滑动条）-> 点一下即「验证通过」并自动发
    /api/v1/user/phone/verify/code/login/verify/code/send -> {'error': 0}。"""
    tab.get('https://sspai.com/login', timeout=25)
    time.sleep(3)
    tel = _find(tab, 'css=input.phone__input', 'css=input[name=username]',
                'css=.comp__PhoneInput input', timeout=6)
    if not tel:
        logger.info('少数派失败：未找到手机号输入框'); return None
    try:
        tel.click()
        time.sleep(0.3)
    except Exception:
        pass
    tel.input(phone)
    time.sleep(0.5)
    btn = _find(tab, 'text=登录 / 注册', timeout=5)
    if dry_run:
        logger.info('少数派 dry-run 通过'); return None
    if not btn:
        logger.info('少数派失败：未找到登录按钮'); return None
    # 点登录 -> 弹阿里云「点击验证」面板
    _click(btn)
    time.sleep(2.5)
    box = _find(tab, '#aliyunCaptcha-checkbox-icon', '#aliyunCaptcha-checkbox-wrapper',
                '#aliyunCaptcha-checkbox-body', timeout=8)
    if not box:
        # 风控升级时会从「点击验证」变成阿里云拼图，走拼图兜底
        if tab.ele('#aliyunCaptcha-img', timeout=1):
            logger.info('少数派：点击验证框没出现，验证码升级为阿里云拼图，改用拼图求解')
            return _send(tab, '少数派', phone, 'code/send',
                         lambda: _sspai_puzzle(tab), timeout=22)
        logger.info('少数派失败：未出现阿里云点击验证框'); return None

    def _verify():
        try:
            tab.actions.move_to(box)
            time.sleep(0.2)
        except Exception:
            pass
        _click(box)

    return _send(tab, '少数派', phone, 'code/send', _verify, timeout=14)


def _sspai_puzzle(tab):
    """少数派兜底：阿里云拼图（300×200 背景 + 52×200 竖条）。
    缺口用「拼图形状区域内 亮度-0.5*饱和度」+「沿拼图轮廓梯度」两个 z 分数取峰；
    滑块→拼图是非线性映射，边拖边读 #aliyunCaptcha-puzzle 的 x 闭环逼近。"""
    import numpy as np
    import cv2

    bg = _find(tab, '#aliyunCaptcha-img', timeout=6)
    pc = _find(tab, '#aliyunCaptcha-puzzle', timeout=4)
    if not (bg and pc):
        logger.info('少数派拼图：图片没找到'); return False
    try:
        bgimg = decode_img(bg.attr('src') or '')
        pcimg = decode_img(pc.attr('src') or '')
    except Exception as ex:
        logger.info(f'少数派拼图：取图失败 {type(ex).__name__}: {ex}'); return False
    if bgimg is None or pcimg is None or pcimg.ndim != 3 or pcimg.shape[2] != 4:
        logger.info('少数派拼图：图片格式不对'); return False
    alpha = pcimg[:, :, 3]
    ys, xs = np.where(alpha > 128)
    if not len(xs):
        return False
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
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
    hole_x = cand[int(np.argmax(score))]
    scale = float(bg.rect.size[0]) / float(bgimg.shape[1])
    target = (hole_x - x0) * scale
    logger.info(f'少数派拼图：缺口 x={hole_x} 目标位移={target:.1f}px')

    handle = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=4)
    if not handle:
        logger.info('少数派拼图：滑块没找到'); return False
    piece_js = ("var e=document.getElementById('aliyunCaptcha-puzzle');"
                "return e?e.getBoundingClientRect().x:null;")
    try:
        tab.actions.move_to(handle)
        tab.actions.hold(handle)
        time.sleep(0.25)
        start = tab.run_js(piece_js)
        if start is None:
            tab.actions.release(); return False
        for _ in range(45):
            cur = tab.run_js(piece_js)
            if cur is None:
                break
            rem = target - (cur - start)
            if rem <= 2.0:
                break
            tab.actions.move(14 if rem > 40 else (8 if rem > 15 else 3), 0, duration=0.05)
            time.sleep(0.05)
        time.sleep(0.1)
        tab.actions.release()
        return True
    except Exception as ex:
        logger.info(f'少数派拼图：拖动异常 {type(ex).__name__}: {ex}')
        try: tab.actions.release()
        except Exception: pass
        return False

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [onezh, sony, alo7, hstong, ibaotu, mockplus, sspai]  # madmen 已下线：慢且近三次全量零成功
