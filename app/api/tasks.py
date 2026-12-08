import re
import json
import math
from fractions import Fraction
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional
import datetime
from app.database import get_db
from app.models import Topic, Task, TaskAttempt, User, StudentPresence
from app.websocket_manager import manager

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

class SubmitAnswerRequest(BaseModel):
    user_id: int
    task_id: int
    submitted_answer: str
    room_code: str

def normalize_general_answer(ans: str) -> str:
    s = ans.strip().lower()
    s = s.replace("−", "-").replace("—", "-").replace("–", "-")
    trans = str.maketrans({"а": "a", "в": "b", "с": "c", "д": "d", "х": "x", "у": "y", "е": "e", "к": "k", "м": "m", "н": "n", "р": "p", "т": "t", "о": "o"})
    s = s.translate(trans)
    # Convert mixed fraction "3 2/5" or "3_2/5" to standardized "3_2/5" before stripping other whitespace
    s = re.sub(r'(\d+)\s+(\d+)\s*/\s*(\d+)', r'\1_\2/\3', s)
    s = s.replace(" ", "").replace("*", "").replace("·", "")
    s = re.sub(r'(\d+),(\d+)', r'\1.\2', s)
    # Only strip leading '+' if it is a signed number (e.g. '+5' -> '5'), but keep for sign sequences (e.g. '+-+', '+++')
    if s.startswith("+") and len(s) > 1 and (s[1].isdigit() or s[1] == '.'):
        s = s[1:]
    return s

def parse_fraction_or_mixed(val: str):
    val_str = val.strip()
    # Match mixed number "3_2/5" or "3 2/5"
    m_mixed = re.match(r'^(\d+)[_\s\+](\d+)/(\d+)$', val_str)
    if m_mixed:
        w, n, d = int(m_mixed.group(1)), int(m_mixed.group(2)), int(m_mixed.group(3))
        if d != 0:
            return w + n / d
    # Match simple fraction "2/5"
    m_frac = re.match(r'^(\d+)/(\d+)$', val_str)
    if m_frac:
        n, d = int(m_frac.group(1)), int(m_frac.group(2))
        if d != 0:
            return n / d
    # Match non-negative integer "2"
    m_int = re.match(r'^\d+$', val_str)
    if m_int:
        return float(val_str)
    return None

def check_monitor_comparison_table(submitted: str) -> bool:
    if len(submitted) > 4096:
        return False
    try:
        payload = json.loads(submitted)
    except (TypeError, ValueError):
        return False

    required_fields = {"model", "manufacturer", "diagonal", "technology", "resolution", "response_time"}
    monitors = payload.get("monitors") if isinstance(payload, dict) else None
    if not isinstance(monitors, list) or len(monitors) != 3:
        return False

    model_names = []
    for monitor in monitors:
        if not isinstance(monitor, dict) or set(monitor) != required_fields:
            return False
        if any(not isinstance(monitor[field], str) for field in required_fields):
            return False
        if any(not monitor[field].strip() or len(monitor[field].strip()) > 120 for field in required_fields):
            return False

        model_name = re.sub(r"\s+", " ", monitor["model"].strip()).casefold()
        model_names.append(model_name)

        for field in ("diagonal", "response_time"):
            value = monitor[field].strip().replace(",", ".")
            if not re.fullmatch(r"\d+(?:\.\d+)?", value):
                return False
            try:
                if float(value) <= 0:
                    return False
            except ValueError:
                return False

        resolution = re.fullmatch(r"([1-9]\d{1,4})\s*[x×]\s*([1-9]\d{1,4})", monitor["resolution"].strip(), re.IGNORECASE)
        if not resolution:
            return False

    return len(set(model_names)) == 3

PC_CONFIGURATION_FIELDS = {
    "system_unit_url", "processor", "cores", "base_frequency", "ram", "ssd",
    "video_adapter", "video_adapter_type", "video_memory", "monitor_url",
    "diagonal", "resolution", "refresh_rate", "system_unit_price", "monitor_price",
    "total_price", "budget", "remaining"
}

COMPUTER_EVOLUTION_FIELDS = {
    "name", "year", "country", "developers", "element_base", "element_count",
    "microprocessor", "mass", "dimensions", "area", "performance", "memory",
    "power", "purpose", "photo_url", "source_url"
}
COMPUTER_EVOLUTION_BASES = [
    "Електромеханічні реле", "Електронні лампи", "Транзистори",
    "Інтегральні схеми", "Мікропроцесори"
]

