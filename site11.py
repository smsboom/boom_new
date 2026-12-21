# -*- coding: utf-8 -*-
"""site11.py：站点 101-110（原 input.py 的 a11~j11）。

复用 site10 的通用件：
  `_find / _click / _fill / _send_any / _wait_pkt / _ocr_img / _img_bytes_by_canvas`
  以及 captcha.py 的 `solve_slider`（img 背景 + 竖条滑块）。
图形验证码统一走「取图（canvas bytes）→ ddddocr → 填入 → 点发送 → 监听响应 → 失败刷新重试」，
滑块视频点复用 `_aliyun_slider` / `_drag_knob` / `solve_slider`。
"""
import base64
import time

from common import logger, mask_phone
from site10 import (_find, _click, _js, _fill, _send_any, _wait_pkt,
                    _ocr_img, _img_bytes_by_canvas)

WONDERSHARE_AGREE = '.protocal-checkbox'      # 亿图/万兴 auth iframe 里的协议勾选框


def _shot(tab, name):
    """临时截图（只用于本地排查，默认不调用）。"""
    try:
        tab.get_screenshot(path='.', name=name)
    except Exception:
        pass


def _img_bytes_by_el(el):
    """元素截图兜底（canvas 取不到图时用；返回 bytes，不落盘）。"""
    if not el:
        return b''
    for kw in ({'as_bytes': 'png'}, {'as_bytes': True}):
        try:
            b = el.get_screenshot(**kw)
            if isinstance(b, (bytes, bytearray)) and b:
                return bytes(b)
        except Exception:
            continue
    return b''


def _send_by_click(tab, site, phone, keywords, btn, timeout=12, body_has=None):
    return _send_any(tab, site, phone, keywords, btn, timeout=timeout, body_has=body_has)


def _click_word_points(img_bytes, words):
    """点选式文字验证码：ddddocr detection 检出字框 + classification 逐框识别，
    按提示词顺序返回每个字在原图上的中心坐标 (cx, cy)。

    AJ-Captcha（如 hhax）的字是彩色变形艺术字，classification 对个别字会误识
    （如「争」→「家/亲」），用「精确匹配优先 + 剩余候选按序补齐」兜底；
    识别为 * / 空 / 装饰字（花、logo）的框会被排除。返回 None 表示定位不全。
    """
    try:
        import cv2
        import numpy as np
        import ddddocr
    except Exception as ex:
        logger.info(f'点选文字定位失败：缺少依赖 {ex}')
        return None
    try:
        det = ddddocr.DdddOcr(det=True, show_ad=False)
        ocr = ddddocr.DdddOcr(show_ad=False)
        boxes = det.detection(img_bytes)
        img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), 1)
        if img is None or not boxes:
            return None
    except Exception as ex:
        logger.info(f'点选文字定位失败：{ex}')
        return None

    cands = []
    for x1, y1, x2, y2 in boxes:
        pad = 4
        crop = img[max(0, int(y1)-pad):int(y2)+pad, max(0, int(x1)-pad):int(x2)+pad]
        try:
            _, buf = cv2.imencode('.png', crop)
            ch = ocr.classification(buf.tobytes()) or ''
        except Exception:
            ch = ''
        cands.append({'ch': ch, 'cx': (x1+x2)/2.0, 'cy': (y1+y2)/2.0})

    targets, used = {}, set()
    for w in words:
        hit = next((i for i, c in enumerate(cands) if c['ch'] == w and i not in used), None)
        if hit is not None:
            targets[w], _ = cands[hit], used.add(hit)
    # 未精确匹配的字：从剩余「像字」的候选里按序补
    junk = ('*', '', '几', '花')
    leftover = [i for i, c in enumerate(cands)
                if i not in used and c['ch'] not in junk]
    for w in words:
        if w not in targets and leftover:
            i = leftover.pop(0)
            targets[w], _ = cands[i], used.add(i)
    if len(targets) < len(words):
        logger.info(f'点选文字定位不全：目标{words}，识别' +
                    str([c['ch'] for c in cands]))
        return None
    logger.info(f'点选文字定位：' +
                str({w: (round(c['cx']), round(c['cy'])) for w, c in targets.items()}))
    return [targets[w] for w in words]


