# IntentAnalyzer 프롬프트 파일 구조 분석

## 1. 프롬프트 파일 목록 및 역할

| 파일 | 역할 |
|------|------|
| `intent_base.txt` | IntentAnalyzer 시스템 프롬프트 본체. 슬롯 정의, 추출 규칙, intent 분류, 응답 형식 정의. 런타임 변수(`{state}`, `{context}` 등)와 빌드타임 변수(`{slot_definitions}`, `{examples}` 등) 조합 |
| `intent_examples.txt` | Few-shot 예시 모음. `intent_base.txt`의 `{examples}` 자리에 삽입 |
| `slot_definitions/data_source.txt` | data_source 슬롯 정의 (Tool 목록, 파라미터 규칙, 멀티스텝 형식) |
| `slot_definitions/template.txt` | template 슬롯 정의 |
| `slot_definitions/custom_config.txt` | custom_config 슬롯 정의 (섹션, mode, position, length) |
| `slot_definitions/visualization_changes.txt` | visualization_changes 슬롯 정의 (add_types, remove_types) |
| `slot_definitions/other_slots.txt` | format, filename, topic, report_type, special_instructions 슬롯 정의 |
| `edit_type_classification.txt` | 보고서 수정 시 TYPE1/TYPE2/TYPE3 분류용 프롬프트 (IntentAnalyzer와 별개, `_handle_edit_action`에서 사용) |
| `section_revision.txt` | TYPE2 부분 재생성 시 사용하는 프롬프트 |

## 2. intent_examples.txt 예시 분석

### 총 예시 개수: 46개

### 카테고리별 분류

| 카테고리 | 개수 | 대표 예시 |
|----------|------|-----------|
| 인사/기타 intent | 1 | "안녕하세요" → greeting |
| 템플릿 선택 | 2 | "default", "technical" |
| 데이터 소스 + 보고서 생성 (기본) | 4 | "할일 보고서", "상품 보고서 pdf" 등 |
| 데이터 소스 + custom_config 복합 | 4 | "할일 보고서를 텍스트만으로 pdf로", "결론만 넣어서" 등 |
| 섹션 배치 (custom_config.position) | 7 | "핵심요약을 제일 앞에", "결론 뒤에 인사이트 추가" 등 |
| 시각화 변경 (remove_types) | 15 | 차트/표/이미지 제거, section/title 기준, exclude/include/all 모드 |
| 시각화 변경 (add_types) | 7 | 이미지/차트/표 추가, 섹션 지정/미지정 |
| 시각화 복합 (add + remove) | 2 | "차트 다 없애고 결론에만 이미지 넣어줘" 등 |
| 분량 설정 (length) | 6 | "짧게", "자세하게", "500자", "섹션당 2문단" 등 |
| report_type 분류 | 4 | "문서형 보고서", "분석 보고서", "가이드 문서" 등 |
| 멀티스텝 데이터 소스 | 4 | 해커뉴스 체이닝, 피카츄, 해리포터 등 |
| 플러그인 없음 (ask_for_info) | 1 | "CPU 사용량 레포트" |
| 데이터 소스 + 시각화 복합 | 1 | "할일 보고서를 만들고 결론에 표도 넣어줘" |

### 누락된 카테고리

- **trending 도서 관련 예시 0개** (get_trending_books 사용 예시 없음)
- 파일명/형식 단독 예시 없음 (복합 예시에만 포함)

## 3. IntentAnalyzer 프롬프트 로드 방식

`_build_system_prompt()` 메서드 흐름:

1. `load_directory("slot_definitions", ...)` → `slot_definitions/` 하위 **모든 .txt 파일**을 알파벳순 로드 후 결합
2. `load("intent_examples.txt", ...)` → 예시 파일 **전체** 로드
3. `load_for_langchain("intent_base.txt", ...)` → 본체에 위 결과를 삽입

**현재 모든 파일을 항상 전부 로드한다.** 요청 타입에 따른 선택적 로드 로직 없음. 매 LLM 호출마다 전체 슬롯 정의 + 전체 46개 예시가 시스템 프롬프트에 포함됨.

## 4. 요청 타입 사전 판단 가능 여부

### 현재 가능한 판단 축

| 축 | 현재 활용 | 비고 |
|----|-----------|------|
| 상태 기반 (`state`) | ❌ 미활용 | COLLECTING/COMPLETED 구분 가능하나 동일 프롬프트 사용 |
| 키워드 기반 | ❌ 미구현 | 시각화/분량/데이터 키워드로 분류 가능 |
| `awaiting_template_selection` | ✅ 활용 중 | 프롬프트 내 규칙으로만 반영, 예시 필터링은 안 함 |

### 키워드 기반 사전 분류 가능성

- 시각화 키워드: "차트", "표", "이미지", "빼줘", "추가", "제거", "넣어줘"
- 분량 키워드: "짧게", "자세하게", "문단", "자 내외", "자 이상"
- 데이터 키워드: Tool 이름, 플러그인 관련 명사
- 템플릿 키워드: 템플릿 ID, 별칭

## 5. 카테고리 분류안 (선택적 로드 도입 시)

| 카테고리 ID | 포함 예시 수 | 트리거 조건 |
|-------------|-------------|-------------|
| `greeting` | 1 | 항상 포함 (가벼움) |
| `data_source` | ~13 | data_source 슬롯 정의와 함께 |
| `template` | 2 | `awaiting_template_selection=True`일 때만 |
| `custom_config` | ~11 | 섹션/스타일 관련 키워드 감지 시 |
| `visualization` | ~24 | 시각화 관련 키워드 감지 시 |
| `length` | 6 | 분량 관련 키워드 감지 시 |

> 시각화 관련이 24개로 전체의 52%를 차지. 선택적 로드 도입 시 토큰 절약 효과가 가장 큼.
