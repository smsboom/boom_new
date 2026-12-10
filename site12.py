# -*- coding: utf-8 -*-
"""site12.py：站点 111-120（原 input.py 的 a12~j12）。

复用 site10 的通用件：`_find / _click / _js / _fill / _send_any / _wait_pkt /
_ocr_img / _img_bytes_by_canvas`。
2026-12-10 本地无头逐站探查：这批站点多为改版 + 风控（腾讯防水墙 / 百度旋转码 /
极验4代 / 阿里云 405 拦截），只有图形码站点保留 a8 重试链路，其余保留原结构并记录失败原因。
"""
import base64
import time
import requests

from common import logger, mask_phone
from site10 import (_find, _click, _js, _fill, _send_any, _wait_pkt,
                    _ocr_img, _img_bytes_by_canvas)


def _img_bytes_requests(tab, el, referer=None):
    """图形码：优先 requests 下载图片直链（比元素截图清晰），失败退化到 canvas/元素截图。"""
    if not el:
        return b''
    try:
        src = el.property('src')
        if src and src.startswith('data:image'):
            return base64.b64decode(src.split(',', 1)[-1])
        if src:
            from urllib.parse import urljoin
            url = urljoin(tab.url, src)
            r = requests.get(url, headers={'Referer': referer or tab.url,
                                           'User-Agent': 'Mozilla/5.0'}, timeout=12)
            if r.status_code == 200 and len(r.content) > 200:
                return r.content
    except Exception:
        pass
    return _img_bytes_by_canvas(el.parent, 'arguments[0].querySelector("img")')


def _ocr_char(raw, ranges=6):
    """ddddocr 字符验证码，兼容 dict/str 返回。"""
    if not raw:
        return ''
    try:
        import ddddocr
        o = ddddocr.DdddOcr(show_ad=False)
        try:
            o.set_ranges(ranges)
        except Exception:
            pass
        r = o.classification(raw)
        return (r or '').strip() if isinstance(r, str) else str(r.get('charsets', '') if isinstance(r, dict) else r)
    except Exception:
        return ''


