# -*- coding: utf-8 -*-
"""site13.py：站点 121-130（原 input.py 的 a13~j13）。

复用 site10 的通用件：`_find / _click / _js / _fill / _send_any / _wait_pkt`。
2026-12-11 本地无头逐站探查：121 58同城 / 124 多多买菜 / 128 爱卡 / 129 花礼网
本地真实发码成功；其余改版或风控（中图网阿里云勾选、优购极验、酒窝图形码、
孔夫子注册入口失效、安徽博物院 NWAF405、美非遗注册入口改版）。
"""
import time

from common import logger, mask_phone
from site10 import _find, _click, _js, _fill, _send_any, _wait_pkt

STATIC = ['.js', '.css', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.woff', '.ttf',
          '.ico', '.map', '.webp', 'data:', 'blob:']


def _listen(tab, keywords, timeout=12, click=None):
    """全量监听 + 先 start 再点击（请求瞬间发出，点击后再 start 会漏光）。
    云端 4.1.1.4 必须用 p.request.url，本地 4.1.0.4 的 p.url 云端不可靠。"""
    tab.listen.start()
    if click is not None:
        if hasattr(click, 'click'):
            _click(click)
        else:
            click()
    end = time.time() + timeout
    hit = None
    while time.time() < end and hit is None:
        try:
            p = tab.listen.wait(timeout=2, count=1)
        except Exception:
            continue
        if not p:
            continue
        try:
            u = (p.request.url or '').lower()
        except Exception:
            u = ''
        if not u or any(x in u for x in STATIC):
            continue
        if any(k.lower() in u for k in keywords):
            try:
                hit = p.response.body if p.response else None
            except Exception:
                hit = None
    try:
        tab.listen.stop()
    except Exception:
        pass
    return hit


def _ok_body(site, body, keywords, fail_words=()):
    if body is None:
        logger.info(f'{site}失败：未抓到发码响应'); return None
    s = str(body)
    for w in fail_words:
        if w in s:
            logger.info(f'{site}失败：{s[:120]}'); return None
    if any(k in s for k in keywords):
        logger.info(f'{site}成功：{s[:160]}'); return body
    logger.info(f'{site}失败：响应不符 {s[:120]}')
    return None


