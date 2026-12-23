# -*- coding: utf-8 -*-
"""站点函数 152（jisilu / 集思录）。

2026-12-22 实测（本地无头 Chrome，号码 19908552233）：

流程：
  1. 打开 https://www.jisilu.cn/account/login/ —— 默认是「帐号密码登录」，
     手机号短信入口在「立即免费注册」里（弹 .tabs-register 注册框）。
  2. 点「立即免费注册」-> 注册框里填 `input[name=mobile]`（手机号）。
  3. 点「获取验证码」(`<a onclick="sms_get()">`) -> 弹 `.modal.seccode` 图形码框：
     `<img src="/account/captcha/<rand>">`，6 位字母数字，点图可换一张。
  4. 输入图形码后前端 `POST /webapi/account/check_code_verify/`（参数 code_verify）：
       成功 -> {'code': 200, 'msg': ''}
       失败 -> {'code': 411, 'msg': '请填写正确的验证码'}
     只有 200 才会回调发送短信：
       `POST /webapi/account/get_sms_verify_code/`
       参数 {code_verify, mobile: encrypt(mobile)}（mobile 是站点 jslencode 加密后的串）
       成功 -> {'code': 200, ...}
       频控 -> {'code': 419, 'msg': '短信发送间隔过短'}（60s 冷却，等一会再发就行）

评分：B（简单图形码，ddddocr 可过；发码接口明文 JSON）。
"""
import json
import time

from common import logger, mask_phone
from site10 import _ocr_img

LOGIN_URL = 'https://www.jisilu.cn/account/login/'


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
        try:
            ele.click(by_js=True)
        except Exception:
            pass


def _visible_mobile(tab):
    """注册框里可能有多个同名 input，取可见的那个。"""
    try:
        for el in tab.eles('css=input[name=mobile]'):
            try:
                if el.rect.size[0] > 0:
                    return el
            except Exception:
                continue
    except Exception:
        pass
    return None


def _click_by_text(tab, text):
    try:
        return tab.run_js("""
return (function(){
  var kw=%s, all=document.querySelectorAll('a,button,span,div'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && r.height>0 && t===kw) hit=e;
  }
  if(!hit) return false;
  hit.click(); return true;
})()""" % repr(text).replace("'", '"'))
    except Exception:
        return False


def _cap_src(tab):
    try:
        return str(tab.run_js("""
return (function(){
  var img=document.querySelector('.modal.seccode .seccode_img img');
  return img ? (img.src||'') : '';
})()""") or '')
    except Exception:
        return ''


def _grab_captcha(tab, wait_src=None, timeout=5.0):
    """取图形码原始字节：优先 fetch(img.src) 拿服务器原图（避开 canvas/DPR 失真），
    失败再退回 canvas。返回前校验图片非空白。"""
    import base64 as _b64

    end = time.time() + timeout
    src = ''
    while time.time() < end:
        src = _cap_src(tab)
        if src and (wait_src is None or src != wait_src):
            time.sleep(0.35)   # 给服务器出图留一点时间
            break
        time.sleep(0.25)

    raw = b''
    if src:
        for _ in range(8):
            try:
                data = tab.run_js("""
return (function(){
  var img=document.querySelector('.modal.seccode .seccode_img img');
  if(!img || !img.src) return '';
  var done=false, out='';
  fetch(img.src, {credentials:'include'}).then(function(r){return r.blob();})
    .then(function(b){var fr=new FileReader();fr.onload=function(){window.__ccfimg=fr.result;};fr.readAsDataURL(b);})
    .catch(function(){window.__ccfimg='ERR';});
  return 'started';
})()""")
                time.sleep(0.5)
                d = tab.run_js("return window.__ccfimg || '';")
                if isinstance(d, str) and d.startswith('data:image'):
                    raw = _b64.b64decode(d.split(',', 1)[1])
                    break
            except Exception:
                break
    if not raw:
        # 回退 canvas
        try:
            d = tab.run_js("""
return (function(){
  var img=document.querySelector('.modal.seccode .seccode_img img');
  if(!img || !img.src) return '';
  var c=document.createElement('canvas');
  c.width=img.naturalWidth||img.width; c.height=img.naturalHeight||img.height;
  if(!c.width || !c.height) return '';
  var ctx=c.getContext('2d'); ctx.drawImage(img,0,0);
  try { return c.toDataURL('image/png'); } catch(e){ return ''; }
})()""")
            if isinstance(d, str) and d.startswith('data:image'):
                raw = _b64.b64decode(d.split(',', 1)[1])
        except Exception:
            pass

    if not raw or not _looks_like_captcha(raw):
        return b''
    return raw


def _looks_like_captcha(raw):
    """粗筛：尺寸合理且不是纯色/空白（无头环境偶发截到空图）。"""
    try:
        from PIL import Image
        import numpy as np
        im = Image.open(io.BytesIO(raw)).convert('L')
        if im.width < 40 or im.height < 15:
            return False
        arr = np.array(im, dtype='float32')
        if float(arr.std()) < 8.0:
            return False
        return True
    except Exception:
        return True


def _refresh_captcha(tab):
    try:
        tab.run_js("var img=document.querySelector('.modal.seccode .seccode_img img');"
                   "if(img) img.click();")
    except Exception:
        pass


def _type_code(tab, code):
    el = _find(tab, 'css=.modal.seccode input[name=code_verify]', timeout=3)
    if not el:
        return False
    try:
        el.clear()
    except Exception:
        pass
    try:
        el.input(code)
        return True
    except Exception:
        return False


