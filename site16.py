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


FUNCTIONS = [xunjie]
