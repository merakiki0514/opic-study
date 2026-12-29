# OPIc 단어·숙어 학습 앱

단어·숙어를 쌓고, 랜덤 퀴즈와 카드 작문으로 익히며, 기억률을 확인하는 앱이에요.

## 이 컴퓨터에서 쓰기

`실행.bat`을 두 번 누르면 돼요. 처음에는 가상환경을 만들고 필요한 것을 설치하느라 시간이 걸려요.
Python 3.10 이상이 필요해요. 브라우저가 열리지 않으면 http://localhost:8501 로 접속해 주세요.

직접 실행하려면:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

데이터는 `data` 폴더의 `words.csv`, `idioms.csv`, `reviews.csv`에 저장돼요. 엑셀로 열 수 있지만,
엑셀로 열어 둔 채로는 앱이 저장하지 못할 수 있어요.

## 폰에서 보기 (같은 Wi-Fi)

1. PC에서 앱을 실행하면 검은 창에 `Network URL: http://192.168.x.x:8501` 이 보여요.
2. 폰을 같은 Wi-Fi에 연결하고 그 주소로 접속해요.
3. 접속이 안 되면 Windows 방화벽에서 Python의 "개인 네트워크" 접근을 허용해 주세요.

같은 Wi-Fi에 있는 사람은 누구나 접속할 수 있으니, 공용 Wi-Fi에서는 쓰지 마세요.
비밀번호를 걸고 싶으면 `.streamlit/secrets.toml`에 `[app]`의 `password`를 넣으세요.
화면은 기기에 맞춰 자동으로 바뀌고, "화면 모드"에서 직접 고를 수도 있어요.

## GitHub와 Streamlit Community Cloud에 배포하기

PC가 꺼져 있어도 폰에서 쓸 수 있어요.

### 1. 저장소 만들기

GitHub에서 저장소를 만들고 이 폴더의 파일을 `main` 브랜치에 올려요. 공개(Public)든 비공개(Private)든 괜찮아요.
**공개 저장소라면 `data` 브랜치의 단어와 학습 기록은 앱이 잠겨 있어도 누구나 GitHub에서 읽을 수 있어요.**
`.streamlit/secrets.toml`과 `.venv`는 올리지 않아요(`.gitignore`에 들어 있어요).
`data` 폴더의 CSV는 처음 데이터로 함께 올려 주세요.

**처음 올린 뒤에는 코드를 고쳐 올릴 때 `data/*.csv`를 `main`에 다시 커밋하지 마세요.**
실제 데이터는 `data` 브랜치에 있어요.

### 2. 토큰 만들기

GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens**

- Repository access: **Only select repositories** → 위에서 만든 저장소 하나
- Permissions → Repository permissions → **Contents: Read and write**

토큰은 비밀번호처럼 다루고, 코드나 채팅에 붙여 넣지 마세요. 만료되면 새로 만들어 바꿔 주세요.

### 3. 앱 배포

1. https://share.streamlit.io 에서 GitHub 계정으로 로그인해요.
2. 저장소, 브랜치 `main`, 파일 `app.py`를 골라요.
3. Advanced settings의 **Secrets**에 아래 내용을 넣어요.

```toml
[app]
password = "길고 다른 곳에서 쓰지 않는 비밀번호"

[github]
token = "github_pat_..."
repo = "내아이디/저장소이름"
branch = "data"
```

4. 배포한 뒤 앱 주소로 접속해 비밀번호 화면이 나오는지 확인해 주세요.

### 비밀번호

공개 앱은 주소를 누구나 찾을 수 있으니, **길고 다른 곳에서 쓰지 않는 비밀번호**를 쓰세요.
GitHub 모드인데 비밀번호가 없으면 앱은 잠긴 채로 안내만 보여 줘요.
"이 기기에서 로그인 유지"를 켜면 30일 동안 다시 묻지 않아요. 함께 쓰는 기기에서는 끄세요.

비밀번호를 바꾸려면 Streamlit Cloud의 앱 설정 → **Secrets**에서 `password`를 고치고 저장하세요.
(PC에서 쓰는 `.streamlit/secrets.toml`도 같이 고치면 돼요.) 바꾸면 모든 기기에서 다시 로그인해야 해요.

### 데이터는 어디에 저장되나요

GitHub 모드에서는 저장할 때마다 저장소의 **`data` 브랜치**에 있는 `data/*.csv`가 갱신돼요.
브랜치가 없으면 앱이 처음 실행될 때 만들어요. `main`의 CSV는 처음 데이터일 뿐이라 바뀌지 않고,
최신 데이터는 `data` 브랜치에서 확인해요. 저장할 때 앱이 재배포되지 않게 하려는 거예요.

### PC에서도 같은 데이터 쓰기 (권장)

PC에도 `.streamlit/secrets.toml.example`을 복사해 `.streamlit/secrets.toml`을 만들고 같은 값을 넣으세요(`[app]` 비밀번호도 필요해요).
그러면 PC와 클라우드가 같은 `data` 브랜치를 쓰게 되어 내용이 맞춰져요.
(다른 기기에서 바꾼 내용은 화면을 새로고침하고 1분 안팎 뒤에 다음 동작에서 보여요.)

저장에 실패하면 화면에 알림과 "다시 시도" 버튼이 나와요. 데이터는 그 기기의 `data` 폴더에 남아 있어요.
다만 클라우드의 파일은 재시작하면 사라질 수 있으니 실패 알림은 꼭 확인해 주세요.

## 테스트

```
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```