def _wait_pkt(tab, needles, timeout=8):
    """在 listen 队列里找命中任一关键字的包，返回 (url, body)。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            p = tab.listen.wait(timeout=0.5)
        except Exception:
            continue
        if not p:
            continue
        u = str(p.url)
        if any(n in u for n in needles):
            try:
                body = p.response.body
            except Exception:
                body = None
            return u, body
    return None, None


def _drain(tab, quiet=0.15):
    """把监听队列里已有的包读掉，避免把上一次的响应当成本次的。"""
    while True:
        try:
            p = tab.listen.wait(timeout=quiet)
        except Exception:
            return
        if not p:
            return


def _ocr_best(raw):
    """多预处理识别：原图 / 灰度增强 2x、3x / 二值化 2x，
    有 2 个以上变体给出同一个 6 位结果就直接采用（一致性投票），否则用原图结果。"""
    import io as _io

    texts = []
    for variant in _variants(raw):
        try:
            t = (_ocr_img(variant) or '').strip()
        except Exception:
            t = ''
        if t:
            texts.append(t)
    if not texts:
        return ''
    six = [t for t in texts if len(t) == 6]
    pool = six or texts
    counts = {}
    for t in pool:
        counts[t] = counts.get(t, 0) + 1
    best = max(counts.items(), key=lambda kv: kv[1])
    if best[1] >= 2:
        return best[0]
    return texts[0]


def _variants(raw):
    """返回若干预处理后的图片字节。"""
    out = [raw]
    try:
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(raw)).convert('L') if False else Image.open(__import__('io').BytesIO(raw)).convert('L')
        im = ImageOps.autocontrast(im)
        for k in (2, 3):
            up = im.resize((im.width * k, im.height * k), Image.LANCZOS).convert('RGB')
            buf = __import__('io').BytesIO()
            up.save(buf, format='PNG')
            out.append(buf.getvalue())
        bw = im.point(lambda v: 255 if v > 128 else 0).convert('RGB')
        buf = __import__('io').BytesIO()
        bw.resize((bw.width * 2, bw.height * 2), Image.LANCZOS).save(buf, format='PNG')
        out.append(buf.getvalue())
    except Exception:
        pass
    return out


_CONFUSE = str.maketrans({'0': 'o', 'o': '0', '1': 'l', 'l': '1', '5': 's', 's': '5',
                           '8': 'b', 'b': '8', '2': 'z', 'z': '2', 'u': 'v', 'v': 'u'})


def _variants_of(code):
    """同一张图形码上自己构造若干候选（大小写 + 易混字符替换），逐个试。"""
    out = []
    for v in (code, code.lower(), code.upper(),
              code.translate(_CONFUSE), code.translate(_CONFUSE).upper()):
        if v and v not in out:
            out.append(v)
    return out[:4]


def _submit_code(tab, code):
    """填一个候选并等 check_code_verify，返回 (是否通过, 响应)。"""
    if not _type_code(tab, code):
        return False, ''
    url, body = _wait_pkt(tab, ['check_code_verify'], timeout=8)
    txt = str(body or '')
    return ("'code': 200" in txt or '"code":200' in txt.replace(' ', '')), txt


def _pass_captcha(tab, tries=16):
    """刷图形码 + 每个码自己构造多个变体去试，直到 check_code_verify 返回 200。"""
    prev_src = None
    for attempt in range(1, tries + 1):
        _drain(tab)
        raw = _grab_captcha(tab, wait_src=prev_src)
        prev_src = _cap_src(tab)
        if not raw:
            logger.info('集思录：没取到图形码')
            return False
        code = _ocr_best(raw)
        if not code or len(code) < 4:
            _refresh_captcha(tab)
            time.sleep(1.0)
            continue
        logger.info(f'集思录图形码第{attempt}次 OCR：{code!r}')
        for v in _variants_of(code):
            ok, txt = _submit_code(tab, v)
            if ok:
                logger.info(f'集思录：图形码通过（{v!r}）')
                return True
            logger.info(f'  变体 {v!r} 未通过 {txt[:40]}')
            time.sleep(0.4)
        _refresh_captcha(tab)
        time.sleep(1.0)
    return False


def _send_sms(tab):
    """点获取验证码 -> 过图形码 -> 抓发码响应。返回 (body, reason)。"""
    _click_by_text(tab, '获取验证码')
    time.sleep(2)
    if not tab.ele('css=.modal.seccode', timeout=5):
        return None, '图形码弹层没出现'
    if not _pass_captcha(tab):
        return None, '图形码未通过'
    # 图形码通过后前端会自动发
    url, body = _wait_pkt(tab, ['get_sms_verify_code'], timeout=10)
    if url is None:
        return None, '没抓到发码响应'
    return body, ''


def jisilu(tab, browser, phone, dry_run=True):
    """152 集思录：登录页 ->「立即免费注册」-> 手机号 -> 获取验证码 -> 图形码 -> 发码。"""
    tab.get(LOGIN_URL, timeout=35)
    time.sleep(3)
    if not _click_by_text(tab, '立即免费注册'):
        # 兜底：有些入口是 <a href="javascript:unregistered_to_register();">
        try:
            tab.run_js("if(typeof unregistered_to_register==='function') unregistered_to_register();")
        except Exception:
            pass
    time.sleep(2)

    tel = _visible_mobile(tab)
    if not tel:
        logger.info('集思录失败：注册框里没找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.5)

    if dry_run:
        logger.info('集思录 dry-run 通过'); return None

    tab.listen.start()
    try:
        body, reason = _send_sms(tab)
        if body is None:
            logger.info(f'集思录失败：{reason}')
            return None
        s = str(body)
        logger.info(f'----集思录{mask_phone(phone)}----：{s[:200]}')
        # 419 = 60s 冷却：等一轮再发一次
        if "'code': 419" in s or '"code":419' in s.replace(' ', '') or '间隔过短' in s:
            logger.info('集思录：触发 60s 冷却，等 65s 重试一次')
            time.sleep(65)
            body, reason = _send_sms(tab)
            if body is None:
                logger.info(f'集思录失败：{reason}')
                return None
            s = str(body)
            logger.info(f'----集思录{mask_phone(phone)}----：{s[:200]}')
        if "'code': 200" in s or '"code":200' in s.replace(' ', ''):
            return body
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


def _click_text(tab, text):
    """点文本完全匹配的节点：优先 a/button，且取最内层（没有同样文本的子节点）。"""
    try:
        return tab.run_js("""
