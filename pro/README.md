## VOD Professional 스토리지 스크립트

`pro/` 폴더에는 VOD Professional 관련 산출물만 포함되어 있습니다.

### 포함 파일

- `create_vod_bucket_ap_seoul.py`: SubAppId 기반 `ap-seoul` 스토리지 버킷 생성
- `upload_mpd_to_vod_bucket.py`: 생성된 버킷에 `.mpd` 업로드
- `delete_vod_bucket.py`: 버킷 내 객체 삭제 후 버킷 삭제
- `vod_storage_bucket_e2e_test.py`: 생성→업로드→다운로드 검증→삭제 E2E
- `vod_storage_common.py`: 공통 유틸
- `sample.mpd`: 업로드 테스트용 샘플

### 준비

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export TENCENTCLOUD_SECRET_ID="<YOUR_SECRET_ID>"
export TENCENTCLOUD_SECRET_KEY="<YOUR_SECRET_KEY>"
```

### 1) 버킷 생성 (기본 SubAppId: 1500059787)

```bash
python3 pro/create_vod_bucket_ap_seoul.py \
  --sub-app-id 1500059787 \
  --region ap-seoul \
  --storage-region ap-seoul \
  --endpoint vod.intl.tencentcloudapi.com
```

### 2) MPD 업로드

```bash
python3 pro/upload_mpd_to_vod_bucket.py \
  --bucket-id <BUCKET_ID_OR_COS_BUCKET> \
  --sub-app-id 1500059787 \
  --storage-region ap-seoul \
  --mpd-path ./pro/sample.mpd \
  --object-key sample.mpd
```

### 3) 버킷 삭제

```bash
python3 pro/delete_vod_bucket.py \
  --bucket-id <BUCKET_ID_OR_COS_BUCKET> \
  --sub-app-id 1500059787 \
  --storage-region ap-seoul
```

### 참고

- `BucketId`만 있는 경우 스크립트가 `sub-app-id` 등을 사용해 COS 버킷 후보를 자동 시도합니다.
- 버킷 삭제는 VOD API가 아닌 COS API(`DeleteBucket`)로 수행합니다.
