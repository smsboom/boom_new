import argparse
from common import safe_execute, save_results
from sites_01 import aliyun, baidu, fenghuang, ltyp, tyyp

TASKS = [aliyun, baidu, fenghuang, ltyp, tyyp]

def main():
    ap = argparse.ArgumentParser(description='仅用于自有号码的合规测试')
    ap.add_argument('--phone', required=True)
    ap.add_argument('--confirm', action='store_true', help='真实发送，默认只检查元素')
    ap.add_argument('--dry-run', action='store_true', help='只检查元素，不发送')
    args = ap.parse_args()

    dry = args.dry_run or not args.confirm
    results = [safe_execute(fn, args.phone, dry_run=dry) for fn in TASKS]
    path = save_results(results, args.phone)
    print(f'结果文件：{path}')

if __name__ == '__&#8203;main__':
    main()