return (function(){
  var kw=%r, cands=[];
  document.querySelectorAll('a,button,div,span,li').forEach(function(e){
    var t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && r.height>0 && t===kw) cands.push(e);
  });
  if (!cands.length) return false;
  function depth(e){ var d=0; while(e&&e!==document.body){ d++; e=e.parentElement; } return d; }
  cands.sort(function(a,b){
    var pa = (a.tagName==='A'||a.tagName==='BUTTON') ? 0 : 1;
    var pb = (b.tagName==='A'||b.tagName==='BUTTON') ? 0 : 1;
    if (pa !== pb) return pa - pb;
    return depth(b) - depth(a);   // 越深越内层
  });
  var el=cands[0];
  el.click();
  return true;
})()""" % text)
    except Exception:
        return False


def mubu(tab, browser, phone, dry_run=True):
    """153 幕布（mubu.com）——纯手机号 + 短信，无任何前置验证码。

    2026-12-22 实测（号码 19908556666）：
      打开 https://mubu.com/login 默认就是「验证码登录」：
        input[placeholder="输入手机号"] + input[placeholder="验证码"]
        「获取验证码」按钮（页面上有多个同名节点，真实可点的是最后一个 BUTTON）
      填号 -> 点获取验证码 -> POST https://api2.mubu.com/v3/api/user/sms_login_reg/captcha
        请求体 {'phone': '<手机号>'}
        响应   {'code': 0}         # 0 = 已发送；页面同时出现「已发送 45s」倒计时
      无图形码、无滑块、无风控跳转。评级 A。
    """
    tab.get('https://mubu.com/login', timeout=35)
    time.sleep(4)
    tel = _find(tab, 'css=input[placeholder="输入手机号"]',
                'css=input[placeholder*="手机号"]', timeout=8)
    if not tel:
        logger.info('幕布失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.6)
    try:
        tab.run_js("""
return (function(){
  var e=document.getElementById('txtUserphone');
  if(!e) return 'no-el';
  if(e.value !== '%s'){
    var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
    if(d && d.set){ d.set.call(e,'%s'); } else { e.value='%s'; }
    ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  }
  return e.value;})()""" % (phone, phone, phone))
        logger.info('ncpssd 手机号输入框=%r' % tab.run_js(
            "return (document.getElementById('txtUserphone')||{}).value"))
    except Exception as e:
        logger.info('ncpssd 填号校验异常: %s' % e)
    if dry_run:
        logger.info('幕布 dry-run 通过'); return None

    tab.listen.start()
    try:
        if not _click_text(tab, '获取验证码'):
            logger.info('幕布失败：未找到「获取验证码」'); return None
        url, body = _wait_pkt(tab, ['sms_login_reg/captcha'], timeout=12)
        if url is None:
            logger.info('幕布失败：没抓到发码响应'); return None
        logger.info(f'----幕布{mask_phone(phone)}----：{str(body)[:200]}')
        s = str(body)
        if "'code': 0" in s or '"code":0' in s.replace(' ', ''):
            return body
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


def sole(tab, browser, phone, dry_run=True):
    """154 搜了网（51sole）——服务端渲染的 ASP.NET 注册页，发码接口回明文 JSON。

    2026-12-22 实测（号码 19908556666）：
      打开 https://zhuce.51sole.com/ 就是注册表单：
        input#txtMobile（手机号，maxlength=11，placeholder=手机号）
        input#txtSMSCode（短信验证码）
        <a class="hqyzmR">获取短信验证码</a>
        input#btnReg（同意条款并免费注册）+ 已默认勾选的协议 checkbox
      页面上还挂着一个自建滑条 #vsdr/#vslider1（vslider.js，文案「请按住滑块，拖动到最右边」），
      但实测**没有触发**（display:none），属于站点风控兜底，正常流程碰不到。

      点「获取短信验证码」->
        POST https://zhuce.51sole.com/regNew/handler.ashx
        body: op=getsms&mobile=<手机号>&mb=
      响应 {'state': 1, 'msg': '短信发送成功！'}，页面同时开始「44 秒后重新获取」倒计时。

    评级 A（无验证码 + 明文 JSON + 传统表单）。
    """
    tab.get('https://zhuce.51sole.com/', timeout=35)
    time.sleep(4)
    tel = _find(tab, 'css=#txtMobile', 'css=input[placeholder="手机号"]', timeout=8)
    if not tel:
        logger.info('搜了网失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.6)
    try:
        tab.run_js("""
