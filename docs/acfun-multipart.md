# AcFun 单稿件多视频投稿

一个稿件可以包含多个视频分 P，共用一个 AC 号、一张封面和一组稿件信息。每 P 有独立的视频 ID、标题和顺序。公开示例 AC1914044 的页面数据包含四条 `videoList`，各自有不同的 `id`，`priority` 从 0 排到 3。 [AcFun 公开示例 AC1914044](https://www.acfun.cn/v/ac1914044)

## 创作中心的请求流程

1. 每个文件单独调用 `/video/api/getKSCloudToken`，使用该文件的上传凭证发送视频分块。云端文件上传完成后，使用该文件的 `taskId` 作为 `videoKey`，请求 `/video/api/createVideo`，取得该 P 的 `videoId`。网页也会按文件调用 `/video/api/uploadFinish`，上报上传结束。 [官方上传页脚本的 `uploadProcess`](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/0.768b7fde.js)
2. 网页用可拖动列表决定 P 的顺序，`getVideoInfos()` 按列表遍历。新稿件的每一项为 `{videoId, title}`，从该 P 的标题输入框读标题，空标题回退到 `P1`、`P2` 等。新稿件请求通过数组下标表达顺序。 [官方上传页脚本的 `getVideoInfos` 和分 P 列表](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/0.768b7fde.js)
3. 把数组序列化为 JSON 字符串，放进一次 `POST /video/api/createDouga` 的表单字段 `videoInfos`。稿件标题、简介、标签、分区和 `coverUrl` 同样放在这份表单中。创作中心用 `/video/api/getDougaInfo` 回读稿件及其 `videoList`。 [官方上传页脚本的提交表单](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/0.768b7fde.js) · [官方创作中心的 `SET_CREATE_DOUGA` 与 `SET_DOUGA_INFO`](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/member.3a9ba400.js)

`videoInfos` 字段内容示例，ID 为示意值。

```json
[
  {"videoId": 101, "title": "第一首"},
  {"videoId": 102, "title": "第二首"}
]
```

网页默认允许每稿最多 10 P，分 P 标题输入框设为 45 字符。页面标注单次上传总大小上限为 20G，脚本会通过 `/common/api/getUploadSizeConfig` 读取可能随账号变化的配置。这些是网页当前的默认值和输入限制。 [官方上传页脚本中的文件列表与大小检查](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/0.768b7fde.js) · [官方创作中心的 `maxUploadCount` 默认值](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/member.3a9ba400.js)

## 项目实现

- `create_multipart_douga` 按有序的 `(文件路径, 分 P 标题)` 列表上传。上传前检查所有文件，收齐每一 P 的 `videoId` 后上传一次封面并提交一次。`create_douga` 继续用于单文件。 [项目实现](../acfun_upload/acfun.py) · [接口修复 PR #3](https://github.com/Aruelius/acfun_upload/pull/3)
- 每 P 的视频 ID 会记录在控制台。恢复时可用 `upload_video` 补传缺失的 P，再把全部 ID 和标题按原顺序交给 `submit_multipart_douga`。提交结果不明确时，先通过工作台或稿件查询接口核对。 [命令和调用方法](../README.md#分-p-投稿)
- 在本地执行了网页的 `getVideoInfos()`，验证两条记录按输入顺序输出、交换位置后输出随之交换、空标题回退到对应的 P 编号。实际投稿验证可用两个短视频，返回一个 `dougaId` 后回读 `videoList`，核对两条记录的 ID、标题和顺序。本次未调用上传或投稿接口。 [官方上传页脚本的 `getVideoInfos`](https://ali-imgs.acfun.cn/kos/nlav10360/static/js/chunk/0.768b7fde.js)
