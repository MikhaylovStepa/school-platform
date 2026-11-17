import json
import datetime
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import DeviceReport, PhoneSpecVerification, StudentPresence, Task, TaskAttempt, Topic, User
from app.services.phone_specs import PhoneSpecsError, PhoneSpecsService
from app.websocket_manager import manager

router = APIRouter(prefix="/api/device-reports", tags=["device-reports"])
teacher_router = APIRouter(prefix="/api/teacher", tags=["teacher-device-reports"])
phone_specs_service = PhoneSpecsService()


class DeviceReportPayload(BaseModel):
    device_type: str = Field(max_length=20)
    phone_platform: Optional[str] = None
    phone_model: Optional[str] = Field(default=None, max_length=150)
    cpu_model: str = Field(max_length=200)
    cpu_cores: int
    cpu_frequency_ghz: float
    cpu_bitness: int
    ram_model: str = Field(max_length=150)
    ram_capacity_gb: float
    storage_type: str = Field(max_length=100)
    storage_capacity_gb: float

    @field_validator("device_type")
    @classmethod
    def validate_device_type(cls, value):
        value = value.strip().lower()
        if value not in ("computer", "phone"):
            raise ValueError("Оберіть комп'ютер або телефон")
        return value

    @field_validator("cpu_model", "ram_model", "storage_type")
    @classmethod
    def validate_required_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Поле не може бути порожнім; якщо значення невідоме, так і вкажіть")
        return value

    @field_validator("phone_platform")
    @classmethod
    def normalize_phone_platform(cls, value):
        return value.strip().lower() if value else value

    @field_validator("phone_model")
    @classmethod
    def clean_phone_model(cls, value):
        return value.strip() if value else None

    @field_validator("cpu_cores")
    @classmethod
    def validate_cores(cls, value):
        if not 1 <= value <= 256:
            raise ValueError("Кількість ядер має бути від 1 до 256")
        return value

    @field_validator("cpu_frequency_ghz")
    @classmethod
    def validate_frequency(cls, value):
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Введіть додатне числове значення")
        if value > 100:
            raise ValueError("Частота в ГГц має бути не більшою за 100")
        return value

    @field_validator("ram_capacity_gb", "storage_capacity_gb")
    @classmethod
    def validate_capacity(cls, value):
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Введіть додатний числовий обсяг у ГБ")
        if value > 100000:
            raise ValueError("Обсяг у ГБ перевищує допустиму межу")
        return value

    @field_validator("cpu_bitness")
    @classmethod
    def validate_bitness(cls, value):
        if value not in (32, 64):
            raise ValueError("Розрядність може бути 32 або 64 біти")
        return value

    @model_validator(mode="after")
    def validate_phone_identity(self):
        if self.device_type == "phone":
            if self.phone_platform not in ("android", "ios"):
                raise ValueError("Для телефона оберіть Android або iOS")
            if not self.phone_model:
                raise ValueError("Для телефона вкажіть точну модель")
        else:
            self.phone_platform = None
            self.phone_model = None
        return self


def get_report_topic(room_code: str, db: Session):
    topic = db.query(Topic).filter_by(room_code=room_code, slug="info-8-pc-investigation").first()
    if not topic or topic.is_archived:
        raise HTTPException(status_code=404, detail="Практичну роботу не знайдено")
    return topic


def serialize_report(report: DeviceReport):
    return {
        "id": report.id,
        "user_id": report.user_id,
        "topic_id": report.topic_id,
        "device_type": report.device_type,
        "phone_platform": report.phone_platform,
        "phone_model": report.phone_model,
        "cpu_model": report.cpu_model,
        "cpu_cores": report.cpu_cores,
        "cpu_frequency_ghz": report.cpu_frequency_ghz,
        "cpu_bitness": report.cpu_bitness,
        "ram_model": report.ram_model,
        "ram_capacity_gb": report.ram_capacity_gb,
        "storage_type": report.storage_type,
        "storage_capacity_gb": report.storage_capacity_gb,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "updated_at": report.updated_at.isoformat() if report.updated_at else None,
    }


def serialize_verification(verification: PhoneSpecVerification):
    def parse_json(value, fallback):
        if not value:
            return fallback
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return fallback

    return {
        "id": verification.id,
        "report_id": verification.report_id,
        "provider": verification.provider,
        "status": verification.status,
        "reference_specs": parse_json(verification.reference_specs_json, None),
        "comparison": parse_json(verification.comparison_json, []),
        "sources": parse_json(verification.sources_json, []),
        "error_message": verification.error_message,
        "created_at": verification.created_at.isoformat() if verification.created_at else None,
    }