return (function(){
  var e=document.getElementById('txtUserphone');
  if(!e) return 'no-el';
  if(e.value !== '%s'){
    var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
    if(d && d.set){ d.set.call(e,'%s'); } else { e.value='%s'; }
    ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  }
  return e.value;})()""" % (phone, phone, phone))
        logger.info('ncpssd 手机号输入框=%r' % tab.run_js(
            "return (document.getElementById('txtUserphone')||{}).value"))
    except Exception as e:
        logger.info('ncpssd 填号校验异常: %s' % e)
    if dry_run:
        logger.info('搜了网 dry-run 通过'); return None

    tab.listen.start()
    try:
        if not _click_text(tab, '获取短信验证码'):
            logger.info('搜了网失败：未找到「获取短信验证码」'); return None

        body = None
        end = time.time() + 12
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=1)
            except Exception:
                continue
            if not pkt:
                continue
            if 'handler.ashx' in str(pkt.url):
                try:
                    b = pkt.response.body
                except Exception:
                    b = None
                if b is not None and ('state' in str(b) or '短信' in str(b)):
                    body = b
                    break
        if body is None:
            logger.info('搜了网失败：没抓到 getsms 响应'); return None
        logger.info(f'----搜了网{mask_phone(phone)}----：{str(body)[:200]}')
        s = str(body)
        if "'state': 1" in s or '"state": 1' in s or "'state':1" in s.replace(' ', ''):
            return body
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass

def ncpssd(tab, browser, phone, dry_run=True):
    """155 国家哲学社会科学文献中心（ncpssd.org）——传统服务端渲染表单 + 算术验证码。

    2026-12-23 实测（号码 19908556666）：
      https://www.ncpssd.org/register 默认「手机注册」tab：
        #txtUserphone 手机号 / 「获取验证码」(li#gainCodeBtn onclick=search())
      点「获取验证码」-> search() 弹 layui 层「请完成下方算数验证码」：
        .verificationCodeImg（160x45 JPEG，形如 6+5）
        .verificationCodeNum（无 id 小输入框）+「确定」
      填答案点确定 -> GET /common/sms?phone=<号>&type=1&code=<答案>
        200 = 发码成功 / 503 = 答案错（可换候选或刷新验证码）/ 500 = 5分钟内已发

    修复要点（2026-12-23）：
      1. canvas 取图替代 fetch——fetch 重新请求同一 URL 可能拿到不同验证码（竞态），
         canvas 读的是浏览器实际显示的图，与服务器 session 存的答案一致。
      2. OCR 多预处理变体 + 一致性投票，提高识别率。
      3. OCR 漏识运算符时（如 "112"），对纯数字做拆分候选（1+12 / 11+2 / 1*12 …）。
      4. 候选含除法（a/c、c/a），不只加减乘。
      5. 精确填 .verificationCodeNum，不靠 "width<160 && !id" 猜。
      6. 503 后点「刷新验证码」换新题重试，不死磕同一张图。
    """
    import base64
    import re
    import io as _io

    def _cap_src():
        try:
            return tab.run_js("""
return (function(){
  var s='';
  document.querySelectorAll('img').forEach(function(e){
    var r=e.getBoundingClientRect(), src=e.src||'';
    if(r.width>60 && r.width<260 && /captchaImage/.test(src)) s=src;});
  return s;})()""") or ''
        except Exception:
            return ''

    def _grab_bytes(timeout=6.0):
        """canvas 取浏览器实际显示的验证码图（避免 fetch 竞态）。"""
        end = time.time() + timeout
        while time.time() < end:
            try:
                d = tab.run_js("""
return (function(){
  var img=document.querySelector('.verificationCodeImg');
  if(!img || !img.complete || !img.naturalWidth) return '';
  var c=document.createElement('canvas');
  c.width=img.naturalWidth; c.height=img.naturalHeight;
  var ctx=c.getContext('2d'); ctx.drawImage(img,0,0);
  try { return c.toDataURL('image/png'); } catch(e){ return ''; }
})()""")
            except Exception:
                d = ''
            if isinstance(d, str) and d.startswith('data:image'):
                try:
                    return base64.b64decode(d.split(',', 1)[1])
                except Exception:
                    return b''
            time.sleep(0.4)
        return b''

    def _ocr_variants(raw):
        """多预处理 OCR：原图 / 灰度2x / 灰度3x / 自动对比度2x / 二值化2x。"""
        texts = []
        try:
            texts.append(_ocr_img(raw))
        except Exception:
            pass
        try:
            from PIL import Image, ImageOps
            im = Image.open(_io.BytesIO(raw)).convert('L')
            ac = ImageOps.autocontrast(im)
            for k in (2, 3):
                up = ac.resize((ac.width * k, ac.height * k), Image.LANCZOS).convert('RGB')
                buf = _io.BytesIO(); up.save(buf, format='PNG')
                try:
                    texts.append(_ocr_img(buf.getvalue()))
                except Exception:
                    pass
            bw = ac.point(lambda v: 255 if v > 140 else 0)
            up2 = bw.resize((bw.width * 2, bw.height * 2), Image.LANCZOS).convert('RGB')
            buf = _io.BytesIO(); up2.save(buf, format='PNG')
            try:
                texts.append(_ocr_img(buf.getvalue()))
            except Exception:
                pass
        except Exception:
            pass
        return [t for t in texts if t]

    def _answers(raw):
        """从 OCR 文本生成候选答案：归一化运算符 + 数字拆分 + 加减乘除。"""
        texts = _ocr_variants(raw)
        # 一致性投票
        from collections import Counter
        cnt = Counter(texts)
        best_text = cnt.most_common(1)[0][0] if cnt else (texts[0] if texts else '')

        out = []
        seen = set()

        def _add(v):
            if v >= 0 and v not in seen:
                seen.add(v)
                out.append(v)

        for t in texts:
            s2 = t.lower()
            s2 = (s2.replace('l', '+').replace('i', '+').replace('t', '+')
                    .replace('x', '*').replace('×', '*').replace('÷', '/')
                    .replace('＝', '').replace('=', '').replace('?', '').replace(' ', ''))
            nums = re.findall(r'\d+', s2)
            if len(nums) >= 2:
                a, c = int(nums[0]), int(nums[1])
                _add(a + c); _add(a - c); _add(a * c)
                if c != 0:
                    _add(a // c)   # 整除
                if a != 0:
                    _add(c // a)
            # OCR 漏识运算符：纯数字时做拆分候选
            if not out:
                digits = ''.join(nums)
                if len(digits) >= 2:
                    for split in range(1, len(digits)):
                        a2 = int(digits[:split])
                        c2 = int(digits[split:])
                        _add(a2 + c2); _add(a2 - c2); _add(a2 * c2)
                        if c2 != 0:
                            _add(a2 // c2)
        logger.info(f'ncpssd 算术题 OCR={texts} 投票={best_text!r} 候选={out}')
        return out[:6]

    def _submit(ans):
        ok = False
        try:
            ok = tab.run_js("""
