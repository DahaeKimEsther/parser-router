"""사용자에게 메시지만 보여 줄 오류."""


class RouterError(Exception):
    """CLI는 이 오류를 메시지만 출력하고 종료 코드 2로 끝낸다."""
