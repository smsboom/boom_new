import time, re,os
from common import logger, capture, mask_phone
from captcha import solve_slider, HAS_CV2, decode_img, gen_trajectory

DEBUG_DIR = 'debug'  # _snap 调试快照目录，原未定义

    # phone = str(phone)
    # tab.get('https://www.doubao.com/chat/')
    # time.sleep(2)
    # btn = tab.ele('css:button[data-testid="to_login_button"]', timeout=10)
    # if not btn:
    #     # 找不到登录按钮：多半是该浏览器已登录，或被风控拦截。截图留证
    #     logger.info(f'豆包失败：未找到登录按钮 url={tab.url} title={tab.title}，截图 doubao_debug.png')
    #     tab.get_screenshot(path='doubao_debug.png')
    #     return None
    # btn.click(by_js=True)
    # time.sleep(1.5)
    # if dry_run:
    #     logger.info('豆包 dry-run 通过'); return None
    # pkt = None
    # try:
    #     tab.listen.start(targets='send_code')
    #     tab.ele('css:button[data-testid="login_phone_verify_button"]', timeout=8).click(by_js=True)
    #     time.sleep(1)
    #     # 关闭可能弹出的“下载电脑版”广告弹窗
    #     promo = tab.ele('xpath://button[.//text()[contains(., "立即下载")]]', timeout=0.5)
    #     if promo:
    #         for b in promo.ele('xpath:ancestor::*[@data-slot="dialog"][1]', timeout=1).eles('xpath:.//button'):
    #             if '立即下载' not in (b.text or ''):
    #                 b.click(by_js=True); time.sleep(0.5); break
    #     inp = tab.ele('css:input[data-testid="login_phone_number_input"]', timeout=8)
    #     inp.click(by_js=True)
    #     inp.input(phone)
    #     chk = tab.ele('css:button[data-testid="login_agreement_check"]', timeout=5)
    #     if chk.attr('aria-checked') != 'true':
    #         chk.click(by_js=True)
    #     tab.ele('css:button[data-testid="login_next_button"]', timeout=5).click(by_js=True)
    #     pkt = tab.listen.wait(timeout=12)
    # except Exception as e:
    #     logger.info(f'豆包失败：{type(e).__name__}: {e}'); return None
    # finally:
    #     tab.listen.stop()
    # if not pkt:
    #     logger.info('豆包失败：未拿到响应'); return None
    # res = pkt.response.body
    # logger.info(f'----豆包----：{安全限制}'); return res