return (function(){
  var e=document.querySelector('.verificationCodeNum');
  if(!e) return false;
  e.value='%s';
  ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  return true;})()""" % ans)
        except Exception:
            ok = False
        if not ok:
            return None
        time.sleep(0.3)
        _click_by_text(tab, '确定')
        end = time.time() + 6
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=0.5)
            except Exception:
                continue
            if not pkt:
                continue
            if '/common/sms' in str(pkt.url):
                try:
                    return pkt.response.body
                except Exception:
                    return None
        return None

    def _refresh_captcha():
        """点「刷新验证码」换新题，确认 src 真的变了才返回。"""
        try:
            before = tab.run_js("""
return (function(){
  var img=document.querySelector('.verificationCodeImg');
  return img ? img.src : '';})()""") or ''
            tab.run_js("var e=document.querySelector('.verificationCodeBox span[onclick*=showCaptcha]');"
                       "if(e)e.click();")
        except Exception:
            pass
        # 等 src 变化（最多 4s）
        for _ in range(10):
            time.sleep(0.4)
            try:
                after = tab.run_js("""
return (function(){
  var img=document.querySelector('.verificationCodeImg');
  return img ? img.src : '';})()""") or ''
            except Exception:
                after = ''
            if after and after != before:
                time.sleep(0.6)   # 等新图加载完
                return True
        return False

    def _open_modal():
        for _ in range(20):
            time.sleep(0.4)
            src = _cap_src()
            if src:
                return src
        return ''

    tab.get('https://www.ncpssd.org/register', timeout=35)
    try:
        tab.set.window.size(1280, 900)
    except Exception:
        pass
    time.sleep(5)
    # 等页面真正就绪（站点用 jQuery 绑定弹窗逻辑），最多再等 10s
    for _ in range(20):
        try:
            ready = tab.run_js("return (document.readyState==='complete') && !!window.jQuery;")
        except Exception:
            ready = False
        if ready:
            break
        time.sleep(0.5)
    try:
        logger.info('ncpssd 页面: title=%r ready=%s jq=%s btn=%s' % (
            tab.title,
            tab.run_js("return document.readyState"),
            tab.run_js("return !!window.jQuery"),
            tab.run_js("return !!document.getElementById('gainCodeBtn')")))
    except Exception:
        pass
    tel = _find(tab, 'css=#txtUserphone', timeout=8)
    if not tel:
        logger.info('ncpssd失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.6)
    try:
        tab.run_js("""
return (function(){
  var e=document.getElementById('txtUserphone');
  if(!e) return 'no-el';
  if(e.value !== '%s'){
    var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
    if(d && d.set){ d.set.call(e,'%s'); } else { e.value='%s'; }
    ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  }
  return e.value;})()""" % (phone, phone, phone))
        logger.info('ncpssd 手机号输入框=%r' % tab.run_js(
            "return (document.getElementById('txtUserphone')||{}).value"))
    except Exception as e:
        logger.info('ncpssd 填号校验异常: %s' % e)
    btn = _find(tab, 'css=#gainCodeBtn', timeout=5)
    if not btn:
        logger.info('ncpssd失败：未找到「获取验证码」'); return None
    if dry_run:
        logger.info('ncpssd dry-run 通过'); return None

    # headless 下 element.click() 往往不触发站点绑定的弹窗逻辑：以真实鼠标为主，
    # 再用「JS 合成 mousedown/mouseup/click」中继，最后才退回 .click()。
    def _btn_center():
        return tab.run_js("""
return (function(){
  var e=document.getElementById('gainCodeBtn');
  if(!e) return '';
  e.scrollIntoView({block:'center'});
  var r=e.getBoundingClientRect();
  return r.x+','+r.y+','+r.width+','+r.height;})()""") or ''

    def _mouse_send():
        try:
            time.sleep(0.35)
            vals = []
            for _ in range(4):
                box = _btn_center()
                vals = [float(v) for v in str(box).split(',')]
                if len(vals) == 4 and vals[2] > 0 and vals[3] > 0:
                    break
                # headless 首次布局可能还没撑开，等一下再看
                try:
                    tab.run_js("window.dispatchEvent(new Event('resize'));")
                except Exception:
                    pass
                time.sleep(0.6)
            if len(vals) != 4 or vals[2] <= 0:
                logger.info('ncpssd 按钮尺寸异常 box=%r' % (box,))
                return False
            x, y, w, h = vals
            cx, cy = x + w / 2.0, y + h / 2.0
            tab.run_cdp('Input.dispatchMouseEvent', type='mouseMoved', x=float(cx), y=float(cy),
                        button='none', buttons=0)
            time.sleep(0.2)
            tab.run_cdp('Input.dispatchMouseEvent', type='mousePressed', x=float(cx), y=float(cy),
                        button='left', buttons=1, clickCount=1)
            time.sleep(0.12)
            tab.run_cdp('Input.dispatchMouseEvent', type='mouseReleased', x=float(cx), y=float(cy),
                        button='left', buttons=0, clickCount=1)
            return True
        except Exception as ex:
            logger.info('ncpssd 鼠标点击异常: %s' % ex)
            try:
                _click(tab, btn)
                return True
            except Exception as ex2:
                logger.info('ncpssd _click 也失败: %s' % ex2)
                return False

    def _js_event_send():
        try:
            tab.run_js("""
