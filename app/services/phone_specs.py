import json
import math
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Literal, Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import config


class PhoneSpecsError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class PhoneReferenceSpecs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    canonical_model: str = Field(min_length=1, max_length=200)
    model_confidence: Literal["high", "medium", "low"]
    cpu_model_options: list[str]
    cpu_cores_options: list[int]
    cpu_frequency_ghz_options: list[float]
    cpu_bitness_options: list[int]
    ram_model_options: list[str]
    ram_capacity_gb_options: list[float]
    storage_type_options: list[str]
    storage_capacity_gb_options: list[float]
    notes: str


@dataclass
class PhoneSpecsResult:
    status: str
    reference_specs: dict[str, Any]
    comparison: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    error_message: Optional[str] = None


def _normalize_text(value: Any) -> str:
    return re.sub(r"[\W_]+", "", str(value).casefold())


def _extract_response_text(response: dict[str, Any]) -> str:
    if isinstance(response.get("answer"), str):
        return response["answer"]
    if isinstance(response.get("output_text"), str):
        return response["output_text"]
    if isinstance(response.get("choices"), list) and response["choices"]:
        message = response["choices"][0].get("message", {})
        if isinstance(message.get("content"), str):
            return message["content"]
    for item in response.get("output", []):
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") in ("output_text", "text") and isinstance(content.get("text"), str):
                return content["text"]
    raise PhoneSpecsError("invalid_response", "Сервіс не повернув структуровані характеристики телефона.")