def kye(tab, browser, phone, dry_run=True):
    """12 跨越速运：短信登录 -> 手机号 -> 勾协议 -> 腾讯防水墙拼图滑块 -> 重发短信。

    2026-12-20 实测：
    - https://uc.ky-express.com/#/login/password?sourceFrom=website
      点「短信登录」tab；手机号 input[type=tel]；协议是可见的
      .agreement .check-box-wrap（图标 unchecked→checked）；按钮 button.smsText；
    - 点获取验证码先 POST .../web.login.verification.sendSmsCode，常返回
      code=264587「错误次数太多」并弹 .tencent-captcha-dy 拼图；
    - 腾讯图片：img_index=0 是 682x620 RGBA sprite，img_index=1 是 672x390 背景；
      拼图块来自 sprite 的 background-size/background-position 裁切；
    - ddddocr.slide_match 给出背景上的缺口 x，再换算成拖动距离：
      gap_x * (背景显示宽/背景自然宽) - (拼图块初始相对 x)；
    - 拖 .tencent-captcha-dy__slider-block；成功后弹「验证成功」并再次
      POST sendSmsCode，返回 {'code': 0, 'success': True} 才是真发码。
    """
    try:
        import cv2
        import numpy as np
        import ddddocr
    except Exception as ex:
        logger.info(f'跨越速运失败：缺少 cv2/numpy/ddddocr 依赖 {ex}'); return None

    # DrissionPage 的临时 profile 可能复用，残留的协议/隐私 localStorage 会让
    # 页面出现「已勾选但内部 consent=false」的怪状态；先清干净再重载
    tab.get('https://uc.ky-express.com/#/login/password?sourceFrom=website', timeout=40)
    try:
        tab.run_cdp('Network.clearBrowserCookies')
        tab.run_js("try{localStorage.clear();sessionStorage.clear();}catch(e){}")
        tab.get('https://uc.ky-express.com/#/login/password?sourceFrom=website', timeout=40)
    except Exception:
        pass
    time.sleep(6)
    for t in tab.eles('css=.tabs-container-wrap .tab-item-wrap'):
        try:
            if '短信登录' in (t.text or ''):
                t.click(); break
        except Exception:
            pass
    time.sleep(1.5)
    inp = tab.ele('css=input[type=tel]', timeout=8)
    if not inp:
        logger.info('跨越速运失败：未找到手机号输入框'); return None
    inp.input(phone); time.sleep(0.6)

    # 可见的协议勾选框（页面里还有隐藏的「记住密码」同名 .check-box-wrap）
    try:
        st = tab.run_js(
            "var icons=[...document.querySelectorAll('.agreement .check-box-icon-content')]"
            ".filter(e=>e.getBoundingClientRect().width>0);"
            "return icons.length?icons[0].className:null;")
        if st is not None and 'checked' not in (st or ''):
            tab.run_js(
                "var els=[...document.querySelectorAll('.agreement .check-box-wrap')]"
                ".filter(e=>e.getBoundingClientRect().width>0);"
                "if(els[0])els[0].click();")
            time.sleep(0.6)
            # 点协议可能弹「温馨提示」隐私确认框，挡住发送按钮
            tab.run_js(
                "var ds=[...document.querySelectorAll('.el-dialog__wrapper')]"
                ".filter(e=>e.getBoundingClientRect().width>0);"
                "for(var d of ds){var b=d.querySelector('.el-button--primary');"
                "if(b){b.click();break;}}"
                "var cs=[...document.querySelectorAll('*')].filter(e=>{var r=e.getBoundingClientRect();"
                "return r.width>0&&r.height>0&&e.innerText&&e.innerText.includes('同意并继续');});"
                "cs.sort((a,b)=>a.getBoundingClientRect().width*a.getBoundingClientRect().height-"
                "b.getBoundingClientRect().width*b.getBoundingClientRect().height);"
                "if(cs[0])cs[0].click();")
            time.sleep(0.5)
            st = tab.run_js(
                "var icons=[...document.querySelectorAll('.agreement .check-box-icon-content')]"
                ".filter(e=>e.getBoundingClientRect().width>0);"
                "return icons.length?icons[0].className:null;")
        if 'checked' not in (st or ''):
            logger.info(f'跨越速运失败：协议勾选未生效 ({st})'); return None
    except Exception as ex:
        logger.info(f'跨越速运协议勾选异常：{type(ex).__name__}: {ex}'); return None

    if dry_run:
        logger.info('跨越速运 dry-run 通过'); return None

    def click_send():
        tab.run_js(
            "var els=[...document.querySelectorAll('button.smsText')]"
            ".filter(e=>e.getBoundingClientRect().width>0);"
            "if(els[0])els[0].click();")

    def dismiss_privacy():
        try:
            return bool(tab.run_js(
                "var ds=[...document.querySelectorAll('.el-dialog__wrapper')]"
                ".filter(e=>e.getBoundingClientRect().width>0);"
                "for(var d of ds){var b=d.querySelector('.el-button--primary');"
                "if(b){b.click();return true;}}"
                "var cs=[...document.querySelectorAll('*')].filter(e=>{var r=e.getBoundingClientRect();"
                "return r.width>0&&r.height>0&&e.innerText&&e.innerText.includes('同意并继续');});"
                "cs.sort((a,b)=>a.getBoundingClientRect().width*a.getBoundingClientRect().height-"
                "b.getBoundingClientRect().width*b.getBoundingClientRect().height);"
                "if(cs[0]){cs[0].click();return true;}return false;"))
        except Exception:
            return False

    def get_imgs(imgs):
        for _ in range(25):
            # 发送时可能才弹隐私「温馨提示」，会挡住后续点击
            if dismiss_privacy():
                time.sleep(0.8)
                continue
            pkt = tab.listen.wait(timeout=0.7)
            if not pkt:
                continue
            try:
                u = pkt.request.url or ''
            except Exception:
                continue
            if 'getcapbysig' in u:
                idx = ('0' if 'img_index=0' in u else
                       '1' if 'img_index=1' in u else None)
                if idx:
                    try:
                        raw = pkt.response.body
                        if isinstance(raw, str):
                            raw = raw.encode('latin-1', 'ignore')
                        imgs[idx] = raw
                    except Exception:
                        pass
            elif 'sendSmsCode' in u:
                try:
                    b = pkt.response.body
                except Exception:
                    continue
                logger.info(f'跨越速运 sendSmsCode 响应：{str(b)[:200]}')
                if isinstance(b, dict) and b.get('success') is True:
                    return b
            if '0' in imgs and '1' in imgs:
                break
        return None

    tab.listen.start(targets=['getcapbysig', 'sendSmsCode'])
    try:
        dismiss_privacy()
        click_send()
        imgs = {}
        for attempt in range(1, 4):
            b = get_imgs(imgs)
            if b is not None:              # 无需滑块直接成功
                logger.info(f'----跨越速运{mask_phone(phone)}----：{b}'); return b
            if '0' not in imgs or '1' not in imgs:
                logger.info(f'跨越速运第{attempt}次：未抓到腾讯拼图图片'); break

            for _ in range(20):
                if tab.ele('css=.tencent-captcha-dy__slider-block', timeout=1):
                    break
                time.sleep(0.5)
            meta = tab.run_js(
                "var bg=document.querySelector('.tencent-captcha-dy__verify-bg-img'),"
                "fg=document.querySelector('.tencent-captcha-dy__fg-item');"
                "if(!bg||!fg)return null;"
                "var s=getComputedStyle(fg),b=getComputedStyle(bg);"
                "var r=fg.getBoundingClientRect(),br=bg.getBoundingClientRect();"
                "return {bs:s.backgroundSize,bp:s.backgroundPosition,"
                "fw:r.width,fh:r.height,fx:r.x,bw:br.width,bx:br.x};")
            if not meta:
                logger.info(f'跨越速运第{attempt}次：拼图 DOM 未就绪')
                continue
            try:
                sprite = cv2.imdecode(np.frombuffer(imgs['0'], np.uint8),
                                      cv2.IMREAD_UNCHANGED)
                bg_img = cv2.imdecode(np.frombuffer(imgs['1'], np.uint8),
                                      cv2.IMREAD_UNCHANGED)
                if sprite is None or bg_img is None:
                    raise ValueError('decode failed')
                bsw, bsh = [float(x.replace('px', '')) for x in meta['bs'].split()[:2]]
                bpx, bpy = [float(x.replace('px', '')) for x in meta['bp'].split()[:2]]
                sx = sprite.shape[1] / bsw
                sy = sprite.shape[0] / bsh
                x0 = int(round(-bpx * sx)); y0 = int(round(-bpy * sy))
                w = int(round(meta['fw'] * sx)); h = int(round(meta['fh'] * sy))
                crop = np.ascontiguousarray(sprite[y0:y0 + h, x0:x0 + w])
                ok, buf = cv2.imencode('.png', crop)
                if not ok:
                    raise ValueError('crop encode failed')
                ocr = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
                res = ocr.slide_match(buf.tobytes(), imgs['1'], simple_target=True)
                target = res.get('target') if isinstance(res, dict) else None
                if not target:
                    raise ValueError(f'slide_match no target: {res}')
                gap_x = int(target[0])
                scale = meta['bw'] / float(bg_img.shape[1])
                dist = gap_x * scale - (meta['fx'] - meta['bx'])
                logger.info(f'跨越速运第{attempt}次：gap_x={gap_x} 拖动 {dist:.1f}px')
                if dist <= 0:
                    raise ValueError(f'bad dist {dist}')
            except Exception as ex:
                logger.info(f'跨越速运第{attempt}次：拼图定位失败 {type(ex).__name__}: {ex}')
                try:
                    tab.run_js("var e=document.querySelector('.tencent-captcha-dy__footer-icon--refresh');"
                               "if(e)e.click();")
                except Exception:
                    pass
                imgs = {}; time.sleep(1.5)
                continue

            handle = tab.ele('css=.tencent-captcha-dy__slider-block', timeout=4)
            if not handle:
                logger.info('跨越速运：未找到滑块'); break
            try:
                ac = tab.actions
                ac.move_to(handle); time.sleep(0.25)
                ac.hold(handle); time.sleep(0.15)
                for dx, dy, dur in gen_trajectory(dist):
                    ac.move(dx, dy, duration=dur)
                time.sleep(0.15); ac.release()
            except Exception as ex:
                logger.info(f'跨越速运滑块拖动异常：{type(ex).__name__}: {ex}')
                break

            # 等验证成功后的第二次 sendSmsCode（第一次是 264587 风险提示）
            end = time.time() + 15
            while time.time() < end:
                pkt = tab.listen.wait(timeout=1)
                if not pkt:
                    continue
                try:
                    u = pkt.request.url or ''
                except Exception:
                    continue
                if 'sendSmsCode' not in u:
                    continue
                try:
                    b = pkt.response.body
                except Exception:
                    continue
                if isinstance(b, dict) and b.get('success') is True:
                    logger.info(f'----跨越速运{mask_phone(phone)}----：{b}')
                    return b
            logger.info(f'跨越速运第{attempt}次：滑块后未拿到成功发码响应')
            imgs = {}
            try:
                tab.run_js("var e=document.querySelector('.tencent-captcha-dy__footer-icon--refresh');"
                           "if(e)e.click();")
            except Exception:
                pass
            time.sleep(1.5)
        logger.info('跨越速运失败：腾讯拼图滑块未通过/未拿到成功响应')
        return None
    finally:
        try: tab.listen.stop()
        except Exception: pass


