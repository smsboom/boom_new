import os
import argparse
from datetime import datetime
from common import safe_execute, save_results, update_readme_success_rate
from site01 import aliyun, baidu, fenghuang, ltyp, tyyp, xhs, xueqiu, juliang, tuxi, shuidichou
from site02 import doubao, kye, webcsdn, huoshanyq, juren, kzxy, mita, nfby, ydyp, yiche
from site03 import leyuan233, qyiliao, lmt, sd, sftc, wyyyx, wjs, ycy, yun88, znz
from site04 import aippt, aihaoji, wanxing, jiuyou, youtang, dmxm, sina, hikvision, wysz, amishow
from site05 import acfun, latexlive, baoyueai, cotticoffee, qingtu, flowus, pic49, ibiling, doudou, wenxiaobai
from site06 import jiuma, dcbbs, talkfun, eventwang, paikev, ppt001, pdfjm, meike, souyun, sdoc
from site07 import yiihuu, kaola, heimaohui, c3yun, jcloud, bemfa, youyan3d, qgyyzs, zuiyouliao, cttamsc
from site08 import renrendoc, gapc, fanli, lifevc, qyer, haier, abiz, guhai, todesk, zol
from site09 import onezh, sony, alo7, hstong, ibaotu, moyan, mockplus, madmen, feemoo, sspai
from site10 import cnki, idcyq, jfbym, onezhlogin, jsdesign, jlc, elecfans, niaogebiji, tuanjie, zcool
from site11 import (wanxing2, edraw, cmdi, hepdxs, yonghong,
                    sangfor, modao, doudou2, yuewen, hhax)
from site12 import (ccf, ysw, yunshu, tjbb, ydl,
                    bacaoo, bce, ziyi, yunda, fila)
from site13 import (wutong58, bookschina, yougou, pinduoduo, kongfz,
                    jiuwo, ahm, xcar, hua, meifeiyi)
from site14 import (aiwengke, kimi, ppword, xmind, yunjibang,
                    jieqinwang, taoxinyun, zhubajie, baichuan, qingting)
from site15 import (businessai, luca, minimax, ms, maopaoya,
                    shangliao, mijiazhi, tongyi, zaomeng, feishu)
from site16 import mathtool

# 按序号排列的完整清单：每 10 个一个文件 site01~site15
SITES = [aliyun, baidu, fenghuang, ltyp, tyyp, xhs, xueqiu, juliang, tuxi, shuidichou,
         doubao, kye, webcsdn, huoshanyq, juren, kzxy, mita, nfby, ydyp, yiche,
         leyuan233, qyiliao, lmt, sd, sftc, wyyyx, wjs, ycy, yun88, znz,
         aippt, aihaoji, wanxing, jiuyou, youtang, dmxm, sina, hikvision, wysz, amishow,
         acfun, latexlive, baoyueai, cotticoffee, qingtu, flowus, pic49, ibiling, doudou, wenxiaobai,
         jiuma, dcbbs, talkfun, eventwang, paikev, ppt001, pdfjm, meike, souyun, sdoc,
         yiihuu, kaola, heimaohui, c3yun, jcloud, bemfa, youyan3d, qgyyzs, zuiyouliao, cttamsc,
         renrendoc, gapc, fanli, lifevc, qyer, haier, abiz, guhai, todesk, zol,
         onezh, sony, alo7, hstong, ibaotu, moyan, mockplus, madmen, feemoo, sspai,
         cnki, idcyq, jfbym, onezhlogin, jsdesign, jlc, elecfans, niaogebiji, tuanjie, zcool,
         wanxing2, edraw, cmdi, hepdxs, yonghong, sangfor, modao, doudou2, yuewen, hhax,
         ccf, ysw, yunshu, tjbb, ydl, bacaoo, bce, ziyi, yunda, fila,
         wutong58, bookschina, yougou, pinduoduo, kongfz, jiuwo, ahm, xcar, hua, meifeiyi,
         aiwengke, kimi, ppword, xmind, yunjibang, jieqinwang, taoxinyun, zhubajie, baichuan, qingting,
         businessai, luca, minimax, ms, maopaoya, shangliao, mijiazhi, tongyi, zaomeng, feishu,
         mathtool]


