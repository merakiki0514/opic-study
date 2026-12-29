# Plan: 구현 계획

요구사항은 [PRD.md](PRD.md)를 따른다.

## 역할
| 모델 | 담당 |
|---|---|
| Opus | 기획, 설계, 초기 데이터 교정·번역, 코드 검토, 최종 확인 |
| Sonnet | 앱 코드와 테스트 작성, 검토에서 나온 수정 |
| Haiku | 단순 삭제·재배치 |

## 구조
```
app.py                       시작점: 기기 판별, 메뉴
opic/
  storage.py                 CSV 읽기·쓰기, GitHub 동기화, 행 단위 병합
  memory.py                  기억률, 상태, 출제 가중치
  grading.py                 답안 채점
  compose.py                 카드 만들기, 작문 채점
  ui.py                      기기 판별, 공통 스타일, 저장소 연결
  components/cards/index.html  끌어놓기 카드
views/
  quiz.py  compose.py  dashboard.py  add.py  manage.py
data/                        words.csv, idioms.csv, reviews.csv
tests/                       핵심 로직 및 화면 테스트
단어.txt, 숙어.txt             원본 (수정하지 않음)
```
`memory`, `grading`, `compose`는 Streamlit을 쓰지 않는 순수 함수로 두어 단독으로 테스트한다.

## 단계
1. 원본 txt를 CSV로 변환 (오타 교정, 한글 예문 번역)
2. 핵심 로직 + 테스트
3. 화면 5개 + 끌어놓기 카드
4. 코드 검토와 수정
5. PC·폰 크기에서 실제 동작 확인
6. GitHub 업로드, Streamlit Cloud 배포 (사용자 승인 후)

## 완료 기준
- PRD의 F1~F5가 실제 브라우저에서 동작한다.
- 테스트가 모두 통과한다.
- 앱을 껐다 켜도 추가한 항목과 학습 기록이 남아 있다.