def webcsdn(tab, browser, phone, dry_run=True):
    tab.get('https://webapp.csdn.net/')
    time.sleep(1)
    tab.ele('css=.newLogin-mobile_phoneNum').input(phone)
    if dry_run:
        logger.info('CSDN学院 dry-run 通过'); return None
    tab.listen.start(targets='sendAppVerifyCode')
    tab.ele('css=.newLogin-mobile_send').click()
    time.sleep(1)
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('CSDN学院失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----CSDN学院----：{res}'); return res


def _snap(tab, tag):
    """失败时保存截图和页面源码, 返回截图路径"""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        ts = time.strftime('%H%M%S')
        img = os.path.join(DEBUG_DIR, f'{ts}_{tag}.png')
        tab.get_screenshot(path=DEBUG_DIR, name=f'{ts}_{tag}.png', full_page=True)
        html = os.path.join(DEBUG_DIR, f'{ts}_{tag}.html')
        with open(html, 'w', encoding='utf-8') as f:
            f.write(tab.html)
        logger.info(f'已保存调试快照: {img}')
        return img
    except Exception as e:
        logger.info(f'快照保存失败: {e}')
        return None


def _btn_text(tab):
    """获取验证码按钮当前文本 (倒计时时形如 '获取验证码(47s)')"""
    try:
        e = tab.ele('text=获取验证码', timeout=3)
        return e.text if e else None
    except Exception:
        return None


