#!/usr/bin/env bash
# demo.sh, dev.sh, smoke-mock.sh가 함께 쓰는 함수. 직접 실행하지 않고 `source`로 부른다(저장소 루트에서).
# .env를 통째로 읽어 들이지 않는다(키가 셸 환경에 퍼지지 않게). 필요한 이름 하나씩만 꺼낸다.

# env_value 이름: 셸 환경 변수가 있으면 그것, 없으면 .env의 값(따옴표 제거). 둘 다 없으면 빈 글.
env_value() {
  local name=$1 value=${!1:-}
  if [[ -z "$value" && -f .env ]]; then
    value=$(grep -E "^${name}=" .env | tail -1 | cut -d= -f2- || true)
    value=${value%$'\r'}  # 윈도우 줄바꿈(CRLF) 파일의 줄 끝 CR
    value=${value%\"}; value=${value#\"}; value=${value%\'}; value=${value#\'}
  fi
  printf '%s' "$value"
}

# random_code: 임의 접속 코드(32자). 화면에는 한 번만 보여 주고 파일에는 저장하지 않는다.
random_code() {
  openssl rand -hex 16
}

# confirm_yes 질문: y/N로 묻고 y일 때만 성공한다. 기본은 N.
confirm_yes() {
  local answer
  read -r -p "$1 [y/N] " answer || answer=""
  [[ "$answer" == "y" || "$answer" == "Y" ]]
}