return (function(){
  var e=document.getElementById('gainCodeBtn');
  if(!e) return false;
  var r=e.getBoundingClientRect(), x=r.x+r.width/2, y=r.y+r.height/2;
  ['mousedown','mouseup','click'].forEach(function(t){
    e.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window,clientX:x,clientY:y,button:0}));
  });
  return true;})()""")
            return True
        except Exception:
            return False

    def _js_send():
        try:
            tab.run_js("var e=document.getElementById('gainCodeBtn');if(e)e.click();")
            return True
        except Exception:
            return False

    tab.listen.start()
    try:
        modal_open = False
        for attempt in range(1, 10):
            if not modal_open:
                clicked = _mouse_send()
                if attempt == 1:
                    seen = None
                    end = time.time() + 3
                    while time.time() < end:
                        try:
                            pkt = tab.listen.wait(timeout=0.5)
                        except Exception:
                            continue
                        if pkt and '/common/check/phone' in str(pkt.url):
                            seen = str(pkt.url)
                            break
                    if seen is None:
                        try:
                            logger.info('ncpssd 诊断: clicked=%s check/phone=无 页面尾=%r' % (
                                clicked, str(tab.run_js("return document.body.innerText.slice(-120)"))[:120]))
                        except Exception:
                            pass
                    else:
                        logger.info('ncpssd 诊断: check/phone 已发出 %s' % seen[:90])
                src = _open_modal()
                if not src:
                    _js_event_send()
                    src = _open_modal()
                if not src:
                    _js_send()
                    src = _open_modal()
                if not src:
                    logger.info(f'ncpssd第{attempt}次：没出现算术验证码弹窗')
                    continue
                modal_open = True
            raw = _grab_bytes()
            if not raw:
                _refresh_captcha()
                continue
            for ans in _answers(raw):
                body = _submit(ans)
                if body is None:
                    continue
                logger.info(f'----ncpssd{mask_phone(phone)}----：{str(body)[:200]}')
                s3 = str(body)
                if "'result': True" in s3 or '"result": true' in s3:
                    return body
                if '今日验证码发送已达上限' in s3:
                    logger.info('ncpssd：该号今日发送已达上限（链路是通的，明日再发）')
                    return None
                if '验证码5分钟内有效' in s3:
                    logger.info('ncpssd：5 分钟内已发过（冷却中）')
                    return None
                if '503' in s3 or '安全认证失败' in s3:
                    continue
                return None
            # 候选全 503：点「刷新验证码」换新题再试（弹窗不关，避免叠加 layer）
            logger.info(f'ncpssd第{attempt}次：候选全 503，刷新验证码换新题')
            if not _refresh_captcha():
                # 刷新没换图：关掉弹窗重开（避免叠加 layer）
                try:
                    tab.run_js("""
return (function(){
  var layers=document.querySelectorAll('.layui-layer');
  for (var i=0;i<layers.length;i++){
    var btn=layers[i].querySelector('.layui-layer-btn a');
    if(btn && (btn.innerText||'').trim()==='关闭'){ btn.click(); return true; }
  }
  return false;})()""")
                except Exception:
                    pass
                time.sleep(1.5)
                modal_open = False
                continue
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


def cjbform(tab, browser, phone, dry_run=True):
    """157 超级表单 chaojibiaodan（2026-12-23 实测）：https://www.chaojibiaodan.com/register.html

    注册页结构（传统 jQuery 站，非 SPA）：
      `#nickName` 名称 / `#mobile` 手机号 / `#mobileCode` 手机验证码 / `#password` 密码 /
      `#confirmPassword` 确认密码 / `#captcha` **图形验证码** / `#agreeServiceAgreem` 协议 /
      `#submit-btn` 注册。

    关键点：**发短信不需要图形验证码**，图形码只在最后点「注册」时才校验。
    所以只要填手机号、点「获取验证码」就会真发：
      `POST /getVerifyCode.json` -> `{"respCode":"0000","respMsg":"发送成功！"}`
      （前面还有一发 `POST /checkMobileIsExists.json` -> {"respCode":"0","respMsg":"该手机号没有注册"}）

    坑：这个站的发码 XHR 用 `tab.listen` 抓不到（同样的会话里其它站都能抓到，这里恒为 0 条），
    所以改成「页面内 hook 记录 XHR/fetch」，点完直接从 `window.__reqs` 里取响应，稳。
    """
    HOOK = r"""