def huoshanyq(tab, browser, phone, dry_run=True):
    tab.get('https://console.volcengine.com/auth/signup')
    logger.info(f'页面打开: {tab.url} | {tab.title}')

    # 1. 填手机号
    tel = tab.ele('css=#Tel_input', timeout=10)
    if not tel:
        logger.info('火山引擎失败：未找到手机号输入框'); _snap(tab, 'no_tel_input'); return None
    tel.input(phone)
    time.sleep(0.5)
    actual = tel.attr('value')
    logger.info(f'手机号已输入: {actual}')
    if actual != phone:
        logger.info(f'火山引擎失败：输入未生效 (期望 {phone})'); _snap(tab, 'input_fail'); return None

    if dry_run:
        logger.info('火山引擎 dry-run 通过'); return None

    # 2. 勾选协议
    try:
        cb = tab.ele('css=.arco-checkbox', timeout=5)
        if not cb:
            logger.info('火山引擎失败：未找到协议复选框'); _snap(tab, 'no_checkbox'); return None
        if 'arco-checkbox-checked' not in (cb.attr('class') or ''):
            cb.click()
            time.sleep(0.6)
        cls = tab.ele('css=.arco-checkbox').attr('class') or ''
        if 'arco-checkbox-checked' not in cls:
            logger.info(f'火山引擎失败：复选框勾选未生效 (class={cls})')
            _snap(tab, 'checkbox_fail'); return None
        logger.info('协议复选框已勾选')

        # 3. 检查按钮可用态
        btn = tab.ele('text=获取验证码', timeout=5)
        if not btn or not btn.states.is_enabled:
            logger.info('火山引擎失败：获取验证码按钮不可用')
            _snap(tab, 'btn_disabled'); return None

        # 4. 启动监听并点击
        tab.listen.start(targets='login/mixtureLogin')
        btn.click()
        logger.info('已点击 获取验证码')
    except Exception as e:
        logger.info(f'火山引擎失败：{type(e).__name__}: {e}')
        _snap(tab, 'click_exception')
        try: tab.listen.stop()
        except Exception: pass
        return None

    # 5. 等待响应
    pkt = tab.listen.wait(timeout=12)
    tab.listen.stop()

    if not pkt:
        # 关键诊断: 按钮进入倒计时 = 短信其实发出去了, 只是没抓到包
        txt = _btn_text(tab)
        logger.info(f'未抓到响应包, 当前按钮文本: {txt}')
        if txt and re.search(r'\d+\s*s', txt):
            logger.info('火山引擎：短信已发送(按钮倒计时中), 但响应包未捕获, 视为成功')
            return {'EventName': 'SendTelCode', '_note': 'countdown_detected'}
        logger.info('火山引擎失败：疑似触发人机验证或点击未生效')
        _snap(tab, 'no_packet')
        return None

    # 6. 解析响应
    logger.info(f'抓到响应: {pkt.response.status} {pkt.url[:100]}')
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'火山引擎失败：响应体读取失败 {e}'); return None
    logger.info(f'----火山引擎----：{res}')

    if isinstance(res, dict) and res.get('EventName') == 'SendTelCode':
        # res['Result']['LoginCredentialId'] 后续提交验证码时会用到
        return res

    # 接口有响应但事件不对 (如手机号已注册/触发风控, 错误信息通常在响应体里)
    logger.info('火山引擎失败：响应异常, 未确认短信下发')
    _snap(tab, 'bad_response')
    return None


def juren(tab, browser, phone, dry_run=True):
    tab.get('https://reg.ztgame.com/')
    time.sleep(1.5)
    tab.ele('text=+86').next().input(phone)
    if dry_run:
        logger.info('巨人网络 dry-run 通过'); return None
    tab.listen.start(targets='/query?account=')
    tab.ele('css=input.get-mpcode').click()
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('巨人网络失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----巨人网络----：{res}'); return res


def kzxy(tab, browser, phone, dry_run=True):
    tab.get('https://ci.cn/grzx#/mobile')
    time.sleep(1.5)
    sr = tab.ele('css=ci-m-2').shadow_root
    sr.ele('css=#phone').input(phone)
    if dry_run:
        logger.info('孔子学院 dry-run 通过'); return None
    tab.listen.start(targets='/phoneCode')
    try:
        sr.ele('css=button').click()
    except Exception as e:
        logger.info(f'孔子学院失败：{type(e).__name__}: {e}'); return None
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('孔子学院失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----孔子学院----：{res}'); return res


def _open_login_dialog(tab):
    """点击右上角头像图标打开/激活登录弹窗.
    头像 img 的 src 含 user.png (如 .../xiezuocat/user.png), 任意窗口尺寸都稳定,
    不依赖像素坐标 (服务器默认 800x600 下头像在 x≈697, 用坐标会找不到)."""
    for sel in ('css=img[src*="user.png"]', 'css=img[src*="xiezuocat/user"]'):
        e = tab.ele(sel, timeout=3)
        if e:
            try:
                e.click()
            except Exception:
                e.click(by_js=True)
            time.sleep(1.5)
            return True
    return False


