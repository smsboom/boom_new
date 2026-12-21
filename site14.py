# -*- coding: utf-8 -*-
"""站点函数 131-140（老脚本迁移：ai问客/KIMI/ppword/xmind/云机帮/婚车网/桃心云/猪八戒/百川/蜻蜓）。

统一约定：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理，函数内不 quit
- dry_run=True 只检查关键元素是否存在，不点发送
- 真实运行时 tab.listen 抓发码接口响应，响应体字符串交给 common.judge_success 判定
"""
import os
import random
import time

import requests

from common import logger, mask_phone
from captcha import decode_img, gen_trajectory, solve_slider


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


def _yidun_gap(tab, referer):
    """网易易盾拼图：返回 (显示坐标下的拖动距离, 置信度)。

    形态：.yidun_bg-img 原图 320x160（显示 280x140）+ .yidun_jigsaw 原图 60x158
    带 alpha（图内拼图块 bbox 约 56x56）+ .yidun_control 280x40。
    图片是公开 CDN 直链（necaptcha.nosdn.127.net），requests 带 Referer 即可下载；
    canvas 取图会被跨域污染，不要走那条路。
    缺口用「剥 alpha 取 bbox + TM_CCORR_NORMED(mask)」定位。
    """
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    meta = tab.run_js("""
var bg=document.querySelector('img.yidun_bg-img'), pc=document.querySelector('img.yidun_jigsaw');
if(!bg||!pc||!bg.complete||bg.naturalWidth<100) return null;
return {bg:bg.src, pc:pc.src, disp:Math.round(bg.getBoundingClientRect().width)};
""")
    if not meta:
        return None
    hdr = {'Referer': referer, 'User-Agent': 'Mozilla/5.0'}
    try:
        raw1 = requests.get(meta['bg'], headers=hdr, timeout=12).content
        raw2 = requests.get(meta['pc'], headers=hdr, timeout=12).content
    except Exception as ex:
        logger.info(f'网易盾取图失败：{type(ex).__name__}'); return None
    im1 = cv2.imdecode(np.frombuffer(raw1, np.uint8), cv2.IMREAD_COLOR)
    im2 = cv2.imdecode(np.frombuffer(raw2, np.uint8), cv2.IMREAD_UNCHANGED)
    if im1 is None or im2 is None or im2.ndim < 3 or im2.shape[2] < 4:
        return None
    alpha = im2[:, :, 3]
    ys, xs = np.where(alpha > 10)
    if not len(xs):
        return None
    bx, by = int(xs.min()), int(ys.min())
    bw, bh = int(xs.max() - bx + 1), int(ys.max() - by + 1)
    res = cv2.matchTemplate(im1, im2[by:by + bh, bx:bx + bw, :3],
                            cv2.TM_CCORR_NORMED, mask=alpha[by:by + bh, bx:bx + bw])
    _, score, _, loc = cv2.minMaxLoc(res)
    return (loc[0] - bx) * meta['disp'] / float(im1.shape[1]), float(score)


def _yidun_drag(tab, dist):
    """拟人拖动易盾滑块。轨迹要素缺一不可，否则 check 恒 result:false：
    ① 先移到滑块外再移进来（制造 hover 序列）；② hold 后停 120-220ms；
    ③ 缓动 1-(1-q)^3.1（先快后慢）；④ 每步时长取对数正态 12-90ms（不是均匀分布）；
    ⑤ 中途停 3 次；⑥ 到位后过冲 0.5-2.5px，再回退 1.5-3.5px，最后补 0.5-1.5px；⑦ 停 100ms 再 release。
    """
    knob = _find(tab, 'css=.yidun_slider', timeout=3)
    if not knob:
        return False
    tab.actions.move_to(knob)
    tab.actions.move(random.randint(-25, -12), random.randint(12, 26), duration=0.2)
    time.sleep(0.2)
    tab.actions.move_to(knob)
    time.sleep(random.uniform(0.25, 0.45))
    tab.actions.hold()
    time.sleep(random.uniform(0.12, 0.22))
    prev = 0.0
    total = dist + random.uniform(0.5, 2.5)
    steps = random.randint(38, 52)
    for i in range(1, steps + 1):
        q = i / steps
        x = total * (1 - (1 - q) ** 3.1)
        dt = min(max(random.lognormvariate(-3.55, 0.45), 0.012), 0.09)
        tab.actions.move(x - prev, random.choice((-1, 0, 0, 0, 1)), duration=dt)
        prev = x
        if i in (12, 26, int(steps * 0.8)):
            time.sleep(random.uniform(0.08, 0.2))
    time.sleep(random.uniform(0.25, 0.45))
    back = random.uniform(1.5, 3.5)
    tab.actions.move(-back, 0, duration=random.uniform(0.08, 0.14))
    time.sleep(random.uniform(0.1, 0.2))
    tab.actions.move(back + random.uniform(0.5, 1.5), 0, duration=random.uniform(0.08, 0.14))
    time.sleep(0.1)
    tab.actions.release()
    return True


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
    status = getattr(pkt.response, 'status', None)
    logger.info(f'----{name}{mask_phone(phone)}----：HTTP {status} {body}')
    if status and status >= 400:
        return None
    return body if body else {'success': True, 'http': status}


