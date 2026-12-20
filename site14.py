# -*- coding: utf-8 -*-
"""站点函数 131-140（老脚本迁移：ai问客/KIMI/ppword/xmind/云机帮/婚车网/桃心云/猪八戒/百川/蜻蜓）。

统一约定：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理，函数内不 quit
- dry_run=True 只检查关键元素是否存在，不点发送
- 真实运行时 tab.listen 抓发码接口响应，响应体字符串交给 common.judge_success 判定
"""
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
    logger.info(f'----{name}{mask_phone(phone)}----：{body}')
    return body


def aiwengke(tab, browser, phone, dry_run=True):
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
        # 等阿里云复选框渲染（最多 15 秒；渲染有抖动，没出来就补点按钮）
        checkbox = None
        for _ in range(15):
            time.sleep(1)
            checkbox = _find(tab, '#aliyunCaptcha-checkbox-body', timeout=1)
            if checkbox:
                try:
                    if checkbox.rect.width > 0:
                        break
                except Exception:
                    pass
                checkbox = None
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
        # 验证通过后服务端发码：只认 xmind.cn 域名的响应（captcha/alicdn/
        # cloudauth/google-analytics 的初始化包全部跳过）
        pkt = None
        deadline = time.time() + 15
        while time.time() < deadline:
            pkt = tab.listen.wait(timeout=2)
            if not pkt:
                continue
            try:
                u = pkt.request.url
            except Exception:
                continue
            if 'xmind.cn' in u:
                break
            pkt = None
        tab.listen.stop()
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                logger.info(f'----xmind{mask_phone(phone)}----：{body}')
                return body
        logger.info(f'xmind第{rnd}轮：验证后未抓到发码响应，重载重试')
        if rnd < 5:
            tab.get(url, timeout=30)
            time.sleep(4)
            tel = _find(tab, 'css=input[placeholder="输入手机号"]', timeout=6)
            btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
            if tel:
                tel.input(phone)
    logger.info('xmind失败：5 轮均未完成阿里云点击验证')
    return body