def mita(tab, browser, phone, dry_run=True):
    """53 秘塔写作猫：https://www.xiezuocat.com/

    入口：右上角头像 -> 登录弹窗 ->「手机验证」tab -> 填手机号 -> 获取验证码。

    真实链路（2026-12-22 实测）：
      - `POST /verify?type=login_sms`  老号登录发码（新号返回 2701「手机号不存在」）
      - `POST /verify?type=signup`     新号注册发码
      - 同一号码重复请求会返回
        `2704 / errCode 4004「请进行人机验证」`，页面随即弹 **AJ-Captcha 点选**
        （「请依次点击【十,近,名】」）：
          `captcha/get` 拿图 -> ddddocr 检出字框并分类 -> 真实鼠标依次点选
          -> `captcha/check` 通过 -> 站点自己重发 signup -> code 0 即成功。

    所以这里要处理两种情况：直接命中 code==0，或者需先过点选验证。
    """
    import base64 as _b64

    def _open_dialog():
        for sel in ('css=img[src*="user.png"]', 'css=img[src*="xiezuocat/user"]'):
            e = tab.ele(sel, timeout=3)
            if e:
                try:
                    e.click()
                except Exception:
                    e.click(by_js=True)
                time.sleep(1.5)
                return True
        return False

    def _next_pkt(deadline, keys):
        """全量监听下按 URL 关键字等包，返回 (url, body)。"""
        static = ('.js', '.css', '.png', '.jpg', '.jpeg', '.svg', '.woff', '.ico', 'data:image')
        while time.time() < deadline:
            try:
                p = tab.listen.wait(timeout=2)
            except Exception:
                continue
            if not p:
                continue
            u = p.url or ''
            if any(x in u.lower() for x in static):
                continue
            if not any(k in u for k in keys):
                continue
            try:
                body = p.response.body if p.response else None
            except Exception:
                body = None
            return u, body
        return None, None

    def _prompt_words():
        """读「请依次点击【十,近,名】」里的字。"""
        try:
            tip = str(tab.run_js(
                "var s=document.body.innerText||'';"
                "var m=s.match(/请依次点击[^\\n]{0,40}/);return m?m[0]:'';") or '')
        except Exception:
            tip = ''
        seg = tip.split('【')[-1].split('】')[0] if '【' in tip else ''
        words = [w for w in re.split(r'[，,、\s]+', seg) if w]
        return words

    def _solve_click_captcha(attempt):
        """过 AJ-Captcha 点选；成功返回 True。"""
        try:
            from site11 import _click_word_points
        except Exception as ex:
            logger.info(f'秘塔：点选模块不可用 {ex}')
            return False

        words = _prompt_words()
        panel = tab.ele('css=.verify-img-panel', timeout=6)
        if not panel:
            logger.info(f'秘塔第{attempt}次：未出现点选面板')
            return False
        img = None
        try:
            im_el = panel.ele('tag:img', timeout=2)
        except Exception:
            im_el = None
        for el in (im_el, panel):
            if el is None:
                continue
            try:
                b = el.get_screenshot(as_bytes='png')
                if b:
                    img = b
                    break
            except Exception:
                continue
        if not img:
            logger.info(f'秘塔第{attempt}次：拿不到点选图')
            return False
        if not words:
            logger.info(f'秘塔第{attempt}次：没读到提示字')
            return False
        pts = _click_word_points(img, words)
        if not pts:
            logger.info(f'秘塔第{attempt}次：字框定位失败（{words}）')
            return False

        import cv2 as _cv2
        import numpy as _np
        im = _cv2.imdecode(_np.frombuffer(img, _np.uint8), 1)
        pw, ph = (panel.rect.size if panel.rect else (330, 157))
        sx, sy = pw / float(im.shape[1]), ph / float(im.shape[0])
        for p in pts:
            try:
                tab.actions.move_to(panel, offset_x=p['cx'] * sx, offset_y=p['cy'] * sy).click()
            except Exception:
                return False
            time.sleep(0.35)
        return True

    tab.get('https://www.xiezuocat.com/')
    time.sleep(3)
    if not _open_dialog():
        logger.info('秘塔失败：未找到登录入口'); return None
    try:
        tab.ele('text=手机验证', timeout=5).click(by_js=True)
    except Exception as ex:
        logger.info(f'秘塔失败：未找到手机验证tab {ex}'); return None
    time.sleep(1)

    tel = tab.ele('css=.login-container input[placeholder=手机号]', timeout=5)
    if not tel:
        logger.info('秘塔失败：未找到手机号输入框'); return None
    for _ in range(3):
        tel.input(phone, clear=True)
        time.sleep(0.4)
        if tel.value == phone:
            break
    if tel.value != phone:
        logger.info('秘塔失败：手机号输入未生效'); return None
    if dry_run:
        logger.info('秘塔 dry-run 通过'); return None

    try:
        for cb in tab.eles('css=.login-container .el-checkbox'):
            label = cb.text or ''
            if ('用户协议' in label or '隐私' in label or '18' in label) \
                    and 'is-checked' not in (cb.attr('class') or ''):
                cb.click(by_js=True)
                time.sleep(0.4)
    except Exception as ex:
        logger.info(f'秘塔警告：协议勾选异常 {ex}')

    btn = tab.ele('css=.login-container .phonecode-btn', timeout=3)
    if not btn:
        logger.info('秘塔失败：未找到获取验证码按钮'); return None

    success = None
    for attempt in range(1, 6):
        tab.listen.start()
        try:
            btn.click(by_js=True)
        except Exception:
            pass
        deadline = time.time() + 10
        need_captcha = False
        body = None
        while time.time() < deadline:
            u, body = _next_pkt(deadline, ['verify?type=signup', 'verify?type=login_sms', 'captcha/'])
            if u is None:
                continue
            s = str(body)
            logger.info(f'秘塔第{attempt}次：{u} | {s[:160]}')
            if isinstance(body, dict) and body.get('code') == 0:
                success = body
                break
            if '人机验证' in s:
                need_captcha = True
                break
            if '频率' in s or '频繁' in s:
                break
        try:
            tab.listen.stop()
        except Exception:
            pass
        if success:
            return success
        s = str(body)
        if need_captcha:
            # 过 AJ-Captcha 点选；通过后站点会记状态，下一轮点击即可发码
            _solve_click_captcha(attempt)
            time.sleep(2)
            continue
        if '频率' in s or '频繁' in s:
            logger.info(f'秘塔第{attempt}次：{s[:80]}（站点限流）')
            time.sleep(6)
            continue
        time.sleep(1.5)

    msg = ''
    try:
        msg = str((body or {}).get('msg') or '')
    except Exception:
        msg = ''
    if '频率' in msg or '频繁' in msg:
        logger.info(f'秘塔失败：该号码今日已达站点发送上限（站点返回：{msg}），换号或次日再试')
    elif msg:
        logger.info(f'秘塔失败：站点返回 {msg}')
    else:
        logger.info('秘塔失败：多次尝试未拿到 code==0')
    return None

