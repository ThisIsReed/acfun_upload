import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import call, patch

from acfun_upload import AcFun
from acfun_upload.__main__ import main


class MultipartTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.first = Path(directory.name, "第一段.mkv")
        self.second = Path(directory.name, "第二段.mkv")
        self.cover = Path(directory.name, "cover.jpg")
        for path in (self.first, self.second, self.cover):
            path.write_bytes(b"sample")
        self.client = AcFun()
        self.cover_url = "https://imgs.aixifan.com/example.jpg"

    def test_uploads_in_order_and_creates_one_article(self):
        with patch.object(self.client, "get_token", side_effect=[(31, "first", 100), (32, "second", 100)]) as token, \
             patch.object(self.client, "upload_chunk") as chunk, \
             patch.object(self.client, "complete") as complete, \
             patch.object(self.client, "_post_creator", side_effect=[
                 {"videoId": 101}, {}, {"videoId": 102}, {}, {"dougaId": 500},
             ]) as creator, patch.object(self.client, "cover", return_value=self.cover_url) as cover, \
             patch.object(self.client, "log"):
            douga_id = self.client.create_multipart_douga(
                [(self.first, "先唱"), (self.second, "")],
                "曲目", 207, self.cover, desc="简介", tags=["歌切"],
                originalLinkUrl="https://example.test/source",
            )

        self.assertEqual(douga_id, 500)
        self.assertEqual(token.call_args_list, [call(self.first.name, 6), call(self.second.name, 6)])
        self.assertEqual(chunk.call_args_list, [call(b"sample", 0, "first"), call(b"sample", 0, "second")])
        self.assertEqual(complete.call_args_list, [call(1, "first"), call(1, "second")])
        cover.assert_called_once_with(self.cover)
        self.assertEqual(
            creator.call_args_list[:-1],
            [
                call(self.client.C_VIDEO_URL, data={"videoKey": 31, "fileName": self.first.name, "vodType": "ksCloud"}),
                call(self.client.FINISH_URL, data={"taskId": 31}),
                call(self.client.C_VIDEO_URL, data={"videoKey": 32, "fileName": self.second.name, "vodType": "ksCloud"}),
                call(self.client.FINISH_URL, data={"taskId": 32}),
            ],
        )
        endpoint, = creator.call_args[0]
        self.assertEqual(endpoint, self.client.C_DOUGA_URL)
        form = creator.call_args[1]["data"]
        self.assertEqual(json.loads(form["videoInfos"]), [
            {"videoId": 101, "title": "先唱"},
            {"videoId": 102, "title": "P2"},
        ])
        self.assertEqual(form["title"], "曲目")
        self.assertEqual(form["description"], "简介")
        self.assertEqual(json.loads(form["tagNames"]), ["歌切"])
        self.assertEqual(form["coverUrl"], self.cover_url)
        self.assertEqual(form["originalLinkUrl"], "https://example.test/source")

    def test_missing_later_part_fails_before_any_upload(self):
        self.second.unlink()
        with patch.object(self.client, "upload_video") as upload:
            with self.assertRaises(FileNotFoundError):
                self.client.create_multipart_douga(
                    [(self.first, "一"), (self.second, "二")], "曲目", 207, self.cover,
                )
        upload.assert_not_called()

    def test_failed_part_does_not_submit_partial_article(self):
        with patch.object(self.client, "upload_video", side_effect=[101, RuntimeError("失败")]), \
             patch.object(self.client, "submit_multipart_douga") as submit, \
             patch.object(self.client, "log") as log:
            with self.assertRaisesRegex(RuntimeError, "失败"):
                self.client.create_multipart_douga(
                    [(self.first, "一"), (self.second, "二")], "曲目", 207, self.cover,
                )
        submit.assert_not_called()
        log.assert_any_call("P1 视频 ID：101")

    def test_resume_with_existing_ids_and_preserve_input_order(self):
        with patch.object(self.client, "upload_video") as upload, \
             patch.object(self.client, "cover", return_value=self.cover_url), \
             patch.object(self.client, "_post_creator", return_value={"dougaId": 500}) as creator, \
             patch.object(self.client, "log"):
            result = self.client.submit_multipart_douga(
                [(289, "较大的 ID 在前"), (101, "在后")], "曲目", 207, self.cover,
                creation_type=3,
            )
        upload.assert_not_called()
        self.assertEqual(result, 500)
        creator.assert_called_once()
        form = creator.call_args[1]["data"]
        self.assertEqual([part["videoId"] for part in json.loads(form["videoInfos"])], [289, 101])
        self.assertEqual(form["originalDeclare"], "1")

    def test_invalid_part_count_and_title_fail_before_upload(self):
        with patch.object(self.client, "upload_video") as upload:
            for parts in ([], [(self.first, "标题")] * 11, [(self.first, "🎵" * 23)]):
                with self.subTest(parts=parts), self.assertRaises(ValueError):
                    self.client.create_multipart_douga(parts, "曲目", 207, self.cover)
        upload.assert_not_called()

    def test_video_chunk_failure_stops_before_merge(self):
        with patch.object(self.client, "get_token", return_value=(31, "token", 100)), \
             patch("acfun_upload.acfun.requests.post") as post, \
             patch.object(self.client, "complete") as complete, \
             patch.object(self.client, "create_video") as create_video, \
             patch.object(self.client, "log"):
            post.return_value.json.return_value = {"result": 0}
            with self.assertRaisesRegex(RuntimeError, "视频分块 1 上传失败"):
                self.client.upload_video(self.first)
        self.assertEqual(post.call_count, 3)
        complete.assert_not_called()
        create_video.assert_not_called()

    def test_single_video_and_resume_keep_the_original_payload(self):
        with patch.object(self.client, "get_token") as token, \
             patch.object(self.client, "create_video", return_value=101) as create_video, \
             patch.object(self.client, "cover", return_value=self.cover_url), \
             patch.object(self.client, "_post_creator", return_value={"dougaId": 500}) as creator, \
             patch.object(self.client, "log"):
            result = self.client.create_douga(
                str(self.first), "原稿", 207, str(self.cover), task_id=31,
            )
        self.assertIsNone(result)
        token.assert_not_called()
        create_video.assert_called_once_with(31, self.first.name)
        self.assertEqual(
            json.loads(creator.call_args[1]["data"]["videoInfos"]),
            [{"videoId": 101, "title": "原稿"}],
        )

    def test_cli_preserves_part_order_and_uses_one_login(self):
        with patch("acfun_upload.__main__.read_account", return_value=("user", "sample")) as credentials, \
             patch("acfun_upload.__main__.AcFun") as client:
            result = main([
                "--part", str(self.second), "先", "--part", str(self.first), "后",
                "--title", "曲目", "--channel-id", "207", "--cover", str(self.cover),
            ])
        self.assertEqual(result, 0)
        credentials.assert_called_once_with()
        client.return_value.login.assert_called_once_with("user", "sample")
        submit = client.return_value.create_multipart_douga
        submit.assert_called_once()
        self.assertEqual(submit.call_args[0][0], [(self.second, "先"), (self.first, "后")])
        client.return_value.create_douga.assert_not_called()

    def test_cli_single_video_and_mixed_input(self):
        metadata = ["--title", "曲目", "--channel-id", "207", "--cover", str(self.cover)]
        with patch("acfun_upload.__main__.read_account", return_value=("user", "sample")) as credentials, \
             patch("acfun_upload.__main__.AcFun") as client:
            self.assertEqual(main([str(self.first)] + metadata), 0)
            client.return_value.create_douga.assert_called_once()
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([str(self.first), "--part", str(self.second), "二"] + metadata)
        credentials.assert_called_once_with()