window.__reqs = [];
(function(){
  var OX = window.XMLHttpRequest;
  function W(){ var x = new OX(); var o = x.open; var s = x.send;
    x.open = function(m,u){ this.__m=m; this.__u=u; return o.apply(x, arguments); };
    x.send = function(b){ var self=this;
      this.addEventListener('load', function(){
        window.__reqs.push({m:self.__m, u:String(self.__u).slice(0,200),
                            body:String(self.responseText||'').slice(0,400)});
      });
      return s.apply(x, arguments); };
    return x; }
  window.XMLHttpRequest = W;
  if (window.fetch) {
    var of = window.fetch;
    window.fetch = function(u, opt){
      return of.apply(this, arguments).then(function(r){
        try{ r.clone().text().then(function(t){
          window.__reqs.push({m:(opt&&opt.method)||'GET', u:String(u).slice(0,200), body:String(t).slice(0,400)});
        }); }catch(e){}
        return r;
      });
    };
  }
})();
"""
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
        tab.run_cdp('Page.addScriptToEvaluateOnNewDocument', source=HOOK)
    except Exception:
        pass

    tab.get('https://www.chaojibiaodan.com/register.html', timeout=40)
    tel = None
    for _ in range(20):
        time.sleep(1)
        tel = _find(tab, 'css=#mobile', timeout=2)
        if tel:
            break
    if not tel:
        logger.info('超级表单失败：没找到手机号输入框')
        return None
    try:
        tel.input(phone)
    except Exception:
        _fill(tel, phone)
    time.sleep(0.6)
    if dry_run:
        logger.info('超级表单 dry-run 通过')
        return None

    body = None
    for attempt in range(1, 4):
        tab.run_js("window.__reqs = [];")
        pos = tab.run_js("""
        var es=[].slice.call(document.querySelectorAll('button,a,span,div')).filter(function(e){
          var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
          return r.width>5&&r.height>5&&t==='获取验证码';});
        if(!es.length)return null;var e=es[es.length-1];var r=e.getBoundingClientRect();
        return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
        """)
        if not pos:
            logger.info(f'超级表单第{attempt}次：没找到「获取验证码」')
            return None
        try:
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
        except Exception as e:
            logger.info(f'超级表单第{attempt}次：点击异常 {type(e).__name__}: {e}')
        # 等 hook 里出现 getVerifyCode 的响应
        end = time.time() + 10
        while time.time() < end:
            time.sleep(0.5)
            reqs = tab.run_js("return window.__reqs || [];") or []
            for r in reqs:
                if 'getVerifyCode' in str(r.get('u', '')):
                    body = r.get('body')
                    break
            if body:
                break
        if body:
            break
        logger.info(f'超级表单第{attempt}次：没抓到发码响应，重试')
        time.sleep(2)

    if not body:
        logger.info('超级表单失败：多次尝试没拿到发码响应')
        return None
    # 顺手把响应从字符串还原成 dict，方便日志/判定
    try:
        parsed = json.loads(body)
    except Exception:
        parsed = body
    logger.info(f'----超级表单{mask_phone(phone)}----：{parsed}')
    # 只有 respCode=0000 才是真发出去；9000 是「操作频繁」，不能当成功
    if isinstance(parsed, dict):
        code = str(parsed.get('respCode', ''))
        if code and code != '0000':
            logger.info(f'超级表单：站点拒绝发码（respCode={code} {parsed.get("respMsg")}）')
            return None
    return parsed


def hanyi(tab, browser, phone, dry_run=True):
    """156 汉仪字库（hanyi.com.cn）——首页弹窗注册：手机号 + 图形识别码 + 短信验证码 + 设置密码。

    2026-12-23 实测（号码 19908556666，已实际发出）：
      打开 https://www.hanyi.com.cn/ -> 点右上登录图标 `img[src*=login]`
        弹窗内先点「注册」tab（a，文本正好是「注册」）
        出现 4 个输入框：手机号 / 请输入右侧图中的识别码 / 请输入验证码 / 设置密码
      图形识别码：<img src="https://www.hanyi.com.cn/api/captcha/image?t=…">（100x30 PNG）
      点「发送验证码」->
        POST https://www.hanyi.com.cn/api/captcha/sms
        form: tel=%2B86<手机号>&type=Register&captcha=<识别码>
        成功 -> {'status': True, 'message': '验证码通过'}
        失败 -> {'Exception': True, 'ExceptionMessage': '识别码错误，请您重新填写'}（同时换一张图）

    评分：B（普通英数图形码，ddddocr 基本一两把就过；发码接口明文 JSON）。
    """
    import base64

    def _set_by_placeholder(keyword, value):
        """按 placeholder 关键字写值（原生 setter + 事件），返回写入结果。"""
        try:
            return tab.run_js("""
return (function(){
  var els=document.querySelectorAll('input');
  for(var i=0;i<els.length;i++){
    var e=els[i], r=e.getBoundingClientRect();
    if(r.width>0 && (e.placeholder||'').indexOf(%r)>=0){
      var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
      if(d && d.set){ d.set.call(e,%r); } else { e.value=%r; }
      ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
      return e.value; } }
  return 'none';})()""" % (keyword, value, value))
        except Exception:
            return None

    def _cap_src():
        try:
            return tab.run_js("""
return (function(){
  var imgs=document.querySelectorAll('img');
  for(var i=0;i<imgs.length;i++){
    if(/captcha\\/image/.test(imgs[i].src||'')) return imgs[i].src; }
  return '';})()""") or ''
        except Exception:
            return ''

    def _fetch_bytes(src):
        try:
            tab.run_js("""
