import json
from dataclasses import dataclass, asdict
from pathlib import Path

COLORS = {
    "Место сбора ТКО": "darkgreen", "Светофор": "red", "Мост": "darkblue",
    "Тротуар": "orange", "Световая опора": "purple", "Жилой фонд": "cadetblue",
}

DATA_FILE = Path("objects.json")
PENDING_FILE = Path("pending.json")
CENTER = (64.5635, 39.8302)

@dataclass
class InfraObject:
    name: str
    type: str
    lat: float
    lon: float
    description: str = ""
    author: str = "Система"

def default_objects():
    return [
        InfraObject("Контейнерная площадка, ул. Ломоносова 100", "Место сбора ТКО", 64.5625, 39.8180, "8 контейнеров", "Система"),
        InfraObject("Светофор, пр. Ленина / ул. Советская", "Светофор", 64.5644, 39.8305, "Светодиодный, с кнопкой", "Система"),
        InfraObject("Мост на Ягры (Никольский рукав)", "Мост", 64.5980, 39.8080, "Совмещённый", "Система"),
        InfraObject("Жилой дом, пр. Труда 30", "Жилой фонд", 64.5700, 39.8430, "9 этажей, 1978 г.", "Система"),
    ]

def load_objects():
    if not DATA_FILE.exists():
        objs = default_objects()
        save_objects(objs)
        return objs
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return [InfraObject(**item) for item in raw]

def save_objects(objects):
    DATA_FILE.write_text(json.dumps([asdict(o) for o in objects], ensure_ascii=False, indent=2), encoding="utf-8")

def load_pending():
    if not PENDING_FILE.exists():
        return []
    raw = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    return [InfraObject(**item) for item in raw]

def save_pending(objects):
    PENDING_FILE.write_text(json.dumps([asdict(o) for o in objects], ensure_ascii=False, indent=2), encoding="utf-8")

def add_pending(obj):
    pending = load_pending()
    pending.append(obj)
    save_pending(pending)