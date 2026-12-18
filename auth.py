import hashlib
import json
import secrets
from pathlib import Path

USERS_FILE = Path("users.json")


def _load_users() -> dict:
    if not USERS_FILE.exists():
        return {}
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _save_users(users: dict) -> None:
    USERS_FILE.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")


def _hash(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def register(username: str, password: str) -> tuple:
    username = username.strip()
    if len(username) < 3:
        return False, "Логин должен быть не короче 3 символов"
    if len(password) < 5:
        return False, "Пароль должен быть не короче 5 символов"

    users = _load_users()
    if username in users:
        return False, "Такой пользователь уже существует"

    salt = secrets.token_hex(16)
    role = "owner" if len(users) == 0 else "viewer"

    users[username] = {
        "password": f"{salt}${_hash(password, salt)}",
        "role": role,
        "blocked": False,
        "block_reason": "",
        "appeal_email": ""
    }
    _save_users(users)

    if role == "owner":
        return True, "Вы первый пользователь! Вам выдана роль Владельца."
    return True, "Регистрация успешна! Ожидайте выдачи прав."


def login(username: str, password: str) -> tuple:
    users = _load_users()
    username = username.strip()
    if username not in users:
        return False, "Пользователь не найден"

    user_data = users[username]

    if user_data.get("blocked", False):
        reason = user_data.get("block_reason", "Не указана")
        email = user_data.get("appeal_email", "Не указан")
        return False, f"Ваш аккаунт заблокирован.\n\nПричина: {reason}\nПочта для апелляции: {email}"

    salt, stored_hash = user_data["password"].split("$", 1)

    if _hash(password, salt) != stored_hash:
        return False, "Неверный пароль"
    return True, "Вход выполнен"


def get_user_role(username: str) -> str:
    users = _load_users()
    if username in users:
        return users[username].get("role", "viewer")
    return "viewer"


def set_user_role(username: str, new_role: str) -> bool:
    users = _load_users()
    if username in users:
        users[username]["role"] = new_role
        _save_users(users)
        return True
    return False


def toggle_user_block(username: str, blocked: bool, reason: str = "", email: str = "") -> bool:
    users = _load_users()
    if username in users:
        users[username]["blocked"] = blocked
        if blocked:
            users[username]["block_reason"] = reason
            users[username]["appeal_email"] = email
        _save_users(users)
        return True
    return False


def get_all_users() -> dict:
    return _load_users()