def check_computer_evolution_form(submitted: str, task_options: dict) -> bool:
    payload = parse_structured_answer(submitted)
    if not payload or set(payload) != {"type", "computer_index", "computer"} or payload.get("type") != "computer_evolution_form":
        return False
    expected_index = task_options.get("computer_index")
    expected_base = task_options.get("element_base")
    if type(expected_index) is not int or payload.get("computer_index") != expected_index:
        return False
    computer = payload.get("computer")
    if not isinstance(computer, dict) or set(computer) != COMPUTER_EVOLUTION_FIELDS:
        return False
    if any(not isinstance(value, str) or not value.strip() or len(value.strip()) > 500 for value in computer.values()):
        return False
    if computer["element_base"].strip() != expected_base:
        return False
    missing_markers = {"—", "-", "немає даних"}
    name = re.sub(r"\s+", " ", computer["name"].strip()).casefold()
    if name in missing_markers:
        return False
    year = computer["year"].strip().casefold()
    if year not in missing_markers and not re.search(r"\b(18\d{2}|19\d{2}|20\d{2})\b", year):
        return False
    for field in ("source_url", "photo_url"):
        value = computer[field].strip()
        if value.casefold() not in missing_markers and not re.fullmatch(r"https?://[^\s]+", value, re.IGNORECASE):
            return False
    return computer["source_url"].strip().casefold() not in missing_markers

def check_pc_configuration(submitted: str, task_options: dict) -> bool:
    payload = parse_structured_answer(submitted)
    if not payload or set(payload) != {"type", "computer_class", "specs"}:
        return False
    if payload.get("type") != "pc_configuration" or payload.get("computer_class") != task_options.get("computer_class"):
        return False
    specs = payload.get("specs")
    if not isinstance(specs, dict) or set(specs) != PC_CONFIGURATION_FIELDS:
        return False
    if any(not isinstance(value, str) or not value.strip() or len(value.strip()) > 500 for value in specs.values()):
        return False
    for field in ("system_unit_url", "monitor_url"):
        if not re.fullmatch(r"https?://[^\s]+", specs[field].strip(), re.IGNORECASE):
            return False
    if not re.fullmatch(r"[1-9]\d{1,4}\s*[x×]\s*[1-9]\d{1,4}", specs["resolution"].strip(), re.IGNORECASE):
        return False

    def number(field):
        try:
            return float(specs[field].strip().replace(" ", "").replace(",", "."))
        except ValueError:
            return None

    positive_fields = (
        "cores", "base_frequency", "ram", "ssd", "diagonal",
        "refresh_rate", "system_unit_price", "monitor_price", "total_price", "budget"
    )
    values = {field: number(field) for field in positive_fields + ("remaining",)}
    if any(values[field] is None or values[field] <= 0 for field in positive_fields):
        return False
    if values["remaining"] is None or values["remaining"] < 0:
        return False
    expected_budget = task_options.get("budget")
    if type(expected_budget) is not int or abs(values["budget"] - expected_budget) > 0.01:
        return False
    calculated_total = values["system_unit_price"] + values["monitor_price"]
    if abs(values["total_price"] - calculated_total) > 0.01 or calculated_total > expected_budget:
        return False
    return abs(values["remaining"] - (expected_budget - calculated_total)) <= 0.01

def parse_structured_answer(submitted: str):
    if len(submitted) > 8192:
        return None
    try:
        payload = json.loads(submitted)
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None

def check_fraction_factor_reduction(submitted: str, task_options: dict) -> bool:
    payload = parse_structured_answer(submitted)
    if not payload or payload.get("type") != "fraction_factor_reduction" or payload.get("action") != "final":
        return False
    if set(payload) != {"type", "action", "initial_numerator", "initial_denominator", "numerator", "denominator", "steps"}:
        return False

    initial_numerator = task_options.get("numerator_factors")
    initial_denominator = task_options.get("denominator_factors")
    if not isinstance(initial_numerator, list) or not isinstance(initial_denominator, list):
        return False
    if not isinstance(payload["initial_numerator"], list) or not isinstance(payload["initial_denominator"], list):
        return False
    if not (2 <= len(initial_numerator) <= 3 and 2 <= len(initial_denominator) <= 3):
        return False
    if not all(type(factor) is int and 2 <= factor <= 99 for factor in initial_numerator + initial_denominator):
        return False
    if not all(type(factor) is int for factor in payload["initial_numerator"] + payload["initial_denominator"]):
        return False
    if payload["initial_numerator"] != initial_numerator or payload["initial_denominator"] != initial_denominator:
        return False

    numerator = initial_numerator[:]
    denominator = initial_denominator[:]
    steps = payload.get("steps")
    if not isinstance(steps, list) or len(steps) > 20:
        return False

    for step in steps:
        if not isinstance(step, dict) or set(step) != {
            "numerator_index", "denominator_index", "numerator_factor", "denominator_factor", "divisor"
        }:
            return False
        ni = step.get("numerator_index")
        di = step.get("denominator_index")
        divisor = step.get("divisor")
        if any(type(step.get(field)) is not int for field in (
            "numerator_index", "denominator_index", "numerator_factor", "denominator_factor", "divisor"
        )):
            return False
        if not (0 <= ni < len(numerator) and 0 <= di < len(denominator)):
            return False
        top_factor, bottom_factor = numerator[ni], denominator[di]
        if step.get("numerator_factor") != top_factor or step.get("denominator_factor") != bottom_factor:
            return False
        if divisor <= 1 or divisor > 99 or top_factor % divisor or bottom_factor % divisor:
            return False

        new_top, new_bottom = top_factor // divisor, bottom_factor // divisor
        numerator[ni] = new_top
        denominator[di] = new_bottom
        numerator = [factor for factor in numerator if factor != 1]
        denominator = [factor for factor in denominator if factor != 1]

    def valid_factors(factors):
        return (
            isinstance(factors, list)
            and len(factors) <= 3
            and all(type(factor) is int and 2 <= factor <= 99 for factor in factors)
        )

    if payload.get("numerator") != numerator or payload.get("denominator") != denominator:
        return False
    if not valid_factors(numerator) or not valid_factors(denominator):
        return False

    numerator_product = math.prod(numerator)
    denominator_product = math.prod(denominator)
    return math.gcd(numerator_product, denominator_product) == 1

