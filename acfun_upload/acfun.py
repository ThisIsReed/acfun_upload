# -*- coding: utf-8 -*-

import json
import os
import re
import time
from hashlib import sha1
from math import ceil
from urllib.parse import urljoin

import requests


MAX_PARTS = 10


class AcFun(object):
    def __init__(self):
        self.session = requests.session()
        self.LOGIN_URL    = "https://id.app.acfun.cn/rest/web/login/signin"
        self.TOKEN_URL    = "https://member.acfun.cn/video/api/getKSCloudToken"
        self.FRAGMENT_URL = "https://mediacloud.kuaishou.com/api/upload/fragment"
        self.COMPLETE_URL = "https://mediacloud.kuaishou.com/api/upload/complete"
        self.FINISH_URL   = "https://member.acfun.cn/video/api/uploadFinish"
        self.C_VIDEO_URL  = "https://member.acfun.cn/video/api/createVideo"
        self.C_DOUGA_URL  = "https://member.acfun.cn/video/api/createDouga"
        self.QINIU_URL    = "https://member.acfun.cn/common/api/getQiniuToken"
        self.COVER_RESULT_URL = "https://member.acfun.cn/common/api/getUrlAfterUpload"

    @staticmethod
    def log(*msg: object):
        print(f'[{time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())}]', *msg)

    def calc_sha1(self, data: bytes) -> str:
        sha1_obj = sha1()
        sha1_obj.update(data)
        return sha1_obj.hexdigest()

    def login(self, username: str, password: str):
        r = self.session.post(
            url=self.LOGIN_URL,
            data={
                'username': username,
                'password': password,
                'key': '',
                'captcha': '',
            },
            timeout=15,
            allow_redirects=False,
        )
        r.raise_for_status()
        if r.is_redirect or r.json().get("result") != 0:
            raise RuntimeError("AcFun 登录失败，请检查凭据或在网页完成账号验证")
        self.log("登录成功")

    def get_token(self, filename: str, filesize: int) -> tuple:
        r = self.session.post(
            url=self.TOKEN_URL,
            data={
                "fileName": filename,
                "size": filesize,
                "template": "1"
            }
        )
        response = r.json()
        return response["taskId"], response["token"], response["uploadConfig"]["partSize"]

    def upload_chunk(self, block: bytes, fragment_id: int, upload_token: str):
        for attempt in range(1, 4):
            r = requests.post(
                url=self.FRAGMENT_URL,
                params={
                    "fragment_id": fragment_id,
                    "upload_token": upload_token
                },
                data=block
            )
            if r.json()["result"] == 1:
                self.log(f"分块{fragment_id+1}上传成功")
                return
            self.log(f"分块{fragment_id+1}上传失败（第 {attempt} 次）")
        raise RuntimeError(f"视频分块 {fragment_id+1} 上传失败")

    def complete(self, fragment_count: int, upload_token: str):
        r = requests.post(
            url=self.COMPLETE_URL,
            params={
                "fragment_count": fragment_count,
                "upload_token": upload_token
            }
        )
        if r.json()["result"] != 1:
            raise RuntimeError("视频分块合并失败")

    def _post_creator(self, url, **payload):
        operation = url.rsplit("/", 1)[-1]
        r = self.session.post(
            url=url,
            headers={
                "Accept": "application/json",
                "Origin": "https://member.acfun.cn",
                "Referer": "https://member.acfun.cn/upload-video",
            },
            timeout=15,
            **payload,
        )
        content_type = r.headers.get("Content-Type", "未知")
        status = f"HTTP {r.status_code}，Content-Type {content_type}"
        if not r.ok:
            raise RuntimeError(f"AcFun {operation} 请求失败（{status}）")
        try:
            response = r.json()
        except ValueError:
            raise RuntimeError(f"AcFun {operation} 返回了非 JSON 响应（{status}）") from None
        if not isinstance(response, dict):
            raise RuntimeError(f"AcFun {operation} 响应格式错误（{status}）")
        result = response.get("result")
        if response.get("isError") or result != 0:
            reason = f"result={result}" if result is not None else status
            raise RuntimeError(f"AcFun {operation} 请求未成功（{reason}）")
        return response

    def upload_finish(self, taskId: int):
        self._post_creator(self.FINISH_URL, data={"taskId": taskId})

    def create_video(self, video_key: int, filename: str) -> int:
        response = self._post_creator(
            self.C_VIDEO_URL,
            data={
                "videoKey": video_key,
                "fileName": filename,
                "vodType": "ksCloud",
            },
        )
        video_id = response.get("videoId")
        if not video_id:
            raise RuntimeError("AcFun createVideo 响应缺少视频 ID")
        self.upload_finish(video_key)
        return video_id

    def create_douga(
        self,
        file_path: str, # 视频文件路径，建议绝对路径
        title: str, # 稿件标题
        channel_id: int, # 频道ID，查看：https://gist.github.com/Aruelius/69b60a141d38ce1e1bfcfe1104b98d62
        cover: str, # 视频封面图片路径，建议绝对路径
        desc: str = "", # 稿件简介
        tags: list = [], # 稿件标签
        creation_type: int = 1, # 1,转载 3,原创
        originalLinkUrl: str = "", # 转载来源
        *,
        task_id=None,
        ):
        """传入已完成分块合并的 task_id，从创建视频记录继续投稿。"""

        video_id = self.upload_video(file_path, task_id=task_id)
        self.submit_douga(video_id, title, channel_id, cover, desc, tags,
                          creation_type, originalLinkUrl)

    def upload_video(self, file_path: str, *, task_id=None) -> int:
        """上传单个文件并返回视频 ID。传入已合并的 task_id 时继续创建视频。"""
        file_name = os.path.basename(file_path)
        if task_id is None:
            with open(file_path, "rb") as video:
                file_size = os.fstat(video.fileno()).st_size
                if not file_size:
                    raise ValueError(f"视频文件为空：{file_path}")
                task_id, token, part_size = self.get_token(file_name, file_size)
                fragment_count = ceil(file_size / part_size)
                self.log(f"{file_name} 开始上传, 一共{fragment_count}个分块")
                for fragment_id in range(fragment_count):
                    size = min(part_size, file_size - fragment_id * part_size)
                    block = video.read(size)
                    if len(block) != size:
                        raise RuntimeError(f"视频文件在上传时发生变化：{file_path}")
                    self.upload_chunk(block, fragment_id, token)
            self.complete(fragment_count, token)
        return self.create_video(task_id, file_name)

    def create_multipart_douga(
        self,
        parts,
        title: str,
        channel_id: int,
        cover: str,
        desc: str = "",
        tags=None,
        creation_type: int = 1,
        originalLinkUrl: str = "",
    ):
        """按 (文件路径, 分 P 标题) 的输入顺序上传，返回单个稿件的 AC 号。"""
        parts = self._normalize_parts(parts)
        for path in [path for path, _ in parts] + [cover]:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"找不到文件：{path}")
            if not os.path.getsize(path):
                raise ValueError(f"文件为空：{path}")

        video_parts = []
        for number, (path, part_title) in enumerate(parts, start=1):
            self.log(f"开始处理 P{number}：{part_title}")
            video_id = self.upload_video(path)
            self.log(f"P{number} 视频 ID：{video_id}")
            video_parts.append((video_id, part_title))
        return self.submit_multipart_douga(
            video_parts, title, channel_id, cover, desc, tags, creation_type,
            originalLinkUrl,
        )

    def submit_multipart_douga(
        self,
        parts,
        title: str,
        channel_id: int,
        cover: str,
        desc: str = "",
        tags=None,
        creation_type: int = 1,
        originalLinkUrl: str = "",
    ):
        """按 (已创建的视频 ID, 分 P 标题) 的输入顺序提交一个稿件。"""
        video_infos = []
        for video_id, part_title in self._normalize_parts(parts):
            if not re.fullmatch(r"[1-9][0-9]*", str(video_id)):
                raise ValueError(f"无效的视频 ID：{video_id}")
            video_infos.append({"videoId": video_id, "title": part_title})
        tags = [] if tags is None else tags
        return self._submit_douga(
            video_infos, title, channel_id, cover, desc, tags, creation_type,
            originalLinkUrl,
        )

    @staticmethod
    def _normalize_parts(parts):
        parts = list(parts)
        if not 1 <= len(parts) <= MAX_PARTS:
            raise ValueError(f"稿件需包含 1 至 {MAX_PARTS} 个分 P")
        normalized = []
        for number, (source, title) in enumerate(parts, start=1):
            title = title or f"P{number}"
            if len(title.encode("utf-16-le")) // 2 > 45:
                raise ValueError(f"P{number} 标题超过 45 字符")
            normalized.append((source, title))
        return normalized

    def submit_douga(
        self,
        video_id,
        title: str,
        channel_id: int,
        cover: str,
        desc: str = "",
        tags: list = [],
        creation_type: int = 1,
        originalLinkUrl: str = "",
    ):
        """上传封面并用已创建的视频 ID 提交稿件。"""
        self._submit_douga(
            [{"videoId": video_id, "title": title}], title, channel_id, cover,
            desc, tags, creation_type, originalLinkUrl,
        )

    def _submit_douga(
        self, video_infos, title, channel_id, cover, desc, tags, creation_type,
        originalLinkUrl,
    ):
        data = {
            "title": title,
            "description": desc,
            "tagNames": json.dumps(tags),
            "creationType": creation_type,
            "channelId": channel_id,
            "coverUrl": self.cover(cover),
            "videoInfos": json.dumps(video_infos),
            "isJoinUpCollege": "0",
        }
        if creation_type == 1:
            data["originalLinkUrl"] = originalLinkUrl
            data["originalDeclare"] = "0"
        else:
            data["originalDeclare"] = "1"
        response = self._post_creator(self.C_DOUGA_URL, data=data)
        douga_id = response.get("dougaId")
        if not douga_id:
            raise RuntimeError("AcFun createDouga 响应缺少稿件 ID，请先检查稿件管理")
        self.log(f"视频投稿成功！AC号：{douga_id}")
        return douga_id

    def cover(self, image_path: str):
        """上传封面并返回 AcFun 分配的地址，需登录。"""
        config = self._post_creator(
            self.QINIU_URL,
            json={"fileName": os.path.basename(image_path)},
        )
        info = config.get("info")
        if not isinstance(info, dict):
            raise RuntimeError("AcFun 封面上传响应缺少凭证信息")
        token = info.get("token")
        endpoints = info.get("httpEndpointList")
        if not token or not isinstance(endpoints, list) or not endpoints:
            raise RuntimeError("AcFun 封面上传响应缺少凭证或上传地址")
        endpoint = endpoints[0]
        if not isinstance(endpoint, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", endpoint):
            raise RuntimeError("AcFun 返回了无效的封面上传地址")

        upload_url = f"https://{endpoint}/api/upload"
        part_size = 1024 * 1024
        with open(image_path, "rb") as image:
            image_size = os.fstat(image.fileno()).st_size
            if not image_size:
                raise RuntimeError("封面文件为空")
            for part, offset in enumerate(range(0, image_size, part_size)):
                size = min(part_size, image_size - offset)
                block = image.read(size)
                if len(block) != size:
                    raise RuntimeError("封面文件在上传时发生变化")
                self._post_cover_upload(
                    f"{upload_url}/fragment",
                    params={"upload_token": token, "fragment_id": part},
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Content-Range": f"bytes {offset}-{offset + size - 1}/{image_size}",
                    },
                    data=block,
                )
        self._post_cover_upload(
            f"{upload_url}/complete",
            params={"upload_token": token, "fragment_count": ceil(image_size / part_size)},
        )

        response = self._post_creator(
            self.COVER_RESULT_URL,
            json={"token": token, "bizFlag": "web-douga-cover"},
        )
        cover_url = response.get("url")
        if not isinstance(cover_url, str) or not cover_url.strip():
            raise RuntimeError("AcFun 响应缺少封面地址")
        self._verify_cover_url(cover_url)
        return cover_url

    def _post_cover_upload(self, url: str, *, params, headers=None, data=None):
        operation = "封面分块上传" if url.endswith("/fragment") else "封面分块合并"
        # 上传网关可能对 requests 的默认标识返回空的 HTTP 200。
        headers = {"User-Agent": "AcFunUpload", **(headers or {})}
        try:
            r = requests.post(
                url=url, params=params, headers=headers, data=data,
                timeout=30, allow_redirects=False,
            )
        except requests.RequestException:
            raise RuntimeError(f"{operation}时网络请求失败") from None
        if not 200 <= r.status_code < 300:
            raise RuntimeError(f"{operation}失败（HTTP {r.status_code}）")
        try:
            receipt = r.json()
        except ValueError:
            raise RuntimeError(f"{operation}未收到有效回执（HTTP {r.status_code}）") from None
        result = receipt.get("result") if isinstance(receipt, dict) else None
        if result not in (1, "1"):
            reason = f"result={result}" if type(result) is int else "结果字段无效"
            raise RuntimeError(f"{operation}未成功（{reason}）")
        if data is not None and "size" in receipt and receipt["size"] != len(data):
            raise RuntimeError("封面分块回执的字节数不匹配")

    def _verify_cover_url(self, cover_url: str):
        url = urljoin(self.COVER_RESULT_URL, cover_url)
        for delay in (0, 1, 2):
            if delay:
                time.sleep(delay)
            try:
                with requests.get(
                    url,
                    headers={"Referer": "https://member.acfun.cn/"},
                    stream=True,
                    timeout=5,
                ) as image:
                    status = image.status_code
                    content_type = image.headers.get("Content-Type", "").lower()
                    if status == 200 and content_type.startswith("image/"):
                        return
                    failure = f"HTTP {status}，Content-Type {content_type or '未知'}"
                    if status != 404 and not 500 <= status < 600:
                        break
            except requests.RequestException:
                failure = "封面地址网络请求失败"
        raise RuntimeError(f"AcFun 封面地址当前不可读取（{failure}），稿件未提交")
