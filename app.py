import streamlit as st
import folium
from streamlit_folium import st_folium
from folium.plugins import MiniMap, Fullscreen, MeasureControl
import extra_streamlit_components as stx
import json
from pathlib import Path

from auth import login, register, get_user_role, set_user_role, get_all_users, toggle_user_block
from data import (InfraObject, COLORS, CENTER, load_objects, save_objects,
                  default_objects, load_pending, save_pending, add_pending)

st.set_page_config(page_title="Инфраструктура Северодвинска", layout="wide")

cookie_manager = stx.CookieManager(key="cookie_manager")

# --- ИНИЦИАЛИЗАЦИЯ СОСТОЯНИЙ ---
if "user" not in st.session_state:
    st.session_state.user = None
if "clicked_coords" not in st.session_state:
    st.session_state.clicked_coords = None
if "map_center" not in st.session_state:
    st.session_state.map_center = CENTER
if "map_zoom" not in st.session_state:
    st.session_state.map_zoom = 13
if "active_pending_idx" not in st.session_state:
    st.session_state.active_pending_idx = None

saved_user = cookie_manager.get("infra_user")
if saved_user and st.session_state.user is None:
    st.session_state.user = saved_user

ROLE_NAMES = {"owner": "Владелец", "editor": "Редактор", "viewer": "Зритель"}

SETTINGS_FILE = Path("settings.json")
DEFAULT_SETTINGS = {"contact_email": "admin@example.com"}


def load_settings():
    """Безопасная загрузка settings.json — не падает на пустом/битом файле."""
    try:
        if not SETTINGS_FILE.exists():
            save_settings(DEFAULT_SETTINGS)
            return DEFAULT_SETTINGS.copy()
        text = SETTINGS_FILE.read_text(encoding="utf-8").strip()
        if not text:
            save_settings(DEFAULT_SETTINGS)
            return DEFAULT_SETTINGS.copy()
        data = json.loads(text)
        if not isinstance(data, dict):
            return DEFAULT_SETTINGS.copy()
        return {**DEFAULT_SETTINGS, **data}
    except Exception:
        return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    """Безопасная запись settings.json."""
    try:
        SETTINGS_FILE.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    except Exception as e:
        st.warning(f"Не удалось сохранить настройки: {e}")


settings = load_settings()


def is_within_bounds(lat, lon):
    return (CENTER[0] - 0.18 <= lat <= CENTER[0] + 0.18) and \
           (CENTER[1] - 0.18 <= lon <= CENTER[1] + 0.18)


def login_page():
    st.title("Карта инфраструктуры Северодвинска")
    tab_login, tab_reg = st.tabs(["Вход", "Регистрация"])

    with tab_login:
        with st.form("login_form"):
            u = st.text_input("Логин")
            p = st.text_input("Пароль", type="password")
            remember = st.checkbox("Запомнить меня", value=True)
            if st.form_submit_button("Войти", use_container_width=True):
                ok, msg = login(u, p)
                if ok:
                    st.session_state.user = u.strip()
                    if remember:
                        cookie_manager.set("infra_user", u.strip(), key="set_user_cookie")
                    st.rerun()
                else:
                    st.error(msg)

    with tab_reg:
        with st.form("reg_form"):
            u = st.text_input("Логин (мин. 3 символа)")
            p = st.text_input("Пароль (мин. 5 символов)", type="password")
            p2 = st.text_input("Повторите пароль", type="password")
            if st.form_submit_button("Зарегистрироваться", use_container_width=True):
                if p != p2:
                    st.error("Пароли не совпадают")
                else:
                    ok, msg = register(u, p)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)


if st.session_state.user is None:
    login_page()
    st.stop()

users_db = get_all_users()
user_info = users_db.get(st.session_state.user, {})
if user_info.get("blocked", False):
    reason = user_info.get("block_reason", "Не указана")
    email = user_info.get("appeal_email", "Не указан")
    st.session_state.user = None
    cookie_manager.delete("infra_user", key="delete_user_cookie")
    st.error(f"Ваш аккаунт заблокирован.\n\nПричина: {reason}\nПочта для апелляции: {email}")
    st.stop()

st.session_state.objects = load_objects()
pending_items = load_pending()

current_role = get_user_role(st.session_state.user)
can_moderate = current_role in ["owner", "editor"]
is_owner = current_role == "owner"