def parse_positive_fraction(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", value)
    if not match:
        return None
    numerator, denominator = int(match.group(1)), int(match.group(2))
    if denominator == 0:
        return None
    return numerator, denominator

def check_fraction_multiplication(submitted: str, task_options: dict) -> bool:
    payload = parse_structured_answer(submitted)
    mode = task_options.get("mode")
    if not payload or payload.get("type") != "fraction_multiplication":
        return False

    expected_numerator = task_options.get("product_numerator")
    expected_denominator = task_options.get("product_denominator")
    expected_gcd = math.gcd(expected_numerator, expected_denominator) if (
        type(expected_numerator) is int and type(expected_denominator) is int and expected_denominator > 0
    ) else None
    if not expected_gcd:
        return False

    result = parse_positive_fraction(payload.get("result"))
    if not result or result != (expected_numerator // expected_gcd, expected_denominator // expected_gcd):
        return False

    if mode == "multiply_then_reduce":
        if set(payload) != {"type", "product", "gcd", "result"}:
            return False
        product = parse_positive_fraction(payload.get("product"))
        gcd_numbers = [int(value) for value in re.findall(r"\d+", str(payload.get("gcd", "")))]
        if not gcd_numbers:
            return False
        submitted_gcd = math.prod(gcd_numbers)
        return product == (expected_numerator, expected_denominator) and submitted_gcd == expected_gcd

    if mode == "cross_cancel_then_multiply":
        if set(payload) != {"type", "action", "initial_numerator", "initial_denominator", "numerator", "denominator", "steps", "result"}:
            return False
        reduction_payload = dict(payload)
        reduction_payload["type"] = "fraction_factor_reduction"
        reduction_payload.pop("result")
        reduction_options = {
            "numerator_factors": task_options.get("numerator_factors"),
            "denominator_factors": task_options.get("denominator_factors")
        }
        return check_fraction_factor_reduction(json.dumps(reduction_payload), reduction_options)
    return False

def normalize_factor_expression(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", "", value.casefold().replace("·", "").replace("*", ""))

def check_factor_out_answer(submitted: str, task_options: dict) -> bool:
    payload = parse_structured_answer(submitted)
    if not payload or set(payload) != {"type", "result"}:
        return False
    if payload.get("type") != "factor_out_common":
        return False
    result = payload.get("result")
    if not isinstance(result, str) or len(result) > 160:
        return False
    expected_result = task_options.get("expected_result")
    if not isinstance(expected_result, str) or not expected_result:
        return False
    return normalize_factor_expression(result) == normalize_factor_expression(expected_result)

def fraction_word_errors(submitted, options):
    payload = parse_structured_answer(submitted) or {}
    numerator, denominator, known = (options.get(key) for key in ("numerator", "denominator", "known"))
    if not all(type(value) is int and value > 0 for value in (numerator, denominator, known)):
        return ["умову задачі"]
    ratio = Fraction(numerator, denominator)
    find_whole = options.get("find_whole")
    whole, part = ("x", Fraction(known)) if find_whole else (Fraction(known), "x")

    def normalize(value):
        if not isinstance(value, str) or len(value) > 100:
            return ""
        return re.sub(r"\s+", "", value.lower()).translate(str.maketrans("х×·,", "x**."))

    def term(value):
        value = value.strip("()")
        if value == "x":
            return value
        if not re.fullmatch(r"\d+(?:[./]\d+)?", value):
            return None
        try:
            return Fraction(value)
        except ZeroDivisionError:
            return None

    errors = [
        label for key, expected, label in (
            ("whole", whole, "ціле число"), ("ratio", ratio, "дріб над стрілкою"),
            ("part", part, "значення частини"),
            ("answer", known / ratio if find_whole else known * ratio, "відповідь")
        ) if term(normalize(payload.get(key))) != expected
    ]
    equation = normalize(payload.get("equation")).split("=")
    if len(equation) == 2:
        for product, result in (equation, equation[::-1]):
            product = re.sub(r"(?<=[\d)])x$", "*x", product)
            factors = product.split("*")
            if len(factors) == 2 and term(result) == part:
                if [term(factor) for factor in factors] in ([whole, ratio], [ratio, whole]):
                    return errors
    errors.append("рівняння")
    return errors


def joint_work_errors(submitted, options):
    payload = parse_structured_answer(submitted) or {}
    amount, time1, time2 = (options.get(key) for key in ("amount", "time1", "time2"))
    if not all(type(value) is int and value > 0 for value in (amount, time1, time2)):
        return ["Умова задачі"]
    rate1, rate2 = Fraction(amount, time1), Fraction(amount, time2)
    total_rate = rate1 + rate2
    errors = []
    numbers = {
        "amount": (amount, "обсяг A"), "time1": (time1, "час t1"), "time2": (time2, "час t2"),
        "rate1": (rate1, "продуктивність p1"), "rate2": (rate2, "продуктивність p2"),
        "rate": (total_rate, "спільна продуктивність P"), "time": (amount / total_rate, "кінцевий час T"),
    }
    for field, (expected, label) in numbers.items():
        raw = payload.get(field)
        value = re.sub(r"\s+", "", raw).replace(",", ".") if isinstance(raw, str) else ""
        try:
            valid = bool(re.fullmatch(r"\d{1,12}(?:[./]\d{1,12})?", value)) and Fraction(value) == expected
        except ZeroDivisionError:
            valid = False
        if not valid:
            errors.append(label)

    formulas = {
        "formula_time": ("t", {"a/p"}, "формула часу T"),
        "formula_rate1": ("p1", {"a/t1"}, "формула p1"),
        "formula_rate2": ("p2", {"a/t2"}, "формула p2"),
        "formula_rate": ("p", {"p1+p2", "p2+p1"}, "формула P"),
    }
    for field, (symbol, expected, label) in formulas.items():
        raw = payload.get(field)
        value = re.sub(r"\s+", "", raw.casefold()) if isinstance(raw, str) else ""
        value = value.translate(str.maketrans("арт₁₂:÷", "apt12//"))
        value = value.removeprefix(f"{symbol}=")
        if value not in expected:
            errors.append(label)
    return errors


def task_feedback_hint(task_type: str) -> str:
    if task_type == "joint_work":
        return "Запиши формули через позначення з форми, а дроби вводь через риску, наприклад 1/6."
    if task_type == "computer_evolution_form":
        return "Обери по одному різному комп’ютеру для кожної елементної бази, заповни всі клітинки та додай посилання на джерела. Якщо відомостей немає, пиши «Немає даних», а якщо характеристика не застосовується — «—»."
    if task_type == "pc_configuration":
        return "Заповни всі характеристики, додай два коректні посилання та перевір, що загальна ціна не перевищує бюджет, а залишок обчислено правильно."
    if task_type == "fraction_multiplication":
        return "Для 1–5 спочатку перемнож чисельники й знаменники, знайди НСД та скороти дріб. Для 6–10 спершу скороти множники навхрест, а тоді перемнож те, що залишилося."
    if task_type == "fraction_factor_reduction":
        return "Обирай спільний дільник для одного множника чисельника й одного множника знаменника; продовжуй, доки добутки не стануть взаємно простими."
    if task_type == "factor_out_common":
        return "Знайди число, що повторюється в обох числових добутках, запиши інші множники в дужках і перевір результат множенням."
    return "Перечитай правило теми, перевір кожен крок і спробуй ще раз."

def check_answer_match(submitted: str, correct_spec: str, task_type: Optional[str] = None, task_options: Optional[dict] = None) -> bool:
    task_options = task_options if isinstance(task_options, dict) else {}
    if task_type == "fraction_word_equation":
        return not fraction_word_errors(submitted, task_options)
    if task_type == "joint_work":
        return not joint_work_errors(submitted, task_options)
    if task_type == "computer_evolution_form":
        return check_computer_evolution_form(submitted, task_options)
    if task_type == "pc_configuration":
        return check_pc_configuration(submitted, task_options)
    if task_type == "fraction_multiplication":
        return check_fraction_multiplication(submitted, task_options)
    if task_type == "fraction_factor_reduction":
        return check_fraction_factor_reduction(submitted, task_options)
    if task_type == "factor_out_common":
        return check_factor_out_answer(submitted, task_options)
    if correct_spec.strip() == "MONITOR_COMPARISON_TABLE":
        return check_monitor_comparison_table(submitted)

    norm_sub = normalize_general_answer(submitted)
    options = [opt.strip() for opt in correct_spec.split("|")]
    fraction_steps_spec = any(len(opt.split(";")) == 4 for opt in options)
    
    # 0. Check URL submission for practical work (e.g. ANY_URL, google_doc_url, or starts with http/docs.google)
    for opt in options:
        if opt in ("ANY_URL", "google_doc_url", "ANY_VALID_URL", "GOOGLE_DOC_URL"):
            raw = submitted.strip()
            if re.match(r'^(https?://|docs\.google\.com|drive\.google\.com)', raw, re.IGNORECASE) and len(raw) > 10:
                return True
    
    # 1. Exact normalized match
    for opt in options:
        norm_opt = normalize_general_answer(opt)
        if norm_sub == norm_opt:
            return True

    # 1b. Check fraction and mixed number mathematical equivalence
    sub_frac = parse_fraction_or_mixed(norm_sub)
    if sub_frac is not None:
        sub_is_improper_fraction = bool(re.fullmatch(r'\d+/\d+', norm_sub)) and sub_frac > 1
        for opt in options:
            norm_opt = normalize_general_answer(opt)
            opt_frac = parse_fraction_or_mixed(norm_opt)
            if opt_frac is not None and abs(sub_frac - opt_frac) < 1e-7:
                opt_is_mixed_number = bool(re.fullmatch(r'\d+_\d+/\d+', norm_opt))
                if not (fraction_steps_spec and sub_is_improper_fraction and opt_is_mixed_number):
                    return True
            try:
                if not any(c.isalpha() for c in norm_opt) and not ("-" in norm_opt and not norm_opt.startswith("-")):
                    val_opt = float(norm_opt)
                    if abs(sub_frac - val_opt) < 1e-7:
                        return True
            except Exception:
                pass

    # 1c. Check combined GCD + Fraction equivalence (e.g. "12; 2/3" or "2, 2, 3; 2/3" vs "2*2*3; 2/3")
    if ";" in norm_sub or any(";" in opt for opt in options):
        def extract_signed_numbers(text: str):
            return [float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', text)]

        sub_parts = [p.strip() for p in norm_sub.split(";") if p.strip()]
        raw_sub_parts = [p.strip() for p in submitted.split(";") if p.strip()]
        if len(sub_parts) == 2:
            sub_gcd_str, sub_frac_str = sub_parts[0], sub_parts[1]
            sub_frac_val = parse_fraction_or_mixed(sub_frac_str)
            sub_gcd_nums = extract_signed_numbers(sub_gcd_str)
            
            for opt in options:
                opt_norm = normalize_general_answer(opt)
                opt_parts = [p.strip() for p in opt_norm.split(";") if p.strip()]
                if len(opt_parts) == 2:
                    opt_gcd_str, opt_frac_str = opt_parts[0], opt_parts[1]
                    opt_frac_val = parse_fraction_or_mixed(opt_frac_str)
                    opt_gcd_nums = extract_signed_numbers(opt_gcd_str)
                    
                    frac_matches = False
                    if sub_frac_val is not None and opt_frac_val is not None and abs(sub_frac_val - opt_frac_val) < 1e-7:
                        frac_matches = True
                    elif sub_frac_str == opt_frac_str:
                        frac_matches = True
                        
                    gcd_matches = False
                    if sub_gcd_nums and opt_gcd_nums:
                        prod_sub = 1
                        for x in sub_gcd_nums: prod_sub *= x
                        prod_opt = 1
                        for x in opt_gcd_nums: prod_opt *= x
                        if prod_sub == prod_opt or sorted(sub_gcd_nums) == sorted(opt_gcd_nums):
                            gcd_matches = True
                    elif sub_gcd_str == opt_gcd_str:
                        gcd_matches = True
                        
                    if frac_matches and gcd_matches:
                        return True

        # 1d. Check fraction common denominator & comparison/add-sub steps (e.g. "12; 3; 2; >" or "12; 3; 2; 1 7/12" or "2, 2, 3; 3; 2; 5/12")
        step_sub_parts = raw_sub_parts if len(raw_sub_parts) == 4 else sub_parts
        if len(step_sub_parts) == 4:
            sub_lcm_str, sub_k1_str, sub_k2_str, sub_res_str = step_sub_parts
            sub_lcm_nums = extract_signed_numbers(sub_lcm_str)
            sub_k1_nums = extract_signed_numbers(sub_k1_str)
            sub_k2_nums = extract_signed_numbers(sub_k2_str)
            sub_sign_clean = re.sub(r'[^<>=]', '', sub_res_str)
            sub_frac_val = parse_fraction_or_mixed(sub_res_str)
            sub_is_improper_fraction = bool(re.fullmatch(r'\d+/\d+', sub_res_str)) and sub_frac_val is not None and sub_frac_val > 1

            for opt in options:
                opt_parts = [p.strip() for p in opt.split(";") if p.strip()]
                if len(opt_parts) == 4:
                    opt_lcm_str, opt_k1_str, opt_k2_str, opt_res_str = opt_parts[0], opt_parts[1], opt_parts[2], opt_parts[3]
                    opt_lcm_nums = extract_signed_numbers(opt_lcm_str)
                    opt_k1_nums = extract_signed_numbers(opt_k1_str)
                    opt_k2_nums = extract_signed_numbers(opt_k2_str)
                    opt_sign_clean = re.sub(r'[^<>=]', '', opt_res_str)
                    opt_frac_val = parse_fraction_or_mixed(opt_res_str)

                    # Check 4th element: either comparison sign or mathematical fraction/mixed value
                    fourth_matches = False
                    opt_is_mixed_number = bool(re.fullmatch(r'\d+[_\s]\d+/\d+', opt_res_str))
                    if opt_sign_clean:
                        if sub_sign_clean == opt_sign_clean:
                            fourth_matches = True
                    elif opt_frac_val is not None and sub_frac_val is not None:
                        if abs(sub_frac_val - opt_frac_val) < 1e-7 and not (sub_is_improper_fraction and opt_is_mixed_number):
                            fourth_matches = True
                    elif sub_res_str == opt_res_str:
                        fourth_matches = True

                    if not fourth_matches:
                        continue

                    # Check k1, k2
                    if not (sub_k1_nums and opt_k1_nums and sub_k1_nums[0] == opt_k1_nums[0]):
                        continue
                    if not (sub_k2_nums and opt_k2_nums and sub_k2_nums[0] == opt_k2_nums[0]):
                        continue

                    # Check LCM value or product
                    prod_sub_lcm = 1
                    for x in sub_lcm_nums: prod_sub_lcm *= x
                    prod_opt_lcm = 1
                    for x in opt_lcm_nums: prod_opt_lcm *= x

                    if prod_sub_lcm == prod_opt_lcm or sorted(sub_lcm_nums) == sorted(opt_lcm_nums) or sub_lcm_str == opt_lcm_str:
                        return True

            # A four-part step answer must not fall through to the generic
            # unordered-number matcher, which would accept swapped k1/k2.
            return False

    # 1e. Check structured log format:
    # "НСК: 12 (2, 2, 3) | Дріб 1: *3 -> 3/12 | Дріб 2: *2 -> 2/12 | Знак: >"
    # or "НСК: 12 (2, 2, 3) | Дріб 1: *3 -> 9/12 | Дріб 2: *2 -> 10/12 | Результат: 1 7/12"
    m_struct = re.search(r'нск:\s*([0-9\s,\*]+).*?дріб\s*1:\s*\*?(\d+).*?дріб\s*2:\s*\*?(\d+).*?(?:знак:\s*([<>=])|результат:\s*([0-9\s/_\-\+]+))', submitted, re.IGNORECASE)
    if m_struct:
        sub_lcm_raw, sub_k1, sub_k2, sub_sign, sub_res = m_struct.group(1), m_struct.group(2), m_struct.group(3), m_struct.group(4), m_struct.group(5)
        sub_lcm_digits = [int(x) for x in re.findall(r'\d+', sub_lcm_raw)]
        sub_prod = 1
        for d in sub_lcm_digits: sub_prod *= d
        sub_frac_val = parse_fraction_or_mixed(normalize_general_answer(sub_res)) if sub_res else None

        for opt in options:
            opt_norm = normalize_general_answer(opt)
            opt_parts = [p.strip() for p in opt_norm.split(";") if p.strip()]
            if len(opt_parts) == 4:
                opt_lcm_nums = [float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', opt_parts[0])]
                opt_k1_nums = [float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', opt_parts[1])]
                opt_k2_nums = [float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', opt_parts[2])]
                opt_sign_clean = re.sub(r'[^<>=]', '', opt_parts[3])
                opt_frac_val = parse_fraction_or_mixed(opt_parts[3])

                fourth_matches = False
                if sub_sign and opt_sign_clean and sub_sign == opt_sign_clean:
                    fourth_matches = True
                elif sub_frac_val is not None and opt_frac_val is not None and abs(sub_frac_val - opt_frac_val) < 1e-7:
                    fourth_matches = True
                elif sub_res and opt_parts[3] and normalize_general_answer(sub_res) == opt_parts[3]:
                    fourth_matches = True

                if fourth_matches:
                    if opt_k1_nums and int(sub_k1) == int(opt_k1_nums[0]) and opt_k2_nums and int(sub_k2) == int(opt_k2_nums[0]):
                        opt_prod = 1
                        for x in opt_lcm_nums: opt_prod *= x
                        if sub_prod == opt_prod or (sub_lcm_digits and sub_lcm_digits[0] == opt_prod):
                            return True
            
    # 2. Check multi-choice list match (e.g. "A, C" vs "C, A" vs "AC")
    sub_letters = sorted(re.findall(r'[a-z]', norm_sub))
    for opt in options:
        opt_letters = sorted(re.findall(r'[a-z]', normalize_general_answer(opt)))
        if sub_letters and opt_letters and sub_letters == opt_letters:
            return True

    # 3. Check prime factors list / equation roots match (e.g. "-2; 4" vs "4; -2", "2, 2, 3" vs "2*2*3")
    def extract_signed_numbers(text: str):
        return [float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', text)]

    sub_signed = extract_signed_numbers(norm_sub)
    sub_has_sign = any(c in norm_sub for c in "<>=")
    if not sub_has_sign:
        for opt in options:
            opt_norm = normalize_general_answer(opt)
            opt_has_sign = any(c in opt_norm for c in "<>=")
            if opt_has_sign:
                continue

            opt_signed = extract_signed_numbers(opt_norm)
            if sub_signed and opt_signed and len(sub_signed) > 1 and len(opt_signed) > 1:
                if sorted(sub_signed) == sorted(opt_signed):
                    return True
            if sub_signed and opt_signed and set(sub_signed) == set(opt_signed):
                if sorted(sub_signed) == sorted(opt_signed):
                    return True
                if len(set(opt_signed)) == 1 and len(set(sub_signed)) == 1:
                    return True

    # 4. Check algebraic equivalents (e.g. "0a" matches "0", "1x" matches "x", "-1x" matches "-x")
    zero_aliases = {"0", "0a", "0b", "0c", "0x", "0y", "0m", "0k", "0n", "0p", "0t", "0z"}
    if norm_sub in zero_aliases:
        for opt in options:
            if normalize_general_answer(opt) in zero_aliases:
                return True
    if norm_sub.startswith("1") and len(norm_sub) > 1 and norm_sub[1:].isalpha():
        var = norm_sub[1:]
        for opt in options:
            if normalize_general_answer(opt) == var:
                return True
    if norm_sub.startswith("-1") and len(norm_sub) > 2 and norm_sub[2:].isalpha():
        var = "-" + norm_sub[2:]
        for opt in options:
            if normalize_general_answer(opt) == var:
                return True
    for opt in options:
        norm_opt = normalize_general_answer(opt)
        if norm_opt.startswith("1") and len(norm_opt) > 1 and norm_opt[1:].isalpha():
            if norm_sub == norm_opt[1:]:
                return True
        if norm_opt.startswith("-1") and len(norm_opt) > 2 and norm_opt[2:].isalpha():
            if norm_sub == "-" + norm_opt[2:]:
                return True

    # 5. Check numeric equivalence with small tolerance
    for opt in options:
        norm_opt = normalize_general_answer(opt)
        try:
            sub_nums = extract_signed_numbers(norm_sub)
            opt_nums = extract_signed_numbers(norm_opt)
            if len(sub_nums) == 1 and len(opt_nums) == 1 and not any(c.isalpha() for c in norm_sub) and not any(c.isalpha() for c in norm_opt):
                sub_num = sub_nums[0]
                opt_num = opt_nums[0]
                if abs(sub_num - opt_num) < 0.06 or (opt_num != 0 and abs(sub_num - opt_num) / abs(opt_num) < 0.05):
                    return True
        except Exception:
            pass
        # Check numeric range (e.g. 320-335 or 190-200)
        if "-" in opt and not opt.startswith("-") and not any(c.isalpha() for c in opt):
            parts = opt.split("-")
            if len(parts) == 2:
                try:
                    low = float(parts[0])
                    high = float(parts[1])
                    sub_val = float(re.sub(r'[^\d\.\-]', '', norm_sub))
                    if low <= sub_val <= high:
                        return True
                except Exception:
                    pass
    return False

@router.get("/topic/{room_code}")
def get_topic_tasks(room_code: str, user_id: Optional[int] = None, db: Session = Depends(get_db)):
    topic = db.query(Topic).filter_by(room_code=room_code).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Тему не знайдено")
    
    tasks = db.query(Task).filter_by(topic_id=topic.id).order_by(Task.task_order).all()
    
    # If user_id is provided, get student's attempt state
    attempts_map = {}
    if user_id:
        user_attempts = db.query(TaskAttempt).filter_by(user_id=user_id).filter(
            TaskAttempt.task_id.in_([t.id for t in tasks])
        ).order_by(TaskAttempt.created_at.asc()).all()

        for a in user_attempts:
            if a.task_id not in attempts_map:
                attempts_map[a.task_id] = {
                    "attempts_count": 0,
                    "is_solved": False,
                    "last_answer": "",
                    "last_is_correct": False
                }
            attempts_map[a.task_id]["attempts_count"] += 1
            attempts_map[a.task_id]["last_answer"] = a.submitted_answer
            attempts_map[a.task_id]["last_is_correct"] = a.is_correct
            if a.is_correct:
                attempts_map[a.task_id]["is_solved"] = True

    result_tasks = []
    for t in tasks:
        user_state = attempts_map.get(t.id, {
            "attempts_count": 0,
            "is_solved": False,
            "last_answer": "",
            "last_is_correct": False
        })
        
        task_type = t.task_type
        options = t.options_json
        if task_type == "factor_out_common":
            options = json.dumps({"mode": "factor_out_common"}, ensure_ascii=False)

        # Ensure multi-number prime factorization tasks for GCD and LCM have proper options
        if topic.slug == "math-6-gcd-lcm" or topic.room_code == "math-6-gcd-lcm":
            if t.task_order == 11:
                task_type = "prime_factorization"
                options = json.dumps({"numbers": [72, 96]}, ensure_ascii=False)
            elif t.task_order == 12:
                task_type = "prime_factorization"
                options = json.dumps({"numbers": [36, 54, 72]}, ensure_ascii=False)
            elif t.task_order == 13:
                task_type = "prime_factorization"
                options = json.dumps({"numbers": [28, 42]}, ensure_ascii=False)
            elif t.task_order == 14:
                task_type = "prime_factorization"
                options = json.dumps({"numbers": [12, 15, 18]}, ensure_ascii=False)

        result_tasks.append({
            "id": t.id,
            "task_order": t.task_order,
            "question": t.question,
            "task_type": task_type,
            "hint": task_feedback_hint(task_type),
            "media_url": t.media_url,
            "options": options,
            "attempts_count": user_state["attempts_count"],
            "is_solved": user_state["is_solved"],
            "last_answer": user_state["last_answer"],
            "last_is_correct": user_state["last_is_correct"]
        })

    return {
        "topic": {
            "id": topic.id,
            "name": topic.name,
            "slug": topic.slug,
            "room_code": topic.room_code,
            "description": topic.description,
            "theory_content": topic.theory_content,
            "subject_name": topic.subject.name,
            "grade_name": topic.subject.grade.name,
            "total_tasks": len(tasks)
        },
        "tasks": result_tasks
    }

@router.post("/submit")
async def submit_task_answer(req: SubmitAnswerRequest, db: Session = Depends(get_db)):
    task = db.query(Task).filter_by(id=req.task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Завдання не знайдено")
    
    user = db.query(User).filter_by(id=req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Користувача не знайдено")

    raw_submitted = req.submitted_answer.strip()
    try:
        task_options = json.loads(task.options_json) if task.options_json else {}
    except (TypeError, ValueError):
        task_options = {}
    work_errors = joint_work_errors(raw_submitted, task_options) if task.task_type == "joint_work" else None
    if task.task_type == "fraction_word_equation":
        work_errors = fraction_word_errors(raw_submitted, task_options)
    is_correct = (
        not work_errors if work_errors is not None
        else check_answer_match(raw_submitted, task.correct_answer, task.task_type, task_options)
    )

    # Previous attempt count
    prev_attempts_count = db.query(TaskAttempt).filter_by(user_id=user.id, task_id=task.id).count()
    attempt_num = prev_attempts_count + 1

    attempt = TaskAttempt(
        user_id=user.id,
        task_id=task.id,
        submitted_answer=raw_submitted,
        is_correct=is_correct,
        attempt_number=attempt_num
    )
    db.add(attempt)

    # Update or create presence
    presence = db.query(StudentPresence).filter_by(user_id=user.id, topic_id=task.topic_id).first()
    if not presence:
        presence = StudentPresence(
            user_id=user.id,
            topic_id=task.topic_id,
            is_online=True,
            is_tab_active=True,
            current_task_id=task.id,
            last_heartbeat=datetime.datetime.utcnow()
        )
        db.add(presence)
    else:
        presence.is_online = True
        presence.current_task_id = task.id
        presence.last_heartbeat = datetime.datetime.utcnow()
        presence.updated_at = datetime.datetime.utcnow()

    user.last_active_at = datetime.datetime.utcnow()
    db.commit()

    # Calculate student overall progress in this topic
    total_tasks = db.query(Task).filter_by(topic_id=task.topic_id).count()
    solved_count = db.query(TaskAttempt.task_id).filter(
        TaskAttempt.user_id == user.id,
        TaskAttempt.is_correct == True,
        TaskAttempt.task_id.in_(db.query(Task.id).filter_by(topic_id=task.topic_id))
    ).distinct().count()

    # Broadcast to teachers in real-time
    await manager.broadcast_to_room_teachers(req.room_code, "task_attempt", {
        "user_id": user.id,
        "student_name": user.name,
        "task_id": task.id,
        "task_order": task.task_order,
        "submitted_answer": raw_submitted,
        "is_correct": is_correct,
        "attempt_number": attempt_num,
        "solved_count": solved_count,
        "total_tasks": total_tasks,
        "timestamp": datetime.datetime.utcnow().isoformat()
    })

    if is_correct:
        message = "Правильно! Відмінна робота! 🎉"
    else:
        message = "Неправильно. Зверни увагу на знаки та спробуй ще раз! 💡"

    return {
        "is_correct": is_correct,
        "attempt_number": attempt_num,
        "hint": ("Перевір: " + ", ".join(work_errors) + ".") if work_errors
        else task_feedback_hint(task.task_type) if not is_correct else None,
        "message": message,
        "solved_count": solved_count,
        "total_tasks": total_tasks
    }
