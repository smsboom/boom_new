# -*- coding: utf-8 -*-
"""site07.py：站点 61-70（原 input.py 的 a7~j7）。
2026-12-09 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
不可达/反复弹窗的站点保留结构并做容错，日志说明原因。"""
import time
import requests
from common import logger, mask_phone
try:
    from captcha import solve_slider, HAS_CV2
except Exception:
    solve_slider, HAS_CV2 = None, False
try:
    import ddddocr
except Exception:
    ddddocr = None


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
    """监听 target -> 点击 -> 读响应 body，统一日志。target 可为字符串或 URL 列表。"""
    tab.listen.start(targets=target)
    pkt = None
    try:
        if callable(click_fn):
            click_fn()
        else:
            _click(_find(tab, click_fn))
        pkt = tab.listen.wait(timeout=timeout)
    except Exception as ex:
        logger.info(f'{site}失败：{type(ex).__name__}: {ex}')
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
        logger.info(f'{site}失败：响应体读取失败')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{body}')
    return body


def yiihuu(tab, browser, phone, dry_run=True):
    """61 翼狐(翼虎)：登录弹窗在 iframe #J_iframe(passport.yiihuu.com)，
    内填 #J_phone -> 阿里云滑动条(拖到最右) -> 点 span.obtain 获取验证码，
    接口 https://passport.yiihuu.com/js-api.php。"""
    tab.get('https://www.yiihuu.com/', timeout=25)
    time.sleep(2)
    try:
        x = tab.ele('css=#gp-closeBtn', timeout=2)
        if x:
            x.click()
            time.sleep(0.5)
    except Exception:
        pass
    reg = _find(tab, 'css=#home span.register', 'css=span.register', timeout=4)
    if not reg:
        logger.info('翼狐失败：未找到注册入口'); return None
    _click(reg)
    time.sleep(2)
    frame = _find(tab, 'css=#J_iframe', timeout=5)
    if not frame:
        logger.info('翼狐失败：未找到登录 iframe'); return None
    tel = frame.ele('css=#J_phone', timeout=4)
    if not tel:
        logger.info('翼狐失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('翼狐 dry-run 通过'); return None
    # 阿里云纯滑动条（无拼图背景）：用 CDP/坐标拖动 #aliyunCaptcha-sliding-slider 到最右
    try:
        slider = frame.ele('css=#aliyunCaptcha-sliding-slider', timeout=2)
        if slider:
            box = frame.ele('css=#aliyunCaptcha-sliding-body', timeout=2)
            width = int(box.rect.size[0]) if box else 260
            tab.actions.move_to(slider)
            tab.actions.hold()
            step = 8
            for i in range(1, step + 1):
                tab.actions.move(int(width * i / step), 0, duration=0.05)
            tab.actions.release()
            time.sleep(2)
    except Exception as ex:
        logger.info(f'翼狐滑块跳过：{type(ex).__name__}: {ex}')
    # 监听在 iframe 内点击，包仍在主 tab.listen
    return _send(tab, '翼狐', phone, 'js-api.php',
                 lambda: _click(_find(frame, 'css=span.obtain', 'text=获取验证码', timeout=4)),
                 timeout=14)


def heimaohui(tab, browser, phone, dry_run=True):
    """63 黑猫会：注册页填手机号 -> 点「发送验证码」，
    接口 api.heimaohui.com/api/userv2/sendCaptcha，成功返回 {'code':0,'msg':'发送成功'}。

    Actions 上偶尔首屏还没渲染出表单（之前报「未找到手机号输入框」、耗时 115s），
    所以这里改成：多选择器轮询 15s -> 还找不到就整页重载再等一轮。
    点按钮也不再用 span.sendClass（页面改版后不一定有这个 class），
    改按可见文字挑最内层那个元素点，避免点到外层容器。
    """
    def _wait_form():
        for sel in ('css=input[placeholder="请输入手机号"]',
                    'css=input[placeholder*="手机号"]',
                    'css=input.ant-input[type="text"]'):
            end = time.time() + 15
            while time.time() < end:
                e = _find(tab, sel, timeout=2)
                if e:
                    return e
                time.sleep(0.5)
        return None

    tab.get('https://www.heimaohui.com/register', timeout=45)
    tel = _wait_form()
    if not tel:
        logger.info('黑猫会：首屏未渲染出表单，重载一次')
        try:
            tab.get('https://www.heimaohui.com/register', timeout=45)
        except Exception:
            pass
        tel = _wait_form()
    if not tel:
        logger.info('黑猫会失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('黑猫会 dry-run 通过'); return None

    def _click_send():
        return tab.run_js("""
        var es=[...document.querySelectorAll('span,div,a,button')].filter(function(e){
          if((e.innerText||'').trim()!=='发送验证码') return false;
          var r=e.getBoundingClientRect(); return r.width>0 && r.height>0;});
        if(!es.length) return false;
        es.sort(function(a,b){var ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();
          return ra.width*ra.height - rb.width*rb.height;});
        es[0].click(); return true;""")

    return _send(tab, '黑猫会', phone, 'sendCaptcha', _click_send, timeout=16)


def c3yun(tab, browser, phone, dry_run=True):
    """64 3C云：https://www.3cccy.com/register

    表单：#phoneInp 手机号 + #allow_register_phone_captcha 图形码
    + #captcha_allow_register_phone_captcha 输入框 + #agreePrivacy 协议
    -> 点「获取验证码」-> `POST /register_phone_send`（body: mk/phone/phone_code/captcha）。

    图形码坑（2026-12-22 实测）：
      - 图片是 **200x62** 的 PNG，页面上被 CSS 拉成 274x46，
        直接截元素图再 OCR 会得到乱码（「三三乙一」那种），
        必须用 `img.src`（data:image/png;base64,...）里的原图；
      - 4 位扭曲字符，单模型偶尔看错（3527 / 362k），
        用「原图 / 2倍+Otsu / 开运算去噪」×「标准模型 / beta 模型」投票取多数，
        实测能稳定过验证码；
      - 码错时站点回 400「图形验证码有误」并自动换一张，所以失败就重读重试；
        若回的是「验证码发送失败」，那是站点短信通道的问题，换码也没用，直接返回。
    """
    import base64
    import io

    try:
        import cv2
        import ddddocr
        import numpy as np
        from PIL import Image
    except Exception as ex:
        logger.info(f'3C云失败：缺少 OCR 依赖 {ex}'); return None

    tab.get('https://www.3cccy.com/register', timeout=30)
    time.sleep(2)
    tel = _find(tab, 'css=#phoneInp', timeout=6)
    if not tel:
        logger.info('3C云失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('3C云 dry-run 通过'); return None

    ocr = ddddocr.DdddOcr(show_ad=False)
    try:
        beta = ddddocr.DdddOcr(show_ad=False, beta=True)
    except Exception:
        beta = None

    def read_captcha():
        """取图形码原图 bytes：优先 data URI，兜底 canvas。"""
        src = str(tab.run_js(
            "var e=document.getElementById('allow_register_phone_captcha');"
            "return e?e.src:'';") or '')
        if src.startswith('data:'):
            try:
                return base64.b64decode(src.split(',', 1)[1])
            except Exception:
                return None
        b64 = tab.run_js(
            "var e=document.getElementById('allow_register_phone_captcha');"
            "if(!e)return '';"
            "try{var c=document.createElement('canvas');c.width=e.naturalWidth;"
            "c.height=e.naturalHeight;c.getContext('2d').drawImage(e,0,0);"
            "return c.toDataURL('image/png').split(',')[1];}catch(err){return '';}")
        try:
            return base64.b64decode(b64) if b64 else None
        except Exception:
            return None

    def ocr_vote(png):
        """多形态 × 多模型投票。"""
        im = Image.open(io.BytesIO(png)).convert('L')
        arr = np.array(im)
        variants = []
        buf = io.BytesIO(); im.save(buf, format='PNG'); variants.append(buf.getvalue())
        try:
            big = cv2.resize(arr, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            _, th = cv2.threshold(big, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            buf = io.BytesIO(); Image.fromarray(th).save(buf, format='PNG'); variants.append(buf.getvalue())
            op = cv2.morphologyEx(arr, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
            buf = io.BytesIO(); Image.fromarray(op).save(buf, format='PNG'); variants.append(buf.getvalue())
        except Exception:
            pass
        votes = {}
        for v in variants:
            for o in (ocr, beta):
                if o is None:
                    continue
                try:
                    r = (o.classification(v) or '').strip()
                except Exception:
                    continue
                r = ''.join(ch for ch in r if ch.isalnum())
                if 3 <= len(r) <= 5:
                    votes[r] = votes.get(r, 0) + 1
        if not votes:
            return ''
        return sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    def click_send():
        return tab.run_js(
            "var es=[...document.querySelectorAll('a,button,span,div')]"
            ".filter(function(e){return (e.innerText||'').trim()==='获取验证码'"
            " && e.getBoundingClientRect().width>0;});"
            "if(!es.length)return false;es[es.length-1].click();return true;")

    last = None
    send_fail = 0
    for attempt in range(1, 9):
        png = read_captcha()
        if not png:
            logger.info(f'3C云第{attempt}次：没取到图形码'); time.sleep(1); continue
        code = ocr_vote(png)
        if not code:
            logger.info(f'3C云第{attempt}次：图形码没识别出来'); time.sleep(1); continue
        cap = _find(tab, 'css=#captcha_allow_register_phone_captcha', timeout=3)
        if not cap:
            logger.info('3C云失败：未找到图形码输入框'); return None
        try:
            cap.input(code)
        except Exception:
            _fill(cap, code)
        agree = _find(tab, 'css=#agreePrivacy', timeout=2)
        if agree:
            try:
                if not agree.is_checked():
                    agree.click(by_js=True)
            except Exception:
                _click(agree)
        tab.listen.start(targets='register_phone_send')
        body = None
        try:
            click_send()
            pkt = tab.listen.wait(timeout=12)
            if pkt:
                body = pkt.response.body
        except Exception as ex:
            logger.info(f'3C云第{attempt}次：点击异常 {type(ex).__name__}: {ex}')
        finally:
            try:
                tab.listen.stop()
            except Exception:
                pass
        last = body
        s = str(body)
        logger.info(f'3C云第{attempt}次：图形码 {code} -> {s[:160]}')
        if body is None:
            time.sleep(1.5)
            continue
        if ('"status":200' in s.replace(' ', '')) or ('成功' in s and '失败' not in s):
            return body
        if '图形验证码' in s or '验证码有误' in s:
            time.sleep(1.5)      # 站点已换图，重读重试
            continue
        if '发送失败' in s:
            # 图形码已经通过，是站点短信通道自己失败；偶发可重试，连续失败就放弃
            send_fail += 1
            logger.info(f'3C云第{attempt}次：站点短信通道「发送失败」（图形码已通过），第 {send_fail} 次')
            if send_fail >= 3:
                logger.info('3C云失败：站点短信通道连续失败（图形码已通过），换码无意义')
                return None
            time.sleep(3)
            continue
        time.sleep(1.5)
    logger.info('3C云失败：多次尝试仍未发码')
    return None

def jcloud(tab, browser, phone, dry_run=True):
    """65 交大云：注册页 #phone -> div.btn.send 发送验证码，
    接口 POST /api/contrib/captcha/ 返回脱敏手机号。"""
    tab.get('https://home.jcloud.sjtu.edu.cn/register/', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#phone', timeout=5)
    if not tel:
        logger.info('交大云失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('交大云 dry-run 通过'); return None
    return _send(tab, '交大云', phone, 'captcha',
                 lambda: _click(_find(tab, 'css=div.btn.send', 'text=发送验证码', timeout=4)),
                 timeout=14)


def bemfa(tab, browser, phone, dry_run=True):
    """66 巴法云：点立即注册 -> 手机注册 tab -> #input-21 手机号 + 密码 ->
    点注册按钮，接口 POST go.bemfa.com/v3/regisPhone -> code:0 OK（注册即发码）。"""
    tab.get('https://cloud.bemfa.com/web/user/index/', timeout=25)
    time.sleep(2)
    reg = _find(tab, 'text=立即注册', timeout=5)
    if not reg:
        logger.info('巴法云失败：未找到立即注册入口'); return None
    _click(reg); time.sleep(2)
    tel = _find(tab, 'css=input[type=tel]', 'css=#input-21', timeout=5)
    if not tel:
        logger.info('巴法云失败：未找到手机号输入框'); return None
    tel.input(phone)
    try:
        pwd = tab.ele('css=#input-23', timeout=2)
        if pwd:
            pwd.input('abcd456753')
        pwd2 = tab.ele('css=#input-25', timeout=2)
        if pwd2:
            pwd2.input('abcd456753')
    except Exception:
        pass
    if dry_run:
        logger.info('巴法云 dry-run 通过'); return None
    return _send(tab, '巴法云', phone, 'regisPhone',
                 lambda: _click(_find(tab, 'css=button.bg-blue-darken-3', 'text=注册', timeout=4)),
                 timeout=14)


def youyan3d(tab, browser, phone, dry_run=True):
    """67 有言：登录页点「其他登录方式」-> 验证码登录 ->
    切 tab 后需重新勾协议（Vue 重渲染会重置协议状态）-> 填手机号 ->
    点获取验证码，接口 POST apis.youyan.xyz/user/mobile/send_sms_code/ -> error_code:0。"""
    tab.get('https://www.youyan3d.com/login', timeout=25)
    time.sleep(2)
    sw = _find(tab, 'css=button.login-form__switch-mode', timeout=5)
    if sw:
        _click(sw)  # 先真实点击，失败回退 JS
        time.sleep(2)
    # 切换后若仍无手机号框，用 JS 强点（云端 4.1.1.4 真实点击有时不切换）
    if not _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=2):
        tab.run_js("""const b=document.querySelector('button.login-form__switch-mode');if(b)b.click();""")
        time.sleep(2)
    # 点验证码登录 tab（默认可能停在密码登录）
    tab.run_js("""const e=[...document.querySelectorAll('button')].find(x=>(x.textContent||'').trim()==='验证码登录');if(e)e.click();""")
    time.sleep(1)
    # 切 tab 后重新勾协议（Vue 重渲染会重置）
    try:
        tab.run_js("""const e=document.querySelector('input.x-checkbox__input');if(e&&!e.checked)e.click();""")
    except Exception:
        pass
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=6)
    if not tel:
        logger.info('有言失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('有言 dry-run 通过'); return None
    return _send(tab, '有言', phone, 'send_sms_code',
                 lambda: tab.run_js("""const b=document.querySelector('button.captcha-input__button');if(b){b.click();return true}return false"""),
                 timeout=14)


def qgyyzs(tab, browser, phone, dry_run=True):
    """68 环球医疗器械：注册页 #Mobile -> #sendbutton（有自定义滑块），
    接口 /SendSmsYzm。"""
    tab.get('https://ylqx.qgyyzs.net/business/registerinfo.asp', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#Mobile', timeout=5)
    if not tel:
        logger.info('环球医疗失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('环球医疗 dry-run 通过'); return None
    btn = _find(tab, 'css=#sendbutton', timeout=4)
    return _send(tab, '环球医疗', phone, 'SendSmsYzm',
                 lambda: _click(btn), timeout=14)


def zuiyouliao(tab, browser, phone, dry_run=True):
    """69 最有料：注册页 /main/Reg 填手机号 -> 获取验证码，接口 /sendCode。
    站点本地反复弹 alert，做容错。"""
    tab.get('https://www.zuiyouliao.com/main/Reg', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#Reg input', 'css=input[placeholder*=手机]', timeout=4)
    if not tel:
        logger.info('最有料失败：未找到手机号输入框（页面反复弹窗）'); return None
    tel.input(phone)
    if dry_run:
        logger.info('最有料 dry-run 通过'); return None
    return _send(tab, '最有料', phone, 'sendCode',
                 lambda: _click(_find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)),
                 timeout=14)


def cttamsc(tab, browser, phone, dry_run=True):
    """70 乒协：注册页 #register_form_telephone -> 勾协议 -> 点 span 获取验证码，
    接口 POST /api/sms/sendMsg -> code:100 成功。"""
    tab.get('https://www.cttamsc.cn/register', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#register_form_telephone', timeout=5)
    if not tel:
        logger.info('乒协失败：未找到手机号输入框'); return None
    tel.input(phone)
    try:
        cb = tab.ele('css=input.ant-checkbox-input', timeout=2)
        if cb:
            cb.click(by_js=True)
    except Exception:
        pass
    if dry_run:
        logger.info('乒协 dry-run 通过'); return None
    return _send(tab, '乒协', phone, 'sendMsg',
                 lambda: tab.run_js("""const e=[...document.querySelectorAll('span')].find(x=>(x.textContent||'').trim()==='获取验证码');if(e){e.click();return true}return false"""),
                 timeout=14)

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [yiihuu, heimaohui, jcloud, bemfa, youyan3d, qgyyzs, zuiyouliao, cttamsc]  # c3yun 已下线：验证码过不了，2026-12-23用户决定
