# USB 카메라 화면 상태 변화 감지 앱

USB 카메라로 모니터 화면의 특정 영역(ROI)을 지속적으로 촬영하고,
해당 영역의 색상/밝기/이미지 변화량을 감지하여 작업 완료 여부를 판단하는
로컬 앱입니다. CLI + OpenCV preview 창(`main.py`)과 PySide6(Qt) GUI(`gui_main.py`)
두 가지 실행 방식을 제공하며, 카메라/ROI/판정/알림 로직은 두 버전이 동일한
모듈을 공유합니다.

OCR이나 AI 모델을 사용하지 않고, OpenCV 기반의 단순한 이미지 차이 비교만으로
동작하도록 설계되어 있습니다.

## 파일 구조

```
monitor_app/
  main.py           # CLI + OpenCV preview window 실행 진입점
  gui_main.py        # PySide6(Qt) GUI 실행 진입점
  camera.py         # USB 카메라 초기화 및 프레임 읽기
  roi.py            # ROI 선택/저장/불러오기
  detector.py        # baseline 저장, 변화량 계산, 완료 판정
  notifier.py        # 콘솔/사운드/Windows toast/텔레그램/Slack 알림
  config.py          # config.json / notify_config.json 로드/저장
  config.json         # 설정 파일
  notify_config.json  # 텔레그램/Slack 연동 자격증명 (git에 커밋되지 않음, 최초 실행 시 자동 생성)
  requirements.txt
  README.md
  run_gui.bat         # (Windows) GUI 버전 더블클릭 실행
  run_gui.vbs         # (Windows) GUI 버전을 콘솔 창 없이 실행
  run_cli.bat         # (Windows) CLI 버전 더블클릭 실행
  run_gui.command     # (macOS) GUI 버전 더블클릭 실행
  run_cli.command     # (macOS) CLI 버전 더블클릭 실행
```

## 1. 설치 방법

Python 3.9 이상을 권장합니다.

```bash
cd monitor_app
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux (개발/테스트용)
source venv/bin/activate

pip install -r requirements.txt
```

`win10toast`는 Windows에서만 설치되며(requirements.txt에 조건부로 지정됨),
설치되지 않은 환경에서는 toast 알림 없이 콘솔/사운드 알림만 동작합니다.

`PySide6`는 GUI 버전(`gui_main.py`)에만 필요합니다. CLI 버전만 사용할 경우
설치를 생략해도 되지만, 기본 `requirements.txt`에는 함께 포함되어 있습니다.

## 2. 실행 방법

**CLI + OpenCV preview 버전**

```bash
python main.py
```

실행하면 preview window가 뜨고, 콘솔에 단축키 안내가 출력됩니다.

**PySide6(Qt) GUI 버전**

```bash
python gui_main.py
```

버튼 클릭 또는 동일한 키보드 단축키(`r`/`b`/`s`/`a`/`d`/`q`, 창에 포커스가 있어야 함)로
조작할 수 있는 창이 뜹니다. ROI는 별도 창 없이 비디오 화면 위에서 직접 마우스로
드래그하여 지정합니다. "Thresholds" 패널에서 `diff_threshold` /
`brightness_threshold` / `color_threshold` / `stable_frames_required` 값을
스핀박스로 바로 조정할 수 있습니다. 두 버전은 같은 `config.json`, `baseline_roi.png`를
공유하므로 아무 버전이나 먼저 실행해 ROI/baseline/threshold를 잡아두면 다른
버전에서도 그대로 이어서 사용할 수 있습니다.

창 크기를 자유롭게 조절할 수 있으며, 비디오 표시 영역은 창 크기에 맞춰 종횡비를
유지한 채 자동으로 확대/축소됩니다(카메라의 실제 캡처 해상도·ROI 좌표계는
변하지 않고, 화면 표시만 스케일됩니다). ROI 드래그 좌표도 이 스케일을 반영해
실제 해상도 기준으로 정확히 변환되어 저장됩니다.

