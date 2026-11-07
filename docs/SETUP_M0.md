# M0 준비 가이드

> 목표: PC에서 push한 코드를 맥미니에서 받을 수 있고, 폰에서 맥미니의 HTTPS 주소로 접속되는 상태
>
> 토큰과 API 키는 **대화창에 붙여넣지 마세요.** 각 기기의 파일에 직접 입력합니다.

```
[이 PC] ──push──▶ [GitHub 비공개 저장소] ──pull──▶ [맥미니] ◀──Tailscale HTTPS── [폰]
```

---

## 1. GitHub 저장소와 인증

저장소: **`onieoni/princess_wine`** (비공개, 생성 완료)

| 기기 | 주소 | 인증 |
|---|---|---|
| 이 PC (push) | `git@github.com:onieoni/princess_wine.git` | SSH 키 |
| 맥미니 (pull만) | `https://github.com/onieoni/princess_wine.git` | `~/.netrc` + 읽기 전용 토큰 |

### 1-1. 이 PC의 SSH 키를 GitHub에 등록

```bash
ssh -T git@github.com
```

`Hi onieoni!`가 나오면 이미 등록된 것입니다. `Permission denied (publickey)`가 나오면 아래처럼 등록합니다.

1. 공개 키를 복사합니다.

   ```bash
   cat ~/.ssh/id_ed25519.pub
   ```

   반드시 **`.pub` 파일**만 복사합니다. 확장자가 없는 파일은 비밀 키이므로 절대 복사하거나 붙여넣지 마세요. `~/.ssh/config`에 github.com용으로 다른 키가 지정되어 있다면 그 키의 `.pub` 파일을 등록합니다.
2. GitHub → Settings → SSH and GPG keys → New SSH key에 붙여넣고 저장합니다.
3. `ssh -T git@github.com`으로 다시 확인합니다.

### 1-2. 맥미니용 토큰 발급 (fine-grained, 읽기 전용)
GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token

| 항목 | 값 |
|---|---|
| 이름 | `princess-wine-macmini` |
| Repository access | Only select repositories → `princess_wine` |
| Permissions → Contents | **Read-only** (받기만 함) |
| 만료 | 1년 정도 |

발급한 토큰은 4단계에서 맥미니의 `~/.netrc`에 넣습니다. 맥미니를 잃어버리면 이 토큰만 폐기하면 됩니다.

---

## 2. 맥미니 기본 설정

1. **잠자기 해제:** 시스템 설정 → 에너지
   - '디스플레이가 꺼져 있을 때 자동으로 잠자기 방지' 켜기
   - '정전 후 자동으로 시동' 켜기
2. **원격 로그인(SSH):** 시스템 설정 → 일반 → 공유 → 원격 로그인 켜기
3. **Xcode Command Line Tools** (git, python3 포함): 터미널에서

   ```bash
   xcode-select --install
   ```
4. **Homebrew:** https://brew.sh 첫 화면의 설치 명령을 터미널에 붙여넣어 실행합니다. 끝나면 화면에 나오는 `Next steps`의 명령 두 줄(PATH 설정)도 실행합니다.

---

## 3. Tailscale

> 이 PC(`selee-desktop`)에는 이미 Tailscale이 설치되어 연결되어 있습니다. 같은 계정으로 나머지 기기를 추가하면 됩니다.

1. 나머지 기기에 설치하고 이 PC와 **같은 계정**으로 로그인합니다.
   - 맥미니: https://tailscale.com/download 에서 macOS 앱
   - 아이폰: App Store "Tailscale"
   - 안드로이드: Play 스토어 "Tailscale"
2. 관리 화면 https://login.tailscale.com/admin/dns 에서
   - **MagicDNS** 켜기 (이미 켜져 있는 것으로 보임)
   - **HTTPS Certificates** 켜기 (이 PC에서 확인했을 때는 꺼져 있는 것으로 보였음)
3. 관리 화면 Machines → 맥미니 → **Disable key expiry**
   (서버는 키가 만료되면 폰에서 접속이 끊기므로 만료를 끕니다.)
4. 맥미니에서 `tailscale` 명령 사용 설정: Tailscale 앱 설정에서 CLI 설치 항목을 켭니다. 항목이 보이지 않으면 `~/.zshrc`에 아래 줄을 추가하고 터미널을 다시 엽니다.

   ```bash
   alias tailscale=/Applications/Tailscale.app/Contents/MacOS/Tailscale
   ```

---

## 4. 맥미니에 저장소 받기

> Claude가 첫 push를 마친 뒤에 진행합니다.

1. 맥미니에 `~/.netrc` 작성 (1-2에서 만든 **읽기 전용** 토큰 사용)

   ```bash
   nano ~/.netrc
   ```

   ```
   machine github.com
   login onieoni
   password <맥미니용 토큰>
   ```

   ```bash
   chmod 600 ~/.netrc
   ```

2. 저장소 받기

   ```bash
   cd ~
   git clone https://github.com/onieoni/princess_wine.git wine-diary
   cd wine-diary
   ```

3. 환경 점검과 설치

   ```bash
   bash ops/bootstrap-mac.sh            # 점검만
   bash ops/bootstrap-mac.sh --install  # 빠진 프로그램 설치 (uv, Node.js, ffmpeg, Python 3.12)
   ```

---

## 5. Claude API 키

1. https://console.anthropic.com → 결제 수단 등록 또는 크레딧 충전
2. **월 사용 한도(spend limit)** 설정을 권장합니다 (예: $10). 예상 사용량은 한 달 $1~2 수준입니다.
3. API Keys → Create Key (이름 예: `wine-diary-macmini`)
4. 맥미니에서 키를 파일에 직접 붙여넣습니다.

   ```bash
   cd ~/wine-diary
   cp server/.env.example server/.env
   chmod 600 server/.env
   nano server/.env      # ANTHROPIC_API_KEY= 뒤에 붙여넣고 저장
   ```

점검 스크립트는 키가 **있는지만** 확인하고 값은 보여 주지 않습니다.

---

## 6. 폰에서 접속 테스트 (빈 페이지)

맥미니 터미널에서 실행합니다.

```bash
tailscale serve status        # 이미 쓰고 있는 serve 설정이 있는지 먼저 확인

mkdir -p /tmp/wd-test
echo '<h1>wine-diary OK</h1>' > /tmp/wd-test/index.html
python3 -m http.server 8000 --directory /tmp/wd-test &
tailscale serve --bg 8000
```

폰에서 Tailscale을 켠 상태로 `https://<맥미니 이름>.<tailnet 이름>.ts.net` 에 접속합니다(정확한 주소는 점검 스크립트의 "맥미니 주소"에 나옵니다). **wine-diary OK**가 보이면 성공입니다. 첫 접속은 인증서 발급 때문에 몇 초 걸릴 수 있습니다.

테스트가 끝나면 정리합니다.

```bash
tailscale serve --https=443 off
kill %1
```

---

## 7. M0 완료 체크리스트

- [ ] PC에서 push한 커밋을 맥미니에서 `git pull`로 받음
- [ ] `bash ops/bootstrap-mac.sh` 결과에 '필요' 항목이 없음
- [ ] 아이폰과 안드로이드에서 테스트 페이지가 열림
- [ ] (선택) PC에서 `ssh <맥미니 사용자>@<맥미니 이름>` 접속됨

모두 끝나면 Claude에게 알려 주세요. M1(뼈대 배포와 폰 기능 검증)으로 넘어갑니다.
