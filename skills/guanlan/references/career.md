# 公开招聘

```bash
guanlan search "公司名 城市 岗位 校园招聘" --limit 80 --trace --json
guanlan map URL --include '/careers/*' --check 招聘 --read-top 2 --format json
guanlan read URL --question "工作地点 截止日期 任职条件" --format json
```

以企业招聘官网和正式通知为准。校招、社招、外包、实习要分开。标明发布日期、投递截止、岗位编号、地点、级别及招聘主体，检查是否已关闭。招聘平台与过期转载仅作线索。薪酬标注币种、周期、固定部分与浮动条件。不得抓取私人履历、登录态通讯录或主动投递。
