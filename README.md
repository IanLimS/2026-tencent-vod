## Tencent Cloud VOD 테스트 스크립트 모음

이 저장소의 스크립트는 용도별로 분리되었습니다.

- **VOD Professional 스토리지 관련 산출물**: `pro/` 폴더
- **VOD Standard(FileId) 테스트 스크립트**: 루트의 `vod_standard_category_file.py`

### VOD Professional 사용 안내

Professional 관련 내용은 아래 문서를 확인하세요.

- `pro/README.md`

빠른 실행 예시:

```bash
python3 pro/create_vod_bucket_ap_seoul.py --sub-app-id 1500059787 --region ap-seoul --storage-region ap-seoul --endpoint vod.intl.tencentcloudapi.com
python3 pro/upload_mpd_to_vod_bucket.py --bucket-id <BUCKET_ID_OR_COS_BUCKET> --sub-app-id 1500059787 --storage-region ap-seoul --mpd-path ./pro/sample.mpd --object-key sample.mpd
python3 pro/delete_vod_bucket.py --bucket-id <BUCKET_ID_OR_COS_BUCKET> --sub-app-id 1500059787 --storage-region ap-seoul
```

### VOD Standard(FileId) 테스트 스크립트

`vod_standard_category_file.py`는 VOD Standard 모델에서 아래 동작을 CLI로 제공합니다.

- `list-folders`: Category 목록 조회 (`DescribeAllClass`)
- `list-files`: 파일 목록 조회 (`SearchMedia`, 선택적으로 `--class-id` 필터)
- `create-folder`: Category 생성 (`CreateClass`)
- `upload-mpd`: MPD 업로드 (`qcloud_vod`) 후 필요 시 Category 이동 (`ModifyMediaInfo`)
- `delete-file`: FileId 기반 파일 삭제 (`DeleteMedia`)
- `delete-folder`: Category 삭제 (`DeleteClass`) + 옵션 `--force`로 하위 파일 선삭제

예시:

```bash
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul list-folders
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul list-files --class-id <CLASS_ID>
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul create-folder --name 0-delete-me
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul upload-mpd --mpd-path ./sample.mpd --media-name test --class-id <CLASS_ID>
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul delete-file --file-id <FILE_ID>
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul delete-folder --class-id <CLASS_ID> --force
```

주의:

- `--media-name`은 경로가 아닌 **표시 이름**입니다. `/` 또는 `\\`를 넣지 마세요.
- VOD Standard에서는 실제 COS object key를 직접 지정할 수 없습니다.