# ---------------------------------------------------------------- 111
def ccf(tab, browser, phone, dry_run=True):
    """111 中国计算机学会（原 a12）：原注册页 `#phone` + `#verify-wrap` 纯滑动条 +
    `user!sendAuthCodePhone.action`，现整站改版为 Vue SPA `memberweb/registerAccount`
    （`#el-id-...` 动态 id + 「获取验证码」`.codeBtn`）。本地点按钮能出发码链路但被前端
    拦截（姓名/密码/协议校验 + 手机输入框默认空）；无图形码图/滑块节点暴露。保留改版后
    的填表链路并尽力点发码，判定看响应内容。"""
    tab.get('https://web.ccf.org.cn/CCF/regTo.action?flag=0&url=', timeout=35)
    time.sleep(3)
    # 切「手机号」注册方式（radio 第 3 个：专业/学生 会员 + 手机号/邮箱）
    try:
        radios = tab.eles('css=input.el-radio__original')
        if len(radios) >= 3:
            _js(radios[2])
            time.sleep(1.2)
    except Exception:
        pass
    # Vue 动态 id，用 placeholder 定位字段
    name = _find(tab, 'css=input[placeholder*="真实姓名"]', timeout=4)
    pws = tab.eles('css=input[type=password]') or []
    tel = _find(tab, 'css=input[placeholder*="境外用户"]', 'css=input[placeholder*="手机号"]', timeout=4)
    if not tel:
        logger.info('CCF失败：未找到手机号输入框（页面已改版）'); return None
    try:
        if name:
            _fill(name, '张三')
        for p in pws[:2]:
            _fill(p, 'Abc123456')
        _fill(tel, phone)
    except Exception:
        pass
    # 勾会员条例协议
    try:
        for c in (tab.eles('css=.el-checkbox__inner') or []):
            _click(c)
    except Exception:
        pass
    btn = _find(tab, 'css=button.codeBtn', 'text=获取验证码', timeout=4)
    if dry_run:
        logger.info('CCF dry-run 通过'); return None
    if not btn:
        logger.info('CCF失败：未找到获取验证码按钮'); return None
    tab.listen.start()
    try:
        btn.click()
    except Exception:
        _js(btn)
    body = _wait_pkt(tab, 'CCF', ['sendAuthCodePhone', 'sendCode', 'sms', 'verifyCode'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    return body


# ---------------------------------------------------------------- 112
def ysw(tab, browser, phone, dry_run=True):
    """112 钻石网（原 b12）：原注册表单 `#r_username` + `#r_captcha_code > img` +
    `?act=captchas`，现首页「注册」链接 target=_blank 开新标签（无头下新标签是
    chrome://newtab/，注册面板未真正打开），原表单节点全部下线。保留改版后的
    新窗口检测 + 图形码兜底链路。"""
    tab.get('https://www.ilovezuan.com/', timeout=35)
    time.sleep(3)
    reg = None
    for e in (tab.eles('css=a') or []):
        if '注册' in (e.text or ''):
            reg = e
            break
    if dry_run:
        logger.info('钻石网 dry-run 通过'); return None
    if not reg:
        logger.info('钻石网失败：未找到注册入口'); return None
    try:
        reg.click()
    except Exception:
        _js(reg)
    time.sleep(3)
    # 注册在新标签打开，找含注册表单的 tab
    target = None
    for tid in tab.browser.tab_ids:
        try:
            t2 = tab.browser.get_tab(tid)
            if t2.ele('#r_username', timeout=1) or t2.ele('css=input[placeholder*="手机号"]', timeout=1):
                target = t2
                break
        except Exception:
            continue
    if not target:
        logger.info('钻石网失败：注册新标签未加载表单（target=_blank 在无头环境未打开）'); return None
    tel = _find(target, '#r_username', 'css=input[placeholder*="手机号"]', timeout=4)
    img = _find(target, 'css=#r_captcha_code > img', 'css=img[id*=captcha]', timeout=3)
    inp = _find(target, '#r_captchacode', 'css=input[id*=captcha]', timeout=3)
    btn = _find(target, '#reg_get_code', 'text=获取验证码', timeout=3)
    if not (tel and img and inp and btn):
        logger.info('钻石网失败：注册表单节点不全'); return None
    _fill(tel, phone)
    end = time.time() + 14
    while time.time() < end:
        raw = _img_bytes_requests(target, img, target.url)
        code = _ocr_char(raw, 6)
        _fill(inp, code)
        target.listen.start()
        try:
            btn.click(by_js=True)
        except Exception:
            _js(btn)
        body = _wait_pkt(target, '钻石网', ['act=captchas', 'captcha', 'sms'], timeout=8)
        try:
            target.listen.stop()
        except Exception:
            pass
        if body is not None and str(body).strip() not in ('', 'None'):
            return body
        try:
            img.click(); time.sleep(1)
        except Exception:
            break
    logger.info('钻石网失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 113
def yunshu(tab, browser, phone, dry_run=True):
    """113 云书网（原 c12）：原 `#vicode` 图形码 + `/sendCaptchas.do`，现点「获取验证码」
    弹**腾讯防水墙动态验证码**（`#tCaptchaDyContent` + `turing.captcha.qcloud.com`），
    `ouser-web/api/user/init.do` 下发 `needImgCaptcha:true`。腾讯防水墙轨迹加密，按约定不硬攻。"""
    tab.get('https://www.iyunshu.com/cregis.html', timeout=35)
    time.sleep(3)
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=5)
    if dry_run:
        logger.info('云书网 dry-run 通过'); return None
    if not tel:
        logger.info('云书网失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    tab.listen.start()
    btn = _find(tab, '#sms-btn', 'text=获取验证码', timeout=4)
    if btn:
        try:
            btn.click()
        except Exception:
            _js(btn)
    _wait_pkt(tab, '云书网', ['sendCaptchas', 'sms'], timeout=10)
    try:
        tab.listen.stop()
    except Exception:
        pass
    logger.info('云书网失败：点发送弹腾讯防水墙动态验证码（轨迹加密），按约定不硬攻')
    return None


# ---------------------------------------------------------------- 114
def tjbb(tab, browser, phone, dry_run=True):
    """114 天天（原 d12）：注册页 `#mobile_phone` + `img.captcha_img` 图形码 +
    `#zphone` → `POST /sms.php?act=send&flag=register`（失败 `{'msg':'验证码有误'}`）。
    a8 套路：点图刷新 → requests 取原图 → ddddocr → 填入 → JS 点发送 → 监听 → 重试。"""
    tab.get('https://www.tjbb.com/user.php?act=register', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#mobile_phone', timeout=6)
    img = _find(tab, 'css=img.captcha_img', timeout=6)
    cap = _find(tab, '#captcha', timeout=5)
    btn = _find(tab, '#zphone', timeout=5)
    if dry_run:
        logger.info('天天 dry-run 通过'); return None
    if not all([tel, img, cap, btn]):
        logger.info('天天失败：注册页元素不全'); return None
    _fill(tel, phone)
    for _ in range(10):
        code = _ocr_char(_img_bytes_requests(tab, img), ranges=6)
        if not code:
            logger.info('天天：OCR 空，跳过'); continue
        _fill(cap, code)
        tab.listen.start()
        _js(btn)
        body = _wait_pkt(tab, '天天', ['sms.php', 'act=send'], timeout=8)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body is not None:
            s = str(body)
            if '验证码有误' not in s and '错误' not in s:
                return body
        try:
            img.click(); time.sleep(1)
        except Exception:
            break
    logger.info('天天失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 115
def ydl(tab, browser, phone, dry_run=True):
    """115 心理（原 e12）：`m.ydl.com/login` 有 `#agree_agreement` / `#number` /
    `#loginCaptcha` / `#captcha`，但原 `#sendChkCode` 已下线（点了 `#captcha` 后才出
    下一步）。保留协议+手机号+图形码链路，尽力找下一步按钮；发送节点不可见时记失败。"""
    tab.get('https://m.ydl.com/login', timeout=35)
    time.sleep(3)
    ag = _find(tab, '#agree_agreement', timeout=5)
    tel = _find(tab, '#number', timeout=5)
    if ag:
        _js(ag)
    if dry_run:
        logger.info('心理 dry-run 通过'); return None
    if not tel:
        logger.info('心理失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    img = _find(tab, '#loginCaptcha', timeout=5)
    cap = _find(tab, '#captcha', timeout=5)
    btn = _find(tab, '#sendChkCode', timeout=3)
    if not btn:
        btn = tab.ele('css=.next-arrow', timeout=2)
    if not img or not cap or not btn:
        logger.info('心理失败：验证码图/输入框/发送按钮不全（原 #sendChkCode 已下线）'); return None
    for _ in range(6):
        code = _ocr_char(_img_bytes_requests(tab, img), ranges=6)
        _fill(cap, code)
        tab.listen.start()
        _js(btn)
        body = _wait_pkt(tab, '心理', ['send', 'code'], timeout=8)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body is not None:
            return body
        try:
            img.click(); time.sleep(1)
        except Exception:
            break
    logger.info('心理失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 116
def bacaoo(tab, browser, phone, dry_run=True):
    """116 拔草（原 f12）：`bacaoo.com/user/register/index` 本地/云端均返回阿里云 405
    拦截页（"当前网址/请求时间/请求ID"），注册表单节点全下线，站点对出口 IP 封禁。"""
    tab.get('https://www.bacaoo.com/user/register/index', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#phone', timeout=4)
    if dry_run:
        logger.info('拔草 dry-run 通过'); return None
    if not tel:
        logger.info('拔草失败：站点返回 405 拦截页，注册表单已下线（阿里云 IP 封禁）'); return None
    _fill(tel, phone)
    return None


# ---------------------------------------------------------------- 117
def bce(tab, browser, phone, dry_run=True):
    """117 百度智能云（原 g12）：注册页已改版，原 `#register_mobile` + `#vcode-slide-button708`
    百度滑块下线；现填手机号点「发送验证码」弹百度旋转验证码（`passport.baidu.com/cap/style`
    + `/cap/img`），无 `vcode` 滑块节点。旋转验证码按约定不硬攻。"""
    tab.get('https://login.bce.baidu.com/new-reg?tpl=bceplat&from=portal', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#register_mobile', timeout=5)
    if dry_run:
        logger.info('百度智能云 dry-run 通过'); return None
    if not tel:
        logger.info('百度智能云失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    tab.listen.start()
    btn = tab.ele('css=button:contains(发送验证码)', timeout=3) or _find(tab, 'css=.validate-code-time-btn-2d147', timeout=3)
    if btn:
        try:
            btn.click()
        except Exception:
            _js(btn)
    body = _wait_pkt(tab, '百度智能云', ['/api/iam', 'sms', 'send'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('百度智能云失败：点发送弹百度旋转验证码（passport.baidu.com/cap），按约定不硬攻')
    return body


# ---------------------------------------------------------------- 118
def ziyi(tab, browser, phone, dry_run=True):
    """118 紫一商城（原 h12）：`#phone` + `#captcha-img` 图形码 + `#getCaptchaBtn` →
    `POST /verify/sms.html`（失败 `{'code':1,'msg':'图形验证码不正确'}`，成功 `code:0`）。
    a8 套路重试，requests 取原图 OCR。"""
    tab.get('https://www.ziyimall.com/v2/login/index.html', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#phone', timeout=6)
    img = _find(tab, '#captcha-img', timeout=6)
    cap = _find(tab, '#verifyCode', timeout=5)
    btn = _find(tab, '#getCaptchaBtn', timeout=5)
    if dry_run:
        logger.info('紫衣 dry-run 通过'); return None
    if not all([tel, img, cap, btn]):
        logger.info('紫衣失败：登录页元素不全'); return None
    _fill(tel, phone)
    for _ in range(10):
        code = _ocr_char(_img_bytes_requests(tab, img), ranges=6)
        if not code:
            continue
        _fill(cap, code)
        tab.listen.start()
        _js(btn)
        body = _wait_pkt(tab, '紫衣', ['/verify/sms'], timeout=8)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body is not None:
            s = str(body)
            if 'code\': 0' in s or '"code":0' in s or '"code": 0' in s:
                return body
        try:
            img.click(); time.sleep(1)
        except Exception:
            break
    logger.info('紫衣失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 119
def yunda(tab, browser, phone, dry_run=True):
    """119 韵达（原 i12）：原 `membernew.yundasys.com:15116` 注册页 + `#msg_img_code`
    图形码 + `/sendMessageValidImage`；现端口跳 `:15443` 且默认进登录页，`phoneInput`
    节点在注册 tab 里但「注册」入口不可见（页面改成微信扫码 + 企业/商户服务落地页）。"""
    url = 'http://membernew.yundasys.com:15116/member.website/hywz/login.html?type=register'
    tab.get(url, timeout=35)
    time.sleep(3)
    tel = _find(tab, '#phoneInput', timeout=5)
    if dry_run:
        logger.info('韵达 dry-run 通过'); return None
    if not tel:
        logger.info('韵达失败：端口跳转 15443，默认登录页，注册入口不可见'); return None
    _fill(tel, phone)
    img = _find(tab, '#msg_img_code', timeout=4)
    btn = tab.ele('css=div > p > span', timeout=3)
    if not img or not btn:
        logger.info('韵达失败：图形码图/发送按钮不全'); return None
    cap = tab.ele('css=input[type=text]', timeout=3)
    tab.listen.start()
    if cap:
        _fill(cap, _ocr_char(_img_bytes_requests(tab, img), ranges=6))
    _js(btn)
    body = _wait_pkt(tab, '韵达', ['sendMessageValidImage'], timeout=10)
    try:
        tab.listen.stop()
    except Exception:
        pass
    return body


# ---------------------------------------------------------------- 120
def fila(tab, browser, phone, dry_run=True):
    """120 斐乐 FILA（原 j12）：原 `#user` + `#captcha-img` + `#submit_button` 图形码
    → `/fila/passport/regCheck1`；现点注册弹**极验 4 代**滑块
   （`geetest_slider_*` + `static.geetest.com/v4`），图形码节点已下线。极验 4 代轨迹加密，
    按约定不硬攻。"""
    tab.get('https://www.fila.com.cn/fila/passport/reg', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#user', timeout=5)
    ag = _find(tab, '#agree-check', timeout=5)
    if ag:
        _js(ag)
    if dry_run:
        logger.info('斐乐 dry-run 通过'); return None
    if not tel:
        logger.info('斐乐失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, '#submit_button', timeout=4)
    tab.listen.start()
    if btn:
        try:
            btn.click()
        except Exception:
            _js(btn)
    body = _wait_pkt(tab, '斐乐', ['regCheck1', 'sms', 'send'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('斐乐失败：点注册弹极验 4 代滑块（geetest v4），按约定不硬攻')
    return body
