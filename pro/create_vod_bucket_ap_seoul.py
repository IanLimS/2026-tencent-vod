#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys

from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException

from vod_storage_common import (
    DEFAULT_ENDPOINT,
    DEFAULT_REGION,
    build_cos_client,
    build_vod_client_2024,
    create_storage_bucket,
    log,
    now_tag,
    require_secrets,
    resolve_cos_bucket_name,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create VOD storage bucket in ap-seoul")
    parser.add_argument("--sub-app-id", type=int, default=1500059787, help="Professional VOD SubAppId")
    parser.add_argument("--region", default=DEFAULT_REGION, help="VOD API region")
    parser.add_argument("--storage-region", default=DEFAULT_REGION, help="Storage region")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="VOD API endpoint")
    parser.add_argument("--storage-name", default=f"vod-storage-{now_tag()}", help="Storage logical name")
    args = parser.parse_args()

    try:
        secret_id, secret_key = require_secrets()

        log("Step 1/2: Create VOD storage bucket")
        vod_client = build_vod_client_2024(secret_id, secret_key, args.region, args.endpoint)
        bucket_id = create_storage_bucket(vod_client, args.sub_app_id, args.storage_region, args.storage_name)

        log("Step 2/2: Resolve COS bucket name")
        cos_client = build_cos_client(secret_id, secret_key, args.storage_region)
        cos_bucket_name = resolve_cos_bucket_name(cos_client, bucket_id)

        result = {
            "sub_app_id": args.sub_app_id,
            "bucket_id": bucket_id,
            "cos_bucket_name": cos_bucket_name,
            "storage_region": args.storage_region,
            "endpoint": args.endpoint,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except TencentCloudSDKException as e:
        print(f"TencentCloudSDKException: {e}")
        return 1
    except Exception as e:
        print(f"Exception: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
