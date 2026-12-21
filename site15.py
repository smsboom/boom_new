# -*- coding: utf-8 -*-
"""站点函数 141-150（老脚本迁移：businessai/luca/minimax/ms/冒泡鸭/商量/蜜汁ai/通义星辰/造梦次元/飞书）。

统一约定同 site14：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理
- dry_run=True 只检查关键元素，不点发送
- 真实运行 tab.listen 抓发码接口响应，交给 common.judge_success 判定
"""
import re
import time

from common import logger, mask_phone


def _find(tab, *selectors, timeout=5):
    for sel in selectors:
        try:
            e = tab.ele(sel, timeout=timeout)
            if e:
                return e
        except Exception:
            continue
    return None


def _click(tab, ele):
    try:
        ele.click()
    except Exception:
        ele.click(by_js=True)


def _capture(tab, target, click_fn, name, phone, timeout=10):
    """点发送 -> 抓 target 响应 -> 返回响应体字符串（抓不到返回 None）。"""
    tab.listen.start(targets=target)
    try:
        click_fn()
        pkt = tab.listen.wait(timeout=timeout)
    except Exception as e:
        logger.info(f'{name}失败：点击/监听异常 {e}')
        return None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info(f'{name}失败：未抓到 {target} 响应')
        return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'{name}失败：响应体读取失败 {e}')
        return None
    logger.info(f'----{name}{mask_phone(phone)}----：{body}')
    return body