## 3. 카메라 index 변경 방법

`config.json`의 `camera_index` 값을 원하는 카메라 번호로 변경합니다.
연결된 USB 카메라가 여러 개인 경우 0, 1, 2 ... 순서로 시도해보며 확인합니다.

```json
{
  "camera_index": 1
}
```

카메라 해상도(`frame_width`, `frame_height`)와 `fps`도 같은 파일에서 조정할 수 있습니다.
드라이버가 요청한 해상도/FPS를 지원하지 않으면 실제 적용된 값이 콘솔에 출력됩니다.

## 4. ROI 설정 방법

**CLI 버전 (`main.py`)**

1. 앱 실행 후 `r` 키를 누릅니다.
2. 별도 창이 뜨면 모니터 화면 중 감시할 영역을 마우스로 드래그합니다.
3. `ENTER` 또는 `SPACE`로 확정, `ESC`로 취소합니다.
4. 확정된 ROI는 자동으로 `config.json`에 저장되어 다음 실행 시에도 유지됩니다.

**GUI 버전 (`gui_main.py`)**

1. "Set ROI (r)" 버튼을 클릭합니다 (또는 `r` 키).
2. 비디오 화면 위에서 직접 마우스로 드래그하여 영역을 지정합니다.
3. 마우스를 놓으면 바로 확정되어 `config.json`에 저장됩니다 (별도 확인 창 없음).

ROI를 다시 지정하고 싶을 때는 언제든 `r` 키를 다시 누르면 됩니다.
(ROI를 재설정하면 기존 감시 상태는 초기화됩니다. 필요 시 baseline도 다시 저장하세요.)

## 5. baseline 저장 방법

baseline은 두 가지 방식으로 저장할 수 있습니다.

**자동 저장 (기본 동작)**

`s` 키로 감시를 시작하는 순간, 그 시점의 ROI 영역이 자동으로 baseline("작업 진행 중" 기준
이미지)으로 캡처됩니다. 즉, 진행 창이 떠 있는 상태에서 `s`를 누르기만 하면 별도로 `b`를
누르지 않아도 baseline이 설정되고 곧바로 감시가 시작됩니다.

**수동 저장 (선택적으로 계속 사용 가능)**

1. 모니터에 "작업 진행 중" 상태 화면이 표시되어 있고, ROI가 그 영역을 정확히 감싸고 있는지 확인합니다.
2. `b` 키를 눌러 현재 ROI 영역을 baseline으로 저장합니다.
3. `baseline_roi.png`(이미지)와 `baseline_meta.json`(색상/밝기 통계값)이 생성됩니다.
4. 다음 실행 시 baseline 파일이 있으면 자동으로 불러옵니다.

수동 저장은 감시를 시작하기 전에 baseline 상태를 미리 확인/고정해두고 싶을 때,
또는 감시 도중 baseline을 다시 캡처하고 싶을 때 사용합니다.

## 6. 감시 시작 방법

ROI가 설정된 상태에서 `s` 키를 누르면 현재 ROI 상태가 자동으로 baseline으로
캡처된 뒤 감시가 시작됩니다. 다시 `s`를 누르면 감시를 정지합니다.

작업이 완료되어 ROI 영역의 화면이 baseline과 달라지고, 그 변화가
`stable_frames_required`(기본 10프레임) 이상 연속으로 감지되면
상태가 `DONE_DETECTED`로 바뀌며 알림이 발생합니다.

`DONE_DETECTED` 상태가 되어도 감시는 계속 진행됩니다. ROI 화면이 다시 baseline과
같아지면(예: 다음 작업이 시작되어 진행 창이 다시 표시되는 경우) ACK 없이 자동으로
`MONITORING` 상태로 돌아가며, 이후 같은 방식으로 완료 변화가 다시 발생하면 다시 알림을
받을 수 있습니다. 즉 `a` 키를 누르지 않아도 여러 번의 작업 완료를 반복해서 감지합니다.

