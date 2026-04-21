#!/usr/bin/env python3
"""
VOD Professional Storage E2E Test Script

What this script does (real API calls):
1) Create (or reuse) a Professional VOD sub-application
2) Create a storage bucket for that sub-app in target region
3) Generate sample.mpd locally
4) Upload sample.mpd to the created VOD storage bucket (COS API)
5) Download it back and verify SHA256
6) Delete uploaded object
7) Delete bucket (COS API)

Requirements:
- Environment variables:
  - TENCENTCLOUD_SECRET_ID
  - TENCENTCLOUD_SECRET_KEY
- Python packages:
  - tencentcloud-sdk-python
  - cos-python-sdk-v5

Notes:
- VOD API versions used:
  - 2018-07-17 for CreateSubAppId
  - 2024-07-18 for CreateStorage / DescribeStorage
- No mp4 fallback logic is used. We upload an actual .mpd file object directly.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Optional

from qcloud_cos import CosConfig, CosS3Client

from tencentcloud.common import credential
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.vod.v20180717 import models as vod_models_2018
from tencentcloud.vod.v20180717 import vod_client as vod_client_2018
from tencentcloud.vod.v20240718 import models as vod_models_2024
from tencentcloud.vod.v20240718 import vod_client as vod_client_2024


def now_tag() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")


def log(msg: str) -> None:
    print(f"[{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def sha256_file(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def build_sample_mpd_content() -> str:
    return """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<MPD xmlns=\"urn:mpeg:dash:schema:mpd:2011\"
     type=\"static\"
     profiles=\"urn:mpeg:dash:profile:isoff-on-demand:2011\"
     mediaPresentationDuration=\"PT30S\"
     minBufferTime=\"PT1.5S\">
  <Period id=\"p0\" start=\"PT0S\">
    <AdaptationSet mimeType=\"video/mp4\" codecs=\"avc1.4d401f\" segmentAlignment=\"true\">
      <Representation id=\"v1\" bandwidth=\"800000\" width=\"1280\" height=\"720\" frameRate=\"30\">
        <BaseURL>https://example.invalid/dash/</BaseURL>
        <SegmentTemplate timescale=\"1\" duration=\"2\" initialization=\"init.mp4\" media=\"chunk-$Number$.m4s\" startNumber=\"1\"/>
      </Representation>
    </AdaptationSet>
  </Period>