# 优先组：all 时先跑这些（排后面容易因 IP 信誉/浏览器状态污染失败，
# 单独跑能成功）。只影响 all 的执行顺序，序号和按名选择不变。
PRIORITY = [baichuan, flowus, meike, zol, sony,
            baidu, xueqiu, webcsdn, acfun, jiuma,
            ibaotu, idcyq, edraw, yunshu, mathtool]


def select_tasks(scope):
    """按序号/范围/站点名挑任务。
    - 空 / all           → 全部 130 个
    - '7'                → 第 7 个
    - '11-20'            → 第 11 到 20 个（含两端）
    - 'tyyp'             → 按站点名
    - 'tyyp,baidu'       → 多个，逗号分隔（序号、范围、名字可混用）
    """
    if not scope or not scope.strip() or scope.strip().lower() in ('all', '全部'):
        return PRIORITY + [f for f in SITES if f not in PRIORITY]
    scope = scope.strip()

    # 多个：逗号分隔
    if ',' in scope:
        tasks = []
        for token in scope.split(','):
            tasks.extend(select_tasks(token.strip()))
        seen, out = set(), []
        for t in tasks:                      # 去重且保持顺序
            if t.__name__ not in seen:
                seen.add(t.__name__)
                out.append(t)
        return out

    # 范围：11-20
    if '-' in scope and scope.replace('-', '').isdigit():
        a, b = scope.split('-', 1)
        start, end = int(a), int(b)
        if not (1 <= start <= end <= len(SITES)):
            raise ValueError(f'范围 {scope} 超出 1-{len(SITES)}')
        return SITES[start - 1:end]

    # 单个序号：7
    if scope.isdigit():
        i = int(scope)
        if not (1 <= i <= len(SITES)):
            raise ValueError(f'序号 {scope} 超出 1-{len(SITES)}')
        return [SITES[i - 1]]

    # 站点名：tyyp
    named = [f for f in SITES if f.__name__ == scope]
    if named:
        return named
    raise ValueError(f'无法识别: {scope}（用 all / 序号 / 11-20 / 站点名）')


def main():
    ap = argparse.ArgumentParser(description='自有号码测试')
    ap.add_argument('phone', nargs='?', help='手机号，对应 workflow 传入的位置参数')
    ap.add_argument('--scope', default='all', help='跑哪些: all / 7 / 11-20 / tyyp / tyyp,baidu')
    ap.add_argument('--list', action='store_true', help='列出所有站点及序号后退出')
    ap.add_argument('--confirm', action='store_true', help='真实发送')
    ap.add_argument('--dry-run', action='store_true', help='只检查元素，不发送')
    args = ap.parse_args()

    # 只看清单，不需要手机号
    if args.list:
        for i, f in enumerate(SITES, 1):
            print(f'{i:2}. {f.__name__}')
        return

    if not args.phone:
        ap.error('缺少手机号')

    try:
        tasks = select_tasks(args.scope)
    except ValueError as e:
        ap.error(str(e))

    confirmed = args.confirm or os.environ.get('GITHUB_ACTIONS') == 'true'
    dry = args.dry_run or not confirmed

    # 在日志写入本次运行的分隔标记，workflow 靠它只回显本次内容
    run_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open('boom.log', 'a', encoding='utf-8') as f:
        f.write(f'\n========== RUN START {run_at} ==========\n')

    print('=' * 60)
    print(f'手机号：****{args.phone[-4:]}   模式：{"真实发送" if not dry else "只检查元素"}')
    print(f'本次运行 {len(tasks)} 个站点：{", ".join(f.__name__ for f in tasks)}')
    print('=' * 60)

    results = [safe_execute(fn, args.phone, dry_run=dry) for fn in tasks]
    path = save_results(results, args.phone)
    # 用最新 result.csv 重算 README 站点清单的「成功率」列，
    # 让 workflow 末尾的 git add -A / commit / push 自动把 README 一起推上去
    if not dry:
        try:
            update_readme_success_rate()
        except Exception as e:
            print(f'README 成功率更新失败（不影响结果）：{e}')

    print('=' * 60)
    print('结果明细：')
    for item in results:
        status = '成功' if item['ok'] else '失败'
        extra = item.get('response') or item.get('error') or ''
        print(f"  [{status}] {item['site']} ({item['elapsed']}s) {str(extra)[:160]}")
    ok = sum(r['ok'] for r in results)
    print(f'合计：{ok}/{len(results)} 成功')
    print(f'结果文件：{path}')
    print('=' * 60)


if __name__ == '__main__':
    main()