# ---------------------------------------------------------------- 101
def wanxing2(tab, browser, phone, dry_run=True):
    """101 万兴科技（原 a11）：`accounts.wondershare.cn/web/login_cn` 账号中心，
    与 site04 的 `wanxing` 是同一个页面同一套链路（验证码登录 + 腾讯防水墙无感 + 
    `api/v3/mobile/captcha`），直接复用已跑通的实现。"""
    from site04 import wanxing
    return wanxing(tab, browser, phone, dry_run)


# ---------------------------------------------------------------- 102
def edraw(tab, browser, phone, dry_run=True):
    """102 亿图脑图（2026-12-21 实测）：直接开万兴 SSO 登录页
    https://account.edrawsoft.cn/auth.html

    链路：切「手机验证」tab（`.el-tabs__item`）→ 填 `input[placeholder="请输入手机号码"]`
    → 勾 `img.protocal-checkbox`（不勾按钮不响应）→ 点 `span.el-input__suffix`「获取验证码」
    → `GET goapi.edrawsoft.cn/api/user/ws/mobile-captcha/send?mobile=…&captcha_type=8`
    → `{'status': 'success', 'msg': '', 'data': {}}`，按钮转「55s后重新获取」。

    比老链路（mindmaster 首页 -> #loginBtn -> iframe）少一层 iframe，选择器和点击都在主文档，
    不容易因为 iframe 里 span 不响应真实点击而丢包。
    """
    def center(js):
        return tab.run_js(f"var e={js};if(!e)return null;var r=e.getBoundingClientRect();"
                          "if(r.width<2||r.height<2)return null;"
                          "return [r.x+r.width/2,r.y+r.height/2];")

    tab.get('https://account.edrawsoft.cn/auth.html', timeout=40)
    time.sleep(5)
    pos = None
    for _ in range(12):
        pos = center("[...document.querySelectorAll('.el-tabs__item')]"
                     ".filter(function(e){return (e.innerText||'').trim()==='手机验证';})[0]")
        if pos:
            break
        time.sleep(1)
    if not pos:
        logger.info('亿图失败：登录页没出现「手机验证」tab'); return None
    tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
    time.sleep(2.5)
    tel = _find(tab, 'css=input[placeholder="请输入手机号码"]',
                'css=input[placeholder*="手机号码"]', timeout=8)
    if not tel:
        logger.info('亿图失败：未找到手机号输入框'); return None
    try:
        tel.input(phone)
    except Exception:
        _fill(tel, phone)
    time.sleep(0.5)
    cb = center("document.querySelector('img.protocal-checkbox')")
    if cb:
        tab.actions.move_to((int(cb[0]), int(cb[1]))).click()
        time.sleep(0.8)
    if dry_run:
        logger.info('亿图 dry-run 通过'); return None
    for attempt in range(1, 4):
        gp = center("document.querySelector('span.el-input__suffix')")
        if not gp:
            logger.info(f'亿图第{attempt}次：未找到「获取验证码」'); return None
        tab.listen.start(targets='mobile-captcha/send')
        body = None
        try:
            tab.actions.move_to((int(gp[0]), int(gp[1]))).click()
            end = time.time() + 8
            while time.time() < end:
                p = tab.listen.wait(timeout=0.5)
                if not p:
                    continue
                try:
                    body = p.response.body
                except Exception:
                    body = None
                break
        except Exception as ex:
            logger.info(f'亿图第{attempt}次：点击异常 {type(ex).__name__}: {ex}')
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if body is not None:
            logger.info(f'----亿图{mask_phone(phone)}----：{str(body)[:200]}')
            if 'success' in str(body) or "status': 'ok'" in str(body):
                return body
        # 兜底：按钮进入倒计时也算受理
        try:
            tip = str(tab.run_js(
                "var s=document.body.innerText||'';"
                "var m=s.match(/\\d+\\s*s?后重新获取/);return m?m[0]:'';"))
        except Exception:
            tip = ''
        if '后重新获取' in tip:
            logger.info(f'亿图：未抓到包，但按钮已倒计时（{tip}），按已受理处理')
            return {'raw_code': 0, 'msg': '已进入倒计时'}
        time.sleep(1.5)
    logger.info('亿图失败：未拿到响应')
    return None