# ---------------------------------------------------------------- 121
def wutong58(tab, browser, phone, dry_run=True):
    """121 58同城（原 a13）：`#mask_body_item_phonenum` + `#mask_body_item_getcode`，
    需先勾协议 `#isSelProto`。接口 `GET /58/mobile/getcode` JSONP 返回 `code:0 动态码已发送`。"""
    tab.get('https://passport.58.com/reg/', timeout=35)
    time.sleep(2.5)
    tel = _find(tab, '#mask_body_item_phonenum', timeout=6)
    btn = _find(tab, '#mask_body_item_getcode', timeout=6)
    if dry_run:
        logger.info('58同城 dry-run 通过' if tel and btn else '58同城 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('58同城失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    tab.run_js("var e=document.querySelector('#isSelProto');if(e)e.click();")
    for sel in ('#mask_body_item_username', '#mask_body_item_password', '#mask_body_item_newpassword'):
        el = tab.ele('css=' + sel, timeout=1)
        if el:
            _fill(el, 'testuser9012' if 'username' in sel else 'abc123456')
    body = _listen(tab, ['mobile/getcode'], timeout=12, click=btn)
    return _ok_body('58同城', body, ['"code":0', '"code": 0', '动态码已发送'],
                    ['"code":1', '需要验证码', 'risk', '频繁'])


# ---------------------------------------------------------------- 122
def bookschina(tab, browser, phone, dry_run=True):
    """122 中图网（原 b13）：`#phone` + `#getPhoneCode`，但点发送弹阿里云 CHECK_BOX
    勾选验证（`captcha-open.aliyuncs.com`，`VerifyResult:False`），属强风控不硬攻。"""
    tab.get('https://www.bookschina.com/RegUser/Register.aspx', timeout=35)
    time.sleep(2.5)
    tel = _find(tab, '#phone', timeout=6)
    btn = _find(tab, '#getPhoneCode', timeout=6)
    if dry_run:
        logger.info('中图网 dry-run 通过' if tel and btn else '中图网 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('中图网失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    for sel in ('#password', '#rePassword'):
        el = tab.ele('css=' + sel, timeout=1)
        if el:
            _fill(el, 'abc123456')
    body = _listen(tab, ['RegisterApi.ashx'], timeout=10, click=btn)
    # 阿里云勾选验证拦截，即便拿到其它包也不算成功
    logger.info('中图网失败：点发送弹阿里云 CHECK_BOX 勾选验证（VerifyResult:False），强风控不硬攻')
    return None


# ---------------------------------------------------------------- 123
def yougou(tab, browser, phone, dry_run=True):
    """123 优购（原 c13）：`#reg_mobile_` + `#getMsgSpan`，需先点协议弹窗
    `a.layui-layer-btn1`。点发送触发极验 `api.geevisit.com` slide3 滑块，强风控不硬攻。"""
    tab.get('https://passport.yougou.com/register.jhtml?redirectURL=https://www.yougou.com/', timeout=35)
    time.sleep(3)
    ag = _find(tab, 'css=a.layui-layer-btn1', timeout=3)
    if ag:
        _click(ag)
        time.sleep(1)
    tel = _find(tab, '#reg_mobile_', timeout=6)
    btn = _find(tab, '#getMsgSpan', timeout=6)
    if dry_run:
        logger.info('优购 dry-run 通过' if tel and btn else '优购 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('优购失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    for sel in ('#reg_password_', '#reg_password2'):
        el = tab.ele('css=' + sel, timeout=1)
        if el:
            _fill(el, 'abc123456')
    tab.run_js("['rules','rules2'].forEach(function(id){var e=document.getElementById(id);if(e&&!e.checked)e.click();});")
    body = _listen(tab, ['getMobileCode.jhtml'], timeout=10, click=btn)
    logger.info('优购失败：点发送触发极验 slide3 滑块（api.geevisit.com），强风控不硬攻')
    return None


# ---------------------------------------------------------------- 124
def pinduoduo(tab, browser, phone, dry_run=True):
    """124 多多买菜（原 d13）：选择器简化为 `#mobile` + `text=获取验证码`
    （原超长 CSS 已失效）。接口 `POST /sixers/api/verifyCode/sendVerifyCode` 返回
    `success:True, errorCode:1000000` 即发码成功。"""
    tab.get('https://mdkd.pinduoduo.com/login', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#mobile', timeout=6)
    btn = _find(tab, 'text=获取验证码', timeout=6)
    if dry_run:
        logger.info('多多买菜 dry-run 通过' if tel and btn else '多多买菜 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('多多买菜失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    body = _listen(tab, ['sendVerifyCode'], timeout=12, click=btn)
    # success:True 且 errorCode:1000000 才是真实成功，其它 errorCode 不算
    if body is None:
        logger.info('多多买菜失败：未抓到发码响应'); return None
    s = str(body)
    if 'success' in s and 'True' in s and ('1000000' in s or 'errorCode\': 0' in s):
        logger.info(f'多多买菜成功：{s[:160]}'); return body
    logger.info(f'多多买菜失败：{s[:160]}')
    return None


# ---------------------------------------------------------------- 125
def kongfz(tab, browser, phone, dry_run=True):
    """125 孔夫子旧书网（原 e13）：首页 `#nickName` → `#loginWin .register-btn` 旧链路
    已失效——点击后无注册弹窗，`#phone` / `#register` 节点不再出现（2026-12-11 本地实测）。
    保留原结构，找不到节点即判失败。"""
    tab.get('https://www.kongfz.com/', timeout=35)
    time.sleep(2)
    tab.run_js("var e=document.querySelector('#nickName');if(e)e.click();")
    time.sleep(1)
    tel = _find(tab, '#phone', timeout=3)
    if not tel:
        # 再试 register-btn
        tab.run_js("var e=document.querySelector('#loginWin .register-btn');if(e)e.click();")
        time.sleep(1)
        tel = _find(tab, '#phone', timeout=3)
    if dry_run:
        logger.info('孔夫子 dry-run 通过' if tel else '孔夫子 dry-run：注册弹窗未出现'); return None
    if not tel:
        logger.info('孔夫子失败：注册入口改版，点击后无手机号输入框（#phone 不出现）'); return None
    _fill(tel, phone)
    btn = _find(tab, 'css=#register a', timeout=3)
    if not btn:
        logger.info('孔夫子失败：未找到发送按钮'); return None
    body = _listen(tab, ['sendcode', 'getcode', 'sms'], timeout=10, click=btn)
    return _ok_body('孔夫子', body, ['success', 'code\":0', '发送成功'])


# ---------------------------------------------------------------- 126
def jiuwo(tab, browser, phone, dry_run=True):
    logger.info('jiuwo已跳过：站点失效/无入口，直接返回失败'); return None
    """126 酒窝（原 f13）：`#mobile`/`#reg_passwd`/`#reg_passwd_r` + 图形验证码图
    `img.code-image`（点图刷新），但发送验证码入口不在 `#resend`（已下线），
    点 `#registerBtn` 会提交 `passport-create.html` 并返回"执行失败"页，无独立发码接口。"""
    tab.get('https://www.95bd.com/passport-signup.html', timeout=35)
    time.sleep(2)
    tel = _find(tab, '#mobile', timeout=6)
    if dry_run:
        logger.info('酒窝 dry-run 通过' if tel else '酒窝 dry-run：元素缺失'); return None
    if not tel:
        logger.info('酒窝失败：未找到手机号输入框'); return None
    logger.info('酒窝失败：原 #resend 发送按钮下线，仅剩图形码+注册提交，无独立发码接口')
    return None


# ---------------------------------------------------------------- 127
def ahm(tab, browser, phone, dry_run=True):
    logger.info('ahm已跳过：站点失效/无入口，直接返回失败'); return None
    """127 安徽博物院（原 g13）：站点挂中国电信 NWAF WAF，`/` 直接返回 405
    `- Method Not Allowed` 拦截页（2026-12-11 本地实测），注册表单不可达。"""
    tab.get('https://www.ahm.cn/Account/Login?backUrl=http://www.ahm.cn/', timeout=30)
    time.sleep(1.5)
    tel = _find(tab, '#phonenumber', timeout=3)
    if dry_run:
        logger.info('安徽博物院 dry-run 通过' if tel else '安徽博物院 dry-run：WAF 拦截'); return None
    logger.info('安徽博物院失败：站点返回 NWAF 405 Method Not Allowed 拦截页，注册表单不可达')
    return None


# ---------------------------------------------------------------- 128
def xcar(tab, browser, phone, dry_run=True):
    logger.info('xcar已跳过：站点失效/无入口，直接返回失败'); return None
    """128 爱卡（原 h13）：`#mobile` + `#codePrompt`，勾 `#xyandsm` 后点发送，
    接口 `POST /base/check.php` 返回 `stat:0` + error 含"该手机号已被使用"即号码占用。
    成功应看 `stat` 非 0 且无"已被使用"/"失败"等错误词。"""
    tab.get('https://reg.xcar.com.cn/register.php', timeout=35)
    time.sleep(2)
    tel = _find(tab, '#mobile', timeout=6)
    btn = _find(tab, '#codePrompt', timeout=6)
    if dry_run:
        logger.info('爱卡 dry-run 通过' if tel and btn else '爱卡 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('爱卡失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    tab.run_js("var e=document.querySelector('#xyandsm');if(e&&!e.checked)e.click();")
    body = _listen(tab, ['check.php'], timeout=12, click=btn)
    return _ok_body('爱卡', body, ["'stat': '1'", '"stat":"1"', '发送成功', "'stat': 1"],
                    ['已被使用', '失败', '验证码错误', 'stat\': \'-1'])


# ---------------------------------------------------------------- 129
def hua(tab, browser, phone, dry_run=True):
    """129 花礼网（原 i13）：`#phone` + `#getcode`，点发送后站点后台自动过极验
    （`api.geetest.com` 返回 `result:success`，`checkgeetestcaptcha` 二次验证成功），
    随后 `POST /SmsAuthenCode/SendV3` 返回 `Datas.Message` 含"验证码已经发送到"即真发码。"""
    tab.get('https://www.hua.com/Passport/Register/', timeout=35)
    time.sleep(2)
    tel = _find(tab, '#phone', timeout=6)
    btn = _find(tab, '#getcode', timeout=6)
    if dry_run:
        logger.info('花礼网 dry-run 通过' if tel and btn else '花礼网 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('花礼网失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    body = _listen(tab, ['SendV3'], timeout=15, click=btn)
    return _ok_body('花礼网', body, ['验证码已经发送', 'DataStatus": 0', '发送成功'],
                    ['已被使用', '频繁', '失败'])


# ---------------------------------------------------------------- 130
def meifeiyi(tab, browser, phone, dry_run=True):
    """130 美非遗（2026-12-21 实测）：https://www.meifeiyi.com/

    首页右上「免费注册」是 `javascript:reg_fun()`，它用 aui 层弹
    「注册通行证」，里面内嵌同源 iframe `https://www.meifeiyi.com/reg.html`。
    iframe 里就是注册表单：#phone_id 手机号、#huoqu「免费获取验证码」。
    填号点发送会走到：
        POST https://www.meifeiyi.com/   m=wxsite&mod=reg&a=code&tel=<手机号>
    返回 {"code":"200","codeid":6386,"msg":"success"}。

    注意：iframe 是同源的，DrissionPage 的 tab.ele 能直接穿进去，不用切 frame；
    发送只要求手机号，不勾《会员服务协议》也能发（那条协议只在点「注册」时校验）。
    """
    url = 'https://www.meifeiyi.com/'
    tab.get(url, timeout=40)
    time.sleep(3)

    def find_form(timeout=1):
        return _find(tab, '#phone_id', timeout=timeout)

    tel = None
    for attempt in range(1, 3):
        # 点右上角「免费注册」（href=javascript:reg_fun()）
        clicked = False
        reg = _find(tab, 'text=免费注册', 'css=a[href*="reg_fun"]', timeout=5)
        if reg:
            try:
                _click(reg)
                clicked = True
            except Exception:
                clicked = False
        if not clicked:
            try:
                tab.run_js('reg_fun && reg_fun()')
                clicked = True
            except Exception:
                pass
        if not clicked:
            logger.info('美非遗失败：未找到「免费注册」入口')
            return None
        # 等 aui 层里的 reg.html iframe 加载完
        for _ in range(12):
            time.sleep(0.8)
            tel = find_form(timeout=1)
            if tel:
                break
        if tel:
            break
        logger.info(f'美非遗第{attempt}次：点「免费注册」后注册表单没出现')
        # 兜底：直接开注册页（同一份表单）
        try:
            tab.get('https://www.meifeiyi.com/reg.html', timeout=40)
            time.sleep(2.5)
        except Exception:
            pass
    if not tel:
        logger.info('美非遗失败：注册表单（#phone_id）未出现')
        return None
    try:
        tel.input(phone)
    except Exception as ex:
        logger.info(f'美非遗失败：手机号输入异常 {type(ex).__name__}: {ex}'); return None
    time.sleep(0.5)
    btn = _find(tab, '#huoqu', timeout=5)
    if dry_run:
        logger.info('美非遗 dry-run 通过' if btn else '美非遗 dry-run：未找到发送按钮'); return None
    if not btn:
        logger.info('美非遗失败：未找到「免费获取验证码」'); return None
    # 发码接口是 `POST https://www.meifeiyi.com/`，参数全在 body 里
    # （m=wxsite&mod=reg&a=code&tel=...），URL 上看不出来，只能匹配 postData。
    body = None
    tab.listen.start()
    try:
        _click(btn)
        end = time.time() + 12
        while time.time() < end and body is None:
            try:
                p = tab.listen.wait(timeout=2, count=1)
            except Exception:
                continue
            if not p:
                continue
            try:
                u = (p.request.url or '').lower()
            except Exception:
                u = ''
            if any(x in u for x in STATIC):
                continue
            try:
                pd = str(p.request.postData or '')
            except Exception:
                pd = ''
            if 'a=code' in pd or 'mod=reg' in pd or 'tel=' in pd:
                try:
                    body = p.response.body
                except Exception:
                    body = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if body is None:
        logger.info('美非遗失败：未拿到发码响应'); return None
    txt = str(body)
    logger.info(f'----美非遗{mask_phone(phone)}----：{txt[:200]}')
    if "'code': '200'" in txt or '"code":"200"' in txt.replace(' ', '') or 'success' in txt:
        return body
    return None