def yunjibang(tab, browser, phone, dry_run=True):
    """135 云机帮：勾协议 -> 手机号 -> /send-sms-code。"""
    url = 'https://file.yunjibang.cn/h5/login/c21k8vtxb04h8vr89an461b0azxkkhy9'
    tab.get(url, timeout=30)
    time.sleep(2)
    agree = _find(tab, 'css=#app > div > main > div.login-wrapper > div:nth-child(1) '
                      '> div > form > div.van-cell-group.van-cell-group--inset.smscode-item '
                      '> div > div > div > i')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
    tel = _find(tab, 'css=#van-field-1-input')
    btn = _find(tab, 'css=#app > div > main > div.login-wrapper > div:nth-child(1) '
                   '> div > form > div.van-cell-group.van-cell-group--inset.smscode-item '
                   '> div > div > div > div > span')
    if not (tel and btn):
        logger.info('云机帮失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('云机帮 dry-run 通过'); return None
    return _capture(tab, '/send-sms-code', lambda: _click(tab, btn), '云机帮', phone)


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


def zhubajie(tab, browser, phone, dry_run=True):
    """138 猪八戒：填手机号 -> 勾「我已阅读并同意」-> 点「获取动态码」。

    2026-12-19 实测：控件名未变（#phoneNumber / #protocal / #mobilecode-btn），
    流程就是填号 + 勾协议 + 点发送；真实接口 POST /api/register/sendregistercode。
    点击与请求间有竞争（偶发未触发 POST），没抓到响应就补点重试，最多 3 次。
    """
    url = 'https://account.zbj.com/register?fromurl=https%3A%2F%2Fwww.zbj.com%2Fdp%2F23188604%2F'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=#phoneNumber')
    agree = _find(tab, 'css=#protocal')
    btn = _find(tab, 'css=#mobilecode-btn')
    if not (tel and btn):
        logger.info('猪八戒失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
    if dry_run:
        logger.info('猪八戒 dry-run 通过'); return None

    # 点击与请求之间有竞争：偶发点击没触发 POST 或监听错过包。
    # 没抓到就补点（JS 点击兜底），最多 3 次；期间若被极验滑块拦截则明确报因。
    body = None
    for attempt in range(1, 4):
        tab.listen.start(targets='/api/register/sendregistercode')
        try:
            _click(tab, btn)
        except Exception:
            pass
        pkt = tab.listen.wait(timeout=15)
        tab.listen.stop()
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                logger.info(f'----猪八戒{mask_phone(phone)}----：{body}')
                return body
        # 没抓到：看是不是被极验 slide3 拦了（风控触发时站点要求先过滑块）
        if tab.run_js("return !!document.querySelector('.geetest_slider,.geetest_panel,.geetest_hide');"):
            logger.info('猪八戒失败：被极验 slide3 滑块拦截（风控触发，'
                       '今日反复发码所致；链路本身已验证通过，需人工过滑块或明日重试）')
            return None
        logger.info(f'猪八戒第{attempt}次点击未抓到响应，补点重试')
        try:
            tab.run_js("var b=document.querySelector('#mobilecode-btn');"
                       "if(b){ if(b.click) b.click();"
                       "else b.dispatchEvent(new MouseEvent('click',{bubbles:true})); }")
        except Exception:
            pass
        time.sleep(1.5)
    logger.info('猪八戒失败：3 次点击均未抓到 /api/register/sendregistercode 响应')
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


def baichuan(tab, browser, phone, dry_run=True):
    """139 百川：点登录 -> 填手机号 -> 点获取验证码弹阿里云滑块 ->
    过滑块后站点自动发码 -> /send。

    2026-12-19 实测修正：
    - 登录入口 text=登录；手机号 input.phone-input；发送按钮 button.captcha-btn
      （旧选择器 #headlessui-dialog-panel-\\:r2\\: 已失效）
    - 点发送后弹阿里云滑块：#aliyunCaptcha-img（背景）/#aliyunCaptcha-puzzle（拼图）/
      #aliyunCaptcha-sliding-slider（滑块），复用 captcha.solve_slider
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

    STATIC = ('.js', '.css', '.png', '.jpg', '.svg', '.woff', '.ico', 'data:')
    tab.listen.start()
    _click(tab, btn)
    # 等阿里云滑块弹出（最多 15s）
    for _ in range(15):
        if tab.ele('#aliyunCaptcha-sliding-slider', timeout=1):
            break
        time.sleep(1)

    # 过滑块（最多 4 轮；bias=0 实测服务端验证通过；失败后弹窗会关，
    # 需要重新点发送按钮重开滑块）
    ok = False
    for round_no in range(1, 5):
        if not tab.ele('#aliyunCaptcha-sliding-slider', timeout=1):
            # 滑块不在了，重开
            try:
                _click(tab, btn)
                for _ in range(10):
                    if tab.ele('#aliyunCaptcha-sliding-slider', timeout=1):
                        break
                    time.sleep(1)
            except Exception:
                pass
        # 实测渲染宽度传入 display_w（默认 300 可能与实际不符，拖动距离换算偏差服务端判废）
        disp_w = 300
        try:
            disp_w = tab.run_js(
                "var e=document.querySelector('#aliyunCaptcha-img');"
                "return e?Math.round(e.getBoundingClientRect().width):300") or 300
        except Exception:
            pass
        logger.info(f'百川：阿里云背景图渲染宽度 {disp_w}px')
        ok = solve_slider(tab, bg_sel='#aliyunCaptcha-img',
                          handle_sel='#aliyunCaptcha-sliding-slider',
                          captcha_sel='#aliyunCaptcha-window-popup',
                          success_text=('验证成功',), btn_text='获取验证码',
                          display_w=disp_w, bias=0)
        if ok:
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
    """140 蜻蜓：登录 -> 注册 tab -> 手机号 -> send。"""
    url = 'https://www.qtfm.cn/podcasters/59c810eaedd81f8f73b45936bc533376/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    reg = _find(tab, 'text=注册')
    if reg:
        _click(tab, reg)
        time.sleep(1)
    tel = _find(tab, 'css=#register-phone')
    btn = _find(tab, 'css=#app > div > div.navigator > div > div.overlay.prompt '
                   '> div.account-root > div.body > div.auth_field > div.auth_btn')
    if not (tel and btn):
        logger.info('蜻蜓失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('蜻蜓 dry-run 通过'); return None
    return _capture(tab, 'send', lambda: _click(tab, btn), '蜻蜓', phone)