`a` 키는 baseline 상태로 돌아오기를 기다리지 않고 즉시 `MONITORING` 상태로 리셋하고
싶을 때 사용하는 수동 단축키입니다(선택 사항). `DONE_DETECTED` 상태인 동안에는
같은 완료에 대해 중복 알림이 발생하지 않습니다.

## 7. threshold 조정 방법

**CLI 버전**: `config.json`을 직접 편집합니다.

**GUI 버전**: 창 우측의 "Thresholds" 패널에서 스핀박스로 바로 조정할 수 있습니다.
값을 바꾸면 즉시 감시 로직에 반영되고 `config.json`에도 자동 저장되어, 앱을
다시 실행할 때도 유지됩니다(감시를 멈추지 않고 실시간으로 조정 가능).

| 값 | 의미 |
|---|---|
| `diff_threshold` | baseline과 현재 ROI의 평균 절대 픽셀 차이(mean_abs_diff) 임계값 |
| `brightness_threshold` | 평균 밝기 변화량 임계값 |
| `color_threshold` | 평균 색상(BGR) 벡터 거리 임계값 |
| `stable_frames_required` | 변화가 몇 프레임 연속되어야 완료로 판정할지 |

세 조건(`mean_abs_diff`, `brightness_diff`, `color_distance`) 중
**하나라도** 임계값을 넘으면 "변화 감지"로 취급하고,
이 변화가 `stable_frames_required` 프레임 이상 연속되면 완료로 최종 판정합니다.

CLI 버전의 preview window debug 표시(기본 켜짐, `d` 키로 토글) 또는 GUI 버전의
"Status" 패널에서 현재 각 지표 값과 threshold를 실시간으로 확인하며 값을
조정하는 것을 권장합니다.

## 8. 오탐(false positive)이 발생할 때 조정해야 하는 값

오탐 = 작업이 끝나지 않았는데 DONE으로 잘못 판정되는 경우
(예: 조명 흔들림, 카메라 자동 노출/화이트밸런스 변화, 진행 창 내부 애니메이션 등)

- `diff_threshold`, `brightness_threshold`, `color_threshold` 값을 **높입니다.**
- `stable_frames_required` 값을 **높입니다** (더 오래 지속되어야 완료로 인정).
- 가능하다면 카메라의 자동 노출/자동 화이트밸런스를 끄고 조명을 고정합니다.
- ROI를 진행 창 중에서도 변화가 거의 없는 배경/테두리보다,
  창이 사라졌을 때 확실히 색이 바뀌는 영역으로 좁혀 잡습니다.

## 9. 미탐(false negative)이 발생할 때 조정해야 하는 값

미탐 = 작업이 끝났는데 DONE으로 감지되지 않는 경우

- `diff_threshold`, `brightness_threshold`, `color_threshold` 값을 **낮춥니다.**
- `stable_frames_required` 값을 **낮춥니다** (더 빨리 완료로 인정).
- ROI 영역이 실제로 진행 창이 사라질 때 변화가 뚜렷한 위치인지 다시 확인합니다
  (변화가 미세한 배경 영역은 감지가 어렵습니다).
- 카메라 초점이 흐리거나 진동으로 흔들리는 경우 화질/고정 상태를 점검합니다.

## 10. 키보드 단축키 요약

| 키 | 동작 |
|---|---|
| `q` | 종료 |
| `r` | ROI 재설정 |
| `b` | 현재 ROI를 baseline으로 수동 저장 |
| `s` | 감시 시작/정지 (시작 시 baseline 자동 캡처) |
| `a` | (선택) 완료 알림 즉시 확인(ACK) 및 상태 초기화 — 누르지 않아도 baseline 복귀 시 자동 재개 |
| `d` | debug 표시 on/off |

## 11. 완료 알림 사운드 (notify.wav)

`monitor_app` 디렉토리에 `notify.wav` 파일을 두면, DONE 감지 시 해당 파일이 재생됩니다.