def _click_register_panel(tab):
    """点击'注册'按钮切换到注册面板"""
    for b in tab.eles('css=button.btn'):
        if (b.text or '').strip() == '注册':
            b.click()
            return True
    return False


def nfby(tab, browser, phone, dry_run=True):
    tab.get('https://www.cnppump.ltd/#/CN/login/tel')
    time.sleep(3)

    # 1. 切换到注册面板
    if not _click_register_panel(tab):
        logger.info('南方泵业失败：未找到注册按钮'); return None
    time.sleep(2)

    # 2. 填手机号, 失焦触发 GetAuth (拿图形码答案)
    tel = tab.ele('css=input[placeholder=请输入手机号]', timeout=8)
    if not tel:
        logger.info('南方泵业失败：未找到手机号输入框'); return None
    tab.listen.start(targets='SmsAuth/GetAuth')
    tel.input(phone)
    tab.run_js('document.activeElement && document.activeElement.blur()')
    pkt = tab.listen.wait(timeout=8)
    tab.listen.stop()
    if not pkt:
        logger.info('南方泵业失败：未拿到图形码(GetAuth无响应)'); return None
    try:
        auth_body = pkt.response.body
        auth_code = auth_body['Data']
        if auth_body.get('Code') != 0 or not auth_code:
            raise ValueError(str(auth_body))
    except Exception as e:
        logger.info(f'南方泵业失败：图形码获取异常 {e}'); return None
    logger.info(f'图形码答案: {auth_code}')

    if dry_run:
        logger.info('南方泵业 dry-run 通过'); return None

    # 3. 填图形码 (验证码按钮随后出现)
    time.sleep(1)
    img_inp = tab.ele('css=input[placeholder=请输入图文验证码]', timeout=5)
    if not img_inp:
        logger.info('南方泵业失败：未找到图形码输入框'); return None
    img_inp.input(auth_code)
    tab.run_js('document.activeElement && document.activeElement.blur()')
    time.sleep(1.5)

    # 4. 找"验证码"按钮并点击
    code_btn = None
    for b in tab.eles('tag:button'):
        try:
            if b.states.is_displayed and b.rect.size[0] > 0 and (
                    '获取' in (b.text or '') or (b.text or '').strip() == '验证码'):
                code_btn = b
                break
        except Exception:
            continue
    if not code_btn:
        logger.info('南方泵业失败：验证码按钮未出现(图形码可能未通过校验)'); return None

    tab.listen.start(targets='GetTelVerifyCode')
    code_btn.click()
    pkt = tab.listen.wait(timeout=10)
    tab.listen.stop()
    if not pkt:
        logger.info('南方泵业失败：未拿到响应'); return None

    res = pkt.response.body
    logger.info(f'----南方泵业----：{res}')

    if isinstance(res, dict) and res.get('Code') == 0:
        return res   # 短信已发送
    logger.info('南方泵业失败：接口返回异常')
    return None


def _yd_gap_contrast(bg_img, pc_img):
    """阿里云拼图缺口：拼图 alpha 形状内/外平均亮度对比（CCORR 易偏 15~25px）。"""
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    if bg_img is None or pc_img is None or pc_img.ndim < 3 or pc_img.shape[2] < 4:
        return None
    alpha = pc_img[:, :, 3]
    ys, xs = np.where(alpha > 128)
    if not len(xs):
        return None
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    m = alpha[y0:y1 + 1, x0:x1 + 1] > 128
    if not m.any() or m.all():
        return None
    gray = cv2.cvtColor(bg_img[:, :, :3], cv2.COLOR_BGR2GRAY).astype(np.float32)
    h, w = m.shape
    if h >= gray.shape[0] or w >= gray.shape[1]:
        return None
    best = (-1e9, 0)
    for y in range(max(0, y0 - 4), min(gray.shape[0] - h, y0 + 4) + 1):
        for x in range(0, gray.shape[1] - w + 1):
            reg = gray[y:y + h, x:x + w]
            score = abs(float(reg[m].mean() - reg[~m].mean()))
            if score > best[0]:
                best = (score, x)
    if best[0] < 8:
        return None
    return best[1], x0, best[0]