def aiwengke(tab, browser, phone, dry_run=True):
    logger.info('aiwengke已跳过：站点失效/无入口，直接返回失败'); return None
    """131 ai问客：注册页填手机号 -> 点发送 -> /add。"""
    url = 'https://ai.myprad.com/pages/login/reg'
    tab.get(url, timeout=30)
    time.sleep(2)
    tel = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                    '> uni-view > uni-view > uni-view.cp-flex-col.section.space-y-56.pos_2 '
                    '> uni-view > uni-view.cp-flex-col.space-y-27 > uni-view.cp-flex-row.cp-items-center'
                    '.section_2.space-x-19 > uni-input > div > input')
    btn = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                    '> uni-view > uni-view > uni-view.cp-flex-col.section.space-y-56.pos_2 '
                    '> uni-view > uni-view.cp-flex-col.space-y-27 > uni-view:nth-child(2) '
                    '> uni-view:nth-child(2)')
    if not (tel and btn):
        logger.info('ai问客失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('ai问客 dry-run 通过'); return None
    return _capture(tab, '/add', lambda: _click(tab, btn), 'ai问客', phone)


def kimi(tab, browser, phone, dry_run=True):
    """132 KIMI（开放平台 platform.kimi.com/login）：手机号 tab 填号 ->
    点「发送验证码」弹网易易盾拼图滑块 -> 过滑块后服务端自动发码。

    2026-12-19 实测：页面为 SPA（手机号/账号密码 tab），输入框
    input[placeholder="输入手机号"]，发送按钮 button.login-text-button，
    点发送后 .yidun_popup 面板出现，标准 .yidun_bg-img/.yidun_jigsaw/.yidun_slider
    结构，复用 _yidun_gap/_yidun_drag。过验证后服务端自动 POST 发码。
    """
    url = 'https://platform.kimi.com/login'
    referer = 'https://platform.kimi.com/'
    tab.get(url, timeout=40)
    time.sleep(4)
    # 页面偶发慢，轮询等表单
    tel = btn = None
    for i in range(8):
        tel = _find(tab, 'css=input[placeholder="输入手机号"]', timeout=2)
        btn = _find(tab, 'css=button.login-text-button', timeout=2)
        if tel and btn:
            break
        time.sleep(2)
    if not (tel and btn):
        logger.info('KIMI失败：未找到手机号输入框/发送按钮')
        return None
    tel.input(phone)
    if dry_run:
        logger.info('KIMI dry-run 通过'); return None

    body = None
    tab.listen.start()
    _click(tab, btn)
    time.sleep(1.5)
    # 首次点击未弹面板则补 JS 点击
    if not tab.run_js("return !!document.querySelector('.yidun_popup, img.yidun_bg-img');"):
        logger.info('KIMI首次点击未弹验证码，改用 JS 点击发送按钮')
        try:
            tab.run_js("var b=document.querySelector('button.login-text-button');"
                       "if(b){ if(b.click) b.click(); else b.dispatchEvent(new MouseEvent('click',{bubbles:true})); }")
        except Exception:
            pass
    for attempt in range(1, 4):
        ready = False
        for _ in range(30):
            time.sleep(1)
            if tab.run_js("var i=document.querySelector('img.yidun_bg-img');"
                          "return !!(i&&i.complete&&i.naturalWidth>100&&"
                          "i.getBoundingClientRect().width>200&&document.querySelector('.yidun_slider'));"):
                ready = True
                break
        if not ready:
            diag = tab.run_js("""
return {popup: !!document.querySelector('.yidun_popup'),
        dur: !!document.querySelector('script[src*="cstaticdun"], script[src*="dun.163"]'),
        btn: (document.querySelector('button.login-text-button')||{}).textContent,
        bodyLen: (document.body.innerText||'').length};
""")
            logger.info(f'KIMI网易盾面板未出现（第{attempt}次）：{diag}')
            if attempt <= 2:
                try:
                    tab.run_js("var b=document.querySelector('button.login-text-button');"
                               "if(b){ if(b.click) b.click(); else b.dispatchEvent(new MouseEvent('click',{bubbles:true})); }")
                except Exception:
                    pass
                continue
            break
        gap = _yidun_gap(tab, referer)
        if not gap:
            logger.info(f'KIMI网易盾取图/定位失败（第{attempt}次）'); break
        dist, score = gap
        logger.info(f'KIMI网易盾缺口 {dist:.1f}px（置信度 {score:.2f}，第{attempt}次）')
        if not _yidun_drag(tab, dist):
            logger.info('KIMI网易盾未找到滑块'); break
        passed = False
        for _ in range(16):
            pkt = tab.listen.wait(timeout=1.2, count=1)
            if not pkt:
                continue
            try:
                url_p = pkt.request.url
            except Exception:
                continue
            rb = str(pkt.response.body)
            if '/api/v3/check' in url_p or 'check' in url_p.lower():
                logger.info(f'KIMI网易盾 check：{rb[:110]}')
                if '"result":true' in rb or '"result": true' in rb:
                    passed = True
            elif 'sms' in url_p.lower() or 'send' in url_p.lower() or 'code' in url_p.lower():
                body = pkt.response.body
                if body:
                    return body
        if passed:
            for _ in range(10):
                pkt = tab.listen.wait(timeout=1.2, count=1)
                if not pkt:
                    continue
                try:
                    url_p = pkt.request.url
                except Exception:
                    continue
                if 'sms' in url_p.lower() or 'send' in url_p.lower() or 'code' in url_p.lower():
                    return pkt.response.body
            return {'result': 'error', 'data': {'msg': '易盾已通过，短信接口未回包'}}
        try:
            _click(tab, _find(tab, 'css=.yidun_refresh', timeout=1))
        except Exception:
            pass
        time.sleep(1.5)
    tab.listen.stop()
    return body


def ppword(tab, browser, phone, dry_run=True):
    logger.info('ppword已跳过：站点失效/无入口，直接返回失败'); return None
    """133 ppword：切注册 tab -> 手机号 -> /sendSms。"""
    url = 'https://www.ppword.cn/loginCenter.html'
    tab.get(url, timeout=30)
    time.sleep(2)
    tab_ = _find(tab, 'css=body > div.login-panel:nth-child(1) > div.login-content:nth-child(2) '
                     '> div.login-sw.flex-between:nth-child(1) '
                     '> p.login-sw-item.login-sw-normal:nth-child(2) '
                     '> span.login-sw-normal-title:nth-child(1)')
    if tab_:
        _click(tab, tab_)
        time.sleep(1)
    reg_btn = _find(tab, 'css=body > div > div.login-content > div.login-normal '
                        '> div:nth-child(10) > a.nav.reg-btn')
    if reg_btn:
        _click(tab, reg_btn)
        time.sleep(1)
    tel = _find(tab, 'css=body > div.login-panel > div.login-content > div.login-normal '
                    '> input.login-input.login-input-username')
    btn = _find(tab, 'css=body > div.login-panel > div.login-content > div.login-normal '
                   '> div.sms-panel.flex-between.margin_top_24 > a')
    if not (tel and btn):
        logger.info('ppword失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('ppword dry-run 通过'); return None
    return _capture(tab, '/sendSms', lambda: _click(tab, btn), 'ppword', phone)


def xmind(tab, browser, phone, dry_run=True):
    """134 xmind：注册页填手机号 -> 点「获取验证码」-> 阿里云「确认您不是机器人」
    点击复选框（#aliyunCaptcha-checkbox-body）-> 验证通过后服务端发码。

    2026-12-19 实测：页面改版，旧 #ssf 深层选择器失效，新结构：
    - 手机号 input[placeholder="输入手机号"]（type=tel）
    - 发送按钮 button.btn.btn-primary（「获取验证码」）
    - 点发送弹阿里云 captcha 弹窗（「请完成安全验证」），里面是点击式复选框
      #aliyunCaptcha-checkbox-body（文本「确认您不是机器人」），点一下就通过
    - captcha 渲染有抖动（偶发 30s 内不渲染），轮询等渲染
    """
    url = 'https://xmind.cn/signup/?next=https://xmind.cn/account/#phone'
    tab.get(url, timeout=30)
    time.sleep(4)
    tel = None
    for _ in range(6):
        tel = _find(tab, 'css=input[placeholder="输入手机号"]', timeout=3)
        if tel:
            break
        time.sleep(2)
    btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
    if not (tel and btn):
        logger.info('xmind失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('xmind dry-run 通过'); return None

    body = None
    for rnd in range(1, 6):
        tab.listen.start()
        _click(tab, btn)
        # 等阿里云复选框渲染（run_js 查 rect：DrissionPage 元素引用的 rect
        # 会失效返回 0，getBoundingClientRect 是准的）
        checkbox = None
        for _ in range(15):
            time.sleep(1)
            rect = tab.run_js(
                "var e=document.querySelector('#aliyunCaptcha-checkbox-body');"
                "if(!e) return null;"
                "var r=e.getBoundingClientRect();"
                "return r.width>0?[r.x,r.y,r.width,r.height]:null;")
            if rect:
                checkbox = tab.ele('#aliyunCaptcha-checkbox-body', timeout=2)
                break
            if _ % 8 == 0:  # 8 秒还没渲染，补点一次按钮触发 captcha
                try:
                    tab.run_js("var b=document.querySelector('button.btn-primary');"
                               "if(b&&b.click) b.click();")
                except Exception:
                    pass
        if not checkbox:
            tab.listen.stop()
            logger.info(f'xmind第{rnd}轮：阿里云复选框未渲染（captcha 加载抖动），重载重试')
            if rnd < 5:
                tab.get(url, timeout=30)
                time.sleep(4)
                tel = _find(tab, 'css=input[placeholder="输入手机号"]', timeout=6)
                btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
                if tel:
                    tel.input(phone)
                continue
            break
        _click(tab, checkbox)
        logger.info('xmind：已点击「确认您不是机器人」复选框')
        time.sleep(1)
        # 验证通过判定（阿里云标准行为）：弹窗加 window-hidden/mask-hidden 类
        # 或弹窗消失即通过；通过后服务端自动发码
        passed = False
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                pop = tab.ele('#aliyunCaptcha-window-popup', timeout=1)
                if pop is None:
                    passed = True
                    break
                cls = (pop.attr('class') or '')
                if 'hidden' in cls.lower():
                    passed = True
                    break
                try:
                    if pop.states.is_displayed is False:
                        passed = True
                        break
                except Exception:
                    pass
            except Exception:
                passed = True
                break
            # 发码包先到也算过
            pkt = tab.listen.wait(timeout=1)
            if pkt:
                try:
                    u = pkt.request.url
                    if 'xmind.cn' in u:
                        body = pkt.response.body
                        logger.info(f'----xmind{mask_phone(phone)}----：HTTP {getattr(pkt.response, "status", None)} {body}')
                        tab.listen.stop()
                        return body if body else {'success': True, 'http': getattr(pkt.response, 'status', None)}
                except Exception:
                    pass
        tab.listen.stop()
        if passed:
            # 通过后再等发码响应（服务端自动发码）
            pkt = None
            deadline2 = time.time() + 10
            while time.time() < deadline2:
                pkt = tab.listen.wait(timeout=2)
                if not pkt:
                    continue
                try:
                    u = pkt.request.url
                    if 'xmind.cn' in u:
                        body = pkt.response.body
                        logger.info(f'----xmind{mask_phone(phone)}----：HTTP {getattr(pkt.response, "status", None)} {body}')
                        return body if body else {'success': True, 'http': getattr(pkt.response, 'status', None)}
                except Exception:
                    continue
            logger.info(f'xmind第{rnd}轮：验证通过但未抓到发码响应')
        else:
            logger.info(f'xmind第{rnd}轮：验证未通过，重载重试')
        if rnd < 5:
            tab.get(url, timeout=30)
            time.sleep(4)
            tel = _find(tab, 'css=input[placeholder="输入手机号"]', timeout=6)
            btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
            if tel:
                tel.input(phone)
    logger.info('xmind失败：5 轮均未完成阿里云点击验证')
    return None


def yunjibang(tab, browser, phone, dry_run=True):
    """135 云机帮：手机号 -> 获取验证码 -> anji-plus blockPuzzle 滑块 -> 自动发码。

    2026-12-20 实测：
    - 页面是 SPA，首屏需 8s+ 才渲染出表单；Actions 冷启动更慢，必须轮询等待，
      不能像旧代码那样 sleep(2) 后直接找元素（boom.log 里多次「未找到手机号输入框」）。
    - 手机号 #van-field-1-input；发送按钮 .sms-code-input .code-btn / span.code-btn。
    - 点发送后弹 AJ-Captcha 拼图：.verify-img-panel img（背景 310x155）/
      .verify-sub-block img（47x155 alpha 拼图条）/ .verify-move-block（滑块）。
    - 复用 captcha.solve_slider：alpha 掩码定位缺口 + 拟人轨迹拖动，310 显示宽度 1:1。
    - 滑块通过后前端自动 POST /api/merchant/auth/send-sms-code，响应 code:0 即发码成功。
    """
    url = 'https://file.yunjibang.cn/h5/login/c21k8vtxb04h8vr89an461b0azxkkhy9'
    tab.get(url, timeout=45)

    tel = btn = None
    for _ in range(15):                 # 最多等 30s 首屏渲染
        tel = _find(tab, 'css=#van-field-1-input', timeout=2)
        btn = _find(tab, 'css=.sms-code-input .code-btn', timeout=2)
        if not btn:
            btn = _find(tab, 'css=span.code-btn', timeout=2)
        if tel and btn:
            break
        time.sleep(2)
    if not (tel and btn):
        logger.info('云机帮失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('云机帮 dry-run 通过'); return None

    tab.listen.start(targets='send-sms-code')
    try:
        _click(tab, btn)

        # 等滑块面板真正渲染出来（宽高 > 0）
        ready = False
        for _ in range(30):
            time.sleep(0.5)
            if tab.run_js("var b=document.querySelector('.verify-move-block');"
                          "return !!b && b.getBoundingClientRect().width>0;"):
                ready = True
                break
        if not ready:
            logger.info('云机帮失败：点击后滑块未弹出')
            return None

        if not solve_slider(tab, bg_sel='.verify-img-panel img',
                            handle_sel='.verify-move-block',
                            captcha_sel='.verifybox',
                            display_w=310, attempts=5, bias=0, jitter=1):
            logger.info('云机帮失败：滑块验证未通过')
            return None

        # 滑块通过后前端自动发码，等 send-sms-code 响应（过滤 -logging 上报）
        deadline = time.time() + 15
        while time.time() < deadline:
            pkt = tab.listen.wait(timeout=2)
            if not pkt:
                continue
            try:
                u = pkt.request.url or ''
            except Exception:
                u = ''
            if not u.split('?')[0].rstrip('/').endswith('/send-sms-code'):
                continue
            try:
                body = pkt.response.body
            except Exception:
                continue
            if body is not None:
                logger.info(f'----云机帮{mask_phone(phone)}----：{body}')
                return body
        logger.info('云机帮失败：滑块通过但未抓到发码响应')
        return None
    finally:
        try: tab.listen.stop()
        except Exception: pass


def jieqinwang(tab, browser, phone, dry_run=True):
    """136 婚车网：勾协议 -> 手机号 -> /Common/code。"""
    url = 'https://www.jieqinwang.com/register/user'
    tab.get(url, timeout=30)
    time.sleep(2)
    agree = _find(tab, 'css=#login_xieyi')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
    tel = _find(tab, 'css=#phonenumber')
    btn = _find(tab, 'css=#sends')
    if not (tel and btn):
        logger.info('婚车网失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('婚车网 dry-run 通过'); return None
    return _capture(tab, 'https://www.jieqinwang.com/Common/code',
                    lambda: _click(tab, btn), '婚车网', phone)


def taoxinyun(tab, browser, phone, dry_run=True):
    """137 桃心云：手机号 -> 获取验证码（span.form-btn）。

    2026-12-19 实测：页面重定向到 /h5/index.html#/login/index，
    旧 #app > form > ul 选择器全部失效，新结构：
    - 手机号 input[placeholder="请输入手机号码"]
    - 验证码 input[placeholder="请输入验证码"]
    - 发送按钮 span.form-btn（文本「获取验证码」）
    - 有协议勾选（「我已阅读并同意」旁）
    """
    url = 'https://h5.txyunos.com/#/login/index?redirect=/index'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=input[placeholder="请输入手机号码"]')
    btn = _find(tab, 'css=span.form-btn')
    if not (tel and btn):
        logger.info('桃心云失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('桃心云 dry-run 通过'); return None
    # 勾协议（页面有「我已阅读并同意」条款）
    try:
        tab.run_js("var c=document.querySelector('input[type=checkbox]');"
                   "if(c&&!c.checked) c.click();")
    except Exception:
        pass
    return _capture(tab, '/GetCode', lambda: _click(tab, btn), '桃心云', phone)


def _zbj_geetest_ready(tab, timeout=0):
    end = time.time() + timeout
    while True:
        try:
            if tab.run_js("var e=document.querySelector('.geetest_slider_button');"
                          "return !!e && e.getBoundingClientRect().width>0;"):
                return True
        except Exception:
            pass
        if time.time() >= end:
            return False
        time.sleep(0.3)


def _zbj_canvas(tab, cls, need_alpha=False, timeout=10):
    try:
        import base64
        import cv2
        import numpy as np
    except Exception:
        return None
    end = time.time() + timeout
    while time.time() < end:
        try:
            b64 = tab.run_js(
                "var c=document.querySelector('canvas.%s');if(!c)return null;"
                "try{return c.toDataURL('image/png').split(',')[1]}catch(e){return null}" % cls)
        except Exception:
            b64 = None
        if b64:
            try:
                im = cv2.imdecode(np.frombuffer(base64.b64decode(b64), np.uint8),
                                  cv2.IMREAD_UNCHANGED)
            except Exception:
                im = None
            if im is not None:
                if need_alpha:
                    if im.ndim == 3 and im.shape[2] == 4 and int((im[:, :, 3] > 128).sum()) > 100:
                        return im
                elif float(im.mean()) > 1:
                    return im
        time.sleep(0.4)
    return None


def _zbj_geetest_distance(tab):
    """极验 slide3：fullbg-bg 差值找缺口，再减去 slice 图左边距。

    2026-12-20 实测：缺口在 canvas 坐标 x，拼图块 alpha 左边距通常 5px，
    直接拖缺口 x 会过冲 5px，必须拖 x - 左边距。
    """
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    bg = _zbj_canvas(tab, 'geetest_canvas_bg')
    full = _zbj_canvas(tab, 'geetest_canvas_fullbg')
    sl = _zbj_canvas(tab, 'geetest_canvas_slice', need_alpha=True)
    if bg is None or full is None or sl is None:
        logger.info('猪八戒极验：canvas 未就绪'); return None
    try:
        d = cv2.absdiff(full[:, :, :3], bg[:, :, :3]).max(axis=2)
        th = (d > 25).astype(np.uint8)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(th, 8)
        cands = []
        for i in range(1, n):
            x, y, w, h, a = [int(v) for v in stats[i]]
            if a >= 500 and 25 <= w <= 110 and 25 <= h <= 110:
                cands.append((a, x, y, w, h))
        if not cands:
            if n <= 1:
                return None
            i = 1 + int(np.argmax(stats[1:, 4]))
            a, x, y, w, h = [int(v) for v in stats[i]]
            if a < 300:
                return None
            cands.append((a, x, y, w, h))
        a, gx, gy, gw, gh = max(cands)
        alpha = sl[:, :, 3]
        ys, xs = np.where(alpha > 128)
        if not len(xs):
            return None
        x0 = int(xs.min())
        dist = gx - x0
        if dist <= 0:
            return None
        logger.info(f'猪八戒极验缺口 x={gx}（{gw}x{gh}），拼图左边距 {x0}，拖动 {dist}px')
        return dist
    except Exception as ex:
        logger.info(f'猪八戒极验偏移计算失败：{type(ex).__name__}: {ex}')
        return None


def _zbj_solve_geetest(tab):
    """解猪八戒极验 slide3；成功返回 True（页面会自动发码）。"""
    if not _zbj_geetest_ready(tab, timeout=10):
        return False
    for attempt in range(1, 4):
        dist = _zbj_geetest_distance(tab)
        if not dist:
            return False
        slider = _find(tab, 'css=.geetest_slider_button', timeout=5)
        if not slider:
            logger.info('猪八戒极验：未找到滑块'); return False
        try:
            ac = tab.actions
            ac.move_to(slider)
            time.sleep(0.2)
            ac.hold(slider)
            time.sleep(0.15)
            for dx, dy, dur in gen_trajectory(dist):
                ac.move(dx, dy, duration=dur)
            time.sleep(0.15)
            ac.release()
        except Exception as ex:
            logger.info(f'猪八戒极验拖动异常：{type(ex).__name__}: {ex}'); return False

        end = time.time() + 6
        while time.time() < end:
            time.sleep(0.4)
            try:
                if tab.ele('css=.geetest_success', timeout=0.5):
                    logger.info(f'猪八戒极验第{attempt}次通过')
                    return True
            except Exception:
                pass
            try:
                txt = tab.run_js("var e=document.querySelector('.geetest_result');"
                                 "return e?e.innerText:''") or ''
            except Exception:
                txt = ''
            if '正确拼合' in txt or '失败' in txt:
                break
        logger.info(f'猪八戒极验第{attempt}次未通过，刷新重试')
        try:
            rf = _find(tab, 'css=.geetest_refresh', timeout=2)
            if rf:
                _click(tab, rf)
        except Exception:
            pass
        time.sleep(1)
    return False


def zhubajie(tab, browser, phone, dry_run=True):
    """138 猪八戒：手机号 -> 勾协议 -> 获取动态码 -> 极验 slide3 -> 自动发码。

    2026-12-20 实测：
    - 控件：#phoneNumber / #protocal（原生 checkbox）/ #mobilecode-btn；
    - 点获取动态码会弹极验 slide3：
      canvas.geetest_canvas_bg / fullbg / slice（260x160）；
    - 缺口 x = fullbg-bg 最大差值连通域左边，拖动距离 = 缺口 x - slice 左边距；
    - 滑块通过后页面自动 POST /api/register/sendregistercode，
      响应 {'success': True, 'code': '0', ...} 即发码成功。
    """
    url = 'https://account.zbj.com/register?fromurl=https%3A%2F%2Fwww.zbj.com%2Fdp%2F23188604%2F'
    tab.get(url, timeout=40)
    # 极验/发码组件是异步初始化的；页面刚 load 完就点「获取动态码」不会触发任何请求
    time.sleep(10)
    tel = btn = None
    for _ in range(12):
        tel = _find(tab, 'css=#phoneNumber', timeout=2)
        btn = _find(tab, 'css=#mobilecode-btn', timeout=2)
        if tel and btn:
            break
        time.sleep(1)
    if not (tel and btn):
        logger.info('猪八戒失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    agree = _find(tab, 'css=#protocal', timeout=3)
    try:
        if agree and not tab.run_js("return document.querySelector('#protocal').checked"):
            _click(tab, agree)
    except Exception:
        if agree:
            _click(tab, agree)
    time.sleep(0.3)
    if dry_run:
        logger.info('猪八戒 dry-run 通过'); return None

    body = None
    for attempt in range(1, 4):
        tab.listen.start(targets='sendregistercode')
        got_gt = False
        try:
            _click(tab, btn)
            # 等：发码响应，或极验滑块出现
            deadline = time.time() + 15
            while time.time() < deadline:
                if _zbj_geetest_ready(tab):
                    got_gt = True
                    break
                pkt = tab.listen.wait(timeout=0.5)
                if pkt:
                    try:
                        body = pkt.response.body
                    except Exception:
                        body = None
                    if body is not None:
                        break
            if body is not None:
                logger.info(f'----猪八戒{mask_phone(phone)}----：{body}')
                return body
            if got_gt:
                if _zbj_solve_geetest(tab):
                    # 极验通过后页面自动发码
                    end = time.time() + 12
                    while time.time() < end:
                        pkt = tab.listen.wait(timeout=1)
                        if pkt:
                            try:
                                body = pkt.response.body
                            except Exception:
                                body = None
                            if body is not None:
                                logger.info(f'----猪八戒{mask_phone(phone)}----：{body}')
                                return body
                else:
                    logger.info(f'猪八戒第{attempt}次极验未通过')
            else:
                logger.info(f'猪八戒第{attempt}次：未出现极验/未抓到发码响应')
        finally:
            try: tab.listen.stop()
            except Exception: pass

        # 重载再来一轮（极验失败后面板可能残留）
        time.sleep(1)
        tab.get(url, timeout=40)
        time.sleep(10)
        tel = btn = None
        for _ in range(10):
            tel = _find(tab, 'css=#phoneNumber', timeout=2)
            btn = _find(tab, 'css=#mobilecode-btn', timeout=2)
            if tel and btn:
                break
            time.sleep(1)
        if not (tel and btn):
            break
        tel.input(phone)
        agree = _find(tab, 'css=#protocal', timeout=3)
        try:
            if agree and not tab.run_js("return document.querySelector('#protocal').checked"):
                _click(tab, agree)
        except Exception:
            if agree:
                _click(tab, agree)
        time.sleep(0.5)
    logger.info('猪八戒失败：3 次均未拿到发码响应')
    return body


def _aliyun_puzzle_drag(tab, phone, name):
    """阿里云拼图滑块：#aliyunCaptcha-img 背景 + #aliyunCaptcha-puzzle 拼图块（带 alpha），
    cv2 定位缺口后拖到缺口位（不是拖到底）。返回 True=已拖 / False=失败。"""
    try:
        import cv2
        import numpy as np
    except Exception:
        return False
    meta = tab.run_js("""
var bg=document.querySelector('#aliyunCaptcha-img'), pc=document.querySelector('#aliyunCaptcha-puzzle');
var body=document.querySelector('#aliyunCaptcha-sliding-body');
if(!bg||!pc||!bg.complete||bg.naturalWidth<100) return null;
return {bg:bg.src, pc:pc.src, bodyW: body?Math.round(body.getBoundingClientRect().width):0};
""")
    if not meta:
        return False
    hdr = {'Referer': 'https://www.baichuan-ai.com/', 'User-Agent': 'Mozilla/5.0'}
    try:
        raw_bg = requests.get(meta['bg'], headers=hdr, timeout=12).content
        raw_pc = requests.get(meta['pc'], headers=hdr, timeout=12).content
        im_bg = cv2.imdecode(np.frombuffer(raw_bg, np.uint8), cv2.IMREAD_COLOR)
        im_pc = cv2.imdecode(np.frombuffer(raw_pc, np.uint8), cv2.IMREAD_UNCHANGED)
    except Exception as ex:
        logger.info(f'{name}阿里云取图失败：{type(ex).__name__}')
        return False
    if im_bg is None or im_pc is None or im_pc.ndim < 3 or im_pc.shape[2] < 4:
        return False
    alpha = im_pc[:, :, 3]
    ys, xs = np.where(alpha > 10)
    if not len(xs):
        return False
    bx, by = int(xs.min()), int(ys.min())
    bw, bh = int(xs.max() - bx + 1), int(ys.max() - by + 1)
    res = cv2.matchTemplate(im_bg, im_pc[by:by + bh, bx:bx + bw, :3],
                            cv2.TM_CCORR_NORMED, mask=alpha[by:by + bh, bx:bx + bw])
    _, score, _, loc = cv2.minMaxLoc(res)
    scale = meta['bodyW'] / float(im_bg.shape[1])
    dist = (loc[0] - bx) * scale
    logger.info(f'{name}阿里云拼图缺口 x={loc[0]}（置信度 {score:.2f}），拖动 {dist:.1f}px')
    slider = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=3)
    if not slider:
        return False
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
    return True


def _baichuan_slider(tab, phone):
    """百川阿里云滑块：CCORR 缺口检测 + 分段校准拖动（site04 同款方案）。

    一次拖动鼠标位移和拼图位移不是 1:1，直接拖会差几 px 被站点级校验拒。
    方案：按住后每 35px 拖一小段、停 0.45s 读拼图实际 x，建立「鼠标位移->拼图位移」
    映射；接近目标后按局部斜率把残差压到 3px 内再松手。release() 不带参数。
    """
    try:
        import cv2
        import numpy as np
    except Exception:
        return False

    def js_rect(sel):
        """按选择器查 rect（传元素参数会拿到失效引用返回全 0）。"""
        r = tab.run_js('const e=document.querySelector(\'' + sel + '\');'
                       'if(!e) return null;'
                       'const r=e.getBoundingClientRect();'
                       'return [r.x, r.y, r.width, r.height];')
        return [float(v) for v in r] if r else None

    def rel_x():
        return js_rect('#aliyunCaptcha-puzzle')[0] - js_rect('#aliyunCaptcha-img')[0]

    def glide(dist):
        sign = 1.0 if dist >= 0 else -1.0
        for dx, dy, dur in gen_trajectory(abs(dist)):
            tab.actions.move(offset_x=sign * dx, offset_y=dy, duration=dur)

    bg = piece = btn = None
    for _ in range(4):
        try:
            bg = tab.ele('#aliyunCaptcha-img', timeout=5)
            piece = tab.ele('#aliyunCaptcha-puzzle', timeout=5)
            btn = tab.ele('#aliyunCaptcha-sliding-slider', timeout=5)
            # rect 有效性校验：元素引用可能失效（rect 全 0），退化就重找
            r = js_rect('#aliyunCaptcha-img')
            if r and r[2] > 50 and r[3] > 50:
                break
        except Exception:
            pass
        bg = piece = btn = None
        time.sleep(1.2)
    if not (bg and piece and btn):
        logger.info('百川滑块：元素没找全')
        return False

    # 缺口定位（CCORR alpha 掩码）
    try:
        bg_img = decode_img(bg.attr('src') or '')
        pc_img = decode_img(piece.attr('src') or '')
    except Exception:
        return False
    if bg_img is None or pc_img is None or pc_img.ndim < 3 or pc_img.shape[2] < 4:
        return False
    alpha = pc_img[:, :, 3]
    ys, xs = np.where(alpha > 128)
    if not len(xs):
        return False
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    logger.info(f'百川滑块：piece shape={pc_img.shape} alpha bbox x[{x0},{x1}] y[{y0},{y1}]')
    tpl = pc_img[y0:y1 + 1, x0:x1 + 1, :3]
    mask = (alpha[y0:y1 + 1, x0:x1 + 1] > 128).astype(np.uint8) * 255
    bg3 = cv2.cvtColor(bg_img, cv2.COLOR_BGRA2BGR) if bg_img.shape[2] == 4 else bg_img
    try:
        res = cv2.matchTemplate(bg3, tpl, cv2.TM_CCORR_NORMED, mask=mask)
        _, score, _, loc = cv2.minMaxLoc(res)
    except Exception:
        return False
    logger.info(f'百川滑块：CCORR best native={loc[0]} score={score:.2f}')
    if score < 0.6:
        logger.info('百川滑块：置信度不足，判失败')
        return False

    natural_w = float(bg_img.shape[1])
    # 弹窗动画未结束时元素坐标是瞬态，等 settle 后读两次取一致值
    time.sleep(1.2)
    bg_r, pc_r, btn_r = js_rect('#aliyunCaptcha-img'), js_rect('#aliyunCaptcha-puzzle'), js_rect('#aliyunCaptcha-sliding-slider')
    scale = bg_r[2] / natural_w if natural_w else 1.0
    # 拼图块在拼图条内的显示偏移（拼图条可能有自己的缩放：宽 sprite 显示在窄元素里）
    piece_scale = pc_r[2] / float(pc_img.shape[1]) if pc_img.shape[1] else 1.0
    target_rel = loc[0] * scale
    piece_start = (pc_r[0] - bg_r[0]) + x0 * piece_scale
    want_move = target_rel - piece_start
    # 守卫：缺口必须在拼图起始位右侧至少 30px，否则坐标读取异常或检测假阳性
    if want_move < 30:
        time.sleep(1.5)
        bg_r2, pc_r2 = js_rect('#aliyunCaptcha-img'), js_rect('#aliyunCaptcha-puzzle')
        piece_start2 = (pc_r2[0] - bg_r2[0]) + x0 * piece_scale
        want_move2 = target_rel - piece_start2
        if abs(want_move2 - want_move) < 1.0:
            logger.info(f'百川滑块：检测异常 want_move={want_move:.1f}（缺口不在右侧），判失败')
            return False
        want_move = want_move2
        piece_start = piece_start2
        logger.info(f'百川滑块：坐标重读修正 want_move={want_move:.1f}')
    logger.info(f'百川滑块：缺口 native={loc[0]} score={score:.2f} '
                f'want_move={want_move:.1f}')

    # 按下
    ac = tab.actions
    for _ in range(3):
        try:
            ac.move_to(btn)
            time.sleep(random.uniform(0.25, 0.45))
            ac.hold(btn)
            time.sleep(random.uniform(0.12, 0.25))
            break
        except Exception:
            time.sleep(0.8)
            btn = tab.ele('#aliyunCaptcha-sliding-slider', timeout=3)
            if not btn:
                return False

    # 分段拖：35px 一段，读拼图位置建映射，接近目标后修正残差
    calib = []
    moved = 0.0
    p_now = piece_start
    while moved < want_move + 40:
        chunk = 35.0
        glide(chunk)
        moved += chunk
        time.sleep(0.45)
        p_now = rel_x()
        calib.append((moved, p_now - piece_start))
        if p_now >= target_rel - 5.0:
            break
        if len(calib) >= 2 and (p_now - piece_start) - calib[-2][1] < 1.5 and moved > 60:
            break

    # 修正残差到 3px 内
    for _ in range(3):
        resid = target_rel - p_now
        if abs(resid) <= 3.0:
            break
        slope = 1.3
        pts = [(m, p) for m, p in calib if p > 0]
        if len(pts) >= 2:
            (m1, p1), (m2, p2) = pts[-2], pts[-1]
            if m2 > m1 + 2 and p2 > p1 + 1:
                s = (p2 - p1) / (m2 - m1)
                if 0.15 <= s <= 3.0:
                    slope = s
        extra = max(-60.0, min(60.0, resid / slope))
        if abs(extra) < 1.5:
            break
        glide(extra)
        moved += extra
        time.sleep(0.65)
        p_now = rel_x()
        calib.append((moved, p_now - piece_start))

    time.sleep(random.uniform(0.2, 0.4))
    logger.info(f'百川滑块：松手前拼图偏移={p_now - piece_start:.1f} '
                f'目标={want_move:.1f} 残差={target_rel - p_now:.1f}')
    try:
        ac.release()   # 不带参数！带元素会先 move_to 回来，滑块弹回起点
    except Exception:
        pass
    time.sleep(random.uniform(2.5, 3.5))

    # 判定通过：弹窗 hidden 或消失
    try:
        pop = tab.ele('#aliyunCaptcha-window-popup', timeout=2)
        if pop is None:
            return True
        cls = (pop.attr('class') or '')
        if 'hidden' in cls.lower():
            return True
        if pop.states.is_displayed is False:
            return True
    except Exception:
        pass
    return False


def _bc_gap_contrast(bg_img, pc_img):
    """百川阿里云拼图缺口：拼图块 alpha 形状在背景上的亮度对比。

    2026-12-20 实测：原来的 captcha.detect_gap（CCORR 模板匹配）会把缺口定位
    偏 15~25px（背景里的纹理干扰），导致拖到位置仍判失败。阿里云缺口是亮色
    拼图形状，用「拼图 alpha 内平均亮度 - 同 bbox 内 alpha 外平均亮度」找最大
    对比更准；y 只需在拼图 bbox 的 y0 附近搜索。
    """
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
    best = (-1e9, 0, 0)
    for y in range(max(0, y0 - 4), min(gray.shape[0] - h, y0 + 4) + 1):
        for x in range(0, gray.shape[1] - w + 1):
            reg = gray[y:y + h, x:x + w]
            # 缺口可能是亮色，也可能是暗色；取绝对对比，避免白底/暗底漏检
            score = abs(float(reg[m].mean() - reg[~m].mean()))
            if score > best[0]:
                best = (score, x, y)
    if best[0] < 8:
        return None
    return best[1], x0, best[0]


def baichuan(tab, browser, phone, dry_run=True):
    """139 百川：点登录 -> 填手机号 -> 点获取验证码弹阿里云滑块 ->
    过滑块后站点自动发码 -> /send。

    2026-12-19 实测修正：
    - 登录入口 text=登录；手机号 input.phone-input；发送按钮 button.captcha-btn
      （旧选择器 #headlessui-dialog-panel-\\:r2\\: 已失效）
    - 点发送后弹阿里云滑块：#aliyunCaptcha-img（背景）/#aliyunCaptcha-puzzle（拼图）/
      #aliyunCaptcha-sliding-slider（滑块）
    - 滑块求解用校准方案（移植自 site04 aihaoji）：阿里云拼图块起步几乎不动
      （鼠标 35px 块只移 7px），鼠标位移与拼图位移非线性映射，朴素 1:1 拖动
      块落不进缺口，服务端判 503；先验校准表 + 拖后实测残差 + 局部斜率补拖
    - 滑块通过后服务端自动发码，监听非静态包抓响应
    """
    url = 'https://www.baichuan-ai.com/home'
    tab.get(url, timeout=40)
    time.sleep(4)
    entry = _find(tab, 'text=登录', timeout=5)
    if entry:
        _click(tab, entry)
        time.sleep(2)
    tel = _find(tab, 'css=input.phone-input', timeout=5)
    btn = _find(tab, 'css=button.captcha-btn', timeout=5)
    if not (tel and btn):
        logger.info('百川失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('百川 dry-run 通过'); return None

    # Actions 海外网络下阿里云验证脚本可能更慢；等 initAliyunCaptcha 就绪
    ready = False
    for _ in range(25):
        try:
            ready = bool(tab.run_js(
                "return typeof window.initAliyunCaptcha==='function' "
                "&& !!document.querySelector('#captcha-btn');"))
        except Exception:
            ready = False
        if ready:
            break
        time.sleep(1)
    logger.info(f'百川：阿里云验证组件 ready={ready}')

    # React 受控 input：确认「获取验证码」已启用；必要时用原生 setter + input 事件推状态
    st = None
    for _ in range(12):
        try:
            st = tab.run_js(
                "var b=document.querySelector('button.captcha-btn');"
                "var i=document.querySelector('input.phone-input');"
                "return {disabled:b?!!b.disabled:null,text:b?b.innerText:null,val:i?i.value:null};")
        except Exception:
            st = None
        if st and st.get('disabled') is False:
            break
        try:
            tab.run_js(
                "var i=document.querySelector('input.phone-input');if(i){"
                "var s=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;"
                "s.call(i,arguments[0]);"
                "i.dispatchEvent(new Event('input',{bubbles:true}));"
                "i.dispatchEvent(new Event('change',{bubbles:true}));}", phone)
        except Exception:
            pass
        time.sleep(0.5)
    logger.info(f'百川：发送按钮状态 {st}')

    STATIC = ('.js', '.css', '.png', '.jpg', '.svg', '.woff', '.ico', 'data:')
    tab.listen.start()
    if st and st.get('disabled'):
        logger.info('百川：发送按钮仍 disabled，改点隐藏 #captcha-btn')
        tab.run_js("var b=document.querySelector('#captcha-btn');if(b)b.click();")
    else:
        _click(tab, btn)
    # 等阿里云滑块弹出（最多 25s）
    slider_found = False
    for _ in range(25):
        if tab.ele('#aliyunCaptcha-sliding-slider', timeout=1):
            slider_found = True
            break
        time.sleep(1)
    if not slider_found:
        try:
            diag = tab.run_js("""
var b=document.querySelector('button.captcha-btn');
return {disabled:b?!!b.disabled:null,text:b?b.innerText:null,
  init:typeof window.initAliyunCaptcha, phone:(document.querySelector('input.phone-input')||{}).value,
  mask:!!document.getElementById('aliyunCaptcha-mask'),
  popup:!!document.getElementById('aliyunCaptcha-window-popup'),
  slider:!!document.getElementById('aliyunCaptcha-sliding-slider'),
  body:document.body.innerText.slice(-200)};
""")
            logger.info(f'百川：滑块未弹出诊断 {diag}')
        except Exception as ex:
            logger.info(f'百川：滑块未弹出诊断失败 {type(ex).__name__}: {ex}')

    # 过滑块（校准方案，移植自 site04 aihaoji——阿里云拼图块起步几乎不动，
    # 鼠标位移与拼图位移非线性映射，朴素 1:1 拖动块落不进缺口，服务端判 503）
    # 先验校准表：鼠标累计位移 -> 拼图相对偏移（300px 宽基准，实测）
    PRIOR_CALIB = [(35.0, 7.0), (70.0, 22.8), (105.0, 47.2), (140.0, 80.3),
                   (175.0, 122.2), (210.0, 172.7), (245.0, 231.9)]
    PRIOR_WIDTH = 300.0

    def js_rect(sel):
        # 选择器级查询：元素引用可能因弹窗重渲染失效（rect 全 0）
        r = tab.run_js(
            "const e=document.querySelector('" + sel + "');"
            'if(!e) return null;'
            'const r=e.getBoundingClientRect();'
            'return [r.x, r.y, r.width, r.height];')
        return [float(v) for v in r] if r else None

    def rel_x():
        return js_rect('#aliyunCaptcha-puzzle')[0] - js_rect('#aliyunCaptcha-img')[0]

    def predict_mouse(target, table):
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

    def begin_drag(handle):
        ac = tab.actions
        ac.move_to(handle)
        time.sleep(random.uniform(0.25, 0.45))
        ac.hold(handle)
        time.sleep(random.uniform(0.12, 0.25))

    def drag_like_human(handle, distance):
        begin_drag(handle)
        cur = 0.0
        for dx, dy, dur in _gen_traj(abs(distance)):
            tab.actions.move(offset_x=dx, offset_y=dy, duration=dur)
            cur += dx

    def _gen_traj(distance):
        """拟人轨迹（与 captcha.gen_trajectory 同款：ease_out_expo + 过冲回拉）"""
        if distance <= 0:
            return [(0, 0, 0.05)]
        count = 30 + int(distance / 2)
        t = random.randint(50, 100)
        _x, abs_track = 0, []
        for i in range(count):
            x = round((1 if t == 1 else 1 - pow(2, -10 * (i / count))) * distance)
            t += random.randint(10, 20)
            if x != _x:
                abs_track.append((x, t))
                _x = x
        pts, prev_x, prev_t = [], 0, 0
        for x, tt in abs_track:
            pts.append((x - prev_x, 0, max((tt - prev_t) / 1000.0, 0.005)))
            prev_x, prev_t = x, tt
        for dx in (5, 2, 3):
            pts.append((dx, round(random.uniform(1, 3)), 0.1))
        pts.append((0, 0, 0.1))
        for dx in (-3, -2, -5):
            pts.append((dx, round(random.uniform(1, 3)), 0.1))
        return pts

    def popup_passed():
        try:
            pop = tab.ele('#aliyunCaptcha-window-popup', timeout=1)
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
        except Exception:
            pass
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

    calib = []
    ok = False
    for round_no in range(1, 5):
        if not tab.ele('#aliyunCaptcha-sliding-slider', timeout=1):
            try:
                _click(tab, btn)
                for _ in range(10):
                    if tab.ele('#aliyunCaptcha-sliding-slider', timeout=1):
                        break
                    time.sleep(1)
            except Exception:
                pass
        # 强制显示弹窗 + 等渲染（captcha 有时渲染成 display:none）
        try:
            tab.run_js(
                "['aliyunCaptcha-mask','aliyunCaptcha-window-popup']"
                ".forEach(id=>{const e=document.getElementById(id);"
                "if(e){e.classList.remove('aliyunCaptcha-hidden');"
                "e.style.display='block';}})")
            time.sleep(1.2)
        except Exception:
            pass
        bg = piece = btn_el = None
        try:
            bg = tab.ele('#aliyunCaptcha-img', timeout=5)
            piece = tab.ele('#aliyunCaptcha-puzzle', timeout=5)
            btn_el = tab.ele('#aliyunCaptcha-sliding-slider', timeout=5)
        except Exception:
            pass
        if not (bg and piece and btn_el):
            logger.info(f'百川第{round_no}轮：滑块元素没找全')
            continue

        # 等元素真的有尺寸（渲染完成）
        rendered = False
        for _ in range(8):
            try:
                bg_r = js_rect('#aliyunCaptcha-img')
                btn_r = js_rect('#aliyunCaptcha-sliding-slider')
                if bg_r and bg_r[2] > 50 and btn_r and btn_r[2] > 0:
                    rendered = True
                    break
            except Exception:
                pass
            time.sleep(1)
        if not rendered:
            logger.info(f'百川第{round_no}轮：滑块渲染超时')
            continue

        # 量坐标 + 算目标鼠标位移
        try:
            bg_r = js_rect('#aliyunCaptcha-img')
            natural_w = float(tab.run_js(
                'return document.querySelector("#aliyunCaptcha-img").naturalWidth'
                ' || document.querySelector("#aliyunCaptcha-img").width') or bg_r[2])
            scale = bg_r[2] / natural_w if natural_w else 1.0
            # 缺口定位：captcha.detect_gap（CCORR_NORMED alpha 掩码）
            import cv2
            import numpy as np
            from captcha import decode_img, detect_gap
            bg_src = pc_src = ''
            for _ in range(20):
                bg_src = tab.run_js(
                    "return document.querySelector('#aliyunCaptcha-img').src") or ''
                pc_src = tab.run_js(
                    "return document.querySelector('#aliyunCaptcha-puzzle').src") or ''
                if bg_src.startswith('data:image') and pc_src.startswith('data:image'):
                    break
                time.sleep(0.3)
            bg_img = decode_img(bg_src)
            pc_img = decode_img(pc_src)
            if bg_img is not None and pc_img is not None:
                contrast = _bc_gap_contrast(bg_img, pc_img)
                if contrast:
                    gap_x, piece_x0, contrast_score = contrast
                    logger.info(f'百川缺口对比定位 x={gap_x} (score={contrast_score:.0f})')
                else:
                    gap_x, piece_x0 = detect_gap(bg_img, pc_img)
                # 拼图块在拼图条内的显示偏移（拼图条可能有自己的缩放：宽 sprite 显示在窄元素里）
                pc_r = js_rect('#aliyunCaptcha-puzzle')
                piece_scale = pc_r[2] / float(pc_img.shape[1]) if pc_img.shape[1] else 1.0
                piece_start = (pc_r[0] - bg_r[0]) + piece_x0 * piece_scale
                target_rel = gap_x * scale
                want_move = target_rel - piece_start
                logger.info(f'百川第{round_no}轮：scale={scale:.3f} '
                           f'piece_start={piece_start:.1f} want_move={want_move:.1f}')
            else:
                want_move = None
        except Exception as ex:
            logger.info(f'百川第{round_no}轮：坐标/定位失败 {type(ex).__name__}: {ex}')
            want_move = None

        if want_move is None or abs(want_move) < 1 or want_move < 30:
            logger.info(f'百川第{round_no}轮：缺口定位无效（want_move={want_move}），重开重试')
            try:
                tab.ele('#aliyunCaptcha-btn-refresh').click(by_js=True)
                time.sleep(2)
            except Exception:
                pass
            continue

        # 选校准表：先验表（按实际宽度缩放）或空表（首次分段实测）
        if calib:
            use_table = calib
            table_src = '实测'
        else:
            k_w = bg_r[2] / PRIOR_WIDTH
            use_table = [(m * k_w, p * k_w) for m, p in PRIOR_CALIB]
            table_src = '先验'
        m_est = predict_mouse(target_rel, use_table) if use_table else None
        if m_est is None and use_table:
            # 两点表 predict_mouse 会返回 None；按 p ≈ c*m² 反推鼠标位移
            pts = [(m, p) for m, p in use_table if m > 0 and p > 0]
            if pts:
                m_last, p_last = pts[-1]
                c = p_last / (m_last * m_last)
                if c > 0:
                    m_est = (max(target_rel, 1.0) / c) ** 0.5
        if m_est is None:
            m_est = (max(target_rel, 1.0) / 0.003863) ** 0.5
        if m_est is not None:
            m_est = max(8.0, min(m_est, 268.0))
            drag_like_human(btn_el, m_est)
            time.sleep(0.75)
            p_now = rel_x()
            resid0 = target_rel - p_now
            calib.append((m_est, p_now - piece_start))
            logger.info(f'百川第{round_no}轮：按{table_src}表拖 {m_est:.1f}px -> '
                       f'拼图偏移={p_now - piece_start:.1f} 目标={want_move:.1f} '
                       f'残差={resid0:.1f}')
            # 残差修正（最多两轮，局部斜率补拖）
            for _ in range(2):
                resid = target_rel - p_now
                if abs(resid) <= 0.6:
                    break
                # p≈c*m² 的导数作为局部斜率，比默认 1.3 更准
                p_move = max(p_now - piece_start, 1.0)
                slope = max(0.5, min(3.0, 2.0 * p_move / max(m_est, 1.0)))
                extra = max(-70.0, min(70.0, resid / slope))
                if abs(extra) < 0.25:
                    break
                cur_drag = 0.0
                for dx, dy, dur in _gen_traj(abs(extra)):
                    tab.actions.move(offset_x=dx * (1 if extra >= 0 else -1),
                                    offset_y=dy, duration=dur)
                    cur_drag += dx
                moved_total = m_est + cur_drag
                time.sleep(0.75)
                p_now = rel_x()
                calib.append((moved_total, p_now - piece_start))
                logger.info(f'百川第{round_no}轮：补拖 {extra:.1f}px -> '
                           f'残差={target_rel - p_now:.1f}')
        else:
            # 不再做慢速分段实测：先验表/二次曲线都推不出来就换一张重来
            logger.info(f'百川第{round_no}轮：无法预测鼠标位移，换图重试')
            continue

        tab.actions.release()
        time.sleep(1.5)
        if popup_passed():
            ok = True
            break
        logger.info(f'百川第{round_no}轮：滑块未通过，重开重试')
        time.sleep(1.5)
    if not ok:
        logger.info('百川失败：滑块未通过')
        tab.listen.stop()
        return None
    logger.info('百川滑块通过，站点自动发码（探查证实：滑块后 cloudauth verify -> /api/sms/send）')
    # 滑块通过后服务端自动发码，等 /send 响应（不再手动点发送，避免二次触发 captcha）
    body = None
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            pkt = tab.listen.wait(timeout=2)
        except Exception:
            continue
        if not pkt:
            continue
        u = pkt.url or ''
        if any(x in u.lower() for x in STATIC):
            continue
        if '/send' not in u and 'sms' not in u.lower() and 'code' not in u.lower():
            continue
        try:
            b = pkt.response.body
        except Exception:
            continue
        # 只认 JSON 文本响应（GIF/PNG 等二进制是验证码刷新图，不是发码接口）
        if isinstance(b, (bytes, bytearray)):
            continue
        if b is not None:
            body = b
            break
    tab.listen.stop()
    if body is None:
        logger.info('百川失败：滑块已过但未抓到发码响应')
        return None
    logger.info(f'百川响应：{str(body)[:200]}')
    return body


def qingting(tab, browser, phone, dry_run=True):
    """140 蜻蜓：右上角登录 -> 弹窗左上角电脑图标 -> 注册 tab -> 填表单 -> 发码。

    2026-12-20 实测流程：
    - 点右上角「登录」弹二维码登录窗；
    - 点左上角 `.login-root.qrcode-login .login-type`（小电脑图标）切到账号登录/注册；
    - 点 `.btn.reg`「注册」进入「注册蜻蜓FM账号」表单；
    - 表单需要用户名 #register-username、手机号 #register-phone、
      验证码 #register-auth、两次密码 #register-password1/2、协议勾选；
    - 点 `.auth_btn`「发送验证码」，接口 POST appcommon.qtfm.cn/common/v1/sms/send，
      返回 {'errorno': 0, 'errormsg': '', 'data': 'success'} 即发码成功；
    - 若环境变量 SMS_CODE 有值，则填验证码并点 `.account-root .btn` 完成注册。
    """
    url = 'https://www.qtfm.cn/podcasters/59c810eaedd81f8f73b45936bc533376/'
    tab.get(url, timeout=40)
    time.sleep(5)
    entry = _find(tab, 'text=登录', timeout=8)
    if entry:
        _click(tab, entry)
        time.sleep(2)
    icon = _find(tab, 'css=.login-root.qrcode-login .login-type', timeout=8)
    if not icon:
        logger.info('蜻蜓失败：未找到登录弹窗左上角电脑图标'); return None
    _click(tab, icon)
    time.sleep(2)
    reg = _find(tab, 'css=.btn.reg', timeout=5) or _find(tab, 'text=注册', timeout=3)
    if reg:
        _click(tab, reg)
        time.sleep(1)
    tel = _find(tab, 'css=#register-phone', timeout=5)
    btn = _find(tab, 'css=.account-root .auth_btn', timeout=5)
    if not (tel and btn):
        logger.info('蜻蜓失败：未找到手机号输入框/发送按钮'); return None

    # 注册表单：用户名/手机号/两次密码 + 协议（验证码先不填）
    username = 'qt' + phone[-4:] + str(random.randint(1000, 9999))
    password = 'Aa12345678'
    for sel, val in (('#register-username', username),
                     ('#register-phone', phone),
                     ('#register-password1', password),
                     ('#register-password2', password)):
        el = _find(tab, 'css=' + sel, timeout=3)
        if el:
            el.input(val)
            time.sleep(0.2)
    try:
        tab.run_js("var c=document.querySelector('.account-root .confirm input[type=checkbox]');"
                   "if(c&&!c.checked)c.click();")
    except Exception:
        pass
    if dry_run:
        logger.info('蜻蜓 dry-run 通过'); return None

    body = _capture(tab, 'common/v1/sms/send', lambda: _click(tab, btn), '蜻蜓', phone)

    # 可选：同一次运行里提供 SMS_CODE 就继续完成注册
    sms_code = (os.environ.get('SMS_CODE') or '').strip()
    if body is not None and sms_code:
        auth = _find(tab, 'css=#register-auth', timeout=3)
        reg_btn = _find(tab, 'css=.account-root .btn', timeout=3)
        if auth and reg_btn:
            auth.input(sms_code)
            time.sleep(0.4)
            tab.listen.start()
            try:
                _click(tab, reg_btn)
                end = time.time() + 15
                while time.time() < end:
                    pkt = tab.listen.wait(timeout=1)
                    if not pkt:
                        continue
                    u = (pkt.request.url or '').lower()
                    if any(k in u for k in ('register', 'signup', 'sign_up', 'user/register')):
                        try:
                            b = pkt.response.body
                        except Exception:
                            continue
                        if b is not None:
                            logger.info(f'----蜻蜓注册{mask_phone(phone)}----：{b}')
                            body = b
                            break
            finally:
                try: tab.listen.stop()
                except Exception: pass
    return body
