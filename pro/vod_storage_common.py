#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import json
import os
import time
from typing import Optional

from qcloud_cos import CosConfig, CosS3Client
from qcloud_cos.cos_exception import CosServiceError
from tencentcloud.common import credential
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.vod.v20240718 import models as vod_models_2024
from tencentcloud.vod.v20240718 import vod_client as vod_client_2024

DEFAULT_REGION = "ap-seoul"
DEFAULT_ENDPOINT = "vod.intl.tencentcloudapi.com"


def log(msg: str) -> None:
    print(f"[{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def now_tag() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")


def require_secrets() -> tuple[str, str]:
    secret_id = os.getenv("TENCENTCLOUD_SECRET_ID")
    secret_key = os.getenv("TENCENTCLOUD_SECRET_KEY")
    if not secret_id or not secret_key:
        raise RuntimeError("TENCENTCLOUD_SECRET_ID/TENCENTCLOUD_SECRET_KEY 환경변수를 설정하세요.")
    return secret_id, secret_key


def build_vod_client_2024(secret_id: str, secret_key: str, region: str, endpoint: str):
    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = endpoint
    profile = ClientProfile()
    profile.httpProfile = http_profile
    return vod_client_2024.VodClient(cred, region, profile)


def build_cos_client(secret_id: str, secret_key: str, region: str, app_id: Optional[str] = None) -> CosS3Client:
    config = CosConfig(Region=region, SecretId=secret_id, SecretKey=secret_key, Appid=app_id)
    return CosS3Client(config)


def build_bucket_candidates(
    cos_client: CosS3Client,
    bucket_id_or_name: str,
    app_id: Optional[str] = None,
    sub_app_id: Optional[int] = None,
) -> list[str]:
    if "-" in bucket_id_or_name:
        return [bucket_id_or_name]

    candidates: list[str] = []

    if app_id:
        candidates.append(f"{bucket_id_or_name}-{app_id}")

    if sub_app_id:
        candidates.append(f"{bucket_id_or_name}-{sub_app_id}")

    # 가능하면 COS 전체 버킷 목록에서 자동 매칭 시도 (권한이 없을 수 있어 실패 허용)
    try:
        service_info = cos_client.list_buckets()
        buckets = service_info.get("Buckets", {}).get("Bucket", []) if service_info else []
        prefix = f"{bucket_id_or_name}-"
        for item in buckets:
            name = item.get("Name")
            if isinstance(name, str) and name.startswith(prefix):
                candidates.append(name)
    except Exception:
        pass

    # 중복 제거 + 순서 유지
    dedup: list[str] = []
    seen = set()
    for c in candidates:
        if c not in seen:
            dedup.append(c)
            seen.add(c)

    return dedup


def choose_existing_bucket(cos_client: CosS3Client, candidates: list[str]) -> str:
    last_error: Optional[Exception] = None
    for b in candidates:
        try:
            cos_client.head_bucket(Bucket=b)
            return b
        except Exception as e:
            last_error = e
            continue

    if candidates:
        raise RuntimeError(
            f"사용 가능한 버킷을 찾지 못했습니다. 시도한 후보: {candidates}. 마지막 오류: {last_error}"
        )
    raise RuntimeError("버킷 후보를 만들지 못했습니다. --bucket-id에 전체 COS 버킷명(<bucket>-<appid>)을 입력하세요.")


def create_storage_bucket(
    client2024,
    sub_app_id: int,
    storage_region: str,
    storage_name: str,
    max_attempts: int = 6,
) -> str:
    req_payload = {
        "SubAppId": sub_app_id,
        "StorageRegion": storage_region,
        "StorageName": storage_name,
    }

    last_error: Optional[TencentCloudSDKException] = None
    for attempt in range(1, max_attempts + 1):
        try:
            req = vod_models_2024.CreateStorageRequest()
            req.from_json_string(json.dumps(req_payload))
            resp = client2024.CreateStorage(req)
            bucket_id = resp.BucketId
            log(
                f"Storage bucket created: BucketId={bucket_id}, Region={storage_region}, Name={storage_name}"
            )
            return bucket_id
        except TencentCloudSDKException as e:
            last_error = e
            if "invalid vod user" in str(e).lower() and attempt < max_attempts:
                wait_sec = attempt * 5
                log(
                    f"CreateStorage transient failure ({attempt}/{max_attempts}): {e}. retry in {wait_sec}s"
                )
                time.sleep(wait_sec)
                continue
            raise

    assert last_error is not None
    raise last_error
