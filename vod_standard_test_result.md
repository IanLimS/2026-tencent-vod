## VOD Standard(FileId) 실제 E2E 테스트 결과

실행 일시: 2026-04-21
대상: `SubAppId=1500059792`, `region=ap-seoul`
스크립트: `vod_standard_category_file.py`

이번 세션에서 아래 순서로 실제 호출을 수행했습니다.

1. 폴더(Category) 생성
2. MPD 업로드 + 해당 Category 이동
3. FileId 기준 파일 삭제
4. 폴더(Category) 강제 삭제

### 1) create-folder
명령:
```bash
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul create-folder --name 0-delete-me-smoke
```
결과:
- status: `folder_created`
- class_id: `1467081`
- class_name: `0-delete-me-smoke`

### 2) upload-mpd
명령:
```bash
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul upload-mpd --mpd-path ./sample.mpd --media-name test --class-id 1467081
```
결과:
- status: `file_uploaded`
- file_id: `5145403723696796974`
- moved_to_class: `true`
- media_url: `https://1500059792.vod-qcloud.com/79ee99f1vodkr1500059792/216681365145403723696796974/vEsPKFpM590A.mpd`

### 3) delete-file
명령:
```bash
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul delete-file --file-id 5145403723696796974
```
결과:
- status: `file_deleted`
- file_id: `5145403723696796974`

### 4) delete-folder --force
명령:
```bash
python3 vod_standard_category_file.py --sub-app-id 1500059792 --region ap-seoul delete-folder --class-id 1467081 --force
```
결과:
- status: `folder_deleted`
- class_id: `1467081`
- drained_count: `0` (이미 3단계에서 파일 삭제 완료)

## 결론

요청하신 4가지 동작(`folder create`, `mpd upload`, `mpd delete`, `folder delete`)이 VOD Standard 기준으로 실제 호출에서 모두 정상 동작함을 확인했습니다.
`media-name`은 경로가 아닌 표시 이름으로 동작하며, 실제 object path는 VOD가 할당합니다.