# ---------------------------------------------------------------- 103
def cmdi(tab, browser, phone, dry_run=True):
    """103 中国医疗器械信息网（原 c11）：注册页 `#mobile` + `span.hqyzm`「获取验证码」
    -> `sendVerifyCode()` -> `/sms/getCode.do`。
    原脚本只填手机号就点，实际站点要求先填完用户名/密码/确认密码/单位名称并勾注册声明，
    否则按钮直接进倒计时但发不出请求（页面变成「57重新获取」）。
    这里补齐必填项再点，并保留倒计时兜底判定。"""
    tab.get('https://www.cmdi.org.cn/cmdi/registerMember/toRegister.do', timeout=35)
    time.sleep(3)
    tab.set.auto_handle_alert(accept=True)
    try:
        tab.run_js("""
var set=function(sel,val){var e=document.querySelector(sel); if(!e) return;
  e.focus(); e.value=val;
  e.dispatchEvent(new Event('input',{bubbles:true}));
  e.dispatchEvent(new Event('change',{bubbles:true}));};
set('#username','testuser2026');
set('#password','Abcd1234!');
set('#ensurePassword','Abcd1234!');
set('#workname','测试单位');
var c=document.querySelector('#disclaimer'); if(c&&!c.checked) c.click();
""")
    except Exception:
        pass
    tel = _find(tab, '#mobile', timeout=8)
    if not tel:
        logger.info('医疗器械失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, 'span.hqyzm', 'css=#memberForm > ul > li.yxyzm > span.hqyzm', timeout=6)
    if dry_run:
        logger.info('医疗器械 dry-run 通过'); return None
    if not btn:
        logger.info('医疗器械失败：未找到获取验证码按钮'); return None

    tab.listen.start()
    _js(btn)
    body = _wait_pkt(tab, '医疗器械', ['sms/getCode', 'getCode'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        # 兜底：按钮变「N秒重新获取」说明站点已受理发码
        txt = ''
        try:
            txt = str(tab.run_js("var e=document.querySelector('span.hqyzm'); return e? e.textContent : ''"))
        except Exception:
            pass
        if '重新获取' in txt:
            logger.info(f'医疗器械：未抓到包，但按钮已进入倒计时（{txt.strip()}），按已受理处理')
            return {'raw_code': 0, 'msg': '已进入倒计时'}
        logger.info('医疗器械失败：未拿到响应'); return None
    return body


# ---------------------------------------------------------------- 104
def hepdxs(tab, browser, phone, dry_run=True):
    """104 中国大学生在线（2026-12-21 实测）：https://dxs-new.u2.hep.com.cn/login

    链路：登录页（Authing 门户）→ 右下角「立即注册」`span.go-to-register`
    → 注册页切「短信验证码」tab → `#emailRegister_identify` 手机号
    → 图形验证码（`img.g2-base-imagepro`，150×50 RGBA，字母+数字 4 位）
    → 填 `#emailRegister_captchaCode` → 点「发送验证码」
    → `POST /api/v2/sms/send {phone, scene:'register', captchaCode}` → `{'code':200,'message':'发送成功'}`。

    要点：
    - 页面是 Authing SPA，`document.body.innerText` 长时间是「Loading」，
      但 DOM 已经有 `.go-to-register`，所以按选择器等而不是等文字；
    - 图形码是 RGBA PNG，直接喂 ddddocr 会把透明区域算成黑色噪声，
      要先合成到白底；再叠「开运算去噪点 / Otsu 二值化 / 2 倍放大」多形态投票；
    - 码错了服务端只回「验证码错误」，这时点码上的「看不清？换一张」重来。
    """
    import base64
    import io as _io
    try:
        import cv2
        import ddddocr
        import numpy as np
        from PIL import Image
    except Exception as ex:
        logger.info(f'大学生在线失败：缺少 OCR 依赖 {ex}'); return None

    JS_IMG = r"""const s=arguments[0];return new Promise(res=>{const i=new Image();
i.onload=()=>{try{const c=document.createElement('canvas');c.width=i.width;c.height=i.height;
c.getContext('2d').drawImage(i,0,0);res(c.toDataURL('image/png').split(',')[1]);}
catch(e){res('')}};i.onerror=()=>res('');i.src=s;});"""

    def safe_js(js, default=None, tries=4):
        """注册/登录之间会真的跳一次页面，元素句柄会失效（ContextLostError），
        这里吞掉刷新类异常重试。"""
        for _ in range(tries):
            try:
                return tab.run_js(js)
            except Exception:
                try:
                    tab.wait.doc_loaded(timeout=8)
                except Exception:
                    pass
                time.sleep(1.2)
        return default

    def center(js):
        return safe_js(f"var e={js};if(!e)return null;var r=e.getBoundingClientRect();"
                       "if(r.width<2||r.height<2)return null;"
                       "return [r.x+r.width/2,r.y+r.height/2];")

    def read_captcha():
        src = tab.run_js("var e=document.querySelector('img.g2-base-imagepro');"
                         "return e?e.src:null;")
        if not src:
            return ''
        b64 = tab.run_js(JS_IMG, src)
        if not b64:
            return ''
        raw = base64.b64decode(b64)
        try:
            im = Image.open(_io.BytesIO(raw)).convert('RGBA')
            flat = Image.alpha_composite(
                Image.new('RGBA', im.size, (255, 255, 255, 255)), im).convert('L')
        except Exception:
            return ''
        arr = np.array(flat)
        variants = []
        buf = _io.BytesIO()
        flat.save(buf, format='PNG')
        variants.append(buf.getvalue())
        try:
            op = cv2.morphologyEx(arr, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
            _, th = cv2.threshold(op, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            buf = _io.BytesIO()
            Image.fromarray(th).save(buf, format='PNG')
            variants.append(buf.getvalue())
            big = cv2.resize(op, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            buf = _io.BytesIO()
            Image.fromarray(big).save(buf, format='PNG')
            variants.append(buf.getvalue())
        except Exception:
            pass
        try:
            o = ddddocr.DdddOcr(show_ad=False)
        except Exception:
            return ''
        votes = {}
        for v in variants:
            try:
                r = o.classification(v)
            except Exception:
                continue
            r = (r or '').strip() if isinstance(r, str) else str(r)
            r = ''.join(ch for ch in r if ch.isalnum())
            if 3 <= len(r) <= 5:
                votes[r] = votes.get(r, 0) + 1
        if not votes:
            return ''
        return sorted(votes.items(), key=lambda kv: -kv[1])[0][0]

    # 每次尝试都重新开页面：验证码是一次性的，失败后站点会重建组件，
    # 句柄失效 + 图没刷新会把「换一张」拖成几十秒（实测 8 次尝试跑了 287s）。
    for attempt in range(1, 7):
        tab.get('https://dxs-new.u2.hep.com.cn/login', timeout=40)
        pos = None
        for _ in range(25):
            time.sleep(1)
            pos = center("document.querySelector('.go-to-register')")
            if pos:
                break
        if not pos:
            logger.info(f'大学生在线第{attempt}次：登录页没渲染出「立即注册」')
            continue
        try:
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
        except Exception:
            safe_js("var e=document.querySelector('.go-to-register');if(e)e.click();")
        p2 = None
        for _ in range(20):
            time.sleep(1)
            p2 = center("[...document.querySelectorAll('.authing-ant-tabs-tab-btn')]"
                        ".filter(function(e){return (e.innerText||'').trim()==='短信验证码';})[0]")
            if p2:
                break
        if not p2:
            logger.info(f'大学生在线第{attempt}次：注册页没出现「短信验证码」tab')
            continue
        try:
            tab.actions.move_to((int(p2[0]), int(p2[1]))).click()
        except Exception:
            safe_js("var es=[...document.querySelectorAll('.authing-ant-tabs-tab-btn')]"
                    ".filter(function(e){return (e.innerText||'').trim()==='短信验证码';});"
                    "if(es.length)es[0].click();")
        time.sleep(2.5)
        tel = _find(tab, '#emailRegister_identify', timeout=8)
        cap = _find(tab, '#emailRegister_captchaCode', timeout=6)
        if not (tel and cap):
            logger.info(f'大学生在线第{attempt}次：短信注册表单元素不全'); continue
        try:
            tel.input(phone)
        except Exception:
            _fill(tel, phone)
        if dry_run:
            logger.info('大学生在线 dry-run 通过'); return None
        code = read_captcha()
        if not code:
            logger.info(f'大学生在线第{attempt}次：图形码没读出来'); continue
        try:
            cap.input(code)          # Authing 是 React 受控表单，必须走真实输入事件
        except Exception:
            _fill(cap, code)
        logger.info(f'大学生在线第{attempt}次：图形码 {code}')
        send = center("[...document.querySelectorAll('button,div,span')]"
                      ".filter(function(e){return (e.innerText||'').trim()==='发送验证码'"
                      " && e.getBoundingClientRect().width>0;})[0]")
        if not send:
            logger.info(f'大学生在线第{attempt}次：未找到「发送验证码」'); continue
        tab.listen.start(targets='/api/v2/sms/send')
        body = None
        try:
            tab.actions.move_to((int(send[0]), int(send[1]))).click()
            end = time.time() + 6
            while time.time() < end:
                p = tab.listen.wait(timeout=0.5)
                if not p:
                    continue
                try:
                    body = p.response.body
                except Exception:
                    body = None
                break
        except Exception as ex:
            logger.info(f'大学生在线第{attempt}次：点击异常 {type(ex).__name__}: {ex}')
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if body is not None:
            s = str(body)
            logger.info(f'----大学生在线{mask_phone(phone)}----：{s[:200]}')
            if "'code': 200" in s or '"code":200' in s.replace(' ', ''):
                return body
        time.sleep(1)
    logger.info('大学生在线失败：图形码多次重试未通过'); return None


# ---------------------------------------------------------------- 105
def yonghong(tab, browser, phone, dry_run=True):
    """105 永洪社区（原 e11）：Discuz 注册页 `#phone_reg` -> 点 `#sendseccoderegbtn > a`
    -> 站点先弹「图片验证码」（`img#image_verify_code` = image_verify_code.php，
    输入框 `#verify_code`）-> OCR 填入 -> 再点一次 -> `/sendseccode`。"""
    tab.get('https://club.yonghongtech.com/member.php?mod=register', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#phone_reg', timeout=8)
    if not tel:
        logger.info('永洪失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, 'css=#sendseccoderegbtn > a', 'css=#sendseccoderegbtn', timeout=6)
    if dry_run:
        logger.info('永洪 dry-run 通过'); return None
    if not btn:
        logger.info('永洪失败：未找到发送短信验证码按钮'); return None

    body = None
    for attempt in range(1, 5):
        # 第一次点击会请求图片验证码，之后每次都刷新
        _js(btn)
        time.sleep(2)
        img_el = _find(tab, 'css=#image_verify_code', timeout=4)
        if not img_el:
            body = _wait_pkt(tab, '永洪', ['sendseccode'], timeout=8)
            if body:
                return body
            logger.info(f'永洪第{attempt}次：既无图片验证码也无响应'); continue
        img = _img_bytes_by_canvas(tab, "document.querySelector('#image_verify_code')")
        code = _ocr_img(img)
        logger.info(f'永洪图片码第{attempt}次 OCR：{code!r}')
        if not code:
            continue
        inp = _find(tab, '#verify_code', timeout=3)
        if not inp:
            logger.info('永洪失败：未找到图片验证码输入框'); return None
        _fill(inp, code)
        tab.listen.start()
        _js(btn)
        body = _wait_pkt(tab, '永洪', ['sendseccode'], timeout=10)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body:
            return body
        # 刷新图片重试
        try:
            tab.run_js("var e=document.querySelector('#image_verify_code'); if(e){ e.src='/image_verify_code.php?'+Math.random(); }")
        except Exception:
            pass
        time.sleep(1)
    return body


# ---------------------------------------------------------------- 106
def sangfor(tab, browser, phone, dry_run=True):
    """106 深信服合作伙伴门户（原 f11）：注册页比原脚本多了「图形验证码」，
    要按顺序：填手机号 -> 取 89×30 的 blob 图（canvas 取 bytes）-> OCR -> 填图形验证码
    -> 点「获取验证码」-> `/sendMobileCaptchaRegister`。"""
    tab.get('https://prm.sangfor.com/register', timeout=35)
    time.sleep(5)
    tel = _find(tab, 'tag:input@placeholder=请输入手机号', timeout=10)
    if not tel:
        logger.info('深信服失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    time.sleep(0.5)
    btn = None
    for b in tab.eles('css=button.auto-btn'):
        if '获取验证码' in (b.text or ''):
            btn = b
            break
    if btn is None:
        btn = _find(tab, 'text=获取验证码', timeout=5)
    if dry_run:
        logger.info('深信服 dry-run 通过'); return None
    if not btn:
        logger.info('深信服失败：未找到获取验证码按钮'); return None

    body = None
    for attempt in range(1, 6):
        img_js = """
(function(){
  var items=document.querySelectorAll('.el-form-item');
  for (var i=0;i<items.length;i++){
    if ((items[i].innerText||'').indexOf('图形验证码') >= 0){
      var im = items[i].querySelector('img');
      if (im) return im;
    }
  }
  var all=[].slice.call(document.querySelectorAll('img')).filter(function(e){return (e.src||'').indexOf('blob:')===0;});
  return all.length ? all[0] : null;
})()
"""
        img = _img_bytes_by_canvas(tab, img_js)
        if not img:
            # 图片是 blob: URL，canvas 有时拿不到（未 load 完），退化为元素截图 bytes
            img_el = _find(tab, 'css=[data-v-74af8ea3] > img', 'css=img[src^="blob:"]', timeout=3)
            img = _img_bytes_by_el(img_el)
        code = _ocr_img(img)
        logger.info(f'深信服图形码第{attempt}次 OCR：{code!r}')
        if code:
            inp = _find(tab, 'css=input[maxlength="4"]', timeout=3)
            if inp:
                try:
                    inp.clear()
                except Exception:
                    pass
                _fill(inp, code)
        tab.listen.start()
        _js(btn)
        body = _wait_pkt(tab, '深信服', ['sendMobileCaptchaRegister', 'MobileCaptcha'], timeout=10)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body:
            return body
        time.sleep(1)
    return body


# ---------------------------------------------------------------- 107
def modao(tab, browser, phone, dry_run=True):
    """107 墨刀（原 g11）：首页登录/注册链接都指向 `modao.cc/embed/auth_box?type=signup`，
    默认是微信扫码；要再点「其他登录方式」里的手机图标 `div.login-way-icon.tel`
    才出「验证码登录」表单（`input[placeholder=请输入手机号/邮箱]` + 获取验证码 `.get-code-text`），
    发码接口 `/sendCaptcha`。"""
    tab.get('https://modao.cc/signup', timeout=35)
    time.sleep(5)
    if 'auth_box' not in tab.url:
        _find(tab, 'a.modao-navbar-btnregister', timeout=3) and _js(
            tab.ele('css=a.modao-navbar-btnregister'))
        time.sleep(3)
    # 切到手机登录
    try:
        tab.run_js("""
var e=document.querySelector('div.login-way-icon.tel');
if(e){ if(e.click) e.click(); else e.dispatchEvent(new MouseEvent('click',{bubbles:true})); }
""")
    except Exception:
        pass
    time.sleep(2)
    tel = _find(tab, 'tag:input@placeholder=请输入手机号/邮箱', 'css=div.entry-input.emailPhone > input', timeout=8)
    if not tel:
        logger.info('墨刀失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    time.sleep(0.5)
    # 勾「我已阅读并同意 使用协议 及 隐私政策」
    try:
        tab.run_js("""
var c=document.querySelector('#auth-box input[type=checkbox]');
if(c && !c.checked){ var lb=c.closest('label') || c.parentElement; if(lb) lb.click(); }
""")
    except Exception:
        pass
    time.sleep(0.5)
    btn = _find(tab, 'css=button.get-code-text', 'css=.entry-input.verifyCode button', 'text=获取验证码', timeout=6)
    if dry_run:
        logger.info('墨刀 dry-run 通过'); return None
    if not btn:
        logger.info('墨刀失败：未找到获取验证码按钮'); return None
    return _send_by_click(tab, '墨刀', phone, ['sendCaptcha'], btn, timeout=14)


# ---------------------------------------------------------------- 108
def doudou2(tab, browser, phone, dry_run=True):
    """108 逗逗游戏伙伴（原 h11）：`doudou.fun` 已改成纯下载落地页（移动端布局，
    只有 首页/下载），页面里没有任何登录/注册入口，原 `#__nuxt ... header-right` 与
    `send_phone_verification_code` 接口都已不存在，无法发码，保留结构并说明。"""
    tab.get('https://www.doudou.fun/', timeout=35)
    time.sleep(3)
    has_login = False
    try:
        has_login = bool(tab.run_js("""
var hit=false;
document.querySelectorAll('a,span,div,button').forEach(function(e){
  var t=(e.textContent||'').trim(); var r=e.getBoundingClientRect();
  if(r.width>0 && r.height>0 && (t==='登录' || t==='登录/注册' || t==='注册')) hit=true;
});
return hit;
"""))
    except Exception:
        pass
    if not has_login:
        logger.info('逗逗游戏失败：站点已改为纯下载落地页，无登录/注册入口，'
                    '原 send_phone_verification_code 接口亦不存在，跳过')
        return None
    logger.info('逗逗游戏失败：找到登录入口但流程已变更，未适配')
    return None


# ---------------------------------------------------------------- 109
def yuewen(tab, browser, phone, dry_run=True):
    logger.info('yuewen已跳过：站点失效/无入口，直接返回失败'); return None
    """109 阶跃星辰 / 跃文（原 i11）：`https://yuewen.cn/chats/new` 现在 TLS 证书已过期
    （Chrome 报 `NET::ERR_CERT_DATE_INVALID`），无头浏览器直接停在证书警告页，
    拿不到登录弹窗，无法发码。保留结构并说明原因。"""
    tab.get('https://yuewen.cn/chats/new', timeout=35)
    time.sleep(3)
    title = ''
    try:
        title = tab.title or ''
    except Exception:
        pass
    if '隐私设置错误' in title or '不是私密连接' in title:
        logger.info(f'阶跃失败：站点证书过期（{title}），浏览器停在证书警告页，无法进入登录流程')
        return None
    tel = _find(tab, 'text=请登录', timeout=3)
    if tel and not dry_run:
        _click(tel)
        time.sleep(2)
        body = _send_by_click(tab, '阶跃', phone, ['SendVerifyCode'], None, timeout=10)
        return body
    logger.info(f'阶跃失败：未找到登录入口（title={title}）')
    return None


# ---------------------------------------------------------------- 110
def hhax(tab, browser, phone, dry_run=True):
    """110 韩红爱心慈善基金会（原 j11）：`/user/reg` 组件化表单
    `input[placeholder=请输入手机号]` + `button.verificationCode`。
    点「获取验证码」先弹 **AJ-Captcha 点选式文字验证**（「请依次点击【x,y,z】」），
    用 ddddocr detection + classification 识别字框坐标 -> 真实鼠标依次点选 ->
    `captcha/check` 通过后再点一次按钮 -> `GET /login/smscode` 真正发码。"""
    import base64 as _b64
    import re as _re

    tab.get('https://www.hhax.org/user/reg', timeout=35)
    time.sleep(4)
    tel = _find(tab, 'tag:input@placeholder=请输入手机号', '#phone2', timeout=8)
    if not tel:
        logger.info('韩红失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    try:
        tab.run_js("var e=document.querySelector('.el-checkbox__label'); if(e) e.click();")
    except Exception:
        pass
    btn = _find(tab, 'css=button.verificationCode', '#sendSmsBtn', timeout=6)
    if dry_run:
        logger.info('韩红 dry-run 通过'); return None
    if not btn:
        logger.info('韩红失败：未找到获取验证码按钮'); return None

    STATIC = ('.js', '.css', '.png', '.jpg', '.svg', '.woff', '.ico', 'data:image')
    def _next_pkt(deadline, keys):
        """全量监听下按 URL 关键字等包，返回 (url, body)；过滤静态资源包。"""
        while time.time() < deadline:
            try:
                p = tab.listen.wait(timeout=2)
            except Exception:
                continue
            if not p:
                continue
            u = p.url or ''
            if any(x in u.lower() for x in STATIC):
                continue
            if not any(k in u for k in keys):
                continue
            try:
                body = p.response.body if p.response else None
            except Exception:
                body = None
            return u, body
        return None, None

    sms_body = None
    for attempt in range(1, 5):
        tab.listen.start()
        try:
            _js(btn)
        except Exception:
            try:
                btn.click(by_js=True)
            except Exception:
                pass
        deadline = time.time() + 9
        hit = False
        while time.time() < deadline:
            u, body = _next_pkt(deadline, ['captcha/get', 'smscode'])
            if u is None or body is None:
                break
            if 'smscode' in u:
                sms_body = body
                hit = True
                break
            if 'captcha/get' in u:
                rd = body.get('repData') if isinstance(body, dict) else None
                if not rd:
                    continue
                img64 = rd.get('originalImageBase64') or ''
                if ',' in img64:
                    img64 = img64.split(',', 1)[1]
                try:
                    img_bytes = _b64.b64decode(img64)
                except Exception:
                    continue
                # 提示词优先用页面文字（更贴近用户所见），兜底用 wordList
                tip = ''
                try:
                    tip = str(tab.run_js(
                        "var s=document.body.innerText||'';"
                        "var m=s.match(/请依次点击[^\\n]{0,30}/);return m?m[0]:'';") or '')
                except Exception:
                    pass
                words = _re.findall(r'[\u4e00-\u9fa5]', tip.split('【')[-1]) if '【' in tip else []
                if not words:
                    words = list(rd.get('wordList') or [])
                if not words:
                    logger.info(f'韩红失败：第{attempt}次未取到提示词'); break
                pts = _click_word_points(img_bytes, words)
                if not pts:
                    break
                panel = _find(tab, 'css=.verify-img-panel', timeout=4)
                if not panel:
                    logger.info('韩红失败：未找到点选图面板'); break
                import cv2 as _cv2
                import numpy as _np
                im = _cv2.imdecode(_np.frombuffer(img_bytes, _np.uint8), 1)
                # 用元素相对偏移点击：move_to(元素, offset_x, offset_y) 内部会 scroll.to_see
                # 并把页面坐标正确转视口坐标；传绝对 tuple 在云端滚动时会点偏。
                pw = panel.rect.size[0] if panel.rect else 330
                ph = panel.rect.size[1] if panel.rect else 155
                sx, sy = pw / float(im.shape[1]), ph / float(im.shape[0])
                for p in pts:
                    ox, oy = p['cx']*sx, p['cy']*sy
                    tab.actions.move_to(panel, offset_x=ox, offset_y=oy).click()
                    time.sleep(0.35)
                # 等 check 结果
                u2, body2 = _next_pkt(time.time() + 8, ['captcha/check'])
                if body2 is None:
                    logger.info(f'韩红第{attempt}次未抓到验证结果'); break
                rep = str(body2)
                if "'0000'" not in rep and '"0000"' not in rep:
                    logger.info(f'韩红第{attempt}次点选验证失败'); break
                logger.info(f'韩红第{attempt}次点选验证通过，再次点获取验证码')
                # 验证通过后再点一次按钮触发真正发码
                try:
                    btn2 = _find(tab, 'css=button.verificationCode', '#sendSmsBtn', timeout=5)
                    if btn2:
                        _js(btn2)
                except Exception:
                    pass
                u3, body3 = _next_pkt(time.time() + 9, ['smscode'])
                if body3 is not None:
                    sms_body = body3
                    hit = True
                break
        try:
            tab.listen.stop()
        except Exception:
            pass
        if hit:
            break
        time.sleep(1)
        # 验证码错误时刷新图再试
        try:
            tab.run_js("var e=document.querySelector('.verify-refresh');if(e)e.click();")
        except Exception:
            pass

    if sms_body is None:
        logger.info('韩红失败：未抓到发码响应')
        return None
    s = str(sms_body)
    # 成功看响应内容：失败词优先，成功需 code:0 / success / repCode:0000
    fail = ('频繁', '失败', '错误', '参数', '验证码', 'code:-1', 'code":-1',
            'code":-2', 'repCode":', 'false')
    if any(x in s for x in fail) and not any(x in s for x in ('code:0', 'code":0', 'success":true', 'repCode":0000')):
        logger.info(f'韩红失败：{s[:160]}')
        return None
    return sms_body
