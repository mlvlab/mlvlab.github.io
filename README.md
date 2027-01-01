# MLV Lab 홈페이지 운영 안내

홈페이지는 **Notion의 내용과 GitHub의 디자인·이미지 백업**으로 관리합니다. 기존 Google Sites를 수정하거나 유지할 필요 없이 GitHub Pages가 HTML과 이미지를 제공합니다.

- 사이트: [mlvlab.github.io](https://mlvlab.github.io/)
- 저장소: [mlvlab/mlvlab.github.io](https://github.com/mlvlab/mlvlab.github.io)
- Notion: [MLV Lab homepage DB](https://app.notion.com/p/mlvku/MLV-Lab-homepage-DB-3ff587eaf1a280eea5a6dcd3e8f61afe)

```text
Notion DB → fetch_notion.py → build/ 데이터 + site/img/ 이미지
          → render.py → validate_site.py → GitHub Pages
```

## 평소에는 이렇게 관리합니다

1. Notion의 해당 DB에서 내용을 수정합니다. 논문은 Publications, 소식은 News, 멤버는 People입니다.
2. 새 이미지와 교체 이미지는 `Photo File`, `Thumbnail File`, `Image File`에 **파일을 직접 업로드**합니다.
3. GitHub Actions의 **Build site from Notion and deploy → Run workflow**를 실행하면 바로 새 빌드를 요청할 수 있습니다. 자동 빌드는 6시간 간격으로 예약되어 있으며 실제 시작·완료 시각은 GitHub 상황에 따라 늦어질 수 있습니다.
4. Actions 실행이 성공했는지와 실제 홈페이지에서 수정 내용이 보이는지 확인합니다.

`Show on Site` 체크를 끄면 행을 삭제하지 않고 숨길 수 있습니다. 페이지 본문에만 글을 적어서는 대부분의 DB에 반영되지 않으므로 아래의 **열 이름**을 사용해 주세요. 열 이름과 Site Content의 `Key`는 코드가 그대로 읽으므로 임의로 바꾸지 않습니다.

레이아웃, 메뉴, 고정 안내 문구는 `template.html`에서 관리합니다. `main`에 변경을 올리면 자동 빌드가 시작됩니다. 도메인 설정은 콘텐츠 관리와 별도이며 이 저장소의 이미지 보존·백업 작업에서 변경하지 않습니다.

상단 로고는 `assets/logo/`의 PNG 파일로 관리합니다. 기본 상태에서는 `mlv_logo_white.png`, 스크롤하거나 모바일 메뉴를 열어 헤더 배경이 흰색으로 바뀌면 `mlv_logo_blue.png`를 표시합니다. `render.py`가 일반 빌드와 `--snapshot` 빌드 모두에서 두 파일을 배포 폴더에 복사합니다.

오른쪽 하단에는 투명 배경의 흰색 로고인 `assets/logo/kaist_logo_trans(white).png`를 별도 배경 없이 표시합니다. 이 파일도 일반 빌드와 `--snapshot` 빌드 모두에 포함합니다.

Home, Research, Publications, Teaching, MLV TV, Contact, Openings의 상단 배경은 `assets/bg/soc2.jpeg`를 사용합니다. `render.py`가 일반 빌드와 `--snapshot` 빌드 모두에 이 파일을 포함하며, 공통 배경을 교체하려면 이 파일을 수정합니다.
사진 속 `KRAFTON × SoC` 간판을 각 배너의 정중앙에 맞춥니다. `template.html`의 `.banner.hero`에서 `--hero-focus-x`와 `--hero-focus-y`가 원본 사진 속 간판 위치(가로 `0.515`, 세로 `0.78`)를 지정합니다. 화면 너비와 배너 높이에 맞춰 간판을 중앙에 두면서 여백이 생기지 않는 최소 크기를 계산하며, 블러는 사용하지 않습니다.

## 논문과 썸네일 추가

### 홈페이지 주소 공유 시 대표 이미지

카카오톡·Slack 등에 홈페이지 주소를 붙여 넣었을 때 사용할 대표 이미지는 GitHub의 `assets/social/mlv-lab-20261030.png`입니다. 파란 배경의 MLV 로고와 KAIST 문구를 사용합니다. 공유 제목은 **MLV Lab | KAIST**, 설명은 **Machine Learning and Vision Lab at KAIST**이며 `social-meta.html`에서 관리합니다. Notion을 수정할 필요는 없습니다.

`render.py`가 일반 빌드와 복구용 `--snapshot` 빌드 모두에서 이미지를 배포하고, 루트 페이지 및 기존 `/home` 주소의 HTML에 같은 공유 정보를 넣습니다. `#/publications` 등 메뉴 주소도 같은 홈페이지 대표 이미지를 사용합니다. 공유 주소는 `https://mlv.kaist.ac.kr/`이며 Notion의 `site_url` 값과 별도로 관리합니다.

나중에 이미지를 교체할 때는 새 파일명을 사용하고 `social-meta.html`의 이미지 URL·크기·설명과 `render.py`의 복사 파일명을 함께 수정합니다. 메신저가 이전 정보를 저장해 두었다면 새 이미지 표시가 늦어질 수 있습니다.

### 논문별 그림

Publications에 새 행을 만들고 다음 항목을 입력합니다.

| 열 | 입력할 내용 |
|---|---|
| `Title` | 논문 제목 |
| `Year` | 발표 연도, 숫자 |
| `Type` | `Conference`, `Journal`, `Workshop`, `Preprint`, `Thesis`, `Book chapter` 등 기존 분류 |
| `Authors` | 저자를 쉼표로 구분한 문자열 |
| `Venue`, `Venue (short)` | 학회·저널 전체 이름과 짧은 이름 |
| `Paper Link` | 논문 URL |
| `Thumbnail File` | 논문을 대표하는 이미지, 움직이는 GIF 또는 MP4 파일 1개 |
| `MLV Members` | 저자에 해당하는 People 행과 관계 연결 |
| `Research Topics` | 해당 연구 주제와 관계 연결 |
| `Code`, `Video`, `Slides`, `Poster`, `Project Page`, `Demo`, `Supplement` | 필요한 추가 링크 |
| `Presentation`, `Collaboration`, `Note` | Oral 등 발표 정보, 협력기관, 추가 설명 |
| `Order`, `Show on Site` | 순서와 표시 여부 |

- 순번 자동 배정을 사용하는 테이블은 전체 논문을 `Order` 내림차순으로 표시합니다. 연도 필터에서도 같은 순서를 유지합니다. 새 논문은 `Order`를 비워 두면 다음 빌드에서 자동으로 정수 순번을 받습니다.
- 썸네일은 `Thumbnail File`에 파일 1개를 직접 올리면 됩니다. 기존 Figures 이미지와의 연결이나 `Thumbnail` / `Thumbnail URL`도 읽지만 외부 URL의 접근 권한·만료에 영향을 받습니다. 논문 아래 **Video** 링크는 기존처럼 별도로 사용할 수 있습니다.
- JPG·PNG는 WebP, 움직이는 GIF는 애니메이션 WebP로 변환합니다. 목록에서는 최대 560px로 줄인 파일이 더 작을 때 사용하며, 클릭하면 큰 이미지를 불러옵니다.
- MP4는 소리를 제거하고 H.264로 변환합니다. 목록용 영상은 긴 변 최대 560px, 최대 24fps로 만들고, 확대용 영상은 긴 변 최대 1400px로 따로 저장합니다. 짧은 시연 영상을 권장합니다.
- GIF와 MP4는 먼저 정지 화면을 보여주고 화면 안에 머무를 때만 미리보기를 재생합니다. 브라우저가 동작 줄이기나 데이터 절약을 요청하면 썸네일을 클릭해 재생할 수 있습니다.
- `MLV Members`를 연결해야 멤버별 논문 조회에 포함됩니다. 저자 이름에 버튼이 붙으려면 `Authors`의 이름도 People의 영문 이름과 맞아야 합니다.
- Publications의 `Research Topics`를 연결하면 다음 빌드부터 Research 페이지의 **Related papers**와 논문 수, Publications의 주제 필터에 함께 반영됩니다. Research 목록은 Publications와 같은 순서로 최대 10편을 표시하며, 남은 논문 수는 목록 아래의 **+N more**로 안내합니다. **+N more** 또는 **Open in Publications**를 누르면 해당 topic의 전체 목록을 확인할 수 있습니다. Topic에 표시하는 논문 수는 전체 개수입니다. Topics DB의 `Related Publications`는 사용하지 않습니다.
- `Presentation`에 Gold Star, Spotlight, Oral, Highlight가 있으면 해당 배지가 표시됩니다. 별도의 `Highlight` 체크박스는 현재 화면에서 사용하지 않습니다.

## 글자 색으로 강조하기

### News에서 특정 단어 강조

News DB에 **`Display text`**라는 열을 추가하고 유형을 **텍스트(Text)**로 선택합니다. 해당 소식의 전체 문장을 이 칸에 넣은 뒤 강조할 단어만 선택해 Notion의 글자 색이나 굵게를 지정합니다. 예를 들어 `Seven papers …`를 넣고 `Seven`에 파란색과 굵게를 적용합니다. Notion의 텍스트 속성은 서식을 지원하고, API에는 글자별 색과 굵기 정보가 포함됩니다. ([텍스트 속성 안내](https://www.notion.com/help/database-properties), [서식 데이터 안내](https://developers.notion.com/reference/rich-text))

- `Display text`에 내용이 있으면 홈페이지와 검색에 이 문장을 사용합니다. 관리용 `News title`은 그대로 두어도 됩니다.
- `Display text`가 없거나 비어 있으면 기존 `News title`을 사용합니다. 기존 소식 전체를 옮길 필요는 없습니다.
- 기본 글자 색, 굵게, 링크, 배경색을 지원합니다. 홈페이지의 가독성에 맞춘 색조로 표시하므로 Notion과 픽셀 단위로 같지는 않습니다.
- 제목 속성에서 글자 색을 지정할 수 없다면 `Display text`를 사용합니다. 일반 텍스트로 작성하고 Notion의 서식 도구를 사용하며, HTML이나 색상 코드를 입력하지 않습니다.
- 기존 `Link 1`–`Link 3`, `Link Label 1`–`Link Label 3`도 문장 뒤에 계속 붙습니다.

현재 예외: 2026-09-26 NeurIPS 2026 합격 소식의 `Seven`만 홈페이지에서 파란색·굵게 표시하며, 바로 뒤의 `papers`는 기본 글자색으로 표시합니다. 연구실 Notion 연결에 직접 접근할 수 없어 `template.html`의 `newsDisplaySegments`에서 해당 날짜와 전체 문장이 정확히 일치할 때만 적용합니다. 그 밖의 단어의 서식은 유지하며, 이 부분까지 Notion에서만 관리하려면 해당 예외를 제거하면 됩니다.

### 논문 협업 기관과 News의 기업명 색 자동 표시

Publications의 **`Collaboration`**과 **News 문장**에 아래 기관 이름을 평소처럼 적으면 해당 이름에 자동으로 색을 넣고 **굵게** 표시합니다. 예: `TwelveLabs, Microsoft, Amazon AGI team`에서 Microsoft와 Amazon이 각각 강조됩니다. 링크, 쉼표, 나머지 문장은 유지합니다. News는 기존 소식과 새 소식 모두 적용되며, Notion에서 기관명에 색을 따로 지정할 필요가 없습니다. 기관명에는 자동 브랜드 색이 우선하고, 나머지 단어에는 Notion의 색과 굵기를 사용합니다.

| 기관 | 표시 방식 | 인식 예시 |
|---|---|---|
| Google | 글자별 파랑·빨강·노랑·초록, Cloud AI는 진한 회색 | `Google`, `Google Cloud AI` |
| Microsoft | 글자 묶음별 주황·초록·파랑·노랑 | `Microsoft` |
| Amazon | 선명한 주황색 | `Amazon`, `Amazon Inc`, `Amazon AGI team` |
| Wisconsin–Madison | 빨간색 | `University of Wisconsin-Madison`, `Univ. of Wisconsin-Madison`, `Wisconsin-Madison`, `UW-Madison` |
| Meta / Facebook / UNIST | 파란색 / 파란색 / 남색 | `Meta`, `Facebook`, `UNIST` |
| Korea University | 짙은 빨간색 | `Korea Univ`, `Korea Univ.`, `Korea University` |
| TwelveLabs | 논문은 라벤더, News는 진한 회색 | `TwelveLabs` |
| Hyundai Mobis | 논문에서만 빨간색 | `Hyundai Mobis` |
| Adobe | 빨간색 | `Adobe`, `Adobe Research` |
| Seoul National University | 파란색 | `Seoul National Univ`, `Seoul National Univ.`, `Seoul National University` |
| Snapchat / Snap | 노란색 | `Snapchat`, `Snap Inc.`, `Snap Inc` |
| KIST / NUIST | 주홍색 / 파란색 | `KIST`, `NUIST` |
| University of Florida | 짙은 파란색 | `Univ. of Florida`, `Univ of Florida`, `University of Florida` |
| KT | 빨간색 | `KT` |
| NEC | 짙은 파란색 | `NEC`, `NEC Lab America` |
| Naver | 초록색 | `Naver`, `NAVER`, `Naver AI Lab` |
| Kakao / KakaoBrain | 노란색 | `KakaoBrain`, `Kakao Brain`, `Kakao` |
| DeepMind | 파란색 | `DeepMind` |

Publications의 `Collaboration`에 `한화비전`, `한화 비전`, `Hanwha Vision` 중 하나를 입력하면 협업 기관 줄에 **Hanwha Vision**이 주황색으로 표시됩니다. News에서는 입력한 표기를 유지합니다.

대소문자와 일반 하이픈/긴 대시 표기를 인식합니다. 기관 색은 **협업 기관 줄과 News 본문**에 적용하며 논문 제목이나 저자 이름의 색은 바꾸지 않습니다. URL·이메일 주소와 `Amazonian`처럼 기관명이 일부에 포함된 다른 단어에는 적용하지 않습니다. 목록에 없는 기관은 기본 색을 유지합니다. 기존 홈페이지의 기관별 색 조합을 따릅니다. Amazon은 선명한 주황색, Snapchat과 Google의 두 번째 `o`·Microsoft의 `ft`는 밝은 노란색으로 표시합니다. Wisconsin–Madison은 [공식 Badger Red](https://brand.wisc.edu/visual-identity/colors/)를 사용합니다. 추가 기관이나 색상 변경은 `template.html`의 `institutionMatches`, `collaborationName`과 색 스타일에서 관리합니다.

이 기능을 포함한 코드가 배포된 뒤에는 Notion을 수정하고 기존과 같이 **Build site from Notion and deploy → Run workflow**를 실행하면 됩니다. 토큰이나 connection을 다시 설정할 필요는 없습니다.

추가 기관의 색상 참고: [KIST CI](https://kist.re.kr/ko/intro/kist-ci.do), [Florida Core Blue](https://brandcenter.ufl.edu/colors/), [KT CI](https://corp.kt.com/eng/html/intro/design/design.html), [NUIST VI A29](https://nuist.nuist.edu.cn/_upload/article/files/e5/fb/0c41482a421cbfc91651ac209929/32455db7-6291-4cbc-8500-1cbde263391f.pdf), [NAVER](https://www.navercorp.com/company/brandGuide), [Kakao 계열 노랑](https://developers.kakao.com/docs/en/kakaologin/design-guide). NEC와 DeepMind의 파란색은 홈페이지 표시용 색조이며 공식 CI 수치를 의미하지 않습니다.

## 다른 DB의 주요 필드

| DB | 주요 열과 운영 방법 |
|---|---|
| People | `Name`, `Korean Name`, `Group`, `Status`, `Position`, `Email`, `Tel`, `Google Scholar`, `Homepage`, `CV`, `Research Interests`, `Photo File`. 졸업생은 `Graduated`, `After Graduation`도 사용 |
| News | `News title`, `Date`, 서식이 필요한 소식은 선택적으로 `Display text`, 추가 링크는 `Link 1`–`Link 3`, `Link Label 1`–`Link Label 3`. 전환된 테이블은 날짜와 관계없이 `Order`가 큰 소식부터 표시 |
| Research Topics | `Topic`, `Description`, `Order`. Home, Research, Publications에 공개된 주제의 `Topic` 이름을 `Order` 순서대로 표시합니다. `Description`에서 문구를 선택하고 `⌘K`(Windows `Ctrl+K`)로 웹 링크를 넣으면 Research 페이지에서 파란색 밑줄로 표시되고 새 탭에서 열립니다. 굵은 글씨와 줄바꿈도 유지됩니다. 주제별 논문 목록은 Publications의 `Research Topics`에서 자동 생성됩니다. |
| Figures | `Caption`, `Image File`, `Topic`, 선택적으로 `Publication`. Topic·Publication 관계는 각각 첫 번째 항목만 사용 |
| Teaching | `Semester`, `Year`, `Term`, `Course`, `Code`, `Note`, `Institution`. 연도 내림차순, 같은 해는 Fall 먼저, 다음 Course 이름순 |
| Photos | `Caption`, `Image File` |
| Highlights | `Caption`, `Image File`. 모든 행을 숨기면 홈에서 이 영역만 생략. `Link` 열은 현재 슬라이드에서 사용하지 않음 |
| MLV TV | **외부 채널 영상만** 등록합니다. `YouTube URL` 또는 `YouTube ID`를 입력하고 `Show on Site`를 켭니다. |
| Site Content | `Key`, `Value`, 일부 행의 페이지 본문. 아래 표 참고 |

### MLV TV 영상 등록

[MLV TV](https://www.youtube.com/@mlvtv)의 공개 영상은 홈페이지가 6시간마다 채널의 전체 업로드 목록에서 자동 수집합니다. 연구실 채널에 올린 영상은 Notion에 다시 등록할 필요가 없습니다.

1. 홈페이지에도 소개할 **외부 채널 영상**만 MLV TV DB에 한 행씩 추가합니다.
2. `YouTube URL`에 영상 링크를 붙여 넣거나 `YouTube ID`에 11자리 ID를 입력합니다. 일반 링크, youtu.be, Shorts, live, embed 링크를 지원합니다.
3. `Show on Site`를 켭니다. `Title`을 입력하면 홈페이지에서 그 제목을 사용하고, 비우면 YouTube 제목을 사용합니다. 나중에 해당 영상을 내리려면 `Show on Site`를 끕니다.

두 출처의 영상은 YouTube 실제 게시 시각(UTC) 기준으로 최신순으로 섞여 표시됩니다. 동일한 영상은 한 번만 나오며, 게시 후 7일 동안 `NEW`가 붙습니다. `Order`나 게시 날짜를 입력할 필요가 없습니다. 일부 공개 영상 중 기존에 게시한 ‘MLV 드론 만들기 from scratch!!’ 1편만 예외로 유지합니다.

빌더는 전체 재생목록에서 제목과 공개 여부를 확인하고 새 ID의 게시 시각은 최근 피드와 영상 페이지에서 가져옵니다. 전체 목록을 읽을 수 없으면 마지막으로 저장한 목록과 최근 피드를 사용합니다. 최초 실행 시에는 `mlv_tv_catalog.json`의 검증된 메타데이터를 사용합니다. 외부 영상은 캐시에 있어도 Notion에 공개 행이 있어야 표시됩니다.

### Order 입력과 자동 배정

순번 자동 배정을 사용하는 DB에서는 숨김 행을 포함해 각 행에 서로 다른 1 이상의 숫자를 사용합니다. Home Highlights에서 `17`과 `16` 사이에 슬라이드를 넣으려면 새 행의 `Order`에 `16.5`를 입력하세요. 직접 입력한 소수점 값은 그대로 유지됩니다.

`Order`를 비워 두면 빌드가 DB 최댓값보다 큰 첫 정수부터 생성 시각이 빠른 순서로 번호를 저장합니다. 최댓값이 `16.5`이면 `17`부터, 빈 DB에서는 `1`부터 시작합니다. 자동 배정에는 배포용 노션 연결의 페이지 수정 권한이 필요합니다. Teaching과 Site Content에는 Order가 없습니다.

| 테이블 | 전환할 때 번호를 매기는 방법 | 홈페이지 표시 순서 |
|---|---|---|
| Publications | 기존 Order가 가장 큰 논문부터 1, 2, 3, … | 전체 논문의 새 Order 내림차순 |
| News | 기존 공개 목록의 첫 소식에 가장 큰 정수를 주고 아래로 갈수록 1씩 감소. 숨김 행에는 공개 목록보다 작은 번호 배정 | 새 Order 내림차순 |
| Photos, Home Highlights | 기존 Order가 가장 큰 행부터 1, 2, 3, … 부여하고 기존 빈 값은 마지막에 배정 | 새 Order 내림차순 |

네 DB의 설명에는 `홈페이지 정렬 = Order DESC`가 한 줄로 들어 있습니다. 빌드는 이 문구가 있는 테이블에 순번 자동 배정과 내림차순 정렬을 적용합니다. 개인 복제본의 기본 보기에서 Order 오름차순으로 확인한 뒤 운영 페이지의 같은 이름 테이블을 복제본 테이블로 교체합니다. 다음 빌드부터 교체한 테이블별로 적용되며 별도의 GitHub 변수 변경은 필요하지 않습니다.

전체 DB를 한꺼번에 이전하는 경우 GitHub Actions 변수 `NOTION_INTEGER_ORDER=migrating`으로 빌드를 일시 중지할 수 있습니다. 기본값과 `false`는 위 네 테이블의 설명을 확인합니다. `true`는 People, Research Topics, Research Figures까지 모두 정수 전환을 완료했을 때 사용하는 전체 적용 옵션입니다. 원본에서 기존 행의 번호만 변경할 때는 운영 페이지 ID에 맞는 변경표를 준비하고 `python migrate_order.py /path/to/order_changes.csv`로 확인한 뒤 같은 명령에 `--apply`를 붙입니다.

People은 김현우 교수님이 1번이고, 이번 재배정에서는 2번부터 졸업생, 이어서 기존 순서대로 현 구성원에게 정수를 부여합니다. 현 구성원은 그룹 안에서 `Order` 오름차순입니다. 박사·석사 졸업생 표는 각각 `Graduated`의 연월 내림차순, 같은 연월은 `Order` 오름차순이며, 졸업 연월이 비어 있으면 마지막에 표시합니다.

People의 현재 멤버는 `Status = Current`를 사용합니다. `Group`은 기존 값인 `Faculty`, `Post-doctoral researcher`, `Ph.D. Student`, `Master Student`, `Undergraduate Student`, `Intern`, `Doctoral Alumni`, `Master's Alumni`를 유지해 주세요. 임의의 새 그룹 이름은 현재 템플릿에 표시되지 않을 수 있습니다. 교수 소개는 첫 번째 `Faculty` 행의 본문에서 Heading 2인 **About Me**, **Awards** 아래 내용을 읽습니다.

## Site Content에서 바꿀 수 있는 내용

각 행의 `Key`는 아래 값을 유지하고 `Value`를 수정합니다.

| Key | 역할 |
|---|---|
| `lab_name`, `lab_short_name` | 연구실 전체 이름·짧은 이름. 홈 제목, 상단 이름, footer 등에 반영 |
| `pi_email`, `apply_email`, `google_scholar` | 연락처·지원 이메일·Scholar 링크 |
| `home_intro` | 홈 소개 본문 |
| `contact_address_en`, `contact_address_ko` | 영문·국문 주소. 영문 주소 첫 줄은 Contact 상단, 첫 두 줄은 footer에도 표시 |
| `contact_map_embed_url`, `contact_map_link` | 지도 임베드 주소와 지도 열기 링크 |
| `contact_calendar_embed_url` | 달력 임베드 주소 |
| `openings_title`, `openings_en`, `openings_ko` | 모집 제목·영문·국문 본문 |
| `openings_open` | 문자열 `true`이면 모집 중, `false`이면 Closed. 모집 페이지 자체는 유지 |
| `home_news_count` | 홈에 처음 표시할 뉴스 개수, 기본 10 |
| `home_new_count` | 최신 뉴스에 NEW를 붙일 개수, 기본 5. **0이면 배지 숨김** |
| `youtube_url`, `facebook_url`, `x_url` | SNS 링크 |
| `youtube_icon_url`, `facebook_icon_url`, `x_icon_url` | SNS 아이콘 이미지 주소 |
| `home_hero_image_url`, `research_banner_url` | 현재 상단 배너에 사용하지 않음. 공통 배경은 저장소의 `assets/bg/soc2.jpeg` 사용 |
| `home_collaborators_image_url` | 기존 협력기관 이미지의 백업용 주소. 홈에는 `assets/collaborators/`의 개별 PNG를 표시 |
| `logo_url`, `banner_people_url`, `banner_photos_url` | 로고·People/Photos 배너 주소 |
| `youtube_channel_id`, `youtube_auto_sync` | 자동 수집할 채널 ID와 사용 여부. 문자열 `false`로 자동 수집 중지 |

`home_intro`, `contact_address_en`, `contact_address_ko`, `openings_en`, `openings_ko`는 **행의 페이지 본문이 있으면 본문을 우선**합니다. 그 밖의 행도 Value가 `(`로 시작하면 본문을 읽습니다. 본문을 사용하는 행에서 Value만 바꾸고 결과가 그대로라면 페이지 안쪽 내용을 확인하세요.

- 뉴스의 `New` 체크박스는 사용하지 않습니다. 목록 맨 위의 `home_new_count`개에 자동으로 배지가 붙습니다. 개수에는 0 이상의 정수를 입력해 주세요.
- **Supports & Collaborators** 로고를 추가하려면 `assets/collaborators/`에 PNG를 넣고 `template.html`의 `COLLABORATORS`에 파일명(확장자 제외), 대체 텍스트, 한 칸에서 차지할 너비(%)를 추가하세요. 기기의 동작 줄이기 설정과 관계없이 세 줄이 번갈아 반대 방향으로 움직입니다. 제목 옆 버튼으로 전체를 일시정지하거나 다시 재생할 수 있으며, 인쇄할 때만 모든 로고를 고정된 격자로 표시합니다.
- 본문은 문단, 굵게, 링크, 기본 목록 위주로 작성합니다. 중첩 블록, 표, 토글, 본문 이미지, 콜아웃은 홈페이지로 자동 복제되지 않으며 제목·인용문의 Notion 디자인도 그대로 보존되지 않습니다.
- Site Content의 이미지 행은 `Image File`에 첨부한 파일을 우선합니다. 파일이 없으면 기존 `Value`의 URL과 저장소 백업을 순서대로 확인합니다. 홈 배경과 협력사 로고는 계속 `assets/`의 파일을 표시합니다.

## Google Sites와 이미지 보존

새 사이트는 빌드 때 이미지를 다운로드해 `site/img/`에서 직접 제공합니다. 방문자가 Notion의 임시 이미지 주소나 기존 Google Sites에서 그림을 불러오지 않습니다.

이미지 원본은 **Notion File → 외부 URL → 저장소 snapshot** 순서로 사용합니다. Google Sites의 `googleusercontent.com/sitesv/…` 주소는 만료되거나 외부에서 접근할 수 없어 건너뜁니다. 새 이미지·교체 이미지는 해당 DB의 `… File`에 직접 업로드하고, 기존 URL만 남아 있는 중요 이미지도 파일로 옮겨 주세요.

`snapshot/`은 삭제하지 않습니다. 데이터와 이미지의 복사본이며, 행의 고유 ID를 우선하고 기존 공개본에는 이름·논문 제목·사진 설명으로 대체 이미지를 연결합니다. 기존 공개본에는 Notion ID가 없으므로 설명이 같은 여러 사진은 원래 순서에 의존합니다. 이런 사진을 재정렬하거나 설명을 바꿀 때는 `Image File`도 함께 등록하는 것이 정확합니다. 갱신 시 이전 이미지는 `manifest.json`의 `archive`에 보존하므로 숨겼다가 다시 표시할 때도 복구할 수 있습니다. 모든 신규 이미지가 자동으로 저장소에 커밋되는 것은 아니므로 아래 갱신 절차를 사용합니다.

기존 Google Sites를 삭제하더라도 별도로 연결한 Google Drive의 논문·CV, Google Calendar, YouTube 등의 파일·공개 권한은 각각 유지해야 해당 링크가 계속 작동합니다.

## 백업과 복구

### 자동 백업과 배포 검사

MP4가 포함된 빌드와 백업 검증에는 `ffmpeg`(libx264 포함)와 `ffprobe`가 필요합니다. GitHub Actions에서는 자동으로 준비하며, 로컬 macOS에서는 `brew install ffmpeg`로 설치할 수 있습니다. 백업에는 목록용 파일과 확대용 파일이 모두 포함됩니다.

Actions는 생성한 사이트를 `validate_site.py`로 검사하고, **site-backup**이라는 다운로드 가능한 artifact를 **90일** 보관하도록 요청합니다. 실제 보관 기간은 GitHub 조직·저장소 정책의 제한을 받을 수 있습니다. 장기 보관할 실행의 백업은 만료 전에 내려받으세요.

**Notion 조회가 실패하면 오래된 데이터로 자동 대체해 배포하지 않습니다.** 실패 원인을 수정하고 빌드를 다시 실행합니다. 마지막으로 성공한 사이트를 새 배포로 덮어쓰지 않도록 하는 동작이며, `snapshot/`은 필요할 때 선택하는 수동 복구 수단입니다.

### 저장소 snapshot 갱신

현재 서비스 중인 사이트에서 데이터와 이미지를 가져오려면:

```bash
python refresh_snapshot.py --from-site https://mlvlab.github.io/
```

공개 사이트에는 Notion 고유 ID가 포함되지 않습니다. 이미 ID가 보관된 snapshot은 이 명령으로 덮어쓰지 못하게 보호하며, 그 경우 아래 `--from-build` 방식을 사용합니다.

새 Notion 데이터로 만든 로컬 빌드에서 가져오려면:

```bash
python fetch_notion.py
python render.py
python validate_site.py
python refresh_snapshot.py --from-build
```

갱신 결과를 검토한 뒤 `snapshot/` 변경 사항을 Git에 저장합니다. 공개 사이트의 이전 배포를 백업하는 것과 Notion의 최신 변경 내용을 백업하는 것은 다릅니다. 후자는 새 빌드가 성공한 뒤 갱신해야 합니다. Notion 자체의 내보내기도 함께 보관하면 원본 편집 내용을 복구하는 데 도움이 됩니다.

### Notion 없이 수동 복구·미리 보기

```bash
pip install -r requirements.txt
python validate_site.py --snapshot
python render.py --snapshot
open site/index.html
```

이 명령은 **저장소 snapshot 시점**의 사이트를 로컬에 생성합니다. 자동으로 원격 사이트에 배포하거나 최신 Notion을 복구하지 않습니다. 복구가 필요한 경우 결과를 확인한 뒤 별도로 배포해야 합니다.

`python validate_site.py`는 일반 빌드의 `build/site_data.json`, `build/assets.json`, `site/img/`를 검사합니다. `--snapshot`은 저장소의 snapshot 데이터·manifest·이미지 파일을 검사합니다.

화면 동작을 수정했다면 Node.js 22 이상에서 `node --test tests/test_frontend.cjs`로 빈 Highlights, 뉴스 전체 보기, NEW 배지 등의 회귀 검사를 실행할 수 있습니다.

## 연결 설정과 문제 확인

- Notion integration은 해당 상위 페이지와 10개 데이터 소스에 읽기 권한이 있어야 합니다. 페이지의 Connections에서 연결 상태를 확인합니다.
- GitHub의 **Settings → Secrets and variables → Actions**에 `NOTION_TOKEN`을 저장합니다. 토큰은 저장소 파일에 넣지 않습니다.
- GitHub Pages의 Source는 **GitHub Actions**입니다.
- **DB를 다른 워크스페이스로 옮겼을 때** (예: 개인 계정 → 연구실 계정): `config.json`의 `parent_page`에 옮겨진 "MLV Lab homepage DB" 페이지 링크(또는 ID)를 넣으면, 빌더가 그 아래의 10개 DB를 **제목(People, Publications, Research Topics, Research Figures, News, Teaching, Photos, MLV TV, Home Highlights, Site Content)으로 찾아** 씁니다. 아래 `data_sources` ID는 제목을 못 찾았을 때의 예비값이므로 DB 제목은 바꾸지 마세요. 새 워크스페이스에서 만든 integration을 그 페이지의 Connections에 추가하고 `NOTION_TOKEN`을 새 토큰으로 바꾸는 것까지 해야 합니다.
- 수정이 반영되지 않으면 최신 Actions 결과 → `Show on Site` → 열 이름/Key → 실제 본문/Value 우선순위 순으로 확인합니다.
- 이미지가 없으면 `… File` 업로드, 파일 접근 가능 여부, 빌드의 이미지 경고·검사 결과를 확인합니다.

## 주요 파일

| 파일 | 역할 |
|---|---|
| `config.json` | `parent_page`(DB들이 있는 상위 페이지), 예비 데이터 소스 ID, 이미지 크기, 기본 YouTube 채널 |
| `fetch_notion.py` | Notion 데이터·이미지 읽기, snapshot 대체 이미지 연결 |
| `mlv_tv.py`, `mlv_tv_catalog.json` | MLV TV 채널 수집, 게시 시각 캐시, 기존 일부 공개 영상 1편 유지, 외부 영상과 통합 |
| `publication_media.py` | 논문 썸네일의 WebP·MP4 변환과 영상 검증 |
| `render.py` | 데이터와 template으로 사이트 생성, `--snapshot` 수동 복구 |
| `template.html` | 화면 디자인·메뉴·표시 기능 |
| `validate_site.py` | 생성 사이트·이미지의 배포 전 검사 |
| `refresh_snapshot.py` | 공개 사이트 또는 로컬 빌드로 snapshot 갱신 |
| `snapshot/` | 저장소에 보관하는 데이터·이미지 백업 |
| `.github/workflows/deploy.yml` | 6시간 간격/수동/main 변경 빌드, 검사, 백업, Pages 배포 |

`build/`와 `site/`는 생성 결과로 Git에서 제외합니다. 자동 실행은 snapshot 변경을 저장소에 자동 커밋하지 않습니다.
