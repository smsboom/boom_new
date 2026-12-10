# -*- coding: utf-8 -*-
"""site10.py：站点 91-100（原 input.py 的 a10~j10）。

2026-12-10 逐站探查后重写。原脚本这 10 个全是「图形码 + 通用 slide 拖 380」的粗暴写法，
现在按各站真实链路拆分：图形码走 OCR（a8 套路），阿里云滑条按轨道宽拖动，
阿里云拼图用 alpha mask 匹配缺口，站点已下线/风控的保留结构并日志说明原因。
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


def _send_any(tab, site, phone, keywords, click_fn, timeout=14):
    """全量监听 + 按 URL 关键字筛（云端 targets 会漏包），返回响应 body。"""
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


def _ocr_img(img_bytes):
    if not img_bytes or ddddocr is None:
        return ''
    try:
        return ddddocr.DdddOcr(show_ad=False).classification(img_bytes) or ''
    except Exception as ex:
        logger.info(f'OCR 失败：{type(ex).__name__}: {ex}')
        return ''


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
    """91 中国知网：注册页 #txtMobile + 密码 + 勾 protocolFlag -> #smsbtn
    -> 腾讯防水墙 tcaptcha（turing.captcha.qcloud.com）弹「拖动下方滑块完成拼图」。
    防水墙轨迹加密、服务端校验，按约定不硬攻，保留结构并日志说明。"""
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
var c=document.querySelector('#protocolFlag'); if(c&&!c.checked) c.click();
""")
    except Exception:
        pass
    btn = _find(tab, '#smsbtn', timeout=5)
    if dry_run:
        logger.info('知网 dry-run 通过'); return None
    if not btn:
        logger.info('知网失败：未找到获取验证码按钮'); return None
    _click(btn)
    time.sleep(3)
    has_tc = False
    try:
        has_tc = tab.run_js(
            "return !!document.querySelector('#tCaptchaDyContent, .tencent-captcha-dy__content, .tcaptcha-transform');")
    except Exception:
        pass
    if has_tc:
        logger.info('知网失败：触发腾讯防水墙拼图（拖动滑块完成拼图），轨迹加密需人工，按约定不硬攻')
        return None
    return _send_any(tab, '知网', phone, ['send_verify_code', 'verify_code'], lambda: None, timeout=6)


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
    """93 云码 jfbym：注册表单已改为「手机号 + QQ + 图片验证码 + 密码」，
    短信验证码按钮 #sentCode 已下线，注册走 QQ 邮箱验证；图形码是 4 个汉字 + 干扰线，
    ddddocr 准确率低。保留结构，日志说明站点已变更。"""
    tab.get('https://console.jfbym.com/register/?domain=https%3A%2F%2Fwww.jfbym.com', timeout=30)
    time.sleep(2)
    tel = _find(tab, '#phone', timeout=8)
    if not tel:
        logger.info('云码失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    if dry_run:
        logger.info('云码 dry-run 通过'); return None
    btn = _find(tab, '#sentCode', timeout=2)
    if not btn:
        logger.info('云码失败：页面已无短信验证码按钮（#sentCode 下线），现为 QQ 邮箱验证注册')
        return None
    img = _img_bytes_by_canvas(tab, "document.querySelector('#imgVer')")
    code = _ocr_img(img)
    if code:
        inp = _find(tab, '#imgCode', timeout=2)
        if inp:
            inp.clear(); inp.input(code)
    return _send_any(tab, '云码', phone, ['sentCode'], btn, timeout=10)


def onezhlogin(tab, browser, phone, dry_run=True):
    """94 第一展会网(登录页)：/reg/login.asp -> 点「手机号登陆」-> #mobile + 图形码 #fiCode
    （图 #yzm2）-> #gaincode -> getstaffcode.asp。与 81 的注册页是同一站的不同入口。"""
    tab.get('https://www.onezh.com/reg/login.asp', timeout=30)
    time.sleep(2)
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
    tel = _find(tab, '#mobile', timeout=6)
    if not tel:
        logger.info('创配失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, '#gaincode', timeout=5)
    if dry_run:
        logger.info('创配 dry-run 通过'); return None
    if not btn:
        logger.info('创配失败：未找到获取验证码按钮'); return None

    body = None
    for attempt in range(1, 4):
        img = _img_bytes_by_canvas(tab, "document.querySelector('#yzm2')")
        code = _ocr_img(img)
        logger.info(f'创配图形码第{attempt}次 OCR：{code!r}')
        if code:
            inp = _find(tab, '#fiCode', timeout=3)
            if inp:
                inp.clear(); inp.input(code)
        body = _send_any(tab, '创配', phone, ['getstaffcode'], btn, timeout=10)
        if body:
            return body
        _click(_find(tab, '#yzm2', timeout=2))
        time.sleep(1.5)
    return body


def jsdesign(tab, browser, phone, dry_run=True):
    """95 即时设计：登录页填手机号 -> 勾协议 -> 「下一步」-> 「获取验证码」
    -> 阿里云拼图（300x200 背景 + 52x200 竖条）-> 拖动对缺口。
    缺口用 alpha mask 匹配（0.9+ 置信度），但阿里云仍返回 VerifyResult:False，
    属轨迹特征风控，保留实现并日志说明。"""
    tab.get('https://js.design/login?type=register&by=phone', timeout=30)
    time.sleep(3)
    tel = _find(tab, 'tag:input@placeholder=输入手机号', timeout=15)
    if not tel:
        logger.info('即时设计失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    cb = _find(tab, '#remember-protocol_checkbox', timeout=6)
    if cb:
        _click(cb)
    nxt = _find(tab, 'text=下一步', timeout=6)
    if dry_run:
        logger.info('即时设计 dry-run 通过'); return None
    if not nxt:
        logger.info('即时设计失败：未找到下一步按钮'); return None
    _click(nxt)
    time.sleep(2)
    get_btn = _find(tab, 'text=获取验证码', timeout=6)
    if not get_btn:
        logger.info('即时设计失败：未找到获取验证码按钮'); return None
    _click(get_btn)
    # 拼图弹窗有 1~3s 加载延迟，轮询等图出现
    bg_el = pc_el = knob = None
    for _ in range(12):
        time.sleep(1.5)
        bg_el = _find(tab, f'css={ALI_PUZZLE_BG}', timeout=1)
        pc_el = _find(tab, f'css={ALI_PUZZLE_PC}', timeout=1)
        knob = _find(tab, f'css={ALI_SLIDING_KNOB}', timeout=1)
        if bg_el and pc_el and knob:
            break
    if not (bg_el and pc_el and knob):
        logger.info('即时设计失败：阿里云拼图未加载'); return None
    try:
        bg = decode_img(bg_el.attr('src') or '')
        pc = decode_img(pc_el.attr('src') or '')
    except Exception as ex:
        logger.info(f'即时设计取图失败：{ex}'); return None
    gap, score = _puzzle_gap_x(bg, pc)
    if gap is None:
        logger.info('即时设计失败：缺口识别失败'); return None
    dist = gap * bg_el.rect.size[0] / float(bg.shape[1])
    logger.info(f'即时设计缺口 {gap}px 置信度 {score:.2f} -> 拖 {dist:.1f}px')
    _drag_knob(tab, knob, dist, steps=40)
    time.sleep(1.5)
    body = _send_any(tab, '即时设计', phone, ['captcha-open'], lambda: None, timeout=8)
    if body and 'VerifyResult' in str(body) and 'True' not in str(body):
        logger.info('即时设计失败：阿里云 VerifyResult:False（轨迹特征未通过）')
    return body


def jlc(tab, browser, phone, dry_run=True):
    """96 嘉立创：注册中心 -> 点「手机号注册」tab -> 填号 + 勾协议 -> 「下一步」
    -> 弹「安全验证」阿里云滑条 -> check-sms-risk。
    实测风控接口恒返回 code:102280『检测到当前环境有风险，需要安全验证！』。"""
    tab.get('https://passport.jlc.com/register?appId=JLC_OSHWHUB&backCode=1'
            '&redirectUrl=https%3A%2F%2Foshwhub.com', timeout=35)
    time.sleep(5)
    try:
        tab.run_js("""
document.querySelectorAll('button').forEach(function(e){
  if((e.textContent||'').trim()==='手机号注册') e.click();
});
""")
    except Exception:
        pass
    time.sleep(2)
    tel = None
    for _ in range(10):
        tel = _find(tab, 'tag:input@placeholder=请输入手机号码', timeout=1)
        if tel:
            break
        time.sleep(1.5)
    if not tel:
        logger.info('嘉立创失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    try:
        tab.run_js("var b=document.querySelector('input[type=checkbox]'); if(b&&!b.checked) b.click();")
    except Exception:
        pass
    nxt = _find(tab, 'text=下一步', timeout=6)
    if dry_run:
        logger.info('嘉立创 dry-run 通过'); return None
    if not nxt:
        # Vue 渲染按钮层级较深，text 选择器偶发取不到，退化为 JS 找可见的「下一步」
        clicked = tab.run_js("""
var hit=null;
document.querySelectorAll('button,span,div').forEach(function(e){
  var t=(e.textContent||'').trim();
  var r=e.getBoundingClientRect();
  if(t==='下一步' && r.width>0 && r.height>0) hit=e;
});
if(hit){ hit.click(); return 'clicked'; }
return '';
""")
        if not clicked:
            logger.info('嘉立创失败：未找到下一步按钮'); return None
    else:
        _click(nxt)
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
