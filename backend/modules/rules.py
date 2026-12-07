"""
Modül: Kural motoru (Sprint 2).

Eşik kuralları: "sıcaklık > 28 ise fanı aç".
Her yeni sensör ölçümünde kurallar kontrol edilir, eşleşen kural
çekirdeğin komut yolunu (change_device_state) çağırır.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from core.database import get_db
from core.devices import change_device_state

router = APIRouter(prefix="/rules", tags=["rules"])


class Rule(BaseModel):
    sensor_type: str        # temperature, humidity, air_quality
    operator: str           # ">", "<", "="
    threshold: float
    target_device_id: int
    action: str             # "on" / "off"


@router.get("")
def list_rules():
    """Tüm kuralları döndürür."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM rules ORDER BY id").fetchall()
        return [dict(r) for r in rows]


@router.post("")
def create_rule(rule: Rule):
    """Yeni bir kural ekler."""
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO rules (sensor_type, operator, threshold, target_device_id, action) "
            "VALUES (?, ?, ?, ?, ?)",
            (rule.sensor_type, rule.operator, rule.threshold,
             rule.target_device_id, rule.action),
        )
        return {"id": cur.lastrowid, **rule.model_dump()}


def evaluate_rules(sensor_type: str, value: float) -> None:
    """
    Bir sensör değeri geldiğinde ilgili aktif kuralları kontrol eder.
    Eşleşen kural, çekirdeğin TEK komut yolunu çağırır (source='rule').
    """
    with get_db() as conn:
        rules = conn.execute(
            "SELECT * FROM rules WHERE sensor_type = ? AND enabled = 1",
            (sensor_type,),
        ).fetchall()

    for r in rules:
        hit = (
            (r["operator"] == ">" and value > r["threshold"])
            or (r["operator"] == "<" and value < r["threshold"])
            or (r["operator"] == "=" and value == r["threshold"])
        )
        if hit:
            change_device_state(r["target_device_id"], r["action"], source="rule")