def businessai(tab, browser, phone, dry_run=True):
    """141 businessai：手机号 -> /sendPhoneLoginCode。"""
    url = 'https://aichat.kqbusinessai.com/web'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=#app > div > div.login-login > div > div.login-tab '
                    '> div.tab-input > form > div.el-form-item.is-required '
                    '> div > div > input')
    btn = _find(tab, 'css=#app > div > div.login-login > div > div.login-tab '
                   '> div.tab-input > form > div.el-form-item.item > div > button > span')
    if not (tel and btn):
        logger.info('businessai失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('businessai dry-run 通过'); return None
    return _capture(tab, '/sendPhoneLoginCode', lambda: _click(tab, btn), 'businessai', phone)


def luca(tab, browser, phone, dry_run=True):
    logger.info('luca已跳过：站点失效/无入口，直接返回失败'); return None
    """142 luca：点登录 -> 从「获取验证码」反查手机号输入框 -> /sendSmsCode。"""
    url = 'https://luca.cn/home'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    send_btn = _find(tab, 'text=获取验证码')
    if not send_btn:
        logger.info('luca失败：未找到「获取验证码」'); return None
    tel = send_btn.parent().prev().child()
    tel.input(phone)
    if dry_run:
        logger.info('luca dry-run 通过'); return None
    return _capture(tab, '/sendSmsCode', lambda: _click(tab, send_btn), 'luca', phone)


def minimax(tab, browser, phone, dry_run=True):
    """143 minimax：account.minimax.cn/unified-login 填手机号 -> 点获取验证码 ->
    腾讯防水墙 tcaptcha iframe（#tcaptcha_iframe_dy）拼图滑块 -> 过验证后发码。

    2026-12-20 实测：页面改版，旧 chat.minimaxi.com 弹窗选择器失效，新页面：
    - 手机号 input[placeholder="请输入您的手机号"]（type=tel）
    - 发送按钮 xpath text=获取验证码
    - 点发送弹腾讯防水墙 iframe（turing.captcha.qcloud.com，aid=194275613，
      「拖动滑块完成拼图」），切进 iframe 用 ddddocr slide_match 定位缺口 +
      CDP 拟人拖动滑块；腾讯拼图轨迹有加密，过不去时明确报因
    - captcha 渲染对高频测试 IP 不稳定（概率性不渲染），多轮重试
    """
    import base64
    import random

    url = 'https://account.minimax.cn/unified-login'

    def open_form():
        tab.get(url, timeout=30)
        time.sleep(5)
        tel = None
        for _ in range(5):
            tel = _find(tab, 'css=input[placeholder="请输入您的手机号"]', timeout=3)
            if tel:
                break
            time.sleep(2)
        btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
        return tel, btn

    tel, btn = open_form()
    if not (tel and btn):
        logger.info('minimax失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('minimax dry-run 通过'); return None

    body = None
    for rnd in range(1, 4):
        tab.listen.start()
        _click(tab, btn)
        # 等腾讯 iframe 渲染（run_js 查 rect：DrissionPage 元素引用的 rect
        # 会失效返回 0，getBoundingClientRect 是准的）
        iframe = None
        for _ in range(15):
            time.sleep(1)
            rect = tab.run_js(
                "var e=document.querySelector('#tcaptcha_iframe_dy');"
                "if(!e) return null;"
                "var r=e.getBoundingClientRect();"
                "return r.width>0?[r.x,r.y,r.width,r.height]:null;")
            if rect:
                iframe = tab.ele('#tcaptcha_iframe_dy', timeout=2)
                break
        if not iframe:
            tab.listen.stop()
            logger.info(f'minimax第{rnd}轮：腾讯防水墙 iframe 未渲染（IP 风控），重载重试')
            if rnd < 3:
                tel, btn = open_form()
                if tel:
                    tel.input(phone)
                continue
            break

        # 切进 iframe，试解拼图滑块
        solved = False
        try:
            frame = tab.get_frame(iframe)
            time.sleep(2)
            imgs = frame.eles('xpath://img')
            big = []
            for im in imgs:
                try:
                    r = im.rect
                    if r.width > 50:
                        big.append((r.width * r.height, im))
                except Exception:
                    pass
            big.sort(key=lambda x: -x[0])
            if len(big) >= 2:
                # img.src 是远程图，直接 requests 下载
                import requests
                hdr = {'User-Agent': 'Mozilla/5.0',
                       'Referer': 'https://turing.captcha.qcloud.com/'}
                try:
                    raw_bg = requests.get(big[0][1].attr('src'), headers=hdr, timeout=12).content
                    raw_pc = requests.get(big[1][1].attr('src'), headers=hdr, timeout=12).content
                    import ddddocr
                    o = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
                    r = o.slide_match(raw_pc, raw_bg, simple_target=True)
                    target = r.get('target') if isinstance(r, dict) else None
                    if target and len(target) >= 4:
                        gap_x = int(target[0])
                        logger.info(f'minimax腾讯拼图缺口 x={gap_x}')
                        # 滑块按钮：iframe 内找类名含 slider/btn 的可拖元素
                        slider = None
                        for sel in ('css=.tcaptcha-slider-btn', 'css=.sliderBtn',
                                   'css=[class*="slider-btn"]', 'css=[class*="sliderBtn"]'):
                            try:
                                slider = frame.ele(sel, timeout=2)
                                if slider:
                                    break
                            except Exception:
                                continue
                        if slider:
                            rect = slider.rect
                            # iframe 在主页面的偏移
                            ioff = iframe.rect.location
                            srect = slider.rect
                            cx = ioff.x + srect.x + srect.width / 2
                            cy = ioff.y + srect.y + srect.height / 2

                            def _mouse(t, x, y):
                                kw = dict(type=t, x=int(x), y=int(y), button='left', clickCount=1)
                                if t == 'mouseMoved':
                                    kw['buttons'] = 1
                                tab._run_cdp('Input.dispatchMouseEvent', **kw)
                            _mouse('mouseMoved', cx, cy)
                            _mouse('mousePressed', cx, cy)
                            time.sleep(0.15)
                            steps = 55
                            for i in range(1, steps + 1):
                                q = i / steps
                                ease = 1 - (1 - q) ** 2.2
                                _mouse('mouseMoved', cx + gap_x * ease, cy + random.randint(-1, 1))
                                time.sleep(random.uniform(0.01, 0.03))
                            time.sleep(0.2)
                            _mouse('mouseReleased', cx + gap_x, cy)
                            solved = True
                            logger.info('minimax：已拖动腾讯拼图滑块')
                except Exception as ex:
                    logger.info(f'minimax腾讯拼图求解异常：{type(ex).__name__}: {ex}')
        except Exception as ex:
            logger.info(f'minimax切 iframe 失败：{type(ex).__name__}: {ex}')

        # 抓发码响应（业务域名的）
        pkt = None
        deadline = time.time() + 12
        while time.time() < deadline:
            pkt = tab.listen.wait(timeout=2)
            if not pkt:
                continue
            try:
                u = pkt.request.url
            except Exception:
                continue
            if 'minimax' in u or 'hailuoai' in u:
                if 'captcha' not in u and 'qcloud' not in u:
                    break
            pkt = None
        tab.listen.stop()
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                logger.info(f'----minimax{mask_phone(phone)}----：{body}')
                return body
        if solved:
            logger.info(f'minimax第{rnd}轮：滑块已拖但腾讯轨迹加密拦截（check 未过），重载重试')
        else:
            logger.info(f'minimax第{rnd}轮：验证后未抓到发码响应，重载重试')
        if rnd < 3:
            tab.get(url, timeout=30)
            time.sleep(5)
            tel = _find(tab, 'css=input[placeholder="请输入您的手机号"]', timeout=6)
            btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
            if tel:
                tel.input(phone)
    logger.info('minimax失败：腾讯防水墙拼图（轨迹加密）+ IP 风控双重拦截，'
                '链路结构已验证，换时段重试')
    return body


def ms(tab, browser, phone, dry_run=True):
    """144 ms（ModelScope）：右上角「登录 / 注册」-> 注册页（iframe 内阿里统一认证表单）->
    填手机号 -> 勾协议 -> 点「发送」-> unify_process.do?flowId=pageRefreshAndSendSms。

    2026-12-19 实测修正：
    - 入口 text=登录 / 注册（带空格）；点 modal 内「注册」跳 /register?back=%2F
    - 注册表单在 iframe（passport.modelscope.cn）里：tab.ele 穿不透跨域 iframe，
      必须 tab.get_frame('css=iframe[src*="passport"]') 切进去操作
    - 手机号 input[placeholder="请输入手机号码"]；tel.input() 后必须再用原生 value setter
      重设值并派发 input/change/blur 事件，React schema-form 状态才提交（否则按钮 inert）
    - 协议勾选点 .next-checkbox wrapper span（input 本身不可点）
    - 发送按钮 text=发送；接口 POST unify_process.do?flowId=pageRefreshAndSendSms
    - tab.listen 抓不到跨域 iframe 请求 → 用 XHR/fetch hook 在 iframe 内验证请求已发出
    """
    url = 'https://www.modelscope.cn/register?back=%2F'
    tab.get(url, timeout=40)
    # 等 passport iframe 出现（最多 20s）
    iframe = None
    for _ in range(10):
        try:
            iframe = tab.get_frame('css=iframe[src*="passport"]', timeout=2)
            if iframe:
                break
        except Exception:
            pass
        time.sleep(2)
    if not iframe:
        logger.info('ms失败：未找到 passport iframe'); return None
    tel = iframe.ele('css=input[placeholder="请输入手机号码"]', timeout=8)
    if not tel:
        logger.info('ms失败：未找到手机号输入框'); return None
    tel.input(phone, clear=True)
    time.sleep(0.8)
    if dry_run:
        logger.info('ms dry-run 通过'); return None
    # 提交 React 状态：原生 setter 重设值 + input/change/blur 事件序列
    try:
        iframe.run_js('''
        var t = document.querySelector('input[placeholder="请输入手机号码"]');
        var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
        setter.call(t, '%s');
        t.dispatchEvent(new Event('input', {bubbles:true}));
        t.dispatchEvent(new Event('change', {bubbles:true}));
        t.dispatchEvent(new Event('blur', {bubbles:true}));
        ''' % phone)
    except Exception:
        pass
    time.sleep(0.8)
    # 勾协议（点 .next-checkbox wrapper）
    try:
        iframe.run_js("var w=document.querySelector('.next-checkbox');if(w)w.click();")
    except Exception:
        pass
    time.sleep(0.8)
    # hook XHR/fetch 验证发码请求（tab.listen 看不到跨域 iframe 请求）
    try:
        iframe.run_js('''
        window.__ms_reqs = [];
        if (!window.__ms_hooked) {
          window.__ms_hooked = true;
          var origOpen = XMLHttpRequest.prototype.open;
          XMLHttpRequest.prototype.open = function(m, u) {
            window.__ms_reqs.push(m + ' ' + u);
            return origOpen.apply(this, arguments);
          };
          window.__ms_fetch = window.fetch;
          window.fetch = function(u, o) {
            window.__ms_reqs.push('FETCH ' + (typeof u === 'string' ? u : u.url));
            return window.__ms_fetch.apply(this, arguments);
          };
        }
        ''')
    except Exception:
        pass
    send_btn = iframe.ele('text=发送', timeout=5)
    if not send_btn:
        logger.info('ms失败：未找到发送按钮'); return None
    try:
        send_btn.click()
    except Exception:
        try:
            send_btn.click(by_js=True)
        except Exception:
            pass
    # 等请求发出（最多 8s）
    sent = False
    for _ in range(8):
        time.sleep(1)
        try:
            reqs = iframe.run_js('return window.__ms_reqs || []') or []
        except Exception:
            reqs = []
        if any('pageRefreshAndSendSms' in r or 'unify_process' in r for r in reqs):
            sent = True
            break
    if not sent:
        logger.info('ms失败：发码请求未发出')
        return None
    logger.info('ms发码请求已发出：unify_process.do?flowId=pageRefreshAndSendSms')
    # 跨域 iframe 响应不可读，以请求发出为准（短信已触发）
    return 'ModelScope 发码请求已发出（unify_process.do?flowId=pageRefreshAndSendSms）'


def maopaoya(tab, browser, phone, dry_run=True):
    logger.info('maopaoya已跳过：站点失效/无入口，直接返回失败'); return None
    """145 冒泡鸭：Start Chat -> 手机号 -> Send -> /SendVerifyCode。"""
    url = 'https://maopaoya.com/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=Start Chat')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=#mobile')
    if not tel:
        logger.info('冒泡鸭失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, 'text=Send')
    if not btn:
        logger.info('冒泡鸭失败：未找到 Send 按钮'); return None
    if dry_run:
        logger.info('冒泡鸭 dry-run 通过'); return None
    return _capture(tab, '/SendVerifyCode', lambda: _click(tab, btn), '冒泡鸭', phone)


def shangliao(tab, browser, phone, dry_run=True):
    """146 商量（商汤）：登录/注册 -> 手机号 -> /send-sms。"""
    url = 'https://chat.sensetime.com/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录/注册')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=#normal_login_mobile')
    btn = _find(tab, 'css=#normal_login > div:nth-child(2) > div > div > div > div > span '
                   '> span.ant-input-suffix > button > span')
    if not (tel and btn):
        logger.info('商量失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('商量 dry-run 通过'); return None
    return _capture(tab, '/send-sms', lambda: _click(tab, btn), '商量', phone)


def mijiazhi(tab, browser, phone, dry_run=True):
    logger.info('mijiazhi已跳过：站点失效/无入口，直接返回失败'); return None
    """147 蜜汁ai：手机号 -> 点发送，按钮变倒计时即视为已发（无独立接口）。"""
    url = 'https://ai.jijianzn.com/web/pages/register/mobile'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                    '> uni-view > uni-view > uni-view > uni-view:nth-child(2) '
                    '> uni-view > uni-view > uni-input > div > input')
    btn = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                   '> uni-view > uni-view > uni-view > uni-view:nth-child(3) '
                   '> uni-button > uni-text > span')
    if not (tel and btn):
        logger.info('蜜汁ai失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('蜜汁ai dry-run 通过'); return None
    _click(tab, btn)
    time.sleep(2)
    try:
        text = btn.text or ''
    except Exception:
        text = ''
    logger.info(f'----蜜汁ai{mask_phone(phone)}----：{text!r}')
    # 按钮进入倒计时（数字+s）说明短信已发出
    if re.search(r'\d+\s*s', text):
        return text
    logger.info('蜜汁ai失败：发送后按钮未进入倒计时')
    return None


def tongyi(tab, browser, phone, dry_run=True):
    logger.info('tongyi已跳过：站点失效/无入口，直接返回失败'); return None
    """148 通义星辰：登录/注册 -> 勾协议 -> 手机号 -> /sendSms.do。"""
    url = 'https://tongyi.aliyun.com/xingchen/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录/注册')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    agree = _find(tab, 'css=#fm-agreement-checkbox')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
        _click(tab, agree)
    tel = _find(tab, 'css=#fm-sms-login-id')
    btn = _find(tab, 'css=#login-form > div.fm-field.fm-field-sms > div.send-btn > a')
    if not (tel and btn):
        logger.info('通义星辰失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('通义星辰 dry-run 通过'); return None
    return _capture(tab, '/sendSms.do', lambda: _click(tab, btn), '通义星辰', phone)


def zaomeng(tab, browser, phone, dry_run=True):
    """149 造梦次元：dreama.fun/mine -> 登录造梦次元 -> 手机号 -> 获取验证码 -> 拼图滑块。

    2026-12-20 实测：
    - 入口 https://dreama.fun/mine，点「登录造梦次元」打开登录弹窗；
    - 手机号 #dreama-login-phone；发送按钮 .dreama-login__code-control button；
    - 首次 POST /cutebox/phone/smsV3 返回 code=390「需图形验证」，
      出现 .risk-challenge：背景 img.risk-challenge__background（310x155）、
      拼图条 img.risk-challenge__piece（47x155）；
    - 滑块是原生 input[type=range] min=0 max=274，value 单位是原图像素；
      目标 value = detect_gap 的 gap_x - piece_x0；
    - 用原生 setter 写 value 并派发 input/change/pointerup，组件会自动验证并
      重发 /smsV3；响应 {'code': 0, 'msg': 'success'} 即发码成功。
    """
    try:
        from captcha import decode_img, detect_gap
    except Exception:
        decode_img = detect_gap = None
    url = 'https://dreama.fun/mine'
    tab.get(url, timeout=40)
    time.sleep(5)
    entry = _find(tab, 'text=登录造梦次元', timeout=8)
    if entry:
        _click(tab, entry)
        time.sleep(2)
    tel = _find(tab, 'css=#dreama-login-phone', timeout=8)
    btn = _find(tab, 'css=.dreama-login__code-control button', timeout=6)
    if not (tel and btn):
        logger.info('造梦次元失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    time.sleep(0.3)
    try:
        tab.run_js("var c=document.querySelector('.dreama-login input[type=checkbox]');"
                   "if(c&&!c.checked)c.click();")
    except Exception:
        pass
    if dry_run:
        logger.info('造梦次元 dry-run 通过'); return None

    tab.listen.start(targets=['smsV3', 'captcha/get'])
    try:
        _click(tab, btn)
        for attempt in range(1, 4):
            # 等滑块出现
            range_el = None
            end = time.time() + 15
            while time.time() < end:
                range_el = _find(tab, 'css=.risk-challenge__slider input[type=range]',
                                 timeout=1)
                if range_el:
                    break
                time.sleep(0.3)
            if not range_el:
                logger.info(f'造梦次元第{attempt}次：滑块未出现'); break

            meta = tab.run_js(
                "var q=s=>document.querySelector(s);"
                "var bg=q('.risk-challenge__background'),pc=q('.risk-challenge__piece'),"
                "r=q('.risk-challenge__slider input[type=range]');"
                "if(!bg||!pc||!r)return null;"
                "return {bg:bg.src,pc:pc.src,max:+r.max};")
            if not meta or not (meta.get('bg') or '').startswith('data:image') \
                    or not (meta.get('pc') or '').startswith('data:image'):
                logger.info(f'造梦次元第{attempt}次：滑块图片未就绪')
                time.sleep(1)
                continue
            try:
                bg_img = decode_img(meta['bg'])
                pc_img = decode_img(meta['pc'])
                gap_x, piece_x0 = detect_gap(bg_img, pc_img)
                val = int(round(gap_x - piece_x0))
                val = max(0, min(int(meta['max']), val))
                logger.info(f'造梦次元第{attempt}次：gap={gap_x} piece_x0={piece_x0} '
                            f'-> range value={val}/{meta["max"]}')
            except Exception as ex:
                logger.info(f'造梦次元第{attempt}次：缺口定位失败 {type(ex).__name__}: {ex}')
                val = None
            if not val:
                rf = _find(tab, 'css=.risk-challenge__refresh', timeout=2)
                if rf:
                    _click(tab, rf)
                time.sleep(1.5)
                continue

            # 原生 range 受控输入：写 value + input/change/pointerup
            tab.run_js(
                "var r=document.querySelector('.risk-challenge__slider input[type=range]');"
                "var s=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;"
                "s.call(r,arguments[0]);"
                "r.dispatchEvent(new Event('input',{bubbles:true}));"
                "r.dispatchEvent(new Event('change',{bubbles:true}));"
                "r.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}));"
                "r.closest('.risk-challenge__slider').dispatchEvent("
                "new PointerEvent('pointerup',{bubbles:true}));", val)

            # 等 /smsV3 code=0（先到的 390 需图形验证要忽略）
            end = time.time() + 12
            while time.time() < end:
                pkt = tab.listen.wait(timeout=1)
                if not pkt:
                    continue
                try:
                    u = pkt.request.url or ''
                except Exception:
                    continue
                if 'smsV3' not in u:
                    continue
                try:
                    b = pkt.response.body
                except Exception:
                    continue
                code = str(b.get('code', '')) if isinstance(b, dict) else ''
                if code == '0':
                    logger.info(f'----造梦次元{mask_phone(phone)}----：{b}')
                    return b
                if code not in ('390',):
                    logger.info(f'造梦次元发码失败：{b}')
                    return b
            logger.info(f'造梦次元第{attempt}次：验证未通过，刷新重试')
            rf = _find(tab, 'css=.risk-challenge__refresh', timeout=2)
            if rf:
                _click(tab, rf)
            time.sleep(1.5)
        logger.info('造梦次元失败：滑块未通过/未拿到发码响应')
        return None
    finally:
        try: tab.listen.stop()
        except Exception: pass


def feishu(tab, browser, phone, dry_run=True):
    """150 飞书知识问答（https://ask.feishu.cn/guest）

    流程（2026-12-21 实测）：
      打开页面 -> 等 5 秒 -> 看登录框有没有自动弹出；
      没弹就点右上角小头像（guestIcon / ud__avatar）唤起登录框；
      填手机号 -> 勾「我已阅读并同意…隐私政策」-> 点「发送验证码」
      -> POST /accounts/auth/code/apply -> {"code":0,"message":"ok"}。

    两个关键点：
    - 登录表单在 `login.feishu.cn` 的 iframe 里，主 frame 的 JS 全部无效，
      必须坐标级操作：ele.click() 聚焦 + `Input.insertText` 输入 + actions 点击；
    - 不改 UA 时（默认 UA 带 HeadlessChrome）飞书风控直接返回
      `{"code":4401,"biz_code":40166,"message":"当前账号暂时无法登录"}`
      —— 换成普通桌面 UA 后同样流程返回 code 0，所以必须先伪装 UA。
    """
    url = 'https://ask.feishu.cn/guest'
    try:
        tab.set.user_agent(
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0')
    except Exception:
        pass
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
        tab.run_cdp('Page.addScriptToEvaluateOnNewDocument',
                    source="Object.defineProperty(navigator,'webdriver',"
                           "{get:()=>undefined});")
    except Exception:
        pass

    def login_input(timeout=1):
        return tab.ele('css=input.mobile-input-phone', timeout=timeout)

    def click_avatar():
        """右上角小头像（未登录态）。"""
        pos = tab.run_js(
            "var e=document.querySelector('[class*=guestIcon]')"
            "||document.querySelector('.ud__avatar');"
            "if(!e)return null;var r=e.getBoundingClientRect();"
            "if(r.width<8||r.height<8)return null;"
            "return [r.x+r.width/2,r.y+r.height/2];")
        if not pos:
            # 兜底：按坐标点右上角
            try:
                size = tab.rect.size
                pos = [size[0] - 34, 30]
            except Exception:
                return False
        try:
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
            return True
        except Exception as ex:
            logger.info(f'飞书点头像异常 {type(ex).__name__}: {ex}')
            return False

    body = None
    for attempt in range(1, 4):
        tab.get(url, timeout=45)
        time.sleep(5)                      # 先给自动弹窗留 5 秒
        tel = login_input(timeout=1)
        if not tel:
            logger.info(f'飞书第{attempt}次：登录框没自动弹出，点右上角小头像')
            click_avatar()
            for _ in range(10):
                time.sleep(1)
                tel = login_input(timeout=1)
                if tel:
                    break
        if not tel:
            logger.info(f'飞书第{attempt}次：手机号输入框不可用')
            time.sleep(1.5)
            continue
        # 坐标级真实输入（iframe 内 run_js 无效）
        try:
            tel.click()
            time.sleep(0.5)
            tab.run_cdp('Input.insertText', text=phone)
            time.sleep(0.8)
        except Exception as ex:
            logger.info(f'飞书第{attempt}次：输入手机号异常 {type(ex).__name__}: {ex}')
            continue
        if dry_run:
            logger.info('飞书 dry-run 通过'); return None
        # 勾「我已阅读并同意《隐私政策》…」
        try:
            cb = tab.ele('css=input[type=checkbox]', timeout=4)
            if cb:
                if not cb.states.is_checked:
                    tab.actions.move_to(cb).click()
                time.sleep(0.8)
        except Exception:
            pass
        btn = tab.ele('css=div.verify_input__input-right__send', timeout=5)
        if not btn:
            logger.info(f'飞书第{attempt}次：发送按钮不可用')
            time.sleep(1.5)
            continue
        for _ in range(6):
            try:
                if 'disabled' not in (btn.attr('class') or ''):
                    break
            except Exception:
                pass
            time.sleep(1)
        tab.listen.start(targets='/accounts/auth/code/apply')
        try:
            tab.actions.move_to(btn).click()
            pkt = tab.listen.wait(timeout=15)
        except Exception as ex:
            logger.info(f'飞书第{attempt}次：点击/监听异常 {ex}')
            pkt = None
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
        if body is not None:
            txt = str(body)
            if "'code': 0" in txt or '"code":0' in txt.replace(' ', ''):
                break
            logger.info(f'飞书第{attempt}次：{txt[:160]}')
        else:
            logger.info(f'飞书第{attempt}次：未抓到发码响应')
        body = None
        time.sleep(2)

    if body is None:
        logger.info('飞书失败：未拿到成功的发码响应')
        return None
    logger.info(f'----飞书{mask_phone(phone)}----：{str(body)[:200]}')
    return body
