# AcFun 投稿工具
![](https://img.shields.io/badge/pypi-v0.0.1-red) ![](https://img.shields.io/badge/license-GPL%20v3-ff69b4) ![](https://img.shields.io/badge/build-success-brightgreen) ![](https://img.shields.io/badge/Python-3.7-39c5bb)  
基于 Python 的命令行投稿工具

## 安装
```shell
pip install acfun_upload
```
## 使用
```python
from acfun_upload import AcFun
acfun = AcFun()
acfun.login(username="", password="")
acfun.create_douga(...)
```
create_douga 参数  
| 参数 | 注释 | 是否必须 | 类型 |
| :-----| :---- | :----: | :----: |
| file_path | 视频文件路径，建议绝对路径 | 是 | str |
| title | 稿件标题 | 是 | str |
| channel_id | 频道 ID，查看：[频道 ID 汇总](https://gist.github.com/Aruelius/69b60a141d38ce1e1bfcfe1104b98d62) | 是 | int |
| cover | 视频封面图片路径，建议绝对路径 | 是 | str |
| desc | 稿件简介 | 否 | str |
| tags | 稿件标签 | 否 | list |
| creation_type | 创作类型 1:转载 3:原创，默认1 | 是 | int |
| originalLinkUrl | 转载来源 | 否 | str |

## Windows 本地凭据投稿

在当前 Windows 用户的「凭据管理器」中打开「Windows 凭据」并选择「添加普通凭据」。
地址填 `AcFunUpload`，用户名和密码在该窗口录入。修改密码时更新同一条凭据，停用时删除它。

在项目目录执行以下命令会登录并提交稿件。

```powershell
.\.venv\Scripts\python.exe -m acfun_upload "E:\path\video.mkv" --cover "E:\path\cover.jpg" --title "稿件标题" --channel-id 207 --description "简介" --tag "歌切" --tag "翻唱" --creation-type 1 --source-url "https://live.acfun.cn/live/123"
```

命令需要在保存凭据的 Windows 用户下运行。同一用户下有权限访问凭据管理器的其他程序也可以读取这条普通凭据。

## 分 P 投稿

同一稿件的多个视频按 P1、P2 的顺序重复传入 `--part 文件路径 分P标题`。稿件共用标题、简介、封面、分区和标签，提交成功后返回一个 AC 号。

```powershell
.\.venv\Scripts\python.exe -m acfun_upload --part "E:\path\first.mkv" "第一首" --part "E:\path\second.mkv" "第二首" --cover "E:\path\cover.jpg" --title "两首直播歌切" --channel-id 207 --description "直播翻唱选段" --tag "歌切"
```

Python 可调用 `create_multipart_douga(parts, ...)`，其中 `parts` 是按顺序排列的 `(文件路径, 分 P 标题)`。用已创建的分 P 视频 ID 继续提交时，调用 `submit_multipart_douga(parts, ...)`，传入 `(视频 ID, 分 P 标题)`。可用 `upload_video(path)` 补传尚未创建视频 ID 的分 P。每稿最多支持 10 P，空的分 P 标题使用对应的 P 编号。

## License
[GNU General Public License v3.0](https://github.com/Aruelius/acfun_upload/blob/master/LICENSE)