- Windows: `winsound.PlaySound`로 비동기 재생
- macOS: `afplay`로 재생 (개발/테스트 환경)
- Linux: `paplay` 또는 `aplay`로 재생

`notify.wav` 파일이 없으면 자동으로 기본 알림음(Windows는 `MessageBeep`, 그 외에는 터미널 벨)으로
대체되며, 콘솔에 안내 메시지가 출력됩니다. 알림음을 바꾸고 싶으면 `monitor_app/notify.wav` 파일을
원하는 소리 파일로 교체하면 됩니다.

## 12. 완료 시점 타임스탬프

DONE이 감지되면 그 시점의 타임스탬프(`YYYY-MM-DD HH:MM:SS`)가 함께 기록됩니다.

- **터미널**: `[DONE]` 메시지에 타임스탬프가 함께 출력됩니다.
  ```
  ==================================================
  [DONE] 2026-07-03 17:11:51
  모니터링 중이던 작업이 완료된 것으로 감지되었습니다.
  ==================================================
  ```
- **CLI preview 창**: debug 표시가 켜져 있으면 "last DONE at: ..." 줄로 가장 최근 완료
  시각이 표시됩니다(다음 완료가 감지되기 전까지 유지).
- **GUI**: "Status" 패널의 "Last completion: ..." 라벨에 가장 최근 완료 시각이 표시됩니다.
- Windows toast 알림에도 동일한 타임스탬프가 포함됩니다.

이 타임스탬프는 앱을 재시작하면 초기화되며, 별도 로그 파일로 저장되지는 않습니다.

## 13. 텔레그램 / Slack 알림 연동

DONE 감지 시 콘솔/사운드/toast 외에 텔레그램 또는 Slack으로도 알림을 보낼 수 있습니다.
연동 자격증명(Bot Token, Webhook URL 등)은 `config.json`이 아닌 별도 파일
`notify_config.json`에 저장되며, 이 파일은 `.gitignore`에 등록되어 있어 git에
커밋되지 않습니다. GUI 버전(`gui_main.py`)의 "Notifications (Telegram / Slack)"
패널에서 설정합니다(CLI 버전은 설정 UI가 없으므로 GUI로 먼저 설정해두면 CLI
실행 시에도 동일하게 적용됩니다). 두 채널은 서로 독립적이며 동시에 켜둘 수 있습니다.

### 13-1. 텔레그램 연동 가이드

**1단계. 봇 생성 및 Bot Token 발급**

1. 텔레그램 앱에서 `@BotFather`를 검색해 대화를 시작합니다.
2. `/newbot` 명령을 보냅니다.
3. 안내에 따라 봇 이름(예: `Monitoring Alert Bot`)과 사용자이름(반드시 `bot`으로 끝나야 함,
   예: `monitoring_alert_bot`)을 순서대로 입력합니다.
4. 생성이 완료되면 BotFather가 다음과 같은 형태의 **Bot Token**을 보내줍니다.
   ```
   123456789:AAExampleTokenStringDoNotShare
   ```
   이 문자열 전체를 복사해둡니다.

**2단계. 알림받을 대화 시작하기**

텔레그램 봇은 보안상 사용자가 먼저 말을 걸어야만 그 사용자/그룹에게 메시지를
보낼 수 있습니다. 알림을 받을 대상에 따라 아래 중 하나를 진행합니다.

- **개인 알림**: 방금 만든 봇을 검색해 대화방에 들어가서 아무 메시지(예: `hi`)나 보냅니다.
- **그룹 알림**: 봇을 원하는 그룹에 멤버로 초대한 뒤, 그룹 채팅에 아무 메시지나 보냅니다.

**3단계. Chat ID 확인**

1. 브라우저 주소창에 아래 URL을 입력합니다(`<BOT_TOKEN>`을 1단계에서 받은 값으로 교체).
   ```
   https://api.telegram.org/bot<BOT_TOKEN>/getUpdates
   ```