def _yd_solve_aliyun(tab):
    """移动云盘阿里云滑块：亮度对比找缺口 + 非线性鼠标->拼图位移 + 残差补拖。"""
    if not HAS_CV2:
        return False
    try:
        bg = decode_img(tab.run_js(
            "return document.querySelector('#aliyunCaptcha-img').src") or '')
        pc = decode_img(tab.run_js(
            "return document.querySelector('#aliyunCaptcha-puzzle').src") or '')
    except Exception as ex:
        logger.info(f'移动云盘取图失败：{type(ex).__name__}: {ex}')
        return False
    res = _yd_gap_contrast(bg, pc)
    if not res:
        logger.info('移动云盘：缺口对比定位失败'); return False
    gap, px0, score = res
    m = tab.run_js(
        "var bg=document.querySelector('#aliyunCaptcha-img'),"
        "pc=document.querySelector('#aliyunCaptcha-puzzle');"
        "if(!bg||!pc)return null;var b=bg.getBoundingClientRect(),"
        "p=pc.getBoundingClientRect();"
        "return {bx:b.x,bw:b.width,pw:p.width,px:p.x};")
    if not m:
        return False
    scale = m['bw'] / float(bg.shape[1])
    pscale = m['pw'] / float(pc.shape[1])
    piece_start = (m['px'] - m['bx']) + px0 * pscale
    target = gap * scale
    want = target - piece_start
    if want <= 10:
        return False
    # 先验：阿里云鼠标位移 m 与拼图位移 p 近似 p ≈ 0.003863 * m²（300px 宽实测）
    m_est = max(8.0, min(268.0, (want / 0.003863) ** 0.5))
    logger.info(f'移动云盘拖动：gap={gap} px0={px0} score={score:.0f} '
                f'want={want:.1f} m_est={m_est:.1f}')
    handle = tab.ele('#aliyunCaptcha-sliding-slider', timeout=4)
    if not handle:
        logger.info('移动云盘：未找到阿里云滑块'); return False
    ac = tab.actions
    try:
        ac.move_to(handle); time.sleep(0.25)
        ac.hold(handle); time.sleep(0.15)
        for dx, dy, dur in gen_trajectory(m_est):
            ac.move(dx, dy, duration=dur)
        time.sleep(0.6)

        def rel_x():
            try:
                return float(tab.run_js(
                    "var b=document.querySelector('#aliyunCaptcha-img').getBoundingClientRect().x;"
                    "var p=document.querySelector('#aliyunCaptcha-puzzle').getBoundingClientRect().x;"
                    "return p-b") or 0)
            except Exception:
                return 0.0

        p_now = rel_x()
        logger.info(f'移动云盘第一次拖动后 p={p_now:.1f} resid={target - p_now:.1f}')
        total_m = m_est
        for _ in range(2):
            resid = target - p_now
            if abs(resid) <= 0.8:
                break
            slope = max(0.5, min(3.0, 2.0 * max(p_now, 1.0) / max(total_m, 1.0)))
            extra = max(-70.0, min(70.0, resid / slope))
            if abs(extra) < 0.25:
                break
            for dx, dy, dur in gen_trajectory(abs(extra)):
                ac.move(dx * (1 if extra >= 0 else -1), dy, duration=dur)
            total_m += extra
            time.sleep(0.6)
            p_now = rel_x()
            logger.info(f'移动云盘补拖 {extra:.1f} 后 p={p_now:.1f} resid={target - p_now:.1f}')
        ac.release()
    except Exception as ex:
        logger.info(f'移动云盘滑块拖动异常：{type(ex).__name__}: {ex}')
        try: ac.release()
        except Exception: pass
        return False
    time.sleep(2.0)
    try:
        passed = bool(tab.run_js(
            "var p=document.getElementById('aliyunCaptcha-window-popup');"
            "return !p || getComputedStyle(p).display==='none' "
            "|| (p.className||'').indexOf('hidden')>=0;"))
        pop_txt = tab.run_js(
            "var p=document.getElementById('aliyunCaptcha-window-popup');"
            "return p?((p.className||'')+'|'+(p.innerText||'').slice(-120)):null;")
    except Exception:
        passed = False
        pop_txt = None
    logger.info(f'移动云盘阿里云滑块：passed={passed} popup={pop_txt}')
    return passed


