# boom（本地测试版）

仅用于自有手机号的合规测试。默认 dry-run，只检查页面元素，不发送短信。

安装：pip install -r requirements.txt
检查元素：python main.py --phone 19934565544
真实发送：python main.py --phone 19934565544 --confirm

文件说明：
- common.py   浏览器、日志、结果统计
- sites_01.py 前五个网站函数
- main.py     入口

号码白名单在 common.py 的 ALLOWED_TAIL，改成你自己的后四位。
结果文件 result_时间戳.json 只记手机号后四位，存本地，不上传。
禁止用于他人号码。