</MPD>
"""


def build_vod_client_2018(secret_id: str, secret_key: str, region: str, endpoint: str):
    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = endpoint
    profile = ClientProfile()
    profile.httpProfile = http_profile
    return vod_client_2018.VodClient(cred, region, profile)


def build_vod_client_2024(secret_id: str, secret_key: str, region: str, endpoint: str):
    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = endpoint
    profile = ClientProfile()
    profile.httpProfile = http_profile
    return vod_client_2024.VodClient(cred, region, profile)


def create_professional_sub_app(client2018, app_name: str) -> int:
    req = vod_models_2018.CreateSubAppIdRequest()
    req.from_json_string(
        json.dumps(
            {
                "Name": app_name,
                "Description": "Created by vod_storage_bucket_e2e_test.py",
                "Type": "Professional",
            }
        )
    )
    resp = client2018.CreateSubAppId(req)
    sub_app_id = int(resp.SubAppId)
    log(f"Professional SubApp created: SubAppId={sub_app_id}")
    return sub_app_id


def create_storage_bucket(client2024, sub_app_id: int, storage_region: str, storage_name: str) -> str:
    req_payload = {
        "SubAppId": sub_app_id,
        "StorageRegion": storage_region,
        "StorageName": storage_name,
    }

    last_error: Optional[TencentCloudSDKException] = None
    for attempt in range(1, 7):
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
            # 신규 SubApp 생성 직후 반영 지연에 의해 간헐적으로 발생 가능
            if "invalid vod user" in str(e).lower() and attempt < 6:
                wait_sec = attempt * 5
                log(
                    f"CreateStorage transient failure (attempt {attempt}/6): {e}. Retry in {wait_sec}s..."
                )
                time.sleep(wait_sec)
                continue
            raise

    assert last_error is not None
    raise last_error


def describe_storage(client2024, sub_app_id: int, bucket_id: str) -> Optional[dict]:
    req = vod_models_2024.DescribeStorageRequest()
    req.from_json_string(
        json.dumps(
            {
                "SubAppId": sub_app_id,
                "Filters": [
                    {
                        "Name": "BucketId",
                        "Values": [bucket_id],
                    }
                ],
                "Limit": 1,
            }
        )
    )
    resp = client2024.DescribeStorage(req)
    if not resp.StorageInfoSet:
        return None

    info = resp.StorageInfoSet[0]
    return {
        "BucketId": getattr(info, "BucketId", bucket_id),
        "StorageName": getattr(info, "StorageName", ""),
        "StorageRegion": getattr(info, "StorageRegion", ""),
        "InternetAccessDomain": getattr(info, "InternetAccessDomain", ""),
        "InternetAccessDomainStatus": getattr(info, "InternetAccessDomainStatus", ""),
    }


def build_cos_client(secret_id: str, secret_key: str, region: str) -> CosS3Client:
    config = CosConfig(Region=region, SecretId=secret_id, SecretKey=secret_key)
    return CosS3Client(config)


def get_owner_app_id(secret_id: str, secret_key: str) -> str:
    cred = credential.Credential(secret_id, secret_key)
    http_profile = HttpProfile()
    http_profile.endpoint = "sts.tencentcloudapi.com"
    profile = ClientProfile()
    profile.httpProfile = http_profile

    client = sts_client.StsClient(cred, "ap-guangzhou", profile)
    req = sts_models.GetCallerIdentityRequest()
    resp = client.GetCallerIdentity(req)

    app_id = str(resp.AppId)
    if not app_id:
        raise RuntimeError("Failed to resolve owner AppId from STS GetCallerIdentity")
    return app_id


def normalize_cos_bucket_name(bucket_id: str, owner_app_id: str) -> str:
    # VOD CreateStorage returns BucketId (e.g., axau44ssh5340ip),
    # while COS APIs require bucket format: <bucketname>-<appid>
    suffix = f"-{owner_app_id}"
    if bucket_id.endswith(suffix):
        return bucket_id
    return f"{bucket_id}{suffix}"


def upload_object(cos_client: CosS3Client, bucket: str, key: str, local_path: Path) -> None:
    with local_path.open("rb") as f:
        cos_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=f,
            ContentType="application/dash+xml",
        )
    log(f"Uploaded object: cos://{bucket}/{key}")


def download_object(cos_client: CosS3Client, bucket: str, key: str, dst_path: Path) -> None:
    response = cos_client.get_object(Bucket=bucket, Key=key)
    body = response["Body"]
    body.get_stream_to_file(str(dst_path))
    log(f"Downloaded object: cos://{bucket}/{key} -> {dst_path}")


def delete_object(cos_client: CosS3Client, bucket: str, key: str) -> None:
    cos_client.delete_object(Bucket=bucket, Key=key)
    log(f"Deleted object: cos://{bucket}/{key}")


def delete_bucket(cos_client: CosS3Client, bucket: str) -> None:
    cos_client.delete_bucket(Bucket=bucket)
    log(f"Deleted bucket: {bucket}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Tencent Cloud VOD Professional Storage E2E test")
    parser.add_argument("--region", default="ap-seoul", help="VOD control-plane region (default: ap-seoul)")
    parser.add_argument("--storage-region", default="ap-seoul", help="Storage region for CreateStorage (default: ap-seoul)")
    parser.add_argument(
        "--endpoint",
        default="vod.intl.tencentcloudapi.com",
        help="VOD API endpoint (default: vod.intl.tencentcloudapi.com)",
    )
    parser.add_argument("--app-name", default=f"vod-pro-app-{now_tag()}", help="VOD Professional app name")
    parser.add_argument("--sub-app-id", type=int, default=None, help="Existing Professional SubAppId (skip creation if provided)")
    parser.add_argument("--storage-name", default=f"vod-storage-{now_tag()}", help="Storage bucket logical name")
    parser.add_argument("--object-key", default="sample.mpd", help="Object key to upload/download")
    parser.add_argument("--workdir", default=".", help="Working directory for generated and downloaded files")
    args = parser.parse_args()

    secret_id = os.getenv("TENCENTCLOUD_SECRET_ID")
    secret_key = os.getenv("TENCENTCLOUD_SECRET_KEY")

    if not secret_id or not secret_key:
        print("ERROR: Please set TENCENTCLOUD_SECRET_ID and TENCENTCLOUD_SECRET_KEY")
        return 2

    workdir = Path(args.workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    local_mpd = workdir / "sample.mpd"
    downloaded_mpd = workdir / "sample.downloaded.mpd"

    sub_app_id = None
    bucket_id = None
    cos_bucket_name = None
    upload_key = args.object_key

    try:
        if args.sub_app_id:
            sub_app_id = args.sub_app_id
            log(f"Step 1/7: Use existing Professional SubAppId={sub_app_id}")
        else:
            log("Step 1/7: Create Professional VOD sub-application")
            client2018 = build_vod_client_2018(secret_id, secret_key, args.region, args.endpoint)
            sub_app_id = create_professional_sub_app(client2018, args.app_name)

        log("Step 2/7: Create VOD storage bucket")
        client2024 = build_vod_client_2024(secret_id, secret_key, args.region, args.endpoint)
        bucket_id = create_storage_bucket(client2024, sub_app_id, args.storage_region, args.storage_name)

        log("Step 3/7: Verify storage details")
        info = describe_storage(client2024, sub_app_id, bucket_id)
        if info:
            log("Storage info: " + json.dumps(info, ensure_ascii=False))

        log("Step 4/7: Generate sample.mpd locally")
        local_mpd.write_text(build_sample_mpd_content(), encoding="utf-8")
        local_hash = sha256_file(local_mpd)
        log(f"sample.mpd generated: {local_mpd} (sha256={local_hash})")

        log("Step 5/7: Upload sample.mpd to VOD storage bucket")
        owner_app_id = get_owner_app_id(secret_id, secret_key)
        cos_bucket_name = normalize_cos_bucket_name(bucket_id, owner_app_id)
        log(f"Resolved COS bucket name: {cos_bucket_name} (from BucketId={bucket_id}, AppId={owner_app_id})")

        cos_client = build_cos_client(secret_id, secret_key, args.storage_region)
        upload_object(cos_client, cos_bucket_name, upload_key, local_mpd)

        log("Step 6/7: Download and verify sample.mpd")
        download_object(cos_client, cos_bucket_name, upload_key, downloaded_mpd)
        downloaded_hash = sha256_file(downloaded_mpd)
        if local_hash != downloaded_hash:
            raise RuntimeError(
                f"Checksum mismatch: uploaded={local_hash}, downloaded={downloaded_hash}"
            )
        log(f"Checksum OK: {downloaded_hash}")

        log("Step 7/7: Delete object and bucket")
        delete_object(cos_client, cos_bucket_name, upload_key)
        delete_bucket(cos_client, cos_bucket_name)

        log("SUCCESS: End-to-end test completed")
        print("\n=== SUMMARY ===")
        print(f"SubAppId: {sub_app_id}")
        print(f"BucketId: {bucket_id}")
        print(f"COS Bucket: {cos_bucket_name}")
        print(f"Uploaded key: {upload_key}")
        print(f"Downloaded file: {downloaded_mpd}")
        print("Result: PASS")
        return 0

    except TencentCloudSDKException as e:
        print("\nTencentCloudSDKException occurred:")
        print(str(e))
        return 1
    except Exception as e:
        print("\nException occurred:")
        print(str(e))
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
