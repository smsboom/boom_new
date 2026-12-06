import os
import argparse
from common import safe_execute, save_results
from site01 import aliyun, baidu, fenghuang, ltyp, tyyp, xhs, xueqiu, juliang, tuxi, shuidichou

TASKS = [aliyun, baidu, fenghuang, ltyp, tyyp, xhs, xueqiu, juliang, tuxi, shuidichou]

def main():
    ap = argparse.ArgumentParser(description='自有号码测试')
    ap.add_argument('phone', nargs='?', help='手机号，对应 workflow 传入的位置参数')
    ap.add_argument('--confirm', action='store_true', help='真实发送')
    ap.add_argument('--dry-run', action='store_true', help='只检查元素，不发送')
    args = ap.parse_args()

    if not args.phone:
        ap.error('缺少手机号')

    confirmed = args.confirm or os.environ.get('GITHUB_ACTIONS') == 'true'
    dry = args.dry_run or not confirmed

    print('=' * 60)
    print(f'手机号：****{args.phone[-4:]}   模式：{"真实发送" if not dry else "只检查元素"}')
    print('=' * 60)

    results = [safe_execute(fn, args.phone, dry_run=dry) for fn in TASKS]
    path = save_results(results, args.phone)

    # 直接把结果文件内容打到控制台，不用下载 artifact 也能看到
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