with st.sidebar:
    st.markdown(f"Пользователь: **{st.session_state.user}**")
    st.markdown(f"Роль: **{ROLE_NAMES.get(current_role, current_role)}**")

    if st.button("Выйти", use_container_width=True):
        st.session_state.user = None
        cookie_manager.delete("infra_user", key="delete_user_cookie")
        st.rerun()
    st.divider()

    # --- ДОБАВЛЕНИЕ ---
    st.header("Добавить объект")
    if st.session_state.clicked_coords:
        if is_within_bounds(st.session_state.clicked_coords[0], st.session_state.clicked_coords[1]):
            st.info(f"Координаты: {st.session_state.clicked_coords[0]:.5f}, {st.session_state.clicked_coords[1]:.5f}")
        else:
            st.error("Выбранная точка находится дальше 20 км от Северодвинска!")

    with st.form("add_form", clear_on_submit=True):
        name = st.text_input("Название объекта")
        obj_type = st.selectbox("Тип объекта", list(COLORS.keys()))

        col1, col2 = st.columns(2)
        with col1:
            default_lat = st.session_state.clicked_coords[0] if st.session_state.clicked_coords else CENTER[0]
            lat = st.number_input("Широта", value=default_lat, format="%.6f")
        with col2:
            default_lon = st.session_state.clicked_coords[1] if st.session_state.clicked_coords else CENTER[1]
            lon = st.number_input("Долгота", value=default_lon, format="%.6f")

        description = st.text_area("Описание (необязательно)", height=60)

        submit_label = "Добавить на карту" if can_moderate else "Отправить на проверку"

        if st.form_submit_button(submit_label, use_container_width=True):
            if not name.strip():
                st.error("Введите название")
            elif not is_within_bounds(lat, lon):
                st.error("Ошибка: нельзя добавлять объекты дальше 20 км от Северодвинска.")
            else:
                new_obj = InfraObject(name.strip(), obj_type, lat, lon, description, author=st.session_state.user)

                if can_moderate:
                    st.session_state.objects.append(new_obj)
                    save_objects(st.session_state.objects)
                    st.success("Объект добавлен на карту")
                else:
                    add_pending(new_obj)
                    st.success("Заявка отправлена!")

                st.session_state.clicked_coords = None
                st.rerun()
    st.divider()

    # --- УДАЛЕНИЕ ---
    if can_moderate:
        st.header("Удалить объект")
        if st.session_state.objects:
            if is_owner:
                labels = [f"{o.name} ({o.author})" for o in st.session_state.objects]
            else:
                labels = [f"{o.name} ({o.type})" for o in st.session_state.objects]

            to_delete = st.selectbox("Выберите объект", range(len(labels)), format_func=lambda i: labels[i])
            if st.button("Удалить выбранный", type="primary", use_container_width=True):
                removed = st.session_state.objects.pop(to_delete)
                save_objects(st.session_state.objects)
                st.success(f"Удален: {removed.name}")
                st.rerun()
        else:
            st.info("Список пуст")
        st.divider()

    # --- МОДЕРАЦИЯ ---
    if can_moderate:
        st.header("Модерация")
        st.write(f"Новых заявок: **{len(pending_items)}**")

        if pending_items:
            for i, item in enumerate(pending_items):
                with st.expander(f"{item.name} (от {item.author})"):
                    st.write(f"**Тип:** {item.type}")
                    st.write(f"**Координаты:** {item.lat:.5f}, {item.lon:.5f}")
                    if item.description:
                        st.write(f"**Описание:** {item.description}")

                    if st.button("Показать на карте", key=f"show_{i}", use_container_width=True):
                        st.session_state.map_center = (item.lat, item.lon)
                        st.session_state.map_zoom = 16
                        st.session_state.active_pending_idx = i
                        st.rerun()

                    reject_reason = st.text_input("Причина отклонения (если отклоняете)", key=f"reason_{i}")

                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button("Одобрить", key=f"approve_{i}", use_container_width=True):
                            st.session_state.objects.append(item)
                            save_objects(st.session_state.objects)
                            pending_items.pop(i)
                            save_pending(pending_items)
                            st.session_state.active_pending_idx = None
                            st.rerun()
                    with col2:
                        if st.button("Отклонить", key=f"reject_{i}", use_container_width=True):
                            if not reject_reason.strip():
                                st.warning("Укажите причину отклонения!")
                            else:
                                pending_items.pop(i)
                                save_pending(pending_items)
                                st.session_state.active_pending_idx = None
                                st.rerun()
        else:
            st.info("Нет новых заявок.")
        st.divider()

    # --- УПРАВЛЕНИЕ РОЛЯМИ ---
    if is_owner:
        st.header("Пользователи и роли")
        users_db = get_all_users()
        editable_users = [u for u in users_db if u != st.session_state.user]

        if editable_users:
            for user in editable_users:
                user_data = users_db[user]
                current_user_role = user_data.get("role", "viewer")
                is_blocked = user_data.get("blocked", False)
                display_role = ROLE_NAMES.get(current_user_role, current_user_role)
                block_status = " [ЗАБЛОКИРОВАН]" if is_blocked else ""

                with st.expander(f"{user} ({display_role}){block_status}"):
                    new_role = st.radio(
                        f"Роль для {user}",
                        options=["viewer", "editor"],
                        format_func=lambda x: ROLE_NAMES[x],
                        index=0 if current_user_role == "viewer" else 1,
                        key=f"role_{user}"
                    )
                    if st.button(f"Сохранить роль", key=f"save_{user}", use_container_width=True):
                        set_user_role(user, new_role)
                        st.success(f"Роль изменена")
                        st.rerun()

                    st.write("---")
                    if not is_blocked:
                        reason = st.text_input("Причина блокировки", key=f"reason_{user}")
                        email = st.text_input("Email для апелляции", key=f"email_{user}")
                        if st.button(f"Заблокировать", key=f"block_{user}", type="primary", use_container_width=True):
                            if not reason.strip() or not email.strip():
                                st.warning("Заполните причину и почту!")
                            else:
                                toggle_user_block(user, True, reason, email)
                                st.success(f"Пользователь {user} заблокирован")
                                st.rerun()
                    else:
                        st.warning(f"Текущая причина: {user_data.get('block_reason')}")
                        st.info(f"Почта: {user_data.get('appeal_email')}")
                        if st.button(f"Разблокировать", key=f"unblock_{user}", use_container_width=True):
                            toggle_user_block(user, False)
                            st.success(f"Пользователь {user} разблокирован")
                            st.rerun()
        else:
            st.info("Нет других пользователей.")
        st.divider()

    # --- ФИЛЬТРЫ ---
    st.header("Фильтр по типу")
    active_types = st.multiselect("Показать типы", options=list(COLORS.keys()), default=list(COLORS.keys()))

    if is_owner:
        if st.button("Сбросить к исходным", use_container_width=True):
            st.session_state.objects = default_objects()
            save_objects(st.session_state.objects)
            save_pending([])
            st.rerun()
        st.divider()