window.__cap='';
fetch(%r,{credentials:'include'}).then(function(r){return r.blob();})
 .then(function(b){var fr=new FileReader();fr.onload=function(){window.__cap=fr.result;};fr.readAsDataURL(b);})
 .catch(function(){window.__cap='ERR';});""" % src)
        except Exception:
            return b''
        for _ in range(20):
            time.sleep(0.25)
            try:
                d = tab.run_js("return window.__cap||'';")
            except Exception:
                d = ''
            if isinstance(d, str) and d.startswith('data:image'):
                try:
                    return base64.b64decode(d.split(',', 1)[1])
                except Exception:
                    return b''
            if d == 'ERR':
                return b''
        return b''

    def _click_send():
        try:
            return tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,div,span,button'), hit=null;
  for(var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(r.width>0 && /^(发送验证码|获取验证码|重新发送)$/.test(t)) hit=e; }
  if(!hit) return 'none'; hit.click(); return 'ok';})()""")
        except Exception:
            return 'none'

    tab.get('https://www.hanyi.com.cn/', timeout=35)
    time.sleep(5)
    # 1) 点右上登录图标
    try:
        tab.run_js("""
return (function(){
  var imgs=document.querySelectorAll('img');
  for(var i=0;i<imgs.length;i++){
    if(/login/.test(imgs[i].src||'')){ imgs[i].click(); return 'ok'; } }
  return 'none';})()""")
    except Exception:
        pass
    time.sleep(2.5)

    # 2) 切到「注册」tab
    try:
        tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,div,span,button'), hit=null;
  for(var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(r.width>0 && t==='注册') hit=e; }
  if(!hit) return 'none'; hit.click(); return 'ok';})()""")
    except Exception:
        pass
    time.sleep(2.5)

    # 3) 确认注册表单在
    if _set_by_placeholder('手机号', phone) in (None, 'none'):
        logger.info('hanyi失败：未找到手机号输入框'); return None
    _set_by_placeholder('设置密码', 'Abc123456')
    if dry_run:
        logger.info('hanyi dry-run 通过'); return None

    tab.listen.start()
    try:
        for attempt in range(1, 11):
            src = _cap_src()
            if not src:
                logger.info('hanyi：没找到图形识别码图片'); break
            raw = _fetch_bytes(src)
            code = _ocr_img(raw) if raw else ''
            logger.info(f'hanyi 识别码第{attempt}次 OCR：{code!r}')
            if not code:
                _click_send()
                time.sleep(1.5)
                continue
            _set_by_placeholder('识别码', code)
            time.sleep(0.4)
            if _click_send() == 'none':
                logger.info('hanyi失败：没找到「发送验证码」'); break
            body = None
            end = time.time() + 7
            while time.time() < end:
                try:
                    pkt = tab.listen.wait(timeout=0.5)
                except Exception:
                    continue
                if pkt and 'captcha/sms' in str(pkt.url):
                    try:
                        body = pkt.response.body
                    except Exception:
                        body = None
                    break
            if body is None:
                time.sleep(1.2)
                continue
            logger.info(f'----hanyi{mask_phone(phone)}----：{str(body)[:200]}')
            s = str(body)
            if 'Exception' not in s and "'status': True" in s:
                return body
            # 识别码错 -> 图会自动换一张，继续
            time.sleep(1.2)
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
def jinshuju(tab, browser, phone, dry_run=True):
    """158 金数据 jinshuju（2026-12-23 实测）：https://jinshuju.net/signup

    打开 signup 会 302 到 `/signin`（金数据是「未注册手机号自动建号」，所以登录页就是注册入口）：
      手机号 `input[placeholder*="手机号"]` + 手机验证码 `input[placeholder*="手机验证码"]` + 「获取验证码」

    点获取验证码：
      `POST https://jinshuju.net/mobile_verifications` -> **HTTP 201** + `{"cooling_time": 60}`
      201 表示已下发，cooling_time 是 60 秒冷却（响应里没冷却字段就是没发出去）。

    没有图形码 / 没有滑块，纯 JSON，判成功看 status=201 且 body 带 cooling_time。
    """
    for attempt in range(1, 4):
        tab.get('https://jinshuju.net/signup', timeout=40)
        tel = None
        for _ in range(20):
            time.sleep(1)
            tel = _find(tab, 'css=input[placeholder*="手机号"]', timeout=2)
            if tel:
                break
        if not tel:
            logger.info(f'金数据第{attempt}次：没找到手机号输入框')
            continue
        try:
            tel.input(phone)
        except Exception:
            _fill(tel, phone)
        time.sleep(0.8)
        if dry_run:
            logger.info('金数据 dry-run 通过')
            return None

        tab.listen.start(targets='mobile_verifications')
        pkt = None
        try:
            pos = tab.run_js("""
            var es=[].slice.call(document.querySelectorAll('button,a,span,div')).filter(function(e){
              var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
              return r.width>5&&r.height>5&&/获取验证码|发送验证码|获取短信验证码/.test(t)&&t.length<14;});
            if(!es.length)return null;var e=es[es.length-1];var r=e.getBoundingClientRect();
            return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
            """)
            if not pos:
                logger.info(f'金数据第{attempt}次：没找到「获取验证码」')
                continue
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
            pkt = tab.listen.wait(timeout=12)
        except Exception as e:
            logger.info(f'金数据第{attempt}次：点击/监听异常 {type(e).__name__}: {e}')
        finally:
            try:
                tab.listen.stop()
            except Exception:
                pass

        if not pkt:
            logger.info(f'金数据第{attempt}次：没抓到 mobile_verifications 响应')
            time.sleep(2)
            continue
        try:
            body = pkt.response.body
        except Exception:
            body = None
        status = None
        try:
            status = pkt.response.status
        except Exception:
            pass
        logger.info(f'----金数据{mask_phone(phone)}----：status={status} {body}')
        # 201 + cooling_time 才算真发出去
        if isinstance(body, dict) and body.get('cooling_time'):
            return body
        if status == 201:
            return body
        logger.info(f'金数据第{attempt}次：返回不符合成功条件')
        time.sleep(2)
    logger.info('金数据失败：多次尝试没发出去')
    return None


FUNCTIONS = [jisilu, mubu, sole, ncpssd, cjbform, jinshuju, hanyi]
