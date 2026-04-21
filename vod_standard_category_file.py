#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Optional

from qcloud_vod.model import VodUploadRequest
from qcloud_vod.vod_upload_client import VodUploadClient
from tencentcloud.common import credential
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.vod.v20180717 import models as vod_models
from tencentcloud.vod.v20180717 import vod_client

DEFAULT_REGION = "ap-seoul"
DEFAULT_ENDPOINT = "vod.intl.tencentcloudapi.com"
DEFAULT_SUB_APP_ID = 1500059792


def log(msg: str) -> None:
    print(f"[{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def require_secrets() -> tuple[str, str]:
    secret_id = os.getenv("TENCENTCLOUD_SECRET_ID")
    secret_key = os.getenv("TENCENTCLOUD_SECRET_KEY")
    if not secret_id or not secret_key:
        raise RuntimeError("TENCENTCLOUD_SECRET_ID/TENCENTCLOUD_SECRET_KEY 환경변수를 설정하세요.")
    return secret_id, secret_key


def build_vod_client(secret_id: str, secret_key: str, region: str, endpoint: str):
    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = endpoint
    profile = ClientProfile()
    profile.httpProfile = http_profile
    return vod_client.VodClient(cred, region, profile)


def search_media_file_ids_by_class(
    client,
    sub_app_id: int,
    class_id: int,
    limit: int = 50,
    max_loops: int = 200,
) -> list[str]:
    file_ids: list[str] = []
    offset = 0

    for _ in range(max_loops):
        req = vod_models.SearchMediaRequest()
        req.from_json_string(
            json.dumps(
                {
                    "ClassIds": [class_id],
                    "SubAppId": sub_app_id,
                    "Limit": limit,
                    "Offset": offset,
                }
            )
        )
        resp = client.SearchMedia(req)
        items = resp.MediaInfoSet or []

        for item in items:
            if item.BasicInfo and item.BasicInfo.FileId:
                file_ids.append(item.BasicInfo.FileId)

        if len(items) < limit:
            break
        offset += limit

    return file_ids


def cmd_create_folder(args) -> int:
    secret_id, secret_key = require_secrets()
    client = build_vod_client(secret_id, secret_key, args.region, args.endpoint)

    req = vod_models.CreateClassRequest()
    req.from_json_string(
        json.dumps(
            {
                "SubAppId": args.sub_app_id,
                "ParentId": args.parent_id,
                "ClassName": args.name,
            }
        )
    )
    resp = client.CreateClass(req)

    print(
        json.dumps(
            {
                "status": "folder_created",
                "sub_app_id": args.sub_app_id,
                "class_id": resp.ClassId,
                "class_name": args.name,
                "parent_id": args.parent_id,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_upload_mpd(args) -> int:
    secret_id, secret_key = require_secrets()
    mpd_path = Path(args.mpd_path).resolve()
    if not mpd_path.exists() or not mpd_path.is_file():
        print(f"MPD 파일을 찾을 수 없습니다: {mpd_path}")
        return 2

    upload_client = VodUploadClient(secret_id, secret_key)
    req = VodUploadRequest()
    req.MediaFilePath = str(mpd_path)
    req.SubAppId = args.sub_app_id

    if args.media_name:
        if "/" in args.media_name or "\\" in args.media_name:
            raise ValueError("--media-name에는 '/' 또는 '\\'를 넣을 수 없습니다. 경로가 아닌 표시 이름입니다.")
        req.MediaName = args.media_name

    # 참고: MediaName은 경로가 아니라 표시 이름이며, 실제 COS Key는 VOD가 배정합니다.
    resp = upload_client.upload(args.region, req)
    file_id = resp.FileId
    media_url = resp.MediaUrl

    moved_to_class = False
    if args.class_id is not None:
        client = build_vod_client(secret_id, secret_key, args.region, args.endpoint)
        mreq = vod_models.ModifyMediaInfoRequest()
        mreq.from_json_string(
            json.dumps(
                {
                    "SubAppId": args.sub_app_id,
                    "FileId": file_id,
                    "ClassId": args.class_id,
                }
            )
        )
        client.ModifyMediaInfo(mreq)
        moved_to_class = True

    print(
        json.dumps(
            {
                "status": "file_uploaded",
                "sub_app_id": args.sub_app_id,
                "file_id": file_id,
                "media_url": media_url,
                "class_id": args.class_id,
                "moved_to_class": moved_to_class,
                "media_name": args.media_name,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_delete_file(args) -> int:
    secret_id, secret_key = require_secrets()
    client = build_vod_client(secret_id, secret_key, args.region, args.endpoint)

    req = vod_models.DeleteMediaRequest()
    req.from_json_string(
        json.dumps(
            {
                "SubAppId": args.sub_app_id,
                "FileId": args.file_id,
            }
        )
    )
    client.DeleteMedia(req)

    print(
        json.dumps(
            {
                "status": "file_deleted",
                "sub_app_id": args.sub_app_id,
                "file_id": args.file_id,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_delete_folder(args) -> int:
    secret_id, secret_key = require_secrets()
    client = build_vod_client(secret_id, secret_key, args.region, args.endpoint)

    drained_file_ids: list[str] = []
    if args.force:
        file_ids = search_media_file_ids_by_class(
            client=client,
            sub_app_id=args.sub_app_id,
            class_id=args.class_id,
            limit=args.page_limit,
        )
        for fid in file_ids:
            dreq = vod_models.DeleteMediaRequest()
            dreq.from_json_string(
                json.dumps(
                    {
                        "SubAppId": args.sub_app_id,
                        "FileId": fid,
                    }
                )
            )
            client.DeleteMedia(dreq)
            drained_file_ids.append(fid)
        log(f"Delete-folder force: removed {len(drained_file_ids)} file(s) from class {args.class_id}")

    req = vod_models.DeleteClassRequest()
    req.from_json_string(
        json.dumps(
            {
                "SubAppId": args.sub_app_id,
                "ClassId": args.class_id,
            }
        )
    )
    client.DeleteClass(req)

    print(
        json.dumps(
            {
                "status": "folder_deleted",
                "sub_app_id": args.sub_app_id,
                "class_id": args.class_id,
                "force": bool(args.force),
                "drained_count": len(drained_file_ids),
                "drained_file_ids": drained_file_ids,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_list_folders(args) -> int:
    secret_id, secret_key = require_secrets()
    client = build_vod_client(secret_id, secret_key, args.region, args.endpoint)

    req = vod_models.DescribeAllClassRequest()
    req.from_json_string(json.dumps({"SubAppId": args.sub_app_id}))
    resp = client.DescribeAllClass(req)

    classes = []
    for c in (resp.ClassInfoSet or []):
        classes.append(
            {
                "class_id": getattr(c, "ClassId", None),
                "parent_id": getattr(c, "ParentId", None),
                "class_name": getattr(c, "ClassName", None),
                "level": getattr(c, "Level", None),
            }
        )

    if args.parent_id is not None:
        classes = [x for x in classes if x.get("parent_id") == args.parent_id]

    if args.name_contains:
        needle = args.name_contains.lower()
        classes = [x for x in classes if needle in (str(x.get("class_name") or "").lower())]

    if args.limit is not None:
        classes = classes[: args.limit]

    print(
        json.dumps(
            {
                "status": "folders_listed",
                "sub_app_id": args.sub_app_id,
                "count": len(classes),
                "folders": classes,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_list_files(args) -> int:
    secret_id, secret_key = require_secrets()
    client = build_vod_client(secret_id, secret_key, args.region, args.endpoint)

    req_payload = {
        "SubAppId": args.sub_app_id,
        "Limit": args.page_limit,
        "Offset": args.offset,
    }
    if args.class_id is not None:
        req_payload["ClassIds"] = [args.class_id]

    req = vod_models.SearchMediaRequest()
    req.from_json_string(json.dumps(req_payload))
    resp = client.SearchMedia(req)

    files = []
    for item in (resp.MediaInfoSet or []):
        b = getattr(item, "BasicInfo", None)
        files.append(
            {
                "file_id": getattr(item, "FileId", None) or getattr(b, "FileId", None),
                "name": getattr(b, "Name", None),
                "description": getattr(b, "Description", None),
                "class_id": getattr(item, "ClassId", None) or getattr(b, "ClassId", None),
                "class_name": getattr(item, "ClassName", None) or getattr(b, "ClassName", None),
                "type": getattr(b, "Type", None),
                "media_url": getattr(b, "MediaUrl", None),
                "create_time": getattr(b, "CreateTime", None),
                "update_time": getattr(b, "UpdateTime", None),
            }
        )

    if args.name_contains:
        needle = args.name_contains.lower()
        files = [x for x in files if needle in (str(x.get("name") or "").lower())]

    print(
        json.dumps(
            {
                "status": "files_listed",
                "sub_app_id": args.sub_app_id,
                "count": len(files),
                "offset": args.offset,
                "page_limit": args.page_limit,
                "requested_class_id": args.class_id,
                "files": files,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="VOD Standard(FileId) 폴더(Category) + MPD 파일 관리 CLI"
    )
    parser.add_argument("--region", default=DEFAULT_REGION, help="VOD region")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="VOD endpoint")
    parser.add_argument("--sub-app-id", type=int, default=DEFAULT_SUB_APP_ID, help="VOD SubAppId")

    subparsers = parser.add_subparsers(dest="command", required=True)

    p_list_folders = subparsers.add_parser("list-folders", help="Category 목록 조회")
    p_list_folders.add_argument("--parent-id", type=int, default=None, help="부모 ClassId로 필터")
    p_list_folders.add_argument("--name-contains", default=None, help="이름 부분 일치 필터")
    p_list_folders.add_argument("--limit", type=int, default=None, help="반환 개수 제한")
    p_list_folders.set_defaults(func=cmd_list_folders)

    p_list_files = subparsers.add_parser("list-files", help="파일 목록 조회")
    p_list_files.add_argument("--class-id", type=int, default=None, help="Category(ClassId) 필터")
    p_list_files.add_argument("--name-contains", default=None, help="파일명 부분 일치 필터")
    p_list_files.add_argument("--offset", type=int, default=0, help="SearchMedia offset")
    p_list_files.add_argument("--page-limit", type=int, default=50, help="SearchMedia limit")
    p_list_files.set_defaults(func=cmd_list_files)

    p_create = subparsers.add_parser("create-folder", help="Category 생성")
    p_create.add_argument("--name", required=True, help="생성할 폴더(Category) 이름")
    p_create.add_argument("--parent-id", type=int, default=-1, help="부모 ClassId (-1: root)")
    p_create.set_defaults(func=cmd_create_folder)

    p_upload = subparsers.add_parser("upload-mpd", help="MPD 업로드")
    p_upload.add_argument("--mpd-path", default="sample.mpd", help="로컬 MPD 파일 경로")
    p_upload.add_argument(
        "--media-name",
        default=None,
        help="미디어 표시 이름(슬래시 금지, 경로 아님)",
    )
    p_upload.add_argument(
        "--class-id",
        type=int,
        default=None,
        help="업로드 후 이동할 Category(ClassId)",
    )
    p_upload.set_defaults(func=cmd_upload_mpd)

    p_delete_file = subparsers.add_parser("delete-file", help="FileId 기준 파일 삭제")
    p_delete_file.add_argument("--file-id", required=True, help="삭제할 FileId")
    p_delete_file.set_defaults(func=cmd_delete_file)

    p_delete_folder = subparsers.add_parser("delete-folder", help="Category 삭제")
    p_delete_folder.add_argument("--class-id", type=int, required=True, help="삭제할 Category(ClassId)")
    p_delete_folder.add_argument(
        "--force",
        action="store_true",
        help="하위 파일을 먼저 삭제한 뒤 폴더 삭제",
    )
    p_delete_folder.add_argument(
        "--page-limit",
        type=int,
        default=50,
        help="SearchMedia 페이지 크기",
    )
    p_delete_folder.set_defaults(func=cmd_delete_folder)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        return args.func(args)
    except TencentCloudSDKException as e:
        print(f"TencentCloudSDKException: {e}")
        return 1
    except Exception as e:
        print(f"Exception: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