def ydyp(tab, browser, phone, dry_run=True):
    """19 移动云盘：https://yun.139.com/w/#/ -> 手机号 -> 勾选协议
    (.code-sms-check-img-wrap) -> 点获取验证码 -> 等 5 秒 -> 阿里云拼图滑块
    -> /user/sms/getSmsCode。

    2026-12-20 实测：滑块已改为阿里云新版，通用 solve_slider 的 1:1 拖动对
    非线性鼠标->拼图位移无效。改为亮度对比找缺口 + p≈c*m² 拟合 + 残差补拖；
    滑块通过后站点自动再次 POST getSmsCode（加密响应），必须抓到这次响应，
    旧代码只返回 {'solved': True} 是误判。

    协议勾选图标没有 class 变化，只能靠图片 src 长度判断：未勾选 342，已勾选 866。
    勾选后点获取验证码不会再弹「勾选并获取验证码」温馨提示；若仍弹出则兜底点它。
    """
    if not HAS_CV2:
        logger.info('移动云盘失败：缺少 cv2/numpy 依赖, 请 pip install opencv-python numpy')
        return None
    tab.get('https://yun.139.com/w/#/', timeout=40)
    time.sleep(8)
    # Actions 上页面偶发加载慢，先最多等 12s 让输入框挂载
    for _ in range(12):
        if tab.ele('css=input.code-phone-input', timeout=1):
            break
        time.sleep(1)

    def check_agreement():
        try:
            st = tab.run_js(
                "var e=document.querySelector('.code-sms-check-img-wrap');"
                "var im=e?e.querySelector('img'):null;"
                "return im?{len:im.src.length,checked:im.src.length>500}:null;")
            if not st:
                return False
            if not st.get('checked'):
                tab.run_js(
                    "var e=document.querySelector('.code-sms-check-img-wrap');"
                    "if(e)e.click();")
                time.sleep(0.8)
                st = tab.run_js(
                    "var e=document.querySelector('.code-sms-check-img-wrap');"
                    "var im=e?e.querySelector('img'):null;"
                    "return im?{len:im.src.length,checked:im.src.length>500}:null;")
            return bool(st and st.get('checked'))
        except Exception:
            return False

    for attempt in range(1, 4):
        if attempt > 1:
            logger.info(f'移动云盘第{attempt}次尝试：重新加载页面')
            tab.get('https://yun.139.com/w/#/', timeout=40)
            time.sleep(8)
        tel = tab.ele('css=input.code-phone-input', timeout=12)
        if not tel:
            logger.info(f'移动云盘第{attempt}次：未找到手机号输入框 '
                        f'url={tab.url} title={tab.title} html={len(tab.html)}')
            continue
        tel.input(phone, clear=True); time.sleep(0.5)
        if tel.value != phone:
            tel.input(phone, clear=True); time.sleep(0.4)
        if tel.value != phone:
            logger.info(f'移动云盘第{attempt}次：手机号输入未生效'); continue
        if dry_run:
            logger.info('移动云盘 dry-run 通过'); return None
        if not check_agreement():
            logger.info(f'移动云盘第{attempt}次：协议勾选未生效'); continue
        logger.info(f'移动云盘第{attempt}次：协议已勾选')

        tab.listen.start(targets='getSmsCode')
        try:
            tab.ele('text=获取验证码', timeout=5).click(); time.sleep(1.0)
            confirm = tab.ele('text=勾选并获取验证码', timeout=2)
            if confirm:
                confirm.click()
            # 按实测流程：点发送后等 5 秒，再处理滑块
            time.sleep(5)

            # 第一次 getSmsCode 是滑块前的「需图形验证」，先消费掉
            first = None
            end = time.time() + 12
            while time.time() < end:
                pkt = tab.listen.wait(timeout=1)
                if pkt and 'getSmsCode' in (pkt.request.url or ''):
                    try: first = pkt.response.body
                    except Exception: first = None
                    break
            logger.info(f'移动云盘第{attempt}次首次响应：{str(first)[:120]}')

            for _ in range(20):
                if tab.ele('#aliyunCaptcha-img', timeout=1):
                    break
                time.sleep(0.5)
            if not tab.ele('#aliyunCaptcha-img', timeout=2):
                logger.info(f'移动云盘第{attempt}次：阿里云滑块未弹出'); continue

            if not _yd_solve_aliyun(tab):
                logger.info(f'移动云盘第{attempt}次：阿里云滑块未通过'); continue

            # 滑块通过后站点自动第二次 POST getSmsCode，这次才是发码响应
            body = None
            end = time.time() + 15
            while time.time() < end:
                pkt = tab.listen.wait(timeout=1)
                if not pkt:
                    continue
                if 'getSmsCode' not in (pkt.request.url or ''):
                    continue
                try:
                    body = pkt.response.body
                except Exception:
                    continue
                if body is not None:
                    break
            if body is None:
                logger.info(f'移动云盘第{attempt}次：滑块通过但未抓到第二次 getSmsCode'); continue
            logger.info(f'----移动云盘{mask_phone(phone)}----：{str(body)[:300]}')
            return body
        finally:
            try: tab.listen.stop()
            except Exception: pass
        time.sleep(1.5)
    logger.info('移动云盘失败：3 次均未拿到发码响应')
    return None


def yiche(tab, browser, phone, dry_run=True):
    tab.get('https://i.yiche.com/authenservice/login.html')
    time.sleep(1.5)
    tab.ele('css=#mobile').input(phone)
    tab.ele('css=#checkbox').click()
    if dry_run:
        logger.info('易车 dry-run 通过'); return None
    tab.listen.start(targets='login/send_login_sms')
    tab.ele('css=#send-code-button').click()
    time.sleep(2)
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('易车失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----易车----：{res}'); return res

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [kye, webcsdn, huoshanyq, juren, kzxy, mita, nfby, ydyp, yiche]