# --- БЛОК ПОЧТЫ ВНИЗУ МЕНЮ ---
st.sidebar.divider()
st.sidebar.markdown("### Обратная связь")
if is_owner:
    new_email = st.sidebar.text_input("Почта для жалоб и предложений", value=settings.get("contact_email", ""))
    if st.sidebar.button("Сохранить почту", use_container_width=True):
        settings["contact_email"] = new_email.strip()
        save_settings(settings)
        st.sidebar.success("Почта обновлена")
        st.rerun()
else:
    st.sidebar.info(f"Жалобы и предложения:\n\n**{settings.get('contact_email')}**")

# --- ОТРИСОВКА КАРТЫ ---
st.title("Инфраструктура Северодвинска")

severo_bounds = [[CENTER[0] - 0.18, CENTER[1] - 0.18], [CENTER[0] + 0.18, CENTER[1] + 0.18]]

m = folium.Map(
    location=st.session_state.map_center,
    zoom_start=st.session_state.map_zoom,
    tiles="OpenStreetMap",
    control_scale=True,
    max_bounds=severo_bounds,
    min_zoom=12,
    max_zoom=18
)

css = "<style>.leaflet-control-attribution {display: none !important;}</style>"
m.get_root().html.add_child(folium.Element(css))

for obj in st.session_state.objects:
    if obj.type in active_types:
        if is_owner:
            popup_text = f"<b>{obj.name}</b><br>Тип: {obj.type}<br>Добавил: {obj.author}<br>{obj.description}"
        else:
            popup_text = f"<b>{obj.name}</b><br>Тип: {obj.type}<br>{obj.description}"
        folium.CircleMarker(location=(obj.lat, obj.lon), radius=8, color=COLORS[obj.type], fill=True,
                            fill_color=COLORS[obj.type], fill_opacity=0.8,
                            popup=folium.Popup(popup_text, max_width=300)).add_to(m)

if can_moderate and st.session_state.active_pending_idx is not None:
    if st.session_state.active_pending_idx < len(pending_items):
        active_item = pending_items[st.session_state.active_pending_idx]
        folium.CircleMarker(
            location=(active_item.lat, active_item.lon),
            radius=20,
            color="yellow",
            weight=4,
            fill=True,
            fill_color="red",
            fill_opacity=0.8,
            popup=folium.Popup(f"<b>На рассмотрении:</b><br>{active_item.name}", max_width=300)
        ).add_to(m)

MiniMap().add_to(m)
Fullscreen().add_to(m)
MeasureControl().add_to(m)

map_data = st_folium(m, width=None, height=650, returned_objects=["last_clicked"])

if map_data and map_data.get("last_clicked"):
    st.session_state.clicked_coords = (map_data["last_clicked"]["lat"], map_data["last_clicked"]["lng"])
    st.rerun()