def get_student_report_context(room_code: str, user_id: int, db: Session):
    topic = get_report_topic(room_code, db)
    user = db.query(User).filter_by(id=user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Учня не знайдено")
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Звіт доступний лише учню")
    return topic, user


@router.get("/{room_code}/{user_id}")
def get_device_report(room_code: str, user_id: int, db: Session = Depends(get_db)):
    topic, user = get_student_report_context(room_code, user_id, db)
    report = db.query(DeviceReport).filter_by(user_id=user.id, topic_id=topic.id).first()
    return {"report": serialize_report(report) if report else None}


@router.put("/{room_code}/{user_id}")
async def save_device_report(room_code: str, user_id: int, payload: DeviceReportPayload, db: Session = Depends(get_db)):
    topic, user = get_student_report_context(room_code, user_id, db)
    task = db.query(Task).filter_by(topic_id=topic.id, task_order=1, task_type="device_spec_report").first()
    if not task:
        raise HTTPException(status_code=409, detail="Практичне завдання ще не налаштовано")

    report = db.query(DeviceReport).filter_by(user_id=user.id, topic_id=topic.id).first()
    if not report:
        report = DeviceReport(user_id=user.id, topic_id=topic.id)
        db.add(report)

    for field, value in payload.model_dump().items():
        setattr(report, field, value)

    completed_attempt = db.query(TaskAttempt).filter_by(user_id=user.id, task_id=task.id, is_correct=True).first()
    if not completed_attempt:
        attempt_count = db.query(TaskAttempt).filter_by(user_id=user.id, task_id=task.id).count()
        db.add(TaskAttempt(
            user_id=user.id,
            task_id=task.id,
            submitted_answer="Технічний паспорт збережено",
            is_correct=True,
            attempt_number=attempt_count + 1,
        ))

    now = datetime.datetime.utcnow()
    presence = db.query(StudentPresence).filter_by(user_id=user.id, topic_id=topic.id).first()
    if not presence:
        db.add(StudentPresence(
            user_id=user.id,
            topic_id=topic.id,
            is_online=True,
            is_tab_active=True,
            current_task_id=task.id,
            last_heartbeat=now,
        ))
    else:
        presence.is_online = True
        presence.current_task_id = task.id
        presence.last_heartbeat = now
        presence.updated_at = now
    user.last_active_at = now
    db.commit()
    db.refresh(report)

    solved_count = db.query(TaskAttempt.task_id).filter(
        TaskAttempt.user_id == user.id,
        TaskAttempt.is_correct == True,
        TaskAttempt.task_id.in_(db.query(Task.id).filter_by(topic_id=topic.id)),
    ).distinct().count()
    await manager.broadcast_to_room_teachers(room_code, "device_report_saved", {
        "user_id": user.id,
        "student_name": user.name,
        "report_id": report.id,
        "task_id": task.id,
        "task_order": task.task_order,
        "solved_count": solved_count,
        "total_tasks": 1,
        "timestamp": now.isoformat(),
    })

    return {"report": serialize_report(report), "is_completed": True}


@teacher_router.get("/rooms/{room_code}/device-reports")
def get_teacher_device_reports(room_code: str, db: Session = Depends(get_db)):
    topic = get_report_topic(room_code, db)
    reports = db.query(DeviceReport).filter_by(topic_id=topic.id).order_by(DeviceReport.updated_at.desc()).all()
    result = []
    for report in reports:
        report_data = serialize_report(report)
        report_data.update({
            "student_name": report.user.name,
            "grade_level": report.user.grade_level,
            "class_letter": report.user.class_letter,
            "class_name": f"{report.user.grade_level or 6}-{report.user.class_letter or 'Б'}",
            "verification_history": [serialize_verification(item) for item in report.verifications],
        })
        result.append(report_data)
    return {"reports": result}


@teacher_router.post("/device-reports/{report_id}/verify-phone")
async def verify_teacher_phone_report(report_id: int, db: Session = Depends(get_db)):
    report = db.query(DeviceReport).filter_by(id=report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Технічний паспорт не знайдено")
    if report.device_type != "phone":
        raise HTTPException(status_code=400, detail="Автоматично перевіряються лише телефонні звіти")

    report_data = serialize_report(report)
    try:
        result = await phone_specs_service.verify_phone(report_data)
        verification = PhoneSpecVerification(
            report_id=report.id,
            provider="tavily-search",
            status=result.status,
            reference_specs_json=json.dumps(result.reference_specs, ensure_ascii=False),
            comparison_json=json.dumps(result.comparison, ensure_ascii=False),
            sources_json=json.dumps(result.sources, ensure_ascii=False),
            error_message=result.error_message,
        )
    except PhoneSpecsError as error:
        verification = PhoneSpecVerification(
            report_id=report.id,
            provider="tavily-search",
            status=error.code,
            comparison_json=json.dumps([], ensure_ascii=False),
            sources_json=json.dumps([], ensure_ascii=False),
            error_message=error.message,
        )

    db.add(verification)
    db.commit()
    db.refresh(verification)
    return {
        "verification": serialize_verification(verification),
        "verification_history": [serialize_verification(item) for item in report.verifications],
    }