def _normalize_sources(response: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = []
    candidates.extend(response.get("results", []) or [])
    candidates.extend(response.get("citations", []) or [])
    candidates.extend(response.get("search_results", []) or [])
    for item in response.get("output", []):
        if item.get("type") == "search_results":
            candidates.extend(item.get("search_results", item.get("results", [])) or [])
        if item.get("type") == "message":
            for content in item.get("content", []):
                candidates.extend(content.get("annotations", []) or [])

    sources = []
    seen_urls = set()
    for candidate in candidates:
        if isinstance(candidate, str):
            url, title = candidate, candidate
        elif isinstance(candidate, dict):
            url = candidate.get("url") or candidate.get("uri")
            if not url:
                url = candidate.get("url_citation", {}).get("url")
            title = candidate.get("title") or candidate.get("url_citation", {}).get("title") or url
        else:
            continue
        if not isinstance(url, str) or not url.startswith(("https://", "http://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        sources.append({"title": str(title or url), "url": url})
    return sources


def _result_text(response: dict[str, Any]) -> str:
    parts = []
    try:
        parts.append(_extract_response_text(response))
    except PhoneSpecsError:
        pass
    for result in response.get("results", []) or []:
        if not isinstance(result, dict):
            continue
        for key in ("title", "content", "raw_content"):
            value = result.get(key)
            if isinstance(value, str):
                parts.append(value)
    return "\n".join(parts).strip()


def _numbers(value: str) -> list[float]:
    return [float(number.replace(",", ".")) for number in re.findall(r"\d+(?:[.,]\d+)?", value)]


def _unique(values: list[Any]) -> list[Any]:
    return list(dict.fromkeys(values))


def _extract_capacities(text: str, suffix: str) -> list[float]:
    pattern = rf"((?:\d+(?:[.,]\d+)?\s*(?:GB\s*)?(?:/|,|\bor\b|\band\b)\s*)*\d+(?:[.,]\d+)?\s*GB)\s*{suffix}"
    values = []
    for match in re.finditer(pattern, text, flags=re.IGNORECASE):
        values.extend(_numbers(match.group(1)))
    return _unique(values)


def _structured_specs(data: Any) -> PhoneReferenceSpecs:
    if not isinstance(data, dict):
        raise TypeError("Phone specifications must be an object")
    for wrapper in ("specs", "phone_specs", "reference_specs"):
        if isinstance(data.get(wrapper), dict):
            data = data[wrapper]
            break

    def text_options(field: str) -> list[str]:
        value = data.get(field)
        values = value if isinstance(value, list) else ([] if value is None else [value])
        return _unique([str(item).strip() for item in values if str(item).strip()])

    def number_options(field: str, integer: bool = False) -> list[Any]:
        value = data.get(field)
        values = value if isinstance(value, list) else ([] if value is None else [value])
        numbers = []
        for item in values:
            if isinstance(item, bool):
                continue
            parsed = [float(item)] if isinstance(item, (int, float)) else _numbers(str(item))
            for number in parsed:
                if integer:
                    if number.is_integer():
                        numbers.append(int(number))
                else:
                    numbers.append(number)
        return _unique(numbers)

    confidence = str(data.get("model_confidence", "medium")).casefold()
    if confidence not in ("high", "medium", "low"):
        confidence = "medium"
    notes = data.get("notes")
    return PhoneReferenceSpecs(
        canonical_model=str(data.get("canonical_model") or "").strip(),
        model_confidence=confidence,
        cpu_model_options=text_options("cpu_model_options"),
        cpu_cores_options=number_options("cpu_cores_options", integer=True),
        cpu_frequency_ghz_options=number_options("cpu_frequency_ghz_options"),
        cpu_bitness_options=number_options("cpu_bitness_options", integer=True),
        ram_model_options=text_options("ram_model_options"),
        ram_capacity_gb_options=number_options("ram_capacity_gb_options"),
        storage_type_options=text_options("storage_type_options"),
        storage_capacity_gb_options=number_options("storage_capacity_gb_options"),
        notes=str(notes).strip() if notes is not None else "",
    )


def _read_narrative_specs(response: dict[str, Any], requested_model: str) -> PhoneReferenceSpecs:
    text = _result_text(response)
    if not text or not requested_model or _normalize_text(requested_model) not in _normalize_text(text):
        raise PhoneSpecsError("invalid_response", "Сервіс повернув неповні або некоректні характеристики.")

    cpu_models = []
    cpu_pattern = (
        r"(?:uses|powered by|equipped with|chipset(?: is|:)?|processor(?: is|:)?)\s+(?:the\s+)?"
        r"([A-Za-z][A-Za-z0-9+ .-]{2,50}?)(?=\s+(?:octa-core|hexa-core|quad-core|\d+[- ]core|"
        r"processor|chipset|SoC|with\b|and\b|[,;.]))"
    )
    cpu_models.extend(match.group(1).strip() for match in re.finditer(cpu_pattern, text, flags=re.IGNORECASE))

    cores = [int(value) for value in re.findall(r"\b(\d{1,2})[- ]core\b", text, flags=re.IGNORECASE)]
    core_words = {"dual-core": 2, "quad-core": 4, "hexa-core": 6, "octa-core": 8, "deca-core": 10}
    lowered = text.casefold()
    cores.extend(value for label, value in core_words.items() if label in lowered)

    frequencies = [
        float(value.replace(",", "."))
        for value in re.findall(r"\b(\d+(?:[.,]\d+)?)\s*GHz\b", text, flags=re.IGNORECASE)
    ]
    bitness = [int(value) for value in re.findall(r"\b(32|64)[- ]bit\b", text, flags=re.IGNORECASE)]
    ram_types = re.findall(r"\b(?:LPDDR\dX?|DDR\d)\b", text, flags=re.IGNORECASE)
    storage_types = re.findall(r"\b(?:UFS\s*\d(?:\.\d)?|NVMe|eMMC\s*\d(?:\.\d)?)\b", text, flags=re.IGNORECASE)
    ram_capacities = _extract_capacities(text, r"(?:LPDDR\dX?\s*)?RAM\b")
    storage_capacities = _extract_capacities(text, r"(?:(?:UFS\s*\d(?:\.\d)?|NVMe|eMMC\s*\d(?:\.\d)?)\s*)?(?:storage|internal storage)\b")

    found_values = cpu_models + cores + frequencies + bitness + ram_types + storage_types + ram_capacities + storage_capacities
    if not found_values:
        raise PhoneSpecsError("invalid_response", "Сервіс повернув неповні або некоректні характеристики.")
    return PhoneReferenceSpecs(
        canonical_model=requested_model,
        model_confidence="medium",
        cpu_model_options=_unique(cpu_models),
        cpu_cores_options=_unique(cores),
        cpu_frequency_ghz_options=_unique(frequencies),
        cpu_bitness_options=_unique(bitness),
        ram_model_options=_unique([value.upper() for value in ram_types]),
        ram_capacity_gb_options=ram_capacities,
        storage_type_options=_unique([value.upper() for value in storage_types]),
        storage_capacity_gb_options=storage_capacities,
        notes="Характеристики вилучено з текстової відповіді та фрагментів джерел Tavily.",
    )


def _read_specs(response: dict[str, Any], requested_model: str = "") -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        raw_text = _extract_response_text(response).strip()
    except PhoneSpecsError:
        raw_text = ""
    fenced_json = re.search(r"```(?:json)?\s*(.*?)```", raw_text, flags=re.IGNORECASE | re.DOTALL)
    if fenced_json:
        raw_text = fenced_json.group(1).strip()
    elif "{" in raw_text and "}" in raw_text:
        raw_text = raw_text[raw_text.find("{"):raw_text.rfind("}") + 1]
    try:
        data = json.loads(raw_text)
        specs = _structured_specs(data)
    except (json.JSONDecodeError, ValidationError, TypeError) as error:
        try:
            specs = _read_narrative_specs(response, requested_model)
        except PhoneSpecsError as narrative_error:
            raise narrative_error from error

    for field in (
        "cpu_frequency_ghz_options",
        "ram_capacity_gb_options",
        "storage_capacity_gb_options",
    ):
        values = getattr(specs, field)
        if any(not math.isfinite(value) or value <= 0 for value in values):
            raise PhoneSpecsError("invalid_response", "Сервіс повернув некоректне числове значення характеристики.")
    return specs.model_dump(), _normalize_sources(response)


class PhoneSpecsService:
    field_specs = (
        ("cpu_model", "Модель процесора", "cpu_model_options", "text"),
        ("cpu_cores", "Кількість ядер", "cpu_cores_options", "number"),
        ("cpu_frequency_ghz", "Частота (ГГц)", "cpu_frequency_ghz_options", "frequency"),
        ("cpu_bitness", "Розрядність", "cpu_bitness_options", "number"),
        ("ram_model", "Модель / тип RAM", "ram_model_options", "text"),
        ("ram_capacity_gb", "Обсяг RAM (ГБ)", "ram_capacity_gb_options", "number"),
        ("storage_type", "Тип накопичувача", "storage_type_options", "text"),
        ("storage_capacity_gb", "Обсяг накопичувача (ГБ)", "storage_capacity_gb_options", "number"),
    )

    async def _request_reference(self, phone_platform: str, phone_model: str) -> dict[str, Any]:
        if not config.TAVILY_API_KEY:
            raise PhoneSpecsError("missing_api_key", "Не налаштовано TAVILY_API_KEY; перевірку не запущено.")

        query = (
            f'Verify technical specifications for the {phone_platform} phone "{phone_model}". '
            "Prefer official manufacturer sources and do not mix regional models. Return only valid JSON with keys "
            "canonical_model, model_confidence (high, medium, or low), cpu_model_options, cpu_cores_options, "
            "cpu_frequency_ghz_options, cpu_bitness_options, ram_model_options, ram_capacity_gb_options, "
            "storage_type_options, storage_capacity_gb_options, and notes. All option values must be arrays; "
            "use numbers in GHz and GB, include every confirmed RAM/storage variant, and use [] when unknown."
        )
        payload = {
            "query": query,
            "topic": "general",
            "search_depth": "basic",
            "max_results": 8,
            "include_answer": "advanced",
            "include_raw_content": False,
        }
        headers = {
            "Authorization": f"Bearer {config.TAVILY_API_KEY}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                response = await client.post(config.TAVILY_API_URL, headers=headers, json=payload)
                response.raise_for_status()
                response_data = response.json()
                if not isinstance(response_data, dict):
                    raise PhoneSpecsError("invalid_response", "Сервіс повернув некоректний формат відповіді.")
                return response_data
        except httpx.TimeoutException as error:
            raise PhoneSpecsError("timeout", "Час очікування відповіді сервісу вичерпано. Можна повторити перевірку.") from error
        except httpx.HTTPStatusError as error:
            raise PhoneSpecsError("provider_error", f"Сервіс перевірки повернув помилку HTTP {error.response.status_code}.") from error
        except (httpx.RequestError, ValueError) as error:
            raise PhoneSpecsError("provider_error", "Не вдалося зв'язатися із сервісом перевірки телефона.") from error

    @staticmethod
    def _values_match(submitted: Any, references: list[Any], value_type: str) -> bool:
        if value_type == "text":
            student_value = _normalize_text(submitted)
            return any(
                student_value == _normalize_text(reference)
                or student_value in _normalize_text(reference)
                or _normalize_text(reference) in student_value
                for reference in references
                if _normalize_text(reference)
            )
        for reference in references:
            try:
                submitted_number = float(submitted)
                reference_number = float(reference)
            except (TypeError, ValueError):
                continue
            tolerance = max(0.05, abs(reference_number) * 0.05) if value_type == "frequency" else 0.01
            if abs(submitted_number - reference_number) <= tolerance:
                return True
        return False

    def compare(self, report: dict[str, Any], reference_specs: dict[str, Any], sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
        comparison = []
        for field, label, reference_field, value_type in self.field_specs:
            submitted = report[field]
            references = reference_specs.get(reference_field) or []
            if not sources or not references:
                status = "не вдалося перевірити"
                explanation = "Немає достатніх підтверджених джерел або значення не знайдено."
            elif self._values_match(submitted, references, value_type):
                status = "збігається"
                explanation = "Значення відповідає одному з підтверджених варіантів моделі."
            else:
                status = "розбіжність"
                explanation = "Вказане значення не збігається з наведеними джерелами; перевірте регіон або комплектацію."
            comparison.append({
                "field": field,
                "label": label,
                "submitted": submitted,
                "reference_values": references,
                "status": status,
                "explanation": explanation,
            })
        return comparison

    async def verify_phone(
        self,
        report: dict[str, Any],
        provider: Optional[Callable[[str, str], Awaitable[dict[str, Any]]]] = None,
    ) -> PhoneSpecsResult:
        if report.get("device_type") != "phone":
            raise PhoneSpecsError("not_phone", "Автоматично перевіряються лише телефонні звіти.")
        if not report.get("phone_platform") or not report.get("phone_model"):
            raise PhoneSpecsError("missing_model", "Для перевірки вкажіть платформу та точну модель телефона.")

        raw_response = await (provider or self._request_reference)(report["phone_platform"], report["phone_model"])
        reference_specs, sources = _read_specs(raw_response, report["phone_model"])
        canonical = _normalize_text(reference_specs["canonical_model"])
        requested = _normalize_text(report["phone_model"])
        ambiguous = (
            reference_specs["model_confidence"] == "low"
            or not canonical
            or (canonical not in requested and requested not in canonical)
        )
        if ambiguous:
            message = "Не вдалося однозначно підтвердити модель телефона; перевірте її точну назву та повторіть запит."
            comparison = [{
                "field": field,
                "label": label,
                "submitted": report[field],
                "reference_values": reference_specs.get(reference_field, []),
                "status": "не вдалося перевірити",
                "explanation": message,
            } for field, label, reference_field, _ in self.field_specs]
            return PhoneSpecsResult("ambiguous_model", reference_specs, comparison, sources, message)

        comparison = self.compare(report, reference_specs, sources)
        status = "completed" if sources else "incomplete_sources"
        message = None if sources else "Відповідь не містить перевірюваних веб-джерел; поля залишено без автоматичного висновку."
        return PhoneSpecsResult(status, reference_specs, comparison, sources, message)