2. 응답 JSON에서 `"chat":{"id": ... }` 항목을 찾습니다. 이 숫자가 **Chat ID**입니다.
   - 개인 대화의 경우 양수(예: `123456789`)입니다.
   - 그룹 대화의 경우 보통 음수(예: `-1001234567890`)입니다. **`-` 부호까지 포함해서
     입력해야 합니다.**
3. 결과가 `{"ok":true,"result":[]}`처럼 비어 있다면 2단계(먼저 메시지 보내기)를
   빠뜨린 것이니 메시지를 보낸 뒤 새로고침합니다.

**4단계. 앱에 입력**

1. GUI 앱의 "Notifications" 패널에서 "Enable Telegram"을 체크합니다.
2. "Bot Token"에 1단계 값을, "Chat ID"에 3단계 값을 입력합니다(입력창을 벗어나면
   자동으로 `notify_config.json`에 저장됩니다).
3. "Send Test Notification" 버튼으로 정상 수신되는지 확인합니다.

### 13-2. Slack 연동 가이드 (Incoming Webhook)

**1단계. Slack App 생성**

1. [https://api.slack.com/apps](https://api.slack.com/apps) 접속 후 로그인합니다.
2. "Create New App" → "From scratch"를 선택합니다.
3. App Name(예: `Monitoring Alert Bot`)을 입력하고, 알림을 연동할 Workspace를 선택한 뒤
   "Create App"을 클릭합니다.

**2단계. Incoming Webhook 활성화 및 채널 선택**

1. 좌측 메뉴에서 "Incoming Webhooks"를 클릭합니다.
2. 우측 상단의 토글을 켜서 "Activate Incoming Webhooks"를 활성화합니다.
3. 페이지 하단의 "Add New Webhook to Workspace" 버튼을 클릭합니다.
4. 알림을 받을 채널(예: `#작업알림`)을 선택하고 "허용"을 클릭합니다.
5. 생성된 **Webhook URL**을 복사합니다. 아래와 같은 형태입니다.
   ```
   https://hooks.slack.com/services/T000/B000/XXXXXXXXXXXXXXXXXXXXXXXX
   ```

**3단계. 앱에 입력**

1. GUI 앱의 "Notifications" 패널에서 "Enable Slack"을 체크합니다.
2. "Webhook URL"에 2단계에서 복사한 URL을 입력합니다(입력창을 벗어나면 자동으로
   `notify_config.json`에 저장됩니다).
3. "Send Test Notification" 버튼으로 선택한 채널에 테스트 메시지가 오는지 확인합니다.

다른 채널로 바꾸고 싶다면 "Incoming Webhooks" 페이지에서 새 Webhook을 채널별로
추가로 발급받아 URL만 교체하면 됩니다(채널마다 URL이 다릅니다).

### 13-3. 연동 확인 및 문제 해결

"Send Test Notification" 버튼을 누르면 활성화된 채널로 즉시 테스트 메시지를 보내고
성공/실패 결과를 창으로 보여줍니다. 실패 시 아래 오류 메시지를 참고해 원인을 확인하세요.

| 오류 메시지 | 원인 | 해결 방법 |
|---|---|---|
| 텔레그램 `HTTP 404` | Bot Token이 잘못됨 | BotFather에서 발급받은 토큰을 다시 정확히 복사 |
| 텔레그램 `HTTP 400: chat not found` | Chat ID가 잘못됨, 또는 봇에게 먼저 메시지를 보내지 않음 | 13-1의 2~3단계를 다시 진행 |
| Slack `HTTP 404: no_service` | Webhook URL이 잘못되었거나 삭제됨 | Slack App 설정에서 Webhook URL을 다시 확인/재발급 |
| `bot_token 또는 chat_id가 설정되지 않았습니다` | 입력값이 비어 있음 | GUI에서 값을 입력했는지, 체크박스가 켜져 있는지 확인 |

**전송 실패 시 동작**: DONE 감지로 인한 실제 알림 전송은 카메라 프레임 처리를 막지
않도록 별도 스레드에서 이루어지며, 네트워크 오류 등으로 실패하면 짧은 간격을 두고
최대 3회까지 자동 재시도합니다. 재시도가 모두 실패해도 콘솔/사운드/toast 등 다른
알림 채널에는 영향을 주지 않습니다.

**보안 주의사항**: Bot Token과 Webhook URL은 비밀번호와 동일하게 취급해야 합니다.
이 값을 아는 사람은 누구나 해당 봇/채널로 메시지를 보낼 수 있습니다. 유출이 의심되면
텔레그램은 `@BotFather`의 `/revoke` 명령으로, Slack은 App 설정의 Webhook 삭제/재발급
기능으로 즉시 무효화할 수 있습니다.

## 14. 테스트 절차 (권장)

1. `python main.py` 실행 후 카메라가 정상적으로 열리는지 확인합니다.
   (오류 발생 시 `camera_index`를 바꿔가며 재시도)
2. `r` 키로 모니터 화면 중 진행 창이 표시되는 영역을 ROI로 지정합니다.
3. 진행 창이 떠 있는 상태에서 `s` 키를 눌러 감시를 시작합니다
   (이 시점의 ROI 상태가 baseline으로 자동 캡처됩니다).
4. debug 표시를 켠 상태(`d`)에서 진행 창을 수동으로 닫거나 이동시켜
   `mean_abs_diff` / `brightness_diff` / `color_distance` 값이 threshold를
   넘는지, `stable_count`가 올라가는지 확인합니다.
5. `stable_frames_required`에 도달하면 콘솔에 타임스탬프와 함께 `[DONE]` 메시지가
   출력되고, `notify.wav` 사운드가 재생되며(Windows는 toast도 표시), preview 화면에
   `DONE` 텍스트와 "last DONE at: ..." 시각이 표시되는지 확인합니다(GUI 버전은
   "Status" 패널의 "Last completion: ..." 라벨로 동일하게 확인).
6. `a` 키를 눌러 즉시 알림을 확인하거나, 진행 창을 다시 띄워 화면을 baseline과
   같은 상태로 되돌려 ACK 없이 자동으로 `MONITORING`으로 돌아오는지 확인합니다.
7. 진행 창을 다시 띄운 뒤 `s` 키로 재시작하여(또는 `b`로 원하는 시점의 baseline을 미리
   지정한 뒤 `s`로 시작하여) 반복 테스트하고, 오탐/미탐 여부에 따라 threshold 값을 조정합니다.

## 15. exe 패키징 (선택, Windows)

Windows에서 Python 설치 없이 배포하고 싶다면 PyInstaller로 단일 실행 파일을 만들 수 있습니다.

```bash
pip install pyinstaller

# GUI 버전
pyinstaller --noconfirm --onefile --windowed --name MonitorApp gui_main.py

# CLI 버전 (콘솔 창이 필요하므로 --windowed 대신 --console 사용 권장)
pyinstaller --noconfirm --onefile --console --name MonitorAppCLI main.py
```

빌드 후 `dist/` 폴더의 실행 파일과 함께 `config.json`, `notify.wav`를 같은 폴더에
두어야 합니다(코드에서 실행 파일 기준 상대 경로로 찾습니다). `notify_config.json`은
텔레그램/Slack 연동 정보가 없으면 최초 실행 시 빈 값으로 자동 생성되므로 미리
준비해두지 않아도 되지만, 이미 설정해둔 파일이 있다면 함께 복사하면 됩니다.
PySide6/OpenCV는 용량이 크므로(수백 MB) 빌드 시간이 다소 걸릴 수 있습니다.

## 16. 바탕화면 바로가기로 실행 (Windows, Python/venv가 이미 설치된 경우)

대상 PC에 이미 `venv`가 만들어져 있고 `pip install -r requirements.txt`까지
끝난 상태라면, PyInstaller 없이 바로가기만으로 일반 사용자가 더블클릭으로
실행하게 만들 수 있습니다. `monitor_app` 폴더에 아래 launcher 파일들이
포함되어 있습니다.

| 파일 | 용도 |
|---|---|
| `run_gui.bat` | GUI 버전을 `pythonw.exe`로 실행 (콘솔 창 없음, 더블클릭 시 잠깐 깜빡일 수 있음) |
| `run_gui.vbs` | `run_gui.bat`을 완전히 숨김 상태로 실행 (깜빡임 없음, 바로가기용으로 권장) |
| `run_cli.bat` | CLI 버전을 콘솔 창과 함께 실행 (오류 발생 시 창이 바로 닫히지 않도록 `pause` 포함) |

**바탕화면 바로가기 만드는 방법**

1. 파일 탐색기에서 `monitor_app\run_gui.vbs`(또는 `run_gui.bat`)를 마우스 오른쪽 클릭합니다.
2. `보내기` → `바탕 화면에 바로 가기 만들기`를 선택합니다.
3. 생성된 바로가기 이름을 원하는 대로 바꿉니다 (예: "화면 감시 앱").
4. (선택) 바로가기 우클릭 → `속성` → `아이콘 변경`으로 원하는 아이콘(.ico)을 지정할 수 있습니다.

이후 일반 사용자는 이 바탕화면 아이콘을 더블클릭하기만 하면 GUI 앱이 바로
실행됩니다. `venv` 경로나 Python 설치 여부를 신경 쓸 필요가 없습니다.

`run_gui.bat`/`run_cli.bat`은 `venv\Scripts\python(w).exe`가 없으면 오류
메시지를 띄우고 종료하므로, 새 PC에 배포할 때는 먼저 "1. 설치 방법"대로
`venv` 생성과 `pip install`을 한 번 해두어야 합니다.

## 17. macOS에서 더블클릭 실행

macOS에서도 Windows의 `.bat`와 같은 역할을 하는 `.command` 스크립트를 제공합니다
(대상 Mac에 `venv` 생성 + `pip install -r requirements.txt`가 이미 되어 있다는
전제입니다).

| 파일 | 용도 |
|---|---|
| `run_gui.command` | GUI 버전 실행 |
| `run_cli.command` | CLI + OpenCV preview 버전 실행 |

Finder에서 더블클릭하면 Terminal 창이 열리며 스크립트가 실행됩니다
(macOS는 Windows의 `pythonw`처럼 콘솔을 완전히 숨기는 표준 방법이 없어서,
`.command`는 항상 Terminal 창과 함께 뜹니다). `venv/bin/python`을 직접
호출하므로 `python` 커맨드에 다른 alias가 걸려 있어도 영향받지 않습니다.

**사용 방법**

1. 두 파일 모두 이미 실행 권한이 부여되어 있습니다(`chmod +x` 완료).
2. Finder에서 `run_gui.command`를 더블클릭합니다.
3. 처음 실행 시 macOS Gatekeeper가 "확인되지 않은 개발자" 경고를 띄우면,
   파일을 마우스 오른쪽 클릭 → `열기`를 선택한 뒤 다시 한번 `열기`를 눌러
   실행을 허용합니다. 이후에는 더블클릭만으로 바로 실행됩니다.
4. Dock이나 바탕화면에 자주 쓰는 형태로 두고 싶다면, `run_gui.command`를
   마우스 오른쪽 클릭 → `Alias 만들기`로 바로가기를 만들어 원하는 위치로
   옮기면 됩니다.

완전히 콘솔 창 없이(GUI 앱처럼) 실행하고 싶다면, PyInstaller에 `--windowed`
옵션을 준 macOS `.app` 번들로 패키징하는 방법도 있습니다(섹션 14 참고, 다만
macOS용 `.app`은 별도로 macOS 환경에서 빌드해야 합니다).
