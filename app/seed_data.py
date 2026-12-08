import json
import random
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models import Grade, Subject, Topic, Task

def ensure_schema_migrations(db: Session):
    try:
        db.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS grade_level INTEGER DEFAULT 6;"))
        db.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS class_letter VARCHAR(10) DEFAULT 'Б';"))
        db.execute(text("UPDATE users SET grade_level = 6, class_letter = 'Б' WHERE role = 'student';"))
        db.commit()
    except Exception:
        db.rollback()

    if db.bind and db.bind.dialect.name == "postgresql":
        try:
            db.execute(text("ALTER TABLE task_attempts ALTER COLUMN submitted_answer TYPE TEXT USING submitted_answer::TEXT;"))
            db.commit()
        except Exception:
            db.rollback()

    try:
        db.execute(text("ALTER TABLE topics ADD COLUMN IF NOT EXISTS is_archived BOOLEAN DEFAULT FALSE;"))
        db.execute(text("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_archived BOOLEAN DEFAULT FALSE;"))
        db.commit()
    except Exception:
        db.rollback()

    try:
        db.execute(text("""
            UPDATE tasks 
            SET task_type = 'prime_factorization', options_json = '{"numbers": [72, 96]}' 
            WHERE task_order = 11 AND topic_id IN (SELECT id FROM topics WHERE slug = 'math-6-gcd-lcm');
        """))
        db.execute(text("""
            UPDATE tasks 
            SET task_type = 'prime_factorization', options_json = '{"numbers": [36, 54, 72]}' 
            WHERE task_order = 12 AND topic_id IN (SELECT id FROM topics WHERE slug = 'math-6-gcd-lcm');
        """))
        db.execute(text("""
            UPDATE tasks 
            SET task_type = 'prime_factorization', options_json = '{"numbers": [28, 42]}' 
            WHERE task_order = 13 AND topic_id IN (SELECT id FROM topics WHERE slug = 'math-6-gcd-lcm');
        """))
        db.execute(text("""
            UPDATE tasks 
            SET task_type = 'prime_factorization', options_json = '{"numbers": [12, 15, 18]}' 
            WHERE task_order = 14 AND topic_id IN (SELECT id FROM topics WHERE slug = 'math-6-gcd-lcm');
        """))
        db.commit()
    except Exception:
        db.rollback()

def upsert_topic_tasks(db: Session, topic_id: int, tasks_data: list):
    """
    Safely seeds or updates tasks for a topic without deleting tasks,
    preserving Task IDs and existing student progress / TaskAttempt history.
    """
    existing_tasks = {t.task_order: t for t in db.query(Task).filter_by(topic_id=topic_id).all()}
    
    for item in tasks_data:
        order = item["task_order"]
        if order in existing_tasks:
            t = existing_tasks[order]
            t.question = item["question"]
            t.task_type = item["task_type"]
            t.correct_answer = item["correct_answer"]
            t.options_json = item.get("options_json")
            t.hint = item.get("hint")
        else:
            t = Task(
                topic_id=topic_id,
                task_order=order,
                question=item["question"],
                task_type=item["task_type"],
                correct_answer=item["correct_answer"],
                options_json=item.get("options_json"),
                hint=item.get("hint")
            )
            db.add(t)
    
    max_order = max([item["task_order"] for item in tasks_data]) if tasks_data else 0
    for order, t in existing_tasks.items():
        if order > max_order:
            db.delete(t)
            
    db.commit()

def generate_validated_examples():
    """
    Generate 20 examples for each topic adhering strictly to:
    - Operands between -20 and 20 (non-zero).
    - If one number is 2-digit (|x| >= 10), the other MUST be 1-digit (|y| < 10). (Or both 1-digit).
    - Combinations: negative & negative, negative & positive / positive & negative, positive & positive.
    """
    def valid_pair(a, b):
        if a == 0 or b == 0:
            return False
        if abs(a) > 20 or abs(b) > 20:
            return False
        if abs(a) >= 10 and abs(b) >= 10:
            return False
        return True

    def format_first(n):
        return f"({n})" if n < 0 else f"{n}"

    def format_second(n):
        return f"({n})" if n < 0 else f"{n}"

    # Addition examples generator
    def get_addition_tasks(seed_val=42):
        neg_neg = []
        for a in range(-20, 0):
            for b in range(-20, 0):
                if valid_pair(a, b):
                    q = f"Обчисліть: {format_first(a)} + {format_second(b)} = ?"
                    ans = a + b
                    hint = "При додаванні двох від'ємних чисел: додаємо їхні модулі та перед результатом ставимо знак мінус (-)."
                    neg_neg.append((q, str(ans), hint))

        neg_pos = []
        for a in range(-20, 21):
            for b in range(-20, 21):
                if valid_pair(a, b) and ((a < 0 and b > 0) or (a > 0 and b < 0)):
                    q = f"Обчисліть: {format_first(a)} + {format_second(b)} = ?"
                    ans = a + b
                    hint = "При додаванні чисел з різними знаками: від більшого модуля віднімаємо менший і ставимо знак числа з більшим модулем."
                    neg_pos.append((q, str(ans), hint))

        pos_pos = []
        for a in range(1, 21):
            for b in range(1, 21):
                if valid_pair(a, b):
                    q = f"Обчисліть: {format_first(a)} + {format_second(b)} = ?"
                    ans = a + b
                    hint = "При додаванні двох додатних чисел отримуємо додатне число."
                    pos_pos.append((q, str(ans), hint))

        r = random.Random(seed_val)
        r.shuffle(neg_neg)
        r.shuffle(neg_pos)
        r.shuffle(pos_pos)

        # 6 neg-neg, 8 neg-pos, 6 pos-pos = 20 total
        selected = neg_neg[:6] + neg_pos[:8] + pos_pos[:6]
        r.shuffle(selected)
        return selected

    # Subtraction examples generator
    def get_subtraction_tasks(seed_val=101):
        neg_neg = []
        for a in range(-20, 0):
            for b in range(-20, 0):
                if valid_pair(a, b):
                    q = f"Обчисліть: {format_first(a)} - {format_second(b)} = ?"
                    ans = a - b
                    hint = "Віднімання можна замінити додаванням протилежного числа: a - (-b) = a + b."
                    neg_neg.append((q, str(ans), hint))

        neg_pos = []
        for a in range(-20, 21):
            for b in range(-20, 21):
                if valid_pair(a, b) and ((a < 0 and b > 0) or (a > 0 and b < 0)):
                    q = f"Обчисліть: {format_first(a)} - {format_second(b)} = ?"
                    ans = a - b
                    hint = "Пам'ятай: a - b = a + (-b), а також a - (-b) = a + b."
                    neg_pos.append((q, str(ans), hint))

        pos_pos = []
        for a in range(1, 21):
            for b in range(1, 21):
                if valid_pair(a, b):
                    q = f"Обчисліть: {format_first(a)} - {format_second(b)} = ?"
                    ans = a - b
                    hint = "Якщо зменшуване менше за від'ємник, у результаті отримаємо від'ємне число."
                    pos_pos.append((q, str(ans), hint))

        r = random.Random(seed_val)
        r.shuffle(neg_neg)
        r.shuffle(neg_pos)
        r.shuffle(pos_pos)

        # 6 neg-neg, 8 neg-pos, 6 pos-pos = 20 total
        selected = neg_neg[:6] + neg_pos[:8] + pos_pos[:6]
        r.shuffle(selected)
        return selected

    # Mixed addition and subtraction
    def get_mixed_tasks(seed_val=303):
        add_pool = get_addition_tasks(seed_val=seed_val)
        sub_pool = get_subtraction_tasks(seed_val=seed_val + 50)
        r = random.Random(seed_val)
        r.shuffle(add_pool)
        r.shuffle(sub_pool)
        selected = add_pool[:10] + sub_pool[:10]
        r.shuffle(selected)
        return selected

    # Multiplication examples generator
    def get_multiplication_tasks(seed_val=404):
        neg_neg = []
        for a in range(-20, 0):
            for b in range(-20, 0):
                if valid_pair(a, b):
                    q = f"Обчисліть: {format_first(a)} · {format_second(b)} = ?"
                    ans = a * b
                    hint = "Добуток двох від'ємних чисел є додатним числом: (-a) · (-b) = a · b."
                    neg_neg.append((q, str(ans), hint))

        neg_pos = []
        for a in range(-20, 21):
            for b in range(-20, 21):
                if valid_pair(a, b) and ((a < 0 and b > 0) or (a > 0 and b < 0)):
                    q = f"Обчисліть: {format_first(a)} · {format_second(b)} = ?"
                    ans = a * b
                    hint = "Добуток чисел з різними знаками є від'ємним числом: (-a) · b = -(a · b)."
                    neg_pos.append((q, str(ans), hint))

        pos_pos = []
        for a in range(1, 21):
            for b in range(1, 21):
                if valid_pair(a, b):
                    q = f"Обчисліть: {format_first(a)} · {format_second(b)} = ?"
                    ans = a * b
                    hint = "Добуток двох додатних чисел є додатним числом: a · b = c."
                    pos_pos.append((q, str(ans), hint))

        r = random.Random(seed_val)
        r.shuffle(neg_neg)
        r.shuffle(neg_pos)
        r.shuffle(pos_pos)

        selected = neg_neg[:6] + neg_pos[:8] + pos_pos[:6]
        r.shuffle(selected)
        return selected

    # Division examples generator
    def get_division_tasks(seed_val=505):
        neg_neg = []
        for a in range(-20, 0):
            for b in range(-20, 0):
                if valid_pair(a, b) and a % b == 0:
                    q = f"Обчисліть: {format_first(a)} : {format_second(b)} = ?"
                    ans = a // b
                    hint = "Частка двох від'ємних чисел є додатним числом: (-a) : (-b) = a : b."
                    neg_neg.append((q, str(ans), hint))

        neg_pos = []
        for a in range(-20, 21):
            for b in range(-20, 21):
                if valid_pair(a, b) and ((a < 0 and b > 0) or (a > 0 and b < 0)) and a % b == 0:
                    q = f"Обчисліть: {format_first(a)} : {format_second(b)} = ?"
                    ans = a // b
                    hint = "Частка чисел з різними знаками є від'ємним числом: (-a) : b = -(a : b)."
                    neg_pos.append((q, str(ans), hint))

        pos_pos = []
        for a in range(1, 21):
            for b in range(1, 21):
                if valid_pair(a, b) and a % b == 0:
                    q = f"Обчисліть: {format_first(a)} : {format_second(b)} = ?"
                    ans = a // b
                    hint = "Частка двох додатних чисел є додатним числом: a : b = c."
                    pos_pos.append((q, str(ans), hint))

        r = random.Random(seed_val)
        r.shuffle(neg_neg)
        r.shuffle(neg_pos)
        r.shuffle(pos_pos)

        selected = neg_neg[:6] + neg_pos[:8] + pos_pos[:6]
        r.shuffle(selected)
        return selected

    # Modulus of a number
    def get_modulus_tasks(seed_val=606):
        neg_list = []
        pos_list = []
        for x in range(-20, 21):
            if x == 0:
                continue
            q = f"Обчисліть: |{x}| = ?"
            ans = abs(x)
            hint = "Модуль числа — це відстань від початку відліку до даного числа. Модуль завжди невід'ємний: |-a| = a, |a| = a."
            if x < 0:
                neg_list.append((q, str(ans), hint))
            else:
                pos_list.append((q, str(ans), hint))

        r = random.Random(seed_val)
        r.shuffle(neg_list)
        r.shuffle(pos_list)

        # 10 negative, 10 positive = 20 total
        selected = neg_list[:10] + pos_list[:10]
        r.shuffle(selected)
        return selected

    # Opposite number
    def get_opposite_tasks(seed_val=707):
        neg_list = []
        pos_list = []
        for x in range(-20, 21):
            if x == 0:
                continue
            q = f"Знайдіть число, протилежне до {format_first(x)}"
            ans = -x
            hint = "Два числа, які відрізняються лише знаками, називають протилежними: протилежним до a є -a, а до -a є a."
            if x < 0:
                neg_list.append((q, str(ans), hint))
            else:
                pos_list.append((q, str(ans), hint))

        r = random.Random(seed_val)
        r.shuffle(neg_list)
        r.shuffle(pos_list)

        # 10 negative, 10 positive = 20 total
        selected = neg_list[:10] + pos_list[:10]
        r.shuffle(selected)
        return selected

    return {
        "addition_1": get_addition_tasks(seed_val=42),
        "addition_2": get_addition_tasks(seed_val=43),
        "addition_3": get_addition_tasks(seed_val=44),
        "subtraction_1": get_subtraction_tasks(seed_val=101),
        "subtraction_2": get_subtraction_tasks(seed_val=102),
        "subtraction_3": get_subtraction_tasks(seed_val=103),
        "mixed_1": get_mixed_tasks(seed_val=301),
        "mixed_2": get_mixed_tasks(seed_val=302),
        "mixed_3": get_mixed_tasks(seed_val=303),
        "multiplication_1": get_multiplication_tasks(seed_val=401),
        "multiplication_2": get_multiplication_tasks(seed_val=402),
        "division_1": get_division_tasks(seed_val=501),
        "division_2": get_division_tasks(seed_val=502),
        "modulus_1": get_modulus_tasks(seed_val=601),
        "opposite_1": get_opposite_tasks(seed_val=701)
    }


def seed_database(db: Session):
    ensure_schema_migrations(db)

    # Check if preschool grade exists
    grade0 = db.query(Grade).filter_by(slug="grade-0").first()
    if not grade0:
        grade0 = Grade(
            name="0 Клас (дошкільна освіта)",
            slug="grade-0",
            sort_order=0
        )
        db.add(grade0)
        db.commit()
        db.refresh(grade0)

    # Check if 6th grade exists
    grade6 = db.query(Grade).filter_by(slug="grade-6").first()
    if not grade6:
        grade6 = Grade(
            name="6 Клас",
            slug="grade-6",
            sort_order=1
        )
        db.add(grade6)
        db.commit()
        db.refresh(grade6)

    # Check if 7th grade exists
    grade7 = db.query(Grade).filter_by(slug="grade-7").first()
    if not grade7:
        grade7 = Grade(
            name="7 Клас",
            slug="grade-7",
            sort_order=2
        )
        db.add(grade7)
        db.commit()
        db.refresh(grade7)

    # Check if 8th grade exists
    grade8 = db.query(Grade).filter_by(slug="grade-8").first()
    if not grade8:
        grade8 = Grade(
            name="8 Клас",
            slug="grade-8",
            sort_order=3
        )
        db.add(grade8)
        db.commit()
        db.refresh(grade8)

    # Check if 9th grade exists
    grade9 = db.query(Grade).filter_by(slug="grade-9").first()
    if not grade9:
        grade9 = Grade(
            name="9 Клас",
            slug="grade-9",
            sort_order=4
        )
        db.add(grade9)
        db.commit()
        db.refresh(grade9)

    # Check if Subject exists for 6th grade
    subject = db.query(Subject).filter_by(grade_id=grade6.id, slug="math").first()
    if not subject:
        subject = Subject(
            grade_id=grade6.id,
            name="Математика",
            slug="math",
            icon="calculator",
            sort_order=1
        )
        db.add(subject)
        db.commit()
        db.refresh(subject)

    subject_grade0 = db.query(Subject).filter_by(grade_id=grade0.id, slug="math").first()
    if not subject_grade0:
        subject_grade0 = Subject(
            grade_id=grade0.id,
            name="Математика",
            slug="math",
            icon="calculator",
            sort_order=1
        )
        db.add(subject_grade0)
        db.commit()
        db.refresh(subject_grade0)

    theory_addition = """### 📖 Теоретичний матеріал: Складання цілих чисел

#### 1. Додавання двох від'ємних чисел:
Щоб додати два від'ємні числа, треба:
1. Додати їхні модулі (абсолютні величини без знака);
2. Перед отриманим результатом поставити знак **мінус (-)**.

> **Формула:** `(-a) + (-b) = -(a + b)`
> **Приклад:** `(-4) + (-5) = -(4 + 5) = -9`
> **Приклад:** `(-14) + (-3) = -(14 + 3) = -17`

---

#### 2. Додавання чисел з різними знаками:
Щоб додати додатне і від'ємне число, треба:
1. Знайти модулі обох чисел;
2. Від більшого модуля відняти менший модуль;
3. Перед отриманим результатом поставити знак числа, модуль якого більший.

> **Приклад 1:** `(-15) + 8 = -(15 - 8) = -7` *(модуль |-15| = 15 більший за |8| = 8, знак мінус)*
> **Приклад 2:** `(-6) + 14 = +(14 - 6) = 8` *(модуль |14| більший за |-6|, знак плюс)*
> **Приклад 3:** `18 + (-5) = 18 - 5 = 13`
> **Приклад 4:** `7 + (-7) = 0` *(сума протилежних чисел завжди дорівнює нулю)*

---

#### 3. Додавання двох додатних чисел:
Це звичайне додавання натуральних чисел:
> **Приклад:** `14 + 5 = 19`
"""

    theory_subtraction = """### 📖 Теоретичний матеріал: Віднімання цілих чисел

#### Основне правило віднімання:
Щоб від одного числа відняти інше, можна до зменшуваного **додати число, протилежне від'ємнику**.

> **Золоте правило:** `a - b = a + (-b)`  
> **Два мінуси дають плюс:** `a - (-b) = a + b`

---

#### Приклади:

1. **Віднімання від'ємного числа:**
   - `8 - (-5) = 8 + 5 = 13`
   - `(-7) - (-4) = (-7) + 4 = -3`
   - `(-12) - (-15) = (-12) + 15 = 3`

2. **Віднімання додатного числа від меншого або від'ємного:**
   - `5 - 12 = 5 + (-12) = -7`
   - `(-6) - 8 = (-6) + (-8) = -14`
   - `(-14) - 5 = -19`

3. **Корисна порада:**
   Завжди перетворюй знак мінус перед дужками ` - (-x) ` на плюс ` + x `!
"""

    theory_mixed = """### 📖 Теоретичний матеріал: Складання і віднімання цілих чисел (Зведений блок)

#### Швидка пам'ятка знаків:

| Дія | Правило | Приклад |
| :--- | :--- | :--- |
| `(-a) + (-b)` | Додай модулі, постав мінус | `(-8) + (-6) = -14` |
| `(-a) + b` | Від більшого модуля відніми менший | `(-15) + 6 = -9` |
| `a + (-b)` | Від більшого модуля відніми менший | `16 + (-7) = 9` |
| `a - (-b)` | Два мінуси = плюс (`a + b`) | `9 - (-4) = 9 + 4 = 13` |
| `(-a) - b` | `(-a) + (-b)` (два мінуси разом) | `(-8) - 5 = -13` |
| `(-a) - (-b)` | `(-a) + b` | `(-14) - (-6) = (-14) + 6 = -8` |

#### Порада для вирішення прикладів:
Уважно дивіться на знаки чисел та операції. Не поспішайте!
"""

    theory_multiplication = """### 📖 Теоретичний матеріал: Множення цілих чисел

#### Правила множення:
1. **Добуток двох чисел з однаковими знаками — число додатне:**
   - `(-a) · (-b) = a · b`
   - `a · b = a · b`
   > **Приклад:** `(-6) · (-7) = 42`, `8 · 5 = 40`

2. **Добуток двох чисел з різними знаками — число від'ємне:**
   - `(-a) · b = -(a · b)`
   - `a · (-b) = -(a · b)`
   > **Приклад:** `(-8) · 4 = -32`, `7 · (-5) = -35`

3. **Множення на нуль:**
   - `a · 0 = 0`
"""

    theory_division = """### 📖 Теоретичний матеріал: Ділення цілих чисел

#### Правила ділення:
1. **Частка двох чисел з однаковими знаками — число додатне:**
   - `(-a) : (-b) = a : b`
   - `a : b = a : b`
   > **Приклад:** `(-18) : (-3) = 6`, `20 : 4 = 5`

2. **Частка двох чисел з різними знаками — число від'ємне:**
   - `(-a) : b = -(a : b)`
   - `a : (-b) = -(a : b)`
   > **Приклад:** `(-16) : 4 = -4`, `15 : (-3) = -5`

3. **Пам'ятай:**
   - На нуль ділити не можна!
"""

    theory_modulus = """### 📖 Теоретичний матеріал: Знаходження модуля числа

#### Що таке модуль числа:
**Модуль числа** — це відстань від початку відліку (точки 0) на координатній прямій до точки, що зображує це число.

#### Властивості модуля:
1. Модуль додатного числа дорівнює самому числу: `|a| = a`
   > **Приклад:** `|12| = 12`, `|7| = 7`
2. Модуль від'ємного числа дорівнює протилежному йому числу: `|-a| = a`
   > **Приклад:** `|-15| = 15`, `|-8| = 8`
3. Модуль нуля дорівнює нулю: `|0| = 0`
4. Модуль **завжди є невід'ємним числом**: `|x| >= 0`
"""

    theory_opposite = """### 📖 Теоретичний матеріал: Знаходження протилежного числа

#### Визначення:
Два числа, які відрізняються одне від одного лише **знаками**, називаються **протилежними числами**.

#### Властивості:
1. Протилежним до числа `a` є число `-a`.
   > **Приклад:** до `14` протилежним є `-14`.
2. Протилежним до від'ємного числа `-a` є додатне число `a`.
   > **Приклад:** до `-9` протилежним є `9` (бо `-(-9) = 9`).
3. Число `0` протилежне самому собі.
4. Сума двох протилежних чисел завжди дорівнює `0`: `a + (-a) = 0`.
"""

    topics_meta = [
        # Addition (3 cabinets)
        {
            "slug": "integers-addition",
            "room_code": "math-6-add",
            "name": "Складання цілих чисел (Кабінет 1)",
            "description": "Базові правила та практика додавання від'ємних і додатних чисел.",
            "sort_order": 1,
            "theory": theory_addition,
            "task_key": "addition_1"
        },
        {
            "slug": "integers-addition-2",
            "room_code": "math-6-add-2",
            "name": "Складання цілих чисел (Кабінет 2)",
            "description": "Тренувальний кабінет 2 з додавання цілих чисел.",
            "sort_order": 2,
            "theory": theory_addition,
            "task_key": "addition_2"
        },
        {
            "slug": "integers-addition-3",
            "room_code": "math-6-add-3",
            "name": "Складання цілих чисел (Кабінет 3)",
            "description": "Тренувальний кабінет 3 з додавання цілих чисел.",
            "sort_order": 3,
            "theory": theory_addition,
            "task_key": "addition_3"
        },

        # Subtraction (3 cabinets)
        {
            "slug": "integers-subtraction",
            "room_code": "math-6-sub",
            "name": "Віднімання цілих чисел (Кабінет 1)",
            "description": "Правила та практика віднімання цілих чисел з різними знаками.",
            "sort_order": 4,
            "theory": theory_subtraction,
            "task_key": "subtraction_1"
        },
        {
            "slug": "integers-subtraction-2",
            "room_code": "math-6-sub-2",
            "name": "Віднімання цілих чисел (Кабінет 2)",
            "description": "Тренувальний кабінет 2 з віднімання цілих чисел.",
            "sort_order": 5,
            "theory": theory_subtraction,
            "task_key": "subtraction_2"
        },
        {
            "slug": "integers-subtraction-3",
            "room_code": "math-6-sub-3",
            "name": "Віднімання цілих чисел (Кабінет 3)",
            "description": "Тренувальний кабінет 3 з віднімання цілих чисел.",
            "sort_order": 6,
            "theory": theory_subtraction,
            "task_key": "subtraction_3"
        },

        # Mixed addition & subtraction (3 cabinets)
        {
            "slug": "integers-addition-subtraction",
            "room_code": "math-6-mixed",
            "name": "Складання і віднімання цілих чисел (Кабінет 1)",
            "description": "Комплексні тренувальні вправи на всі операції додавання і віднімання.",
            "sort_order": 7,
            "theory": theory_mixed,
            "task_key": "mixed_1"
        },
        {
            "slug": "integers-addition-subtraction-2",
            "room_code": "math-6-mixed-2",
            "name": "Складання і віднімання цілих чисел (Кабінет 2)",
            "description": "Тренувальний кабінет 2: складання та віднімання.",
            "sort_order": 8,
            "theory": theory_mixed,
            "task_key": "mixed_2"
        },
        {
            "slug": "integers-addition-subtraction-3",
            "room_code": "math-6-mixed-3",
            "name": "Складання і віднімання цілих чисел (Кабінет 3)",
            "description": "Тренувальний кабінет 3: складання та віднімання.",
            "sort_order": 9,
            "theory": theory_mixed,
            "task_key": "mixed_3"
        },

        # Multiplication (2 cabinets)
        {
            "slug": "integers-multiplication-1",
            "room_code": "math-6-mul-1",
            "name": "Множення цілих чисел (Кабінет 1)",
            "description": "Правила знаків та практика множення додатних і від'ємних чисел.",
            "sort_order": 10,
            "theory": theory_multiplication,
            "task_key": "multiplication_1"
        },
        {
            "slug": "integers-multiplication-2",
            "room_code": "math-6-mul-2",
            "name": "Множення цілих чисел (Кабінет 2)",
            "description": "Тренувальний кабінет 2 з множення цілих чисел.",
            "sort_order": 11,
            "theory": theory_multiplication,
            "task_key": "multiplication_2"
        },

        # Division (2 cabinets)
        {
            "slug": "integers-division-1",
            "room_code": "math-6-div-1",
            "name": "Ділення цілих чисел (Кабінет 1)",
            "description": "Правила та обчислення часток цілих чисел з різними знаками.",
            "sort_order": 12,
            "theory": theory_division,
            "task_key": "division_1"
        },
        {
            "slug": "integers-division-2",
            "room_code": "math-6-div-2",
            "name": "Ділення цілих чисел (Кабінет 2)",
            "description": "Тренувальний кабінет 2 з ділення цілих чисел.",
            "sort_order": 13,
            "theory": theory_division,
            "task_key": "division_2"
        },

        # Modulus (1 cabinet)
        {
            "slug": "integers-modulus",
            "room_code": "math-6-abs",
            "name": "Знаходження модуля числа",
            "description": "Визначення та обчислення абсолютного значення (модуля) чисел.",
            "sort_order": 14,
            "theory": theory_modulus,
            "task_key": "modulus_1"
        },

        # Opposite number (1 cabinet)
        {
            "slug": "integers-opposite",
            "room_code": "math-6-opp",
            "name": "Знаходження протилежного числа",
            "description": "Визначення та запис протилежних чисел для додатних і від'ємних чисел.",
            "sort_order": 15,
            "theory": theory_opposite,
            "task_key": "opposite_1"
        }
    ]

    generated_tasks = generate_validated_examples()

    for t_meta in topics_meta:
        topic = db.query(Topic).filter_by(subject_id=subject.id, slug=t_meta["slug"]).first()
        if not topic:
            topic = Topic(
                subject_id=subject.id,
                name=t_meta["name"],
                slug=t_meta["slug"],
                room_code=t_meta["room_code"],
                description=t_meta["description"],
                theory_content=t_meta["theory"],
                sort_order=t_meta["sort_order"]
            )
            db.add(topic)
            db.commit()
            db.refresh(topic)
        else:
            topic.room_code = t_meta["room_code"]
            topic.name = t_meta["name"]
            topic.description = t_meta["description"]
            topic.theory_content = t_meta["theory"]
            topic.sort_order = t_meta["sort_order"]
            db.commit()

        # Seed/update 20 tasks for this topic safely
        tasks_data = generated_tasks[t_meta["task_key"]]
        topic_tasks = [
            {
                "task_order": order,
                "question": q_expr,
                "task_type": "input_number",
                "correct_answer": ans,
                "options_json": None,
                "hint": hint
            }
            for order, (q_expr, ans, hint) in enumerate(tasks_data, start=1)
        ]
        upsert_topic_tasks(db, topic.id, topic_tasks)

    # =========================================================================
    # 6th Grade Math: Advanced Topics (Coefficients, Brackets, Like Terms, etc.)
    # =========================================================================

    # 1. Coefficient of Expression
    theory_coefficient = """### 📖 Теоретичний матеріал: Коефіцієнт виразу

#### Що таке числовий коефіцієнт?
Числовий множник у добутку числа і однієї або кількох букв називають **числовим коефіцієнтом** (або просто **коефіцієнтом**).

---

#### Основні правила:
1. Зазвичай числовий множник записують на **першому місці**:
   - У виразі `-5a` коефіцієнт дорівнює **`-5`**.
   - У виразі `7x` коефіцієнт дорівнює **`7`**.
   - У виразі `-12xy` коефіцієнт дорівнює **`-12`**.
   - У виразі `0.4m` коефіцієнт дорівнює **`0.4`**.
   - У виразі `-3.5ab` коефіцієнт дорівнює **`-3.5`**.

2. **Особливі випадки (коефіцієнти 1 та -1):**
   - Якщо перед буквою немає числового множника (наприклад, `x` або `y`), коефіцієнт дорівнює **`1`** (бо `1 · x = x`).
   - Якщо перед буквою стоїть тільки знак мінус (наприклад, `-a` або `-x`), коефіцієнт дорівнює **`-1`** (бо `-1 · a = -a`).
"""

    coeff_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-coefficient").first()
    if not coeff_topic:
        coeff_topic = Topic(
            subject_id=subject.id,
            name="Визначення коефіцієнта виразу",
            slug="math-6-coefficient",
            room_code="math-6-coefficient",
            description="Визначення числового коефіцієнта буквеного виразу (наприклад, -5a -> -5, -a -> -1, y -> 1).",
            theory_content=theory_coefficient,
            sort_order=16
        )
        db.add(coeff_topic)
        db.commit()
        db.refresh(coeff_topic)
    else:
        coeff_topic.name = "Визначення коефіцієнта виразу"
        coeff_topic.room_code = "math-6-coefficient"
        coeff_topic.description = "Визначення числового коефіцієнта буквеного виразу (наприклад, -5a -> -5, -a -> -1, y -> 1)."
        coeff_topic.theory_content = theory_coefficient
        coeff_topic.sort_order = 16
        db.commit()

    coeff_tasks_data = [
        ("Визначте коефіцієнт виразу: -5a", "-5", "Числовий множник перед буквою 'a' дорівнює -5."),
        ("Визначте коефіцієнт виразу: -a", "-1", "Якщо перед буквою стоїть лише знак мінус, коефіцієнт дорівнює -1."),
        ("Визначте коефіцієнт виразу: 7x", "7", "Числовий множник перед буквою 'x' дорівнює 7."),
        ("Визначте коефіцієнт виразу: y", "1", "Якщо перед буквою немає явного числа, коефіцієнт дорівнює 1 (1 · y = y)."),
        ("Визначте коефіцієнт виразу: -12xy", "-12", "Числовий множник перед буквеною частиною 'xy' дорівнює -12."),
        ("Визначте коефіцієнт виразу: 0.4m", "0.4", "Числовий множник дорівнює 0.4."),
        ("Визначте коефіцієнт виразу: -3.5ab", "-3.5", "Числовий множник дорівнює -3.5."),
        ("Визначте коефіцієнт виразу: 15k", "15", "Числовий множник перед буквою 'k' дорівнює 15."),
        ("Визначте коефіцієнт виразу: -b", "-1", "Коефіцієнт перед -b дорівнює -1."),
        ("Визначте коефіцієнт виразу: 2.5c", "2.5", "Числовий множник дорівнює 2.5."),
        ("Визначте коефіцієнт виразу: -18c", "-18", "Числовий множник перед буквою 'c' дорівнює -18."),
        ("Визначте коефіцієнт виразу: 100n", "100", "Числовий множник перед буквою 'n' дорівнює 100."),
        ("Визначте коефіцієнт виразу: -x", "-1", "Коефіцієнт перед -x дорівнює -1."),
        ("Визначте коефіцієнт виразу: 8mn", "8", "Числовий множник перед 'mn' дорівнює 8."),
        ("Визначте коефіцієнт виразу: -13a", "-13", "Числовий множник перед 'a' дорівнює -13."),
        ("Визначте коефіцієнт виразу: 4p", "4", "Числовий множник перед 'p' дорівнює 4."),
        ("Визначте коефіцієнт виразу: -0.7d", "-0.7", "Числовий множник дорівнює -0.7."),
        ("Визначте коефіцієнт виразу: 12xyz", "12", "Числовий множник перед 'xyz' дорівнює 12."),
        ("Визначте коефіцієнт виразу: -k", "-1", "Коефіцієнт перед -k дорівнює -1."),
        ("Визначте коефіцієнт виразу: 3.2ab", "3.2", "Числовий множник дорівнює 3.2.")
    ]

    coeff_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": "input_number",
            "correct_answer": ans,
            "options_json": None,
            "hint": hint
        }
        for order, (q_text, ans, hint) in enumerate(coeff_tasks_data, start=1)
    ]
    upsert_topic_tasks(db, coeff_topic.id, coeff_tasks)

    # 2. Opening Brackets Signs
    theory_brackets_signs = """### 📖 Теоретичний матеріал: Розкриття дужок (знаки доданків)

#### 1. Якщо перед дужками стоїть знак «+»:
Дужки та знак «+» опускають, а всі знаки доданків, що були всередині дужок, **залишають без змін**.
> **Приклад 1:** `+(-4a - c - ab) = -4a - c - ab` *(послідовність знаків: `---`)*
> **Приклад 2:** `+(a - b + c) = +a - b + c` *(послідовність знаків: `+-+`)*

---

#### 2. Якщо перед дужками стоїть знак «−»:
Дужки та знак «−» опускають, а знаки **всіх доданків у дужках змінюють на протилежні**:
- плюс змінюється на мінус;
- мінус змінюється на плюс.
> **Приклад 1:** `-(3x - 5y + 2z) = -3x + 5y - 2z` *(послідовність знаків: `-+-`)*
> **Приклад 2:** `-(-2a + b - 3c) = +2a - b + 3c` *(послідовність знаків: `+-+`)*
> **Приклад 3:** `-(a + b + c) = -a - b - c` *(послідовність знаків: `---`)*
"""

    brackets_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-brackets-signs").first()
    if not brackets_topic:
        brackets_topic = Topic(
            subject_id=subject.id,
            name="Розкриття дужок: знаки доданків",
            slug="math-6-brackets-signs",
            room_code="math-6-brackets-signs",
            description="Визначення послідовності знаків (+ та -) при розкритті дужок, перед якими стоїть плюс або мінус.",
            theory_content=theory_brackets_signs,
            sort_order=17
        )
        db.add(brackets_topic)
        db.commit()
        db.refresh(brackets_topic)
    else:
        brackets_topic.name = "Розкриття дужок: знаки доданків"
        brackets_topic.room_code = "math-6-brackets-signs"
        brackets_topic.description = "Визначення послідовності знаків (+ та -) при розкритті дужок, перед якими стоїть плюс або мінус."
        brackets_topic.theory_content = theory_brackets_signs
        brackets_topic.sort_order = 17
        db.commit()

    brackets_tasks_data = [
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(-4a - c - ab)", "---", "Перед дужками стоїть плюс, тому всі знаки зберігаються: -4a (-), -c (-), -ab (-) -> ---"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(3x - 5y + 2z)", "-+-", "Перед дужками стоїть мінус, тому всі знаки змінюються на протилежні: +3x -> -, -5y -> +, +2z -> - -> -+-"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(-2a + b - 3c)", "+-+", "Перед дужками стоїть мінус: -2a -> +, +b -> -, -3c -> + -> +-+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(a - b + c)", "+-+", "Перед дужками стоїть плюс, знаки не змінюються: +a (+), -b (-), +c (+) -> +-+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(a + b + c)", "---", "Перед дужками стоїть мінус, всі плюси змінюються на мінуси: -a, -b, -c -> ---"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(-x + y - z + t)", "-+-+", "Перед дужками плюс, знаки залишаються: -x (-), +y (+), -z (-), +t (+) -> -+-+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(-x - y - z)", "+++", "Перед дужками мінус, усі мінуси змінюються на плюси: +x, +y, +z -> +++"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(2a - 3b - 4c)", "-++", "Перед дужками мінус: +2a -> -, -3b -> +, -4c -> + -> -++"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(5m - 2n + k)", "+-+", "Перед дужками плюс, знаки без змін: +5m (+), -2n (-), +k (+) -> +-+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(-p - q + r)", "++-", "Перед дужками мінус: -p -> +, -q -> +, +r -> - -> ++-"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(x + y - z)", "++-", "Перед дужками плюс, знаки без змін: +x (+), +y (+), -z (-) -> ++-"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(m - n - k)", "-++", "Перед дужками мінус: +m -> -, -n -> +, -k -> + -> -++"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(-a + b + c)", "-++", "Перед дужками плюс: -a (-), +b (+), +c (+) -> -++"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(-3x + 2y - z)", "+-+", "Перед дужками мінус: -3x -> +, +2y -> -, -z -> + -> +-+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(4p + 3q - 2r)", "++-", "Перед дужками плюс: +4p (+), +3q (+), -2r (-) -> ++-"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(a - b - c - d)", "-+++", "Перед дужками мінус: +a -> -, -b -> +, -c -> +, -d -> + -> -+++"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(-x - y + z)", "--+", "Перед дужками плюс: -x (-), -y (-), +z (+) -> --+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(-m + n - k)", "+-+", "Перед дужками мінус: -m -> +, +n -> -, -k -> + -> +-+"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n+(2a - b - c)", "+--", "Перед дужками плюс: +2a (+), -b (-), -c (-) -> +--"),
        ("Визначте послідовність знаків доданків при розкритті дужок:\n-(3x + 4y - 5z)", "--+", "Перед дужками мінус: +3x -> -, +4y -> -, -5z -> + -> --+")
    ]

    brackets_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": "sign_sequence",
            "correct_answer": ans,
            "options_json": None,
            "hint": hint
        }
        for order, (q_text, ans, hint) in enumerate(brackets_tasks_data, start=1)
    ]
    upsert_topic_tasks(db, brackets_topic.id, brackets_tasks)

    # 3. Combining Like Terms
    theory_combining_like_terms = """### 📖 Теоретичний матеріал: Зведення подібних доданків

#### Що таке подібні доданки?
Доданки, які мають **однакову буквену частину**, називаються **подібними доданками**.
> **Приклади:** `-4a` і `-3a`; `5x` і `-8x`; `12y` і `-15y`.

---

#### Правило зведення подібних доданків:
Щоб звести подібні доданки, треба:
1. **Додати їхні коефіцієнти**;
2. Результат помножити на спільну буквену частину.

> **Приклад 1:** `-4a - 3a = (-4 - 3)a = -7a`
> **Приклад 2:** `5x - 8x = (5 - 8)x = -3x`
> **Приклад 3:** `-2b + 9b = (-2 + 9)b = 7b`
> **Приклад 4:** `-a - a = (-1 - 1)a = -2a`
> **Приклад 5:** `-6c + 6c = (-6 + 6)c = 0`
"""

    terms_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-combining-like-terms").first()
    if not terms_topic:
        terms_topic = Topic(
            subject_id=subject.id,
            name="Зведення подібних доданків",
            slug="math-6-combining-like-terms",
            room_code="math-6-combining-like-terms",
            description="Спрощення буквених виразів шляхом зведення подібних доданків (наприклад, -4a - 3a = -7a).",
            theory_content=theory_combining_like_terms,
            sort_order=18
        )
        db.add(terms_topic)
        db.commit()
        db.refresh(terms_topic)
    else:
        terms_topic.name = "Зведення подібних доданків"
        terms_topic.room_code = "math-6-combining-like-terms"
        terms_topic.description = "Спрощення буквених виразів шляхом зведення подібних доданків (наприклад, -4a - 3a = -7a)."
        terms_topic.theory_content = theory_combining_like_terms
        terms_topic.sort_order = 18
        db.commit()

    terms_tasks_data = [
        ("Зведіть подібні доданки:\n-4a - 3a", "-7a", "Додайте коефіцієнти: (-4 - 3)a = -7a."),
        ("Зведіть подібні доданки:\n5x - 8x", "-3x", "Додайте коефіцієнти: (5 - 8)x = -3x."),
        ("Зведіть подібні доданки:\n-2b + 9b", "7b", "Додайте коефіцієнти: (-2 + 9)b = 7b."),
        ("Зведіть подібні доданки:\n-a - a", "-2a", "Додайте коефіцієнти: (-1 - 1)a = -2a."),
        ("Зведіть подібні доданки:\n12y - 15y", "-3y", "Додайте коефіцієнти: (12 - 15)y = -3y."),
        ("Зведіть подібні доданки:\n-6c + 6c", "0", "Сума протилежних коефіцієнтів (-6 + 6) дорівнює 0."),
        ("Зведіть подібні доданки:\n-10m - 4m", "-14m", "Додайте коефіцієнти: (-10 - 4)m = -14m."),
        ("Зведіть подібні доданки:\n7k - k", "6k", "Додайте коефіцієнти: (7 - 1)k = 6k."),
        ("Зведіть подібні доданки:\n-8p + 3p", "-5p", "Додайте коефіцієнти: (-8 + 3)p = -5p."),
        ("Зведіть подібні доданки:\n-3x + 3x", "0", "Сума протилежних коефіцієнтів (-3 + 3) дорівнює 0."),
        ("Зведіть подібні доданки:\n14a - 20a", "-6a", "Додайте коефіцієнти: (14 - 20)a = -6a."),
        ("Зведіть подібні доданки:\n-9b - b", "-10b", "Додайте коефіцієнти: (-9 - 1)b = -10b."),
        ("Зведіть подібні доданки:\n4c - 11c", "-7c", "Додайте коефіцієнти: (4 - 11)c = -7c."),
        ("Зведіть подібні доданки:\n-5y + 12y", "7y", "Додайте коефіцієнти: (-5 + 12)y = 7y."),
        ("Зведіть подібні доданки:\n-2n - 7n", "-9n", "Додайте коефіцієнти: (-2 - 7)n = -9n."),
        ("Зведіть подібні доданки:\n8x - 13x", "-5x", "Додайте коефіцієнти: (8 - 13)x = -5x."),
        ("Зведіть подібні доданки:\n-6a - 6a", "-12a", "Додайте коефіцієнти: (-6 - 6)a = -12a."),
        ("Зведіть подібні доданки:\n15m - 9m", "6m", "Додайте коефіцієнти: (15 - 9)m = 6m."),
        ("Зведіть подібні доданки:\n-t + 8t", "7t", "Додайте коефіцієнти: (-1 + 8)t = 7t."),
        ("Зведіть подібні доданки:\n-11z - 4z", "-15z", "Додайте коефіцієнти: (-11 - 4)z = -15z.")
    ]

    terms_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": "input_text",
            "correct_answer": ans,
            "options_json": None,
            "hint": hint
        }
        for order, (q_text, ans, hint) in enumerate(terms_tasks_data, start=1)
    ]
    upsert_topic_tasks(db, terms_topic.id, terms_tasks)

    # 4. Divisibility Rules (2, 3, 5, 9, 10)
    theory_divisibility = """### 📖 Теоретичний матеріал: Ознаки подільності чисел (на 2, 3, 5, 9, 10)

#### 1. Ознака подільності на 2:
На **2** діляться всі числа, запис яких закінчується **парною цифрою** (`0`, `2`, `4`, `6`, `8`).

#### 2. Ознака подільності на 5:
На **5** діляться всі числа, запис яких закінчується цифрою **`0`** або **`5`**.

#### 3. Ознака подільності на 10:
На **10** діляться всі числа, запис яких закінчується цифрою **`0`**.

#### 4. Ознака подільності на 3:
На **3** діляться тільки ті числа, **сума цифр** яких ділиться на 3.
> **Приклад:** число `123` ($1 + 2 + 3 = 6$, ділиться на 3) $\rightarrow$ ділиться на 3.

#### 5. Ознака подільності на 9:
На **9** діляться тільки ті числа, **сума цифр** яких ділиться на 9.
> **Приклад:** число `279` ($2 + 7 + 9 = 18$, ділиться на 9) $\rightarrow$ ділиться на 9.
"""

    div_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-divisibility").first()
    if not div_topic:
        div_topic = Topic(
            subject_id=subject.id,
            name="Ознаки подільності чисел (на 2, 3, 5, 9, 10)",
            slug="math-6-divisibility",
            room_code="math-6-divisibility",
            description="Застосування ознак подільності на 2, 3, 5, 9, 10 (тестові завдання з мультивибором варіантів).",
            theory_content=theory_divisibility,
            sort_order=19
        )
        db.add(div_topic)
        db.commit()
        db.refresh(div_topic)
    else:
        div_topic.name = "Ознаки подільності чисел (на 2, 3, 5, 9, 10)"
        div_topic.room_code = "math-6-divisibility"
        div_topic.description = "Застосування ознак подільності на 2, 3, 5, 9, 10 (тестові завдання з мультивибором варіантів)."
        div_topic.theory_content = theory_divisibility
        div_topic.sort_order = 19
        db.commit()

    div_tasks_data = [
        (1, "Виберіть усі числа, які діляться на 2 (закінчуються парною цифрою):", "A, C", [
            {"key": "A", "text": "148"}, {"key": "B", "text": "325"}, {"key": "C", "text": "710"}, {"key": "D", "text": "503"}
        ], "Числа 148 та 710 закінчуються парними цифрами 8 і 0."),

        (2, "Виберіть усі числа, які діляться на 5 (закінчуються на 0 або 5):", "A, B", [
            {"key": "A", "text": "230"}, {"key": "B", "text": "415"}, {"key": "C", "text": "612"}, {"key": "D", "text": "784"}
        ], "Числа 230 і 415 закінчуються на 0 та 5."),

        (3, "Виберіть усі числа, які діляться на 10 (закінчуються цифрою 0):", "A, C", [
            {"key": "A", "text": "450"}, {"key": "B", "text": "525"}, {"key": "C", "text": "1000"}, {"key": "D", "text": "304"}
        ], "Числа 450 і 1000 закінчуються на 0."),

        (4, "Виберіть усі числа, які діляться на 3 (сума цифр ділиться на 3):", "A, C", [
            {"key": "A", "text": "123 (1+2+3 = 6)"}, {"key": "B", "text": "241 (2+4+1 = 7)"}, {"key": "C", "text": "516 (5+1+6 = 12)"}, {"key": "D", "text": "305 (3+0+5 = 8)"}
        ], "Суми цифр чисел 123 (6) та 516 (12) діляться на 3."),

        (5, "Виберіть усі числа, які діляться на 9 (сума цифр ділиться на 9):", "A, B", [
            {"key": "A", "text": "279 (2+7+9 = 18)"}, {"key": "B", "text": "432 (4+3+2 = 9)"}, {"key": "C", "text": "502 (5+0+2 = 7)"}, {"key": "D", "text": "813 (8+1+3 = 12)"}
        ], "Суми цифр чисел 279 (18) та 432 (9) діляться на 9."),

        (6, "Які з чисел діляться і на 2, і на 5 (тобто діляться на 10 і закінчуються на 0)?", "A, C", [
            {"key": "A", "text": "340"}, {"key": "B", "text": "125"}, {"key": "C", "text": "890"}, {"key": "D", "text": "642"}
        ], "Числа 340 і 890 закінчуються на 0, тому діляться на 2 і на 5."),

        (7, "Які з чисел діляться на 3, але НЕ діляться на 9?", "A, C", [
            {"key": "A", "text": "111 (сума 3)"}, {"key": "B", "text": "234 (сума 9)"}, {"key": "C", "text": "312 (сума 6)"}, {"key": "D", "text": "414 (сума 9)"}
        ], "Числа 111 (сума 3) та 312 (сума 6) діляться на 3, але не діляться на 9."),

        (8, "Виберіть усі парні числа (діляться на 2):", "A, C", [
            {"key": "A", "text": "1024"}, {"key": "B", "text": "3117"}, {"key": "C", "text": "5688"}, {"key": "D", "text": "9001"}
        ], "Числа 1024 (зак. на 4) та 5688 (зак. на 8) є парними."),

        (9, "Виберіть усі числа, які діляться на 5, але НЕ діляться на 10 (закінчуються саме на 5):", "A, C", [
            {"key": "A", "text": "175"}, {"key": "B", "text": "420"}, {"key": "C", "text": "865"}, {"key": "D", "text": "900"}
        ], "Числа 175 та 865 закінчуються на 5, тому діляться на 5 і не діляться на 10."),

        (10, "Які з поданих чисел діляться на 3?", "A, C", [
            {"key": "A", "text": "702 (7+0+2 = 9)"}, {"key": "B", "text": "814 (8+1+4 = 13)"}, {"key": "C", "text": "945 (9+4+5 = 18)"}, {"key": "D", "text": "521 (5+2+1 = 8)"}
        ], "Суми цифр чисел 702 (9) і 945 (18) діляться на 3."),

        (11, "Які з поданих чисел діляться на 9?", "A, B, D", [
            {"key": "A", "text": "567 (5+6+7 = 18)"}, {"key": "B", "text": "189 (1+8+9 = 18)"}, {"key": "C", "text": "246 (2+4+6 = 12)"}, {"key": "D", "text": "333 (3+3+3 = 9)"}
        ], "Суми цифр чисел 567 (18), 189 (18) та 333 (9) діляться на 9."),

        (12, "Які з чисел одночасно діляться на 2 і на 3 (тобто діляться на 6):", "A, C", [
            {"key": "A", "text": "114 (парне, сума 6)"}, {"key": "B", "text": "225 (непарне)"}, {"key": "C", "text": "438 (парне, сума 15)"}, {"key": "D", "text": "502 (парне, сума 7)"}
        ], "Числа 114 і 438 є парними і їхні суми цифр діляться на 3."),

        (13, "Виберіть числа, остання цифра яких свідчить про подільність на 5:", "A, B, D", [
            {"key": "A", "text": "1205"}, {"key": "B", "text": "3410"}, {"key": "C", "text": "5678"}, {"key": "D", "text": "9025"}
        ], "Числа 1205, 3410 та 9025 закінчуються на 5 або 0."),

        (14, "Виберіть числа, сума цифр яких ділиться на 9:", "A, B", [
            {"key": "A", "text": "918 (9+1+8 = 18)"}, {"key": "B", "text": "738 (7+3+8 = 18)"}, {"key": "C", "text": "456 (4+5+6 = 15)"}, {"key": "D", "text": "129 (1+2+9 = 12)"}
        ], "Числа 918 та 738 мають суму цифр 18, яка ділиться на 9."),

        (15, "Які з чисел НЕ діляться на 2 (непарні числа):", "A, C", [
            {"key": "A", "text": "311"}, {"key": "B", "text": "428"}, {"key": "C", "text": "579"}, {"key": "D", "text": "640"}
        ], "Числа 311 (зак. на 1) та 579 (зак. на 9) є непарними."),

        (16, "Виберіть усі числа, що діляться на 10:", "A, C, D", [
            {"key": "A", "text": "2030"}, {"key": "B", "text": "4505"}, {"key": "C", "text": "7890"}, {"key": "D", "text": "1110"}
        ], "Числа 2030, 7890 та 1110 закінчуються цифрою 0."),

        (17, "Які з поданих чисел мають суму цифр, що ділиться на 3:", "A, B, D", [
            {"key": "A", "text": "321 (3+2+1 = 6)"}, {"key": "B", "text": "654 (6+5+4 = 15)"}, {"key": "C", "text": "112 (1+1+2 = 4)"}, {"key": "D", "text": "987 (9+8+7 = 24)"}
        ], "Суми цифр чисел 321 (6), 654 (15) та 987 (24) діляться на 3."),

        (18, "Які з чисел діляться на 5 і мають парну передостанню цифру:", "A, B, D", [
            {"key": "A", "text": "245 (передостання 4 - парна)"}, {"key": "B", "text": "360 (передостання 6 - парна)"}, {"key": "C", "text": "135 (передостання 3 - непарна)"}, {"key": "D", "text": "825 (передостання 2 - парна)"}
        ], "У числах 245 (4), 360 (6) та 825 (2) передостанні цифри є парними."),

        (19, "Виберіть числа, що діляться і на 3, і на 5 (тобто діляться на 15):", "A, B, D", [
            {"key": "A", "text": "135 (зак. на 5, сума 9)"}, {"key": "B", "text": "240 (зак. на 0, сума 6)"}, {"key": "C", "text": "305 (зак. на 5, сума 8)"}, {"key": "D", "text": "450 (зак. на 0, сума 9)"}
        ], "Числа 135, 240 та 450 закінчуються на 0 або 5 і їхні суми цифр діляться на 3."),

        (20, "Які з поданих чотирицифрових чисел діляться на 9:", "A, B, C", [
            {"key": "A", "text": "1233 (сума 9)"}, {"key": "B", "text": "5418 (сума 18)"}, {"key": "C", "text": "2007 (сума 9)"}, {"key": "D", "text": "1111 (сума 4)"}
        ], "Числа 1233 (9), 5418 (18) та 2007 (9) мають суми цифр, що діляться на 9.")
    ]

    div_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": "multichoice",
            "correct_answer": ans,
            "options_json": json.dumps(opts, ensure_ascii=False) if opts else None,
            "hint": hint
        }
        for order, q_text, ans, opts, hint in div_tasks_data
    ]
    upsert_topic_tasks(db, div_topic.id, div_tasks)

    # 5. Prime Factorization
    theory_prime_factorization = """### 📖 Теоретичний матеріал: Розкладання складених чисел на прості множники

#### Що таке прості та складені числа?
- **Просте число** — число, яке має рівно два дільники: одиницю і саме себе (`2, 3, 5, 7, 11, 13, 17, 19, 23...`).
- **Складене число** — число, яке має більше ніж два дільники.

---

#### Схема розкладання у стовпчик (від найменшого дільника до найбільшого):
Записують число, праворуч проводять вертикальну риску. Праворуч записують найменший простий дільник, а під числом — частку від ділення. Процес повторюють, поки не отримають 1:

```text
504 | 2   (504 : 2 = 252)
252 | 2   (252 : 2 = 126)
126 | 2   (126 : 2 = 63)
 63 | 3   (63 : 3 = 21)
 21 | 3   (21 : 3 = 7)
  7 | 7   (7 : 7 = 1)
  1
```
> **Канонічний розклад:** $504 = 2 \\times 2 \\times 2 \\times 3 \\times 3 \\times 7 = 2^3 \\times 3^2 \\times 7$.
"""

    factor_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-prime-factorization").first()
    if not factor_topic:
        factor_topic = Topic(
            subject_id=subject.id,
            name="Розкладання складених чисел на прості множники",
            slug="math-6-prime-factorization",
            room_code="math-6-prime-factorization",
            description="Розкладання складених чисел на прості множники у вигляді вертикальної схеми (наприклад, 504 = 2 * 2 * 2 * 3 * 3 * 7).",
            theory_content=theory_prime_factorization,
            sort_order=20
        )
        db.add(factor_topic)
        db.commit()
        db.refresh(factor_topic)
    else:
        factor_topic.name = "Розкладання складених чисел на прості множники"
        factor_topic.room_code = "math-6-prime-factorization"
        factor_topic.description = "Розкладання складених чисел на прості множники у вигляді вертикальної схеми (наприклад, 504 = 2 * 2 * 2 * 3 * 3 * 7)."
        factor_topic.theory_content = theory_prime_factorization
        factor_topic.sort_order = 20
        db.commit()

    factor_tasks_data = [
        (1, "Розкладіть складене число 504 на прості множники у стовпчик (вносьте прості дільники від меншого до більшого):\n504", "2, 2, 2, 3, 3, 7", "504 : 2 = 252; 252 : 2 = 126; 126 : 2 = 63; 63 : 3 = 21; 21 : 3 = 7; 7 : 7 = 1. Множники: 2, 2, 2, 3, 3, 7."),
        (2, "Розкладіть складене число 360 на прості множники у стовпчик (вносьте прості дільники від меншого до більшого):\n360", "2, 2, 2, 3, 3, 5", "360 : 2 = 180; 180 : 2 = 90; 90 : 2 = 45; 45 : 3 = 15; 15 : 3 = 5; 5 : 5 = 1. Множники: 2, 2, 2, 3, 3, 5."),
        (3, "Розкладіть складене число 420 на прості множники у стовпчик (вносьте прості дільники від меншого до більшого):\n420", "2, 2, 3, 5, 7", "420 : 2 = 210; 210 : 2 = 105; 105 : 3 = 35; 35 : 5 = 7; 7 : 7 = 1. Множники: 2, 2, 3, 5, 7."),
        (4, "Розкладіть складене число 210 на прості множники у стовпчик (вносьте прості дільники від меншого до більшого):\n210", "2, 3, 5, 7", "210 : 2 = 105; 105 : 3 = 35; 35 : 5 = 7; 7 : 7 = 1. Множники: 2, 3, 5, 7."),
        (5, "Розкладіть складене число 180 на прості множники у стовпчик (вносьте прості дільники від меншого до більшого):\n180", "2, 2, 3, 3, 5", "180 : 2 = 90; 90 : 2 = 45; 45 : 3 = 15; 15 : 3 = 5; 5 : 5 = 1. Множники: 2, 2, 3, 3, 5.")
    ]

    factor_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": "prime_factorization",
            "correct_answer": ans,
            "options_json": None,
            "hint": hint
        }
        for order, q_text, ans, hint in factor_tasks_data
    ]
    upsert_topic_tasks(db, factor_topic.id, factor_tasks)

    # 5.1. GCD and LCM (НСД та НСК)
    theory_gcd_lcm = """### 📖 Теоретичний матеріал: Найбільший спільний дільник (НСД) та найменше спільне кратне (НСК)

#### 1. Дільники та спільні дільники
- **Дільник** числа $a$ — це натуральне число, на яке число $a$ ділиться без остачі.
- **Спільний дільник** кількох чисел — це число, яке є дільником кожного з цих чисел.
> **Приклад:** для чисел $18$ і $24$:
> - Дільники $18$: $\{1, 2, 3, 6, 9, 18\}$
> - Дільники $24$: $\{1, 2, 3, 4, 6, 8, 12, 24\}$
> - **Спільні дільники:** $\{1, 2, 3, 6\}$.

---

#### 2. Найбільший спільний дільник (НСД)
- **НСД** кількох чисел — це найбільше натуральне число, на яке ділиться кожне з даних чисел.
- **Правило знаходження НСД за допомогою розкладання на прості множники:**
  1. Розкласти дані числа на прості множники.
  2. Знайти спільні прості множники в усіх розкладах.
  3. Перемножити ці спільні прості множники.
> **Приклад:** Знайти $\\text{НСД}(72, 96)$:
> - $72 = 2 \\times 2 \\times 2 \\times 3 \\times 3 = 2^3 \\times 3^2$
> - $96 = 2 \\times 2 \\times 2 \\times 2 \\times 2 \\times 3 = 2^5 \\times 3$
> - Спільні множники: $2, 2, 2, 3$.
> - $\\text{НСД}(72, 96) = 2 \\times 2 \\times 2 \\times 3 = 24$.

---

#### 3. Взаємно прості числа
- Два натуральних числа називають **взаємно простими**, якщо їхній найбільший спільний дільник дорівнює $1$:
  $$\\text{НСД}(a, b) = 1$$
- Будь-які два послідовні натуральні числа $n$ та $n+1$ є взаємно простими (наприклад, $14$ і $15$, $35$ і $36$).
- Приклади: $\\text{НСД}(8, 9) = 1$, $\\text{НСД}(10, 21) = 1$, $\\text{НСД}(21, 25) = 1$.

---

#### 4. Кратні числа та найменше спільне кратне (НСК)
- **Кратним** до числа $a$ називають число, яке ділиться на $a$ націло.
- **НСК** кількох чисел — це найменше натуральне число, яке ділиться на кожне з даних чисел.
- **Правило знаходження НСК:**
  1. Розкласти кожне число на прості множники.
  2. Записати розклад одного з чисел (найкраще найбільшого).
  3. Дописати до нього ті прості множники з розкладів інших чисел, яких немає у виписаному розкладі.
  4. Обчислити добуток отриманих множників.
> **Приклад 1 (два числа):** Знайти $\\text{НСК}(28, 42)$:
> - $28 = 2 \\times 2 \\times 7$
> - $42 = 2 \\times 3 \\times 7$
> - $\\text{НСК}(28, 42) = (2 \\times 2 \\times 7) \\times 3 = 28 \\times 3 = 84$.
>
> **Приклад 2 (три числа):** Знайти $\\text{НСК}(12, 15, 18)$:
> - $12 = 2^2 \\times 3$
> - $15 = 3 \\times 5$
> - $18 = 2 \\times 3^2$
> - $\\text{НСК}(12, 15, 18) = 2^2 \\times 3^2 \\times 5 = 4 \\times 9 \\times 5 = 180$.
"""

    gcd_lcm_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-gcd-lcm").first()
    if not gcd_lcm_topic:
        gcd_lcm_topic = Topic(
            subject_id=subject.id,
            name="Найбільший спільний дільник (НСД) та найменше спільне кратне (НСК)",
            slug="math-6-gcd-lcm",
            room_code="math-6-gcd-lcm",
            description="Спільні дільники, кратні чисел, взаємно прості числа, знаходження НСД та НСК для двох і трьох чисел.",
            theory_content=theory_gcd_lcm,
            sort_order=21
        )
        db.add(gcd_lcm_topic)
        db.commit()
        db.refresh(gcd_lcm_topic)
    else:
        gcd_lcm_topic.name = "Найбільший спільний дільник (НСД) та найменше спільне кратне (НСК)"
        gcd_lcm_topic.room_code = "math-6-gcd-lcm"
        gcd_lcm_topic.description = "Спільні дільники, кратні чисел, взаємно прості числа, знаходження НСД та НСК для двох і трьох чисел."
        gcd_lcm_topic.theory_content = theory_gcd_lcm
        gcd_lcm_topic.sort_order = 21
        db.commit()

    gcd_lcm_tasks_data = [
        # 1 - 3. Обрати спільні дільники для двох чисел (мультиопція)
        {
            "task_order": 1,
            "question": "Оберіть усі спільні дільники для чисел 18 і 24:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "2"},
                {"key": "B", "text": "3"},
                {"key": "C", "text": "4"},
                {"key": "D", "text": "6"},
                {"key": "E", "text": "9"}
            ], ensure_ascii=False),
            "hint": "Дільники 18: {1, 2, 3, 6, 9, 18}. Дільники 24: {1, 2, 3, 4, 6, 8, 12, 24}. Спільними дільниками серед варіантів є 2, 3 та 6."
        },
        {
            "task_order": 2,
            "question": "Оберіть усі спільні дільники для чисел 30 і 45:",
            "task_type": "multichoice",
            "correct_answer": "A, B, E",
            "options_json": json.dumps([
                {"key": "A", "text": "3"},
                {"key": "B", "text": "5"},
                {"key": "C", "text": "6"},
                {"key": "D", "text": "9"},
                {"key": "E", "text": "15"}
            ], ensure_ascii=False),
            "hint": "Дільники 30: {1, 2, 3, 5, 6, 10, 15, 30}. Дільники 45: {1, 3, 5, 9, 15, 45}. Спільними є 3, 5 та 15."
        },
        {
            "task_order": 3,
            "question": "Оберіть усі спільні дільники для чисел 48 і 72:",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "4"},
                {"key": "B", "text": "6"},
                {"key": "C", "text": "8"},
                {"key": "D", "text": "16"},
                {"key": "E", "text": "24"}
            ], ensure_ascii=False),
            "hint": "Спільні дільники чисел 48 і 72: 1, 2, 3, 4, 6, 8, 12, 24. Число 16 ділить 48, але не ділить 72."
        },

        # 4. Обрати спільні дільники для трьох чисел (мультиопція)
        {
            "task_order": 4,
            "question": "Оберіть усі спільні дільники для трьох чисел 24, 36 і 60:",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "2"},
                {"key": "B", "text": "3"},
                {"key": "C", "text": "4"},
                {"key": "D", "text": "8"},
                {"key": "E", "text": "12"}
            ], ensure_ascii=False),
            "hint": "Спільні дільники чисел 24, 36 і 60 — це числа, на які діляться всі три числа одночасно: 1, 2, 3, 4, 6, 12."
        },

        # 5 - 8. Обрати кратні до числа (мультиопція)
        {
            "task_order": 5,
            "question": "Оберіть усі числа, які є кратними до числа 6:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "18"},
                {"key": "B", "text": "24"},
                {"key": "C", "text": "32"},
                {"key": "D", "text": "42"},
                {"key": "E", "text": "56"}
            ], ensure_ascii=False),
            "hint": "Число є кратним до 6, якщо воно ділиться на 6 без остачі. 18 : 6 = 3, 24 : 6 = 4, 42 : 6 = 7."
        },
        {
            "task_order": 6,
            "question": "Оберіть усі числа, які є кратними до числа 8:",
            "task_type": "multichoice",
            "correct_answer": "A, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "16"},
                {"key": "B", "text": "28"},
                {"key": "C", "text": "40"},
                {"key": "D", "text": "56"},
                {"key": "E", "text": "68"}
            ], ensure_ascii=False),
            "hint": "Кратні числа 8 діляться на 8 націло: 16 (8·2), 40 (8·5), 56 (8·7)."
        },
        {
            "task_order": 7,
            "question": "Оберіть усі числа, які є кратними до числа 12:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "24"},
                {"key": "B", "text": "36"},
                {"key": "C", "text": "44"},
                {"key": "D", "text": "60"},
                {"key": "E", "text": "80"}
            ], ensure_ascii=False),
            "hint": "Числа 24 (12·2), 36 (12·3) та 60 (12·5) діляться на 12 без остачі."
        },
        {
            "task_order": 8,
            "question": "Оберіть усі числа, які є кратними до числа 15:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D, E",
            "options_json": json.dumps([
                {"key": "A", "text": "30"},
                {"key": "B", "text": "45"},
                {"key": "C", "text": "55"},
                {"key": "D", "text": "75"},
                {"key": "E", "text": "90"}
            ], ensure_ascii=False),
            "hint": "Кратні до 15 діляться на 15 без остачі: 30, 45, 75, 90. Число 55 на 15 не ділиться націло."
        },

        # 9 - 10. Знайди всі взаємно прості числа (для кожної пари НСД = 1)
        {
            "task_order": 9,
            "question": "Серед поданих пар чисел оберіть усі пари взаємно простих чисел (у яких НСД = 1):",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "14 і 15"},
                {"key": "B", "text": "8 і 9"},
                {"key": "C", "text": "12 і 18"},
                {"key": "D", "text": "21 і 25"},
                {"key": "E", "text": "15 і 35"}
            ], ensure_ascii=False),
            "hint": "Взаємно прості числа не мають спільних дільників, крім 1:\n- НСД(14, 15) = 1 (взаємно прості)\n- НСД(8, 9) = 1 (взаємно прості)\n- НСД(12, 18) = 6\n- НСД(21, 25) = 1 (взаємно прості)\n- НСД(15, 35) = 5"
        },
        {
            "task_order": 10,
            "question": "Серед поданих пар чисел оберіть усі пари взаємно простих чисел (у яких НСД = 1):",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "10 і 21"},
                {"key": "B", "text": "16 і 27"},
                {"key": "C", "text": "14 і 49"},
                {"key": "D", "text": "35 і 36"},
                {"key": "E", "text": "22 і 33"}
            ], ensure_ascii=False),
            "hint": "Перевіримо НСД для кожної пари:\n- НСД(10, 21) = 1 (взаємно прості)\n- НСД(16, 27) = 1 (взаємно прості)\n- НСД(14, 49) = 7\n- НСД(35, 36) = 1 (два послідовні числа завжди взаємно прості)\n- НСД(22, 33) = 11"
        },

        # 11. Знайди НСД двох чисел (зі схемами розкладання для всіх чисел)
        {
            "task_order": 11,
            "question": "Знайдіть найбільший спільний дільник (НСД) чисел 72 і 96.\nРозкладіть кожне число на прості множники за допомогою схеми та введіть спільні множники або значення НСД(72, 96):",
            "task_type": "prime_factorization",
            "correct_answer": "24 | 2, 2, 2, 3 | 2*2*2*3 | 24",
            "options_json": json.dumps({"numbers": [72, 96]}, ensure_ascii=False),
            "hint": "Розклади чисел:\n72 = 2 · 2 · 2 · 3 · 3\n96 = 2 · 2 · 2 · 2 · 2 · 3\nСпільні прості множники: 2, 2, 2, 3. НСД(72, 96) = 2 · 2 · 2 · 3 = 24."
        },

        # 12. Знайди НСД трьох чисел (зі схемами розкладання для всіх чисел)
        {
            "task_order": 12,
            "question": "Знайдіть найбільший спільний дільник (НСД) трьох чисел: 36, 54 і 72.\nРозкладіть кожне число на прості множники за допомогою схеми та введіть спільні множники або значення НСД(36, 54, 72):",
            "task_type": "prime_factorization",
            "correct_answer": "18 | 2, 3, 3 | 2*3*3 | 18",
            "options_json": json.dumps({"numbers": [36, 54, 72]}, ensure_ascii=False),
            "hint": "Розкладемо числа на прості множники:\n36 = 2 · 2 · 3 · 3\n54 = 2 · 3 · 3 · 3\n72 = 2 · 2 · 2 · 3 · 3\nСпільні прості множники для всіх трьох чисел: 2, 3, 3. Отже, НСД(36, 54, 72) = 2 · 3 · 3 = 18."
        },

        # 13. Знайди НСК двох чисел (зі схемами розкладання для всіх чисел)
        {
            "task_order": 13,
            "question": "Знайдіть найменше спільне кратне (НСК) двох чисел: 28 і 42.\nРозкладіть кожне число на прості множники за допомогою схеми та введіть множники або значення НСК(28, 42):",
            "task_type": "prime_factorization",
            "correct_answer": "84 | 2, 2, 3, 7 | 2*2*3*7 | 84",
            "options_json": json.dumps({"numbers": [28, 42]}, ensure_ascii=False),
            "hint": "Розклади:\n28 = 2 · 2 · 7\n42 = 2 · 3 · 7\nБеремо розклад 28 (2 · 2 · 7) і додаємо множник 3 з розкладу 42: НСК(28, 42) = 2 · 2 · 7 · 3 = 84."
        },

        # 14. Знайди НСК трьох чисел (зі схемами розкладання для всіх чисел)
        {
            "task_order": 14,
            "question": "Знайдіть найменше спільне кратне (НСК) трьох чисел: 12, 15 і 18.\nРозкладіть кожне число на прості множники за допомогою схеми та введіть множники або значення НСК(12, 15, 18):",
            "task_type": "prime_factorization",
            "correct_answer": "180 | 2, 2, 3, 3, 5 | 2*2*3*3*5 | 180",
            "options_json": json.dumps({"numbers": [12, 15, 18]}, ensure_ascii=False),
            "hint": "Розклади:\n12 = 2 · 2 · 3 = 2² · 3\n15 = 3 · 5\n18 = 2 · 3 · 3 = 2 · 3²\nБеремо кожен простий множник з найбільшим показником: 2² · 3² · 5 = 4 · 9 · 5 = 180. Отже, НСК(12, 15, 18) = 180."
        }
    ]

    upsert_topic_tasks(db, gcd_lcm_topic.id, gcd_lcm_tasks_data)

    # 6. 6th Grade Math Control Work (Підсумкова контрольна робота за 6 клас)
    theory_control_work = """### 📝 Підсумкова контрольна робота з математики (6 клас)

---

#### 1. Цілі числа та їх класифікація:
- **Множина цілих чисел ($\mathbb{Z}$)** складається з натуральних (додатних) чисел ($1, 2, 3...$), протилежних їм чисел ($-1, -2, -3...$) та числа $0$.
- **Дробові числа** (десяткові дроби $3.4, -2.8$ або звичайні дроби $\\frac{5}{9}$) **не є цілими числами**.

---

#### 2. Модуль числа:
- **Модуль числа $|a|$** — це відстань від початку відліку до точки $a$ на координатній прямій.
- $|a| = a$, якщо $a \\ge 0$; $|-a| = a$, якщо $a < 0$.
- **Приклад:** $|-15| = 15$, $|9| = 9$, $|0| = 0$.

---

#### 3. Координатна пряма:
- **Координатна пряма** — це пряма з вибраним на ній початком відліку $O(0)$, одиничним відрізком і вказаним додатним напрямком (стрілкою праворуч).
- **Координата точки** показує положення точки на прямій. Додатні числа розташовані праворуч від $0$, від'ємні — ліворуч.
- **Середина відрізка:** Якщо кінці відрізка мають координати $x_A$ та $x_B$, то координата середини $C$ обчислюється як півсума:
  $$x_C = \\frac{x_A + x_B}{2}$$

---

#### 4. Правила дій з цілими числами:
- **Додавання чисел з однаковими знаками:** додати їх модулі й поставити їх спільний знак:
  $$(-14) + (-5) = -(14 + 5) = -19$$
- **Додавання чисел з різними знаками:** від більшого модуля відняти менший і поставити знак доданка з більшим модулем:
  $$(-8) + 15 = +(15 - 8) = 7$$
- **Віднімання:** до зменшуваного додати число, протилежне від'ємнику:
  $$a - b = a + (-b) \\implies 6 - 19 = 6 + (-19) = -13$$
  $$(-11) - (-16) = (-11) + 16 = 5$$
- **Множення та ділення:**
  - Добуток/частка чисел з однаковими знаками є додатним ($+ \\cdot + = +$, $- \\cdot - = +$):
    $$(-6) \\cdot (-9) = 54$$
  - Добуток/частка чисел з різними знаками є від'ємним ($+ \\cdot - = -$, $- \\cdot + = -$):
    $$(-7) \\cdot 8 = -56, \\quad (-45) : 5 = -9$$

---

#### 5. Прямокутник на координатній площині:
- Кожна точка на площині задається парою координат $(x, y)$, де $x$ — абсциса (по горизонталі), $y$ — ордината (по вертикалі).
- Для прямокутника зі сторонами, паралельними осям, довжина сторони дорівнює модулю різниці відповідних координат:
  $$a = |x_2 - x_1|, \\quad b = |y_2 - y_1|$$
- **Периметр:** $P = 2 \\cdot (a + b)$
- **Площа:** $S = a \\cdot b$
"""

    control_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-control-1").first()
    if not control_topic:
        control_topic = Topic(
            subject_id=subject.id,
            name="Контрольна робота. Раціональні числа, координатна пряма та площина",
            slug="math-6-control-1",
            room_code="math-6-control-1",
            description="Підсумкова контрольна робота за 6 клас: вибір цілих чисел, робота з координатною прямою (позначення точок, визначення координат, середина відрізка), дії з цілими числами та модулем, побудова прямокутника на координатній площині (периметр і площа).",
            theory_content=theory_control_work,
            sort_order=21
        )
        db.add(control_topic)
        db.commit()
        db.refresh(control_topic)
    else:
        control_topic.name = "Контрольна робота. Раціональні числа, координатна пряма та площина"
        control_topic.room_code = "math-6-control-1"
        control_topic.description = "Підсумкова контрольна робота за 6 клас: вибір цілих чисел, робота з координатною прямою (позначення точок, визначення координат, середина відрізка), дії з цілими числами та модулем, побудова прямокутника на координатній площині (периметр і площа)."
        control_topic.theory_content = theory_control_work
        control_topic.sort_order = 21
        db.commit()

    control_tasks_data = [
        # 1. Choose integers (multichoice with 10 options)
        {
            "task_order": 1,
            "question": "Виберіть усі цілі числа серед наведених 10 варіантів (можна обрати декілька):",
            "task_type": "multichoice",
            "correct_answer": "A, C, D, F, H, J",
            "options_json": json.dumps([
                {"key": "A", "text": "-7"},
                {"key": "B", "text": "3.4"},
                {"key": "C", "text": "0"},
                {"key": "D", "text": "-15"},
                {"key": "E", "text": "5/9"},
                {"key": "F", "text": "18"},
                {"key": "G", "text": "-2.8"},
                {"key": "H", "text": "-40"},
                {"key": "I", "text": "6.12"},
                {"key": "J", "text": "9"}
            ], ensure_ascii=False),
            "hint": "Цілі числа — це натуральні числа (додатні), протилежні їм від'ємні числа та число 0. Дробові числа (3.4, 5/9, -2.8, 6.12) не є цілими."
        },
        # 2-4. Indicate coordinate on number line (3 tasks)
        {
            "task_order": 2,
            "question": "Позначте на координатній прямій точку A з координатою -4. Натисніть на відповідну точку на прямій та підтвердіть вибір:",
            "task_type": "number_line_point",
            "correct_answer": "-4",
            "options_json": json.dumps({"target_point": "A", "target_coord": -4}, ensure_ascii=False),
            "hint": "Знайдіть позначку -4 (ліворуч від 0 на 4 одиничних відрізки) та натисніть на неї."
        },
        {
            "task_order": 3,
            "question": "Позначте на координатній прямій точку B з координатою 3. Натисніть на відповідну точку на прямій та підтвердіть вибір:",
            "task_type": "number_line_point",
            "correct_answer": "3",
            "options_json": json.dumps({"target_point": "B", "target_coord": 3}, ensure_ascii=False),
            "hint": "Знайдіть позначку +3 (праворуч від 0 на 3 одиничних відрізки) та натисніть на неї."
        },
        {
            "task_order": 4,
            "question": "Позначте на координатній прямій точку C з координатою -6. Натисніть на відповідну точку на прямій та підтвердіть вибір:",
            "task_type": "number_line_point",
            "correct_answer": "-6",
            "options_json": json.dumps({"target_point": "C", "target_coord": -6}, ensure_ascii=False),
            "hint": "Знайдіть позначку -6 (ліворуч від 0 на 6 одиничних відрізків) та натисніть на неї."
        },
        # 5-7. What is the coordinate of point (3 tasks)
        {
            "task_order": 5,
            "question": "Яка координата точки K, позначеної на координатній прямій? Введіть її числове значення:",
            "task_type": "number_line_read",
            "correct_answer": "-5",
            "options_json": json.dumps({"point_name": "K", "point_coord": -5}, ensure_ascii=False),
            "hint": "Точка K розташована ліворуч від початку відліку 0 на 5 одиниць, отже її координата дорівнює -5."
        },
        {
            "task_order": 6,
            "question": "Яка координата точки M, позначеної на координатній прямій? Введіть її числове значення:",
            "task_type": "number_line_read",
            "correct_answer": "4",
            "options_json": json.dumps({"point_name": "M", "point_coord": 4}, ensure_ascii=False),
            "hint": "Точка M розташована праворуч від початку відліку 0 на 4 одиниці, отже її координата дорівнює 4."
        },
        {
            "task_order": 7,
            "question": "Яка координата точки P, позначеної на координатній прямій? Введіть її числове значення:",
            "task_type": "number_line_read",
            "correct_answer": "-2",
            "options_json": json.dumps({"point_name": "P", "point_coord": -2}, ensure_ascii=False),
            "hint": "Точка P розташована ліворуч від початку відліку 0 на 2 одиниці, отже її координата дорівнює -2."
        },
        # 8. Midpoint of segment on number line
        {
            "task_order": 8,
            "question": "Знайдіть координату середини відрізка AB на координатній прямій, якщо A(-7) і B(3). Введіть координату середини:",
            "task_type": "number_line_midpoint",
            "correct_answer": "-2",
            "options_json": json.dumps({"pointA": {"name": "A", "coord": -7}, "pointB": {"name": "B", "coord": 3}}, ensure_ascii=False),
            "hint": "Координата середини відрізка дорівнює півсумі координат його кінців: (-7 + 3) / 2 = -4 / 2 = -2."
        },
        # 9-16. 8 arithmetic tasks with integers (-10..10 / addition-subtraction -20..20, one module)
        {
            "task_order": 9,
            "question": "Обчисліть: (-14) + (-5) = ?",
            "task_type": "input_number",
            "correct_answer": "-19",
            "options_json": None,
            "hint": "Щоб додати два від'ємних числа, додайте їх модулі та поставте знак мінус: -(14 + 5) = -19."
        },
        {
            "task_order": 10,
            "question": "Обчисліть: (-8) + 15 = ?",
            "task_type": "input_number",
            "correct_answer": "7",
            "options_json": None,
            "hint": "Додавання чисел з різними знаками: від більшого модуля віднімаємо менший: +(15 - 8) = 7."
        },
        {
            "task_order": 11,
            "question": "Обчисліть: 6 - 19 = ?",
            "task_type": "input_number",
            "correct_answer": "-13",
            "options_json": None,
            "hint": "6 - 19 = 6 + (-19) = -(19 - 6) = -13."
        },
        {
            "task_order": 12,
            "question": "Обчисліть: (-11) - (-16) = ?",
            "task_type": "input_number",
            "correct_answer": "5",
            "options_json": None,
            "hint": "Віднімання замінюємо додаванням протилежного: (-11) + 16 = 16 - 11 = 5."
        },
        {
            "task_order": 13,
            "question": "Обчисліть: (-7) · 8 = ?",
            "task_type": "input_number",
            "correct_answer": "-56",
            "options_json": None,
            "hint": "Добуток чисел з різними знаками є від'ємним: -(7 · 8) = -56."
        },
        {
            "task_order": 14,
            "question": "Обчисліть: (-6) · (-9) = ?",
            "task_type": "input_number",
            "correct_answer": "54",
            "options_json": None,
            "hint": "Добуток двох від'ємних чисел є додатним: + (6 · 9) = 54."
        },
        {
            "task_order": 15,
            "question": "Обчисліть: (-45) : 5 = ?",
            "task_type": "input_number",
            "correct_answer": "-9",
            "options_json": None,
            "hint": "Частка чисел з різними знаками є від'ємною: -(45 : 5) = -9."
        },
        {
            "task_order": 16,
            "question": "Обчисліть значення виразу з модулем: |-15| + |-9| = ?",
            "task_type": "input_number",
            "correct_answer": "24",
            "options_json": None,
            "hint": "Модуль від'ємного числа є числом додатним: |-15| = 15, |-9| = 9. 15 + 9 = 24."
        },
        # 17. Rectangle on coordinate plane, plot points, enter perimeter and area
        {
            "task_order": 17,
            "question": "Побудуйте на координатній площині прямокутник ABCD за координатами його вершин: A(-3, -2), B(3, -2), C(3, 2), D(-3, 2). Поставте 4 точки на координатній площині, після чого обчисліть і введіть периметр (P) та площу (S) прямокутника:",
            "task_type": "coordinate_plane_rect",
            "correct_answer": "P=20, S=24|P=20; S=24|20, 24|20; 24|P:20, S:24|P=20 S=24|20 24",
            "options_json": json.dumps({
                "vertices": [
                    {"name": "A", "x": -3, "y": -2},
                    {"name": "B", "x": 3, "y": -2},
                    {"name": "C", "x": 3, "y": 2},
                    {"name": "D", "x": -3, "y": 2}
                ],
                "expected_perimeter": 20,
                "expected_area": 24
            }, ensure_ascii=False),
            "hint": "Довжини сторін прямокутника: ширина AB = 3 - (-3) = 6, висота BC = 2 - (-2) = 4. Периметр P = 2 · (6 + 4) = 20, площа S = 6 · 4 = 24."
        }
    ]

    upsert_topic_tasks(db, control_topic.id, control_tasks_data)

    # 7. 6th Grade Math Control Work 2 (Контрольна робота №2 з математики для 6 класу)
    theory_control_work_2 = """### 📝 Контрольна робота №2 з математики (6 клас)

---

#### 1. Арифметичні дії з цілими числами:
- **Додавання з однаковими знаками:** додаємо модулі і зберігаємо спільний знак.
  $$(-11) + (-7) = -(11 + 7) = -18$$
- **Додавання з різними знаками:** від більшого модуля віднімаємо менший і ставимо знак доданка з більшим модулем.
  $$(-14) + 9 = -(14 - 9) = -5, \\quad (-6) + 15 = +(15 - 6) = 9$$
- **Віднімання:** додаємо число, протилежне від'ємнику ($a - b = a + (-b)$).
  $$7 - 18 = 7 + (-18) = -11, \\quad (-9) - (-14) = (-9) + 14 = 5$$
- **Множення та ділення:**
  - Однаковий знак ($+ \\cdot +$, $- \\cdot -$, $- : -$): результат **додатний**.
    $$(-9) \\cdot (-4) = 36, \\quad (-45) : (-9) = 5$$
  - Різні знаки ($+ \\cdot -$, $- \\cdot +$, $+ : -$, $- : +$): результат **від'ємний**.
    $$(-6) \\cdot 7 = -42, \\quad 42 : (-6) = -7$$

---

#### 2. Рівняння з модулем виду $|ax + b| = c$:
Модуль числа — це відстань на координатній прямій, тому якщо $c > 0$, рівняння розпадається на два лінійних рівняння:
$$ax + b = c \\quad \\text{або} \\quad ax + b = -c$$

**Приклад розв'язання:**
Розв'язати рівняння: $|2x - 4| = 8$
1) Перший випадок:
   $$2x - 4 = 8 \\implies 2x = 8 + 4 \\implies 2x = 12 \\implies x = 6$$
2) Другий випадок:
   $$2x - 4 = -8 \\implies 2x = -8 + 4 \\implies 2x = -4 \\implies x = -2$$
**Відповідь:** $6; -2$ (або $-2; 6$).

---

#### 3. Рівняння, в яких добуток дорівнює нулю виду $(ax + b)(cx + d) = 0$:
Добуток двох або кількох множників дорівнює нулю тоді і тільки тоді, коли **хоча б один із множників дорівнює нулю**:
$$ax + b = 0 \\quad \\text{або} \\quad cx + d = 0$$

**Приклад розв'язання:**
Розв'язати рівняння: $(x - 5)(3x + 9) = 0$
1) Перший множник дорівнює нулю:
   $$x - 5 = 0 \\implies x = 5$$
2) Другий множник дорівнює нулю:
   $$3x + 9 = 0 \\implies 3x = -9 \\implies x = -3$$
**Відповідь:** $5; -3$ (або $-3; 5$).

---

#### 4. Практичні задачі з від'ємними числами (температура, баланс рахунку):
- Зниження температури або витрати грошей позначаються зі знаком «мінус» (віднімання).
- Підвищення температури або поповнення рахунку позначаються зі знаком «плюс» (додавання).
"""

    control_topic_2 = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-control-2").first()
    if not control_topic_2:
        control_topic_2 = Topic(
            subject_id=subject.id,
            name="Контрольна робота №2. Раціональні числа та рівняння",
            slug="math-6-control-2",
            room_code="math-6-control-2",
            description="Контрольна робота №2 для 6 класу: 20 завдань на додавання, віднімання, множення та ділення цілих чисел, рівняння з модулем, рівняння де добуток дорівнює 0, та практична задача з від'ємними числами.",
            theory_content=theory_control_work_2,
            sort_order=22
        )
        db.add(control_topic_2)
        db.commit()
        db.refresh(control_topic_2)
    else:
        control_topic_2.name = "Контрольна робота №2. Раціональні числа та рівняння"
        control_topic_2.room_code = "math-6-control-2"
        control_topic_2.description = "Контрольна робота №2 для 6 класу: 20 завдань на додавання, віднімання, множення та ділення цілих чисел, рівняння з модулем, рівняння де добуток дорівнює 0, та практична задача з від'ємними числами."
        control_topic_2.theory_content = theory_control_work_2
        control_topic_2.sort_order = 22
        db.commit()

    control_2_tasks_data = [
        # Tasks 1-20: Simple arithmetic operations on integers (-10..10 / addition-subtraction -20..20)
        {
            "task_order": 1,
            "question": "Обчисліть: (-11) + (-7) = ?",
            "task_type": "input_number",
            "correct_answer": "-18",
            "options_json": None,
            "hint": "Щоб додати два від'ємних числа, додайте їх модулі і поставте знак мінус: -(11 + 7) = -18."
        },
        {
            "task_order": 2,
            "question": "Обчисліть: (-14) + 9 = ?",
            "task_type": "input_number",
            "correct_answer": "-5",
            "options_json": None,
            "hint": "Додавання чисел з різними знаками: від більшого модуля віднімаємо менший: -(14 - 9) = -5."
        },
        {
            "task_order": 3,
            "question": "Обчисліть: 8 + (-19) = ?",
            "task_type": "input_number",
            "correct_answer": "-11",
            "options_json": None,
            "hint": "8 + (-19) = -(19 - 8) = -11."
        },
        {
            "task_order": 4,
            "question": "Обчисліть: (-6) + 15 = ?",
            "task_type": "input_number",
            "correct_answer": "9",
            "options_json": None,
            "hint": "(-6) + 15 = +(15 - 6) = 9."
        },
        {
            "task_order": 5,
            "question": "Обчисліть: (-12) + (-8) = ?",
            "task_type": "input_number",
            "correct_answer": "-20",
            "options_json": None,
            "hint": "-(12 + 8) = -20."
        },
        {
            "task_order": 6,
            "question": "Обчисліть: 13 + (-6) = ?",
            "task_type": "input_number",
            "correct_answer": "7",
            "options_json": None,
            "hint": "13 + (-6) = 13 - 6 = 7."
        },
        {
            "task_order": 7,
            "question": "Обчисліть: 7 - 18 = ?",
            "task_type": "input_number",
            "correct_answer": "-11",
            "options_json": None,
            "hint": "7 - 18 = 7 + (-18) = -(18 - 7) = -11."
        },
        {
            "task_order": 8,
            "question": "Обчисліть: (-9) - (-14) = ?",
            "task_type": "input_number",
            "correct_answer": "5",
            "options_json": None,
            "hint": "Віднімання замінюємо додаванням протилежного: (-9) + 14 = 14 - 9 = 5."
        },
        {
            "task_order": 9,
            "question": "Обчисліть: (-13) - 6 = ?",
            "task_type": "input_number",
            "correct_answer": "-19",
            "options_json": None,
            "hint": "(-13) - 6 = (-13) + (-6) = -19."
        },
        {
            "task_order": 10,
            "question": "Обчисліть: 5 - (-12) = ?",
            "task_type": "input_number",
            "correct_answer": "17",
            "options_json": None,
            "hint": "5 - (-12) = 5 + 12 = 17."
        },
        {
            "task_order": 11,
            "question": "Обчисліть: (-15) - (-8) = ?",
            "task_type": "input_number",
            "correct_answer": "-7",
            "options_json": None,
            "hint": "(-15) - (-8) = (-15) + 8 = -(15 - 8) = -7."
        },
        {
            "task_order": 12,
            "question": "Обчисліть: (-4) - 16 = ?",
            "task_type": "input_number",
            "correct_answer": "-20",
            "options_json": None,
            "hint": "(-4) - 16 = (-4) + (-16) = -20."
        },
        {
            "task_order": 13,
            "question": "Обчисліть: (-6) · 7 = ?",
            "task_type": "input_number",
            "correct_answer": "-42",
            "options_json": None,
            "hint": "Добуток чисел з різними знаками є від'ємним: -(6 · 7) = -42."
        },
        {
            "task_order": 14,
            "question": "Обчисліть: 8 · (-5) = ?",
            "task_type": "input_number",
            "correct_answer": "-40",
            "options_json": None,
            "hint": "Добуток чисел з різними знаками є від'ємним: -(8 · 5) = -40."
        },
        {
            "task_order": 15,
            "question": "Обчисліть: (-9) · (-4) = ?",
            "task_type": "input_number",
            "correct_answer": "36",
            "options_json": None,
            "hint": "Добуток двох від'ємних чисел є додатним: +(9 · 4) = 36."
        },
        {
            "task_order": 16,
            "question": "Обчисліть: (-7) · (-8) = ?",
            "task_type": "input_number",
            "correct_answer": "56",
            "options_json": None,
            "hint": "Добуток двох від'ємних чисел є додатним: +(7 · 8) = 56."
        },
        {
            "task_order": 17,
            "question": "Обчисліть: (-32) : 8 = ?",
            "task_type": "input_number",
            "correct_answer": "-4",
            "options_json": None,
            "hint": "Частка чисел з різними знаками є від'ємною: -(32 : 8) = -4."
        },
        {
            "task_order": 18,
            "question": "Обчисліть: (-45) : (-9) = ?",
            "task_type": "input_number",
            "correct_answer": "5",
            "options_json": None,
            "hint": "Частка двох від'ємних чисел є додатним числом: +(45 : 9) = 5."
        },
        {
            "task_order": 19,
            "question": "Обчисліть: 42 : (-6) = ?",
            "task_type": "input_number",
            "correct_answer": "-7",
            "options_json": None,
            "hint": "Частка чисел з різними знаками є від'ємною: -(42 : 6) = -7."
        },
        {
            "task_order": 20,
            "question": "Обчисліть: (-56) : 7 = ?",
            "task_type": "input_number",
            "correct_answer": "-8",
            "options_json": None,
            "hint": "Частка чисел з різними знаками є від'ємною: -(56 : 7) = -8."
        },
        # Task 21: Equation with module |3x - 3| = 9
        {
            "task_order": 21,
            "question": "📘 Приклад: |2x - 4| = 8 розпадається на 2x - 4 = 8 (x = 6) або 2x - 4 = -8 (x = -2), відповідь записується: 6; -2.\n\nРозв'яжіть рівняння з модулем:\n|3x - 3| = 9\nЯкщо рівняння має два розв'язки, запишіть їх через крапку з комою (наприклад: -10;-20):",
            "task_type": "input_number",
            "correct_answer": "4; -2|-2; 4|4;-2|-2;4|4, -2|-2, 4|x=4; x=-2|x=-2; x=4|x=4;x=-2|x=-2;x=4",
            "options_json": None,
            "hint": "Рівняння |3x - 3| = 9 розпадається на два випадки: 1) 3x - 3 = 9 => 3x = 12 => x = 4; 2) 3x - 3 = -9 => 3x = -6 => x = -2. Відповідь: 4; -2 (або -2; 4)."
        },
        # Task 22: Equation where product is zero (x + 3) * (2x + 6) = 0
        {
            "task_order": 22,
            "question": "📘 Приклад: (x - 5) · (3x + 9) = 0 розпадається на x - 5 = 0 (x = 5) або 3x + 9 = 0 (x = -3), відповідь записується: 5; -3.\n\nРозв'яжіть рівняння:\n(x + 3) · (2x + 6) = 0\nЗапишіть знайдені розв'язки (якщо два розв'язки — через крапку з комою):",
            "task_type": "input_number",
            "correct_answer": "-3|-3; -3|-3;-3|x=-3|x1=-3; x2=-3|-3, -3|x=-3; x=-3|x=-3;x=-3",
            "options_json": None,
            "hint": "Добуток дорівнює 0, коли хоча б один із множників дорівнює 0: 1) x + 3 = 0 => x = -3; 2) 2x + 6 = 0 => 2x = -6 => x = -3. Обидва множники дають розв'язок x = -3."
        },
        # Task 23: Practical problem with negative numbers
        {
            "task_order": 23,
            "question": "О 18:00 термометр показував температуру повітря +2 °C. До опівночі температура впала на 9 °C, а до ранку знизилася ще на 3 °C. Яку температуру показував термометр уранці? (У відповідь запишіть лише число у °C, наприклад: -10)",
            "task_type": "input_number",
            "correct_answer": "-10|-10°C|-10 C|-10 град|-10 градусів|-10°",
            "options_json": None,
            "hint": "Обчислюємо послідовно: початкова температура 2 °C, впала на 9 °C: 2 - 9 = -7 °C. Знизилася ще на 3 °C: -7 - 3 = -10 °C."
        }
    ]

    upsert_topic_tasks(db, control_topic_2.id, control_2_tasks_data)

    # =========================================================================
    # 6th Grade Math: Fractions Topic 1 (Звичайні дроби. Самостійна робота номер 1)
    # =========================================================================
    theory_fractions_sr1 = """### 📖 Теоретичний матеріал: Звичайні дроби (Самостійна робота №1)

#### 1. Число у від'ємному степені:
Для будь-якого додатного числа $a$:
$$a^{-1} = \\frac{1}{a}$$
> **Приклади:**
> - $5^{-1} = \\frac{1}{5}$
> - $2^{-1} = \\frac{1}{2}$
> - $7^{-1} = \\frac{1}{7}$

---

#### 2. Порівняння дробів з однаковими знаменниками:
Із двох дробів з однаковими знаменниками **більший той дріб, чисельник якого більший**.
> **Приклад:** $\\frac{5}{7} > \\frac{3}{7}$, бо $5 > 3$.

---

#### 3. Порівняння дробів з однаковими чисельниками:
Із двох дробів з однаковими чисельниками **більший той дріб, знаменник якого менший** (бо ціле поділили на меншу кількість частин).
> **Приклад:** $\\frac{3}{4} > \\frac{3}{8}$, бо $4 < 8$.

---

#### 4. Правильні та неправильні дроби:
- **Правильний дріб:** чисельник строго менший за знаменник ($a < b$). Дріб менший за 1.  
  *(Приклади: $\\frac{2}{3}, \\frac{4}{9}, \\frac{1}{6}$)*
- **Неправильний дріб:** чисельник більший за знаменник або дорівнює йому ($a \\ge b$). Дріб $\\ge 1$.  
  *(Приклади: $\\frac{7}{3}, \\frac{5}{5}, \\frac{12}{7}$)*
"""

    fractions_sr1_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fractions-sr1").first()
    if not fractions_sr1_topic:
        fractions_sr1_topic = Topic(
            subject_id=subject.id,
            name="Звичайні дроби. Самостійна робота номер 1",
            slug="math-6-fractions-sr1",
            room_code="math-6-fractions-sr1",
            description="Самостійна робота №1: число у від'ємному степені у вигляді дробу, порівняння дробів з однаковими знаменниками та чисельниками, вибір правильних та неправильних дробів.",
            theory_content=theory_fractions_sr1,
            sort_order=24
        )
        db.add(fractions_sr1_topic)
        db.commit()
        db.refresh(fractions_sr1_topic)
    else:
        fractions_sr1_topic.room_code = "math-6-fractions-sr1"
        fractions_sr1_topic.name = "Звичайні дроби. Самостійна робота номер 1"
        fractions_sr1_topic.description = "Самостійна робота №1: число у від'ємному степені у вигляді дробу, порівняння дробів з однаковими знаменниками та чисельниками, вибір правильних та неправильних дробів."
        fractions_sr1_topic.theory_content = theory_fractions_sr1
        fractions_sr1_topic.sort_order = 24
        db.commit()

    fractions_sr1_tasks_data = [
        # Tasks 1-5: Number to power -1 as fraction
        {
            "task_order": 1,
            "question": "Запишіть число у вигляді звичайного дробу:\n5^{-1}",
            "task_type": "fraction_input",
            "correct_answer": "1/5|1 / 5|0.2",
            "options_json": None,
            "hint": "Число у степені -1 дорівнює дробу: a^{-1} = 1/a. Тобто 5^{-1} = 1/5."
        },
        {
            "task_order": 2,
            "question": "Запишіть число у вигляді звичайного дробу:\n2^{-1}",
            "task_type": "fraction_input",
            "correct_answer": "1/2|1 / 2|0.5",
            "options_json": None,
            "hint": "За правилом: a^{-1} = 1/a. Тобто 2^{-1} = 1/2."
        },
        {
            "task_order": 3,
            "question": "Запишіть число у вигляді звичайного дробу:\n7^{-1}",
            "task_type": "fraction_input",
            "correct_answer": "1/7|1 / 7",
            "options_json": None,
            "hint": "За правилом: a^{-1} = 1/a. Тобто 7^{-1} = 1/7."
        },
        {
            "task_order": 4,
            "question": "Запишіть число у вигляді звичайного дробу:\n9^{-1}",
            "task_type": "fraction_input",
            "correct_answer": "1/9|1 / 9",
            "options_json": None,
            "hint": "За правилом: a^{-1} = 1/a. Тобто 9^{-1} = 1/9."
        },
        {
            "task_order": 5,
            "question": "Запишіть число у вигляді звичайного дробу:\n4^{-1}",
            "task_type": "fraction_input",
            "correct_answer": "1/4|1 / 4|0.25",
            "options_json": None,
            "hint": "За правилом: a^{-1} = 1/a. Тобто 4^{-1} = 1/4."
        },

        # Tasks 6-10: Compare fractions with same denominator
        {
            "task_order": 6,
            "question": "Порівняйте дроби:\n\\frac{3}{7} і \\frac{5}{7}",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Із двох дробів з однаковими знаменниками більший той, чисельник якого більший. Оскільки 3 < 5, то 3/7 < 5/7."
        },
        {
            "task_order": 7,
            "question": "Порівняйте дроби:\n\\frac{8}{9} і \\frac{4}{9}",
            "task_type": "choice",
            "correct_answer": "B",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Знаменники однакові (9). Оскільки 8 > 4, то 8/9 > 4/9."
        },
        {
            "task_order": 8,
            "question": "Порівняйте дроби:\n\\frac{6}{11} і \\frac{6}{11}",
            "task_type": "choice",
            "correct_answer": "C",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Чисельники і знаменники однакові, отже дроби рівні (=)."
        },
        {
            "task_order": 9,
            "question": "Порівняйте дроби:\n\\frac{2}{15} і \\frac{7}{15}",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Оскільки знаменники однакові, а 2 < 7, маємо 2/15 < 7/15."
        },
        {
            "task_order": 10,
            "question": "Порівняйте дроби:\n\\frac{12}{13} і \\frac{10}{13}",
            "task_type": "choice",
            "correct_answer": "B",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Оскільки знаменники однакові, а 12 > 10, маємо 12/13 > 10/13."
        },

        # Tasks 11-15: Compare fractions with same numerator
        {
            "task_order": 11,
            "question": "Порівняйте дроби:\n\\frac{4}{9} і \\frac{4}{5}",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Із двох дробів з однаковими чисельниками більший той, знаменник якого менший. Оскільки 9 > 5, то 4/9 < 4/5."
        },
        {
            "task_order": 12,
            "question": "Порівняйте дроби:\n\\frac{3}{4} і \\frac{3}{8}",
            "task_type": "choice",
            "correct_answer": "B",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Чисельники однакові (3). Менший знаменник (4 < 8) дає більший дріб, отже 3/4 > 3/8."
        },
        {
            "task_order": 13,
            "question": "Порівняйте дроби:\n\\frac{5}{12} і \\frac{5}{7}",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Знаменник 12 більший за 7, тому 5/12 < 5/7."
        },
        {
            "task_order": 14,
            "question": "Порівняйте дроби:\n\\frac{7}{10} і \\frac{7}{10}",
            "task_type": "choice",
            "correct_answer": "C",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Дроби повністю збігаються, отже 7/10 = 7/10."
        },
        {
            "task_order": 15,
            "question": "Порівняйте дроби:\n\\frac{1}{3} і \\frac{1}{6}",
            "task_type": "choice",
            "correct_answer": "B",
            "options_json": json.dumps([
                {"key": "A", "text": "<"},
                {"key": "B", "text": ">"},
                {"key": "C", "text": "="}
            ], ensure_ascii=False),
            "hint": "Чисельники однакові (1). Оскільки 3 < 6, третина більша за одну шосту: 1/3 > 1/6."
        },

        # Tasks 16-20: Select all proper fractions (multichoice)
        {
            "task_order": 16,
            "question": "Оберіть усі правильні дроби (у яких чисельник менший за знаменник):",
            "task_type": "multichoice",
            "correct_answer": "A, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{3}{7}"},
                {"key": "B", "text": "\\frac{8}{5}"},
                {"key": "C", "text": "\\frac{4}{9}"},
                {"key": "D", "text": "\\frac{11}{11}"},
                {"key": "E", "text": "\\frac{1}{6}"}
            ], ensure_ascii=False),
            "hint": "Правильним називається дріб, у якого чисельник строго менший за знаменник (a < b). Тут це: 3/7, 4/9, 1/6."
        },
        {
            "task_order": 17,
            "question": "Оберіть усі правильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{9}{4}"},
                {"key": "B", "text": "\\frac{2}{5}"},
                {"key": "C", "text": "\\frac{7}{8}"},
                {"key": "D", "text": "\\frac{15}{12}"},
                {"key": "E", "text": "\\frac{5}{6}"}
            ], ensure_ascii=False),
            "hint": "Правильні дроби: 2/5 (2<5), 7/8 (7<8), 5/6 (5<6)."
        },
        {
            "task_order": 18,
            "question": "Оберіть усі правильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "A, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{1}{2}"},
                {"key": "B", "text": "\\frac{6}{6}"},
                {"key": "C", "text": "\\frac{3}{10}"},
                {"key": "D", "text": "\\frac{14}{13}"},
                {"key": "E", "text": "\\frac{5}{9}"}
            ], ensure_ascii=False),
            "hint": "Правильні дроби (чисельник < знаменник): 1/2, 3/10, 5/9. (Дріб 6/6 — неправильний, дорівнює 1)."
        },
        {
            "task_order": 19,
            "question": "Оберіть усі правильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{10}{3}"},
                {"key": "B", "text": "\\frac{4}{7}"},
                {"key": "C", "text": "\\frac{8}{15}"},
                {"key": "D", "text": "\\frac{7}{7}"},
                {"key": "E", "text": "\\frac{11}{12}"}
            ], ensure_ascii=False),
            "hint": "Правильні дроби: 4/7, 8/15, 11/12."
        },
        {
            "task_order": 20,
            "question": "Оберіть усі правильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "A, B, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{2}{3}"},
                {"key": "B", "text": "\\frac{5}{8}"},
                {"key": "C", "text": "\\frac{13}{13}"},
                {"key": "D", "text": "\\frac{7}{4}"},
                {"key": "E", "text": "\\frac{9}{10}"}
            ], ensure_ascii=False),
            "hint": "Правильні дроби: 2/3, 5/8, 9/10."
        },

        # Tasks 21-25: Select all improper fractions (multichoice)
        {
            "task_order": 21,
            "question": "Оберіть усі неправильні дроби (у яких чисельник більший за знаменник або дорівнює йому):",
            "task_type": "multichoice",
            "correct_answer": "A, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{7}{3}"},
                {"key": "B", "text": "\\frac{2}{9}"},
                {"key": "C", "text": "\\frac{5}{5}"},
                {"key": "D", "text": "\\frac{12}{7}"},
                {"key": "E", "text": "\\frac{3}{8}"}
            ], ensure_ascii=False),
            "hint": "Неправильним є дріб, де чисельник >= знаменнику. Тут це: 7/3 (7>3), 5/5 (5=5), 12/7 (12>7)."
        },
        {
            "task_order": 22,
            "question": "Оберіть усі неправильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{4}{5}"},
                {"key": "B", "text": "\\frac{9}{4}"},
                {"key": "C", "text": "\\frac{8}{8}"},
                {"key": "D", "text": "\\frac{1}{6}"},
                {"key": "E", "text": "\\frac{15}{11}"}
            ], ensure_ascii=False),
            "hint": "Неправильні дроби: 9/4 (9>4), 8/8 (8=8), 15/11 (15>11)."
        },
        {
            "task_order": 23,
            "question": "Оберіть усі неправильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "A, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{11}{2}"},
                {"key": "B", "text": "\\frac{3}{14}"},
                {"key": "C", "text": "\\frac{6}{6}"},
                {"key": "D", "text": "\\frac{13}{9}"},
                {"key": "E", "text": "\\frac{5}{7}"}
            ], ensure_ascii=False),
            "hint": "Неправильні дроби: 11/2, 6/6, 13/9."
        },
        {
            "task_order": 24,
            "question": "Оберіть усі неправильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{5}{9}"},
                {"key": "B", "text": "\\frac{10}{7}"},
                {"key": "C", "text": "\\frac{4}{4}"},
                {"key": "D", "text": "\\frac{18}{13}"},
                {"key": "E", "text": "\\frac{2}{11}"}
            ], ensure_ascii=False),
            "hint": "Неправильні дроби: 10/7, 4/4, 18/13."
        },
        {
            "task_order": 25,
            "question": "Оберіть усі неправильні дроби:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{8}{3}"},
                {"key": "B", "text": "\\frac{7}{7}"},
                {"key": "C", "text": "\\frac{4}{9}"},
                {"key": "D", "text": "\\frac{14}{5}"},
                {"key": "E", "text": "\\frac{1}{8}"}
            ], ensure_ascii=False),
            "hint": "Неправильні дроби: 8/3, 7/7, 14/5."
        }
    ]
    upsert_topic_tasks(db, fractions_sr1_topic.id, fractions_sr1_tasks_data)

    # =========================================================================
    # 6th Grade Math: Fractions Topic 2 (Звичайні дроби. Самостійна робота номер 2)
    # =========================================================================
    theory_fractions_sr2 = """### 📖 Теоретичний матеріал: Звичайні дроби (Самостійна робота №2)

#### 1. Дроби, що дорівнюють цілим числам:
Якщо чисельник ділиться на знаменник без остачі, такий дріб дорівнює цілому числу:
- Дорівнюють **1**: $\\frac{5}{5} = 1, \\frac{8}{8} = 1, \\frac{12}{12} = 1$
- Дорівнюють **2**: $\\frac{6}{3} = 2, \\frac{4}{2} = 2, \\frac{10}{5} = 2$
- Дорівнюють **3**: $\\frac{9}{3} = 3, \\frac{15}{5} = 3, \\frac{12}{4} = 3$
- Дорівнюють **4**: $\\frac{8}{2} = 4, \\frac{12}{3} = 4, \\frac{16}{4} = 4$

---

#### 2. Перетворення неправильного дробу у мішане число:
Щоб виділити цілу частину з неправильного дробу $\\frac{a}{b}$:
1. Поділити чисельник $a$ на знаменник $b$ з остачею.
2. Неповна частка стає **цілою частиною**.
3. Остача стає **чисельником** дробової частини.
4. Знаменник залишається **без змін**.

> **Приклад:** $\\frac{17}{5} = ?$  
> $17 : 5 = 3$ (остача $2$) $\\implies \\mathbf{3\\frac{2}{5}}$ (записуємо: `3 2/5`).
"""

    fractions_sr2_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fractions-sr2").first()
    if not fractions_sr2_topic:
        fractions_sr2_topic = Topic(
            subject_id=subject.id,
            name="Звичайні дроби. Самостійна робота номер 2",
            slug="math-6-fractions-sr2",
            room_code="math-6-fractions-sr2",
            description="Самостійна робота №2: вибір дробів, що дорівнюють 1, 2, 3 або 4, та перетворення неправильних дробів у мішані числа.",
            theory_content=theory_fractions_sr2,
            sort_order=25
        )
        db.add(fractions_sr2_topic)
        db.commit()
        db.refresh(fractions_sr2_topic)
    else:
        fractions_sr2_topic.room_code = "math-6-fractions-sr2"
        fractions_sr2_topic.name = "Звичайні дроби. Самостійна робота номер 2"
        fractions_sr2_topic.description = "Самостійна робота №2: вибір дробів, що дорівнюють 1, 2, 3 або 4, та перетворення неправильних дробів у мішані числа."
        fractions_sr2_topic.theory_content = theory_fractions_sr2
        fractions_sr2_topic.sort_order = 25
        db.commit()

    fractions_sr2_tasks_data = [
        # Tasks 1-10: Fractions equal to 1, 2, 3, 4 (multichoice)
        {
            "task_order": 1,
            "question": "Оберіть усі дроби, значення яких дорівнює 1:",
            "task_type": "multichoice",
            "correct_answer": "A, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{5}{5}"},
                {"key": "B", "text": "\\frac{3}{7}"},
                {"key": "C", "text": "\\frac{8}{8}"},
                {"key": "D", "text": "\\frac{12}{12}"},
                {"key": "E", "text": "\\frac{4}{1}"}
            ], ensure_ascii=False),
            "hint": "Дріб дорівнює 1, якщо чисельник дорівнює знаменнику: 5/5 = 1, 8/8 = 1, 12/12 = 1. (4/1 = 4)."
        },
        {
            "task_order": 2,
            "question": "Оберіть усі дроби, значення яких дорівнює 1:",
            "task_type": "multichoice",
            "correct_answer": "B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{2}{3}"},
                {"key": "B", "text": "\\frac{7}{7}"},
                {"key": "C", "text": "\\frac{14}{14}"},
                {"key": "D", "text": "\\frac{9}{9}"},
                {"key": "E", "text": "\\frac{1}{5}"}
            ], ensure_ascii=False),
            "hint": "Дроби 7/7, 14/14, 9/9 дорівнюють 1."
        },
        {
            "task_order": 3,
            "question": "Оберіть усі дроби, значення яких дорівнює 2:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{6}{3}"},
                {"key": "B", "text": "\\frac{4}{2}"},
                {"key": "C", "text": "\\frac{5}{2}"},
                {"key": "D", "text": "\\frac{10}{5}"},
                {"key": "E", "text": "\\frac{7}{3}"}
            ], ensure_ascii=False),
            "hint": "Ділимо чисельник на знаменник: 6:3 = 2, 4:2 = 2, 10:5 = 2."
        },
        {
            "task_order": 4,
            "question": "Оберіть усі дроби, значення яких дорівнює 2:",
            "task_type": "multichoice",
            "correct_answer": "A, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{8}{4}"},
                {"key": "B", "text": "\\frac{9}{4}"},
                {"key": "C", "text": "\\frac{14}{7}"},
                {"key": "D", "text": "\\frac{12}{6}"},
                {"key": "E", "text": "\\frac{3}{2}"}
            ], ensure_ascii=False),
            "hint": "8/4 = 2, 14/7 = 2, 12/6 = 2."
        },
        {
            "task_order": 5,
            "question": "Оберіть усі дроби, значення яких дорівнює 3:",
            "task_type": "multichoice",
            "correct_answer": "A, B, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{9}{3}"},
                {"key": "B", "text": "\\frac{15}{5}"},
                {"key": "C", "text": "\\frac{7}{2}"},
                {"key": "D", "text": "\\frac{12}{4}"},
                {"key": "E", "text": "\\frac{10}{3}"}
            ], ensure_ascii=False),
            "hint": "9:3 = 3, 15:5 = 3, 12:4 = 3."
        },
        {
            "task_order": 6,
            "question": "Оберіть усі дроби, значення яких дорівнює 3:",
            "task_type": "multichoice",
            "correct_answer": "A, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{18}{6}"},
                {"key": "B", "text": "\\frac{8}{3}"},
                {"key": "C", "text": "\\frac{21}{7}"},
                {"key": "D", "text": "\\frac{24}{8}"},
                {"key": "E", "text": "\\frac{11}{4}"}
            ], ensure_ascii=False),
            "hint": "18/6 = 3, 21/7 = 3, 24/8 = 3."
        },
        {
            "task_order": 7,
            "question": "Оберіть усі дроби, значення яких дорівнює 4:",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{8}{2}"},
                {"key": "B", "text": "\\frac{12}{3}"},
                {"key": "C", "text": "\\frac{16}{4}"},
                {"key": "D", "text": "\\frac{9}{2}"},
                {"key": "E", "text": "\\frac{20}{5}"}
            ], ensure_ascii=False),
            "hint": "8/2 = 4, 12/3 = 4, 16/4 = 4, 20/5 = 4."
        },
        {
            "task_order": 8,
            "question": "Оберіть усі дроби, значення яких дорівнює 4:",
            "task_type": "multichoice",
            "correct_answer": "B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{15}{4}"},
                {"key": "B", "text": "\\frac{24}{6}"},
                {"key": "C", "text": "\\frac{28}{7}"},
                {"key": "D", "text": "\\frac{32}{8}"},
                {"key": "E", "text": "\\frac{10}{3}"}
            ], ensure_ascii=False),
            "hint": "24/6 = 4, 28/7 = 4, 32/8 = 4."
        },
        {
            "task_order": 9,
            "question": "Оберіть усі дроби, значення яких дорівнює 1:",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, E",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{4}{4}"},
                {"key": "B", "text": "\\frac{6}{6}"},
                {"key": "C", "text": "\\frac{10}{10}"},
                {"key": "D", "text": "\\frac{8}{4}"},
                {"key": "E", "text": "\\frac{15}{15}"}
            ], ensure_ascii=False),
            "hint": "4/4 = 1, 6/6 = 1, 10/10 = 1, 15/15 = 1."
        },
        {
            "task_order": 10,
            "question": "Оберіть усі дроби, значення яких дорівнює 2:",
            "task_type": "multichoice",
            "correct_answer": "A, B, C",
            "options_json": json.dumps([
                {"key": "A", "text": "\\frac{16}{8}"},
                {"key": "B", "text": "\\frac{18}{9}"},
                {"key": "C", "text": "\\frac{20}{10}"},
                {"key": "D", "text": "\\frac{11}{5}"},
                {"key": "E", "text": "\\frac{7}{4}"}
            ], ensure_ascii=False),
            "hint": "16/8 = 2, 18/9 = 2, 20/10 = 2."
        },

        # Tasks 11-20: Convert improper fraction to mixed number (dual input)
        {
            "task_order": 11,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{17}{5}",
            "task_type": "mixed_fraction",
            "correct_answer": "3 2/5|3_2/5|17/5",
            "options_json": None,
            "hint": "Ділимо чисельник на знаменник: 17 : 5 = 3 (остача 2). Отримуємо 3 цілих і 2/5 (3 2/5)."
        },
        {
            "task_order": 12,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{11}{4}",
            "task_type": "mixed_fraction",
            "correct_answer": "2 3/4|2_3/4|11/4",
            "options_json": None,
            "hint": "11 : 4 = 2 (остача 3). Відповідь: 2 3/4."
        },
        {
            "task_order": 13,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{23}{7}",
            "task_type": "mixed_fraction",
            "correct_answer": "3 2/7|3_2/7|23/7",
            "options_json": None,
            "hint": "23 : 7 = 3 (остача 2). Відповідь: 3 2/7."
        },
        {
            "task_order": 14,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{19}{6}",
            "task_type": "mixed_fraction",
            "correct_answer": "3 1/6|3_1/6|19/6",
            "options_json": None,
            "hint": "19 : 6 = 3 (остача 1). Відповідь: 3 1/6."
        },
        {
            "task_order": 15,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{14}{3}",
            "task_type": "mixed_fraction",
            "correct_answer": "4 2/3|4_2/3|14/3",
            "options_json": None,
            "hint": "14 : 3 = 4 (остача 2). Відповідь: 4 2/3."
        },
        {
            "task_order": 16,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{29}{8}",
            "task_type": "mixed_fraction",
            "correct_answer": "3 5/8|3_5/8|29/8",
            "options_json": None,
            "hint": "29 : 8 = 3 (остача 5). Відповідь: 3 5/8."
        },
        {
            "task_order": 17,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{31}{9}",
            "task_type": "mixed_fraction",
            "correct_answer": "3 4/9|3_4/9|31/9",
            "options_json": None,
            "hint": "31 : 9 = 3 (остача 4). Відповідь: 3 4/9."
        },
        {
            "task_order": 18,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{13}{5}",
            "task_type": "mixed_fraction",
            "correct_answer": "2 3/5|2_3/5|13/5",
            "options_json": None,
            "hint": "13 : 5 = 2 (остача 3). Відповідь: 2 3/5."
        },
        {
            "task_order": 19,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{37}{10}",
            "task_type": "mixed_fraction",
            "correct_answer": "3 7/10|3_7/10|37/10",
            "options_json": None,
            "hint": "37 : 10 = 3 (остача 7). Відповідь: 3 7/10."
        },
        {
            "task_order": 20,
            "question": "Перетворіть неправильний дріб у мішане число:\n\\frac{25}{4}",
            "task_type": "mixed_fraction",
            "correct_answer": "6 1/4|6_1/4|25/4",
            "options_json": None,
            "hint": "25 : 4 = 6 (остача 1). Відповідь: 6 1/4."
        }
    ]
    upsert_topic_tasks(db, fractions_sr2_topic.id, fractions_sr2_tasks_data)

    # =========================================================================
    # 6th Grade Math: Fractions Topic 3 (Звичайні дроби. Самостійна робота номер 3. Десяткові дроби)
    # =========================================================================
    theory_fractions_sr3 = """### 📖 Теоретичний матеріал: Звичайні та десяткові дроби

#### 1. Перетворення звичайного дробу в десятковий:
Дроби зі знаменниками $10, 100, 1000, 10000, \\dots$ записуються у вигляді десяткового дробу:
- Знаменник $10 \\implies 1$ знак після коми: $\\frac{7}{10} = 0.7$
- Знаменник $100 \\implies 2$ знаки після коми: $3\\frac{25}{100} = 3.25$, $5\\frac{7}{100} = 5.07$
- Знаменник $1000 \\implies 3$ знаки після коми: $\\frac{19}{1000} = 0.019$, $\\frac{4}{1000} = 0.004$
- Знаменник $10000 \\implies 4$ знаки після коми: $\\frac{9}{10000} = 0.0009$

---

#### 2. Перетворення десяткового дробу у звичайний / мішане число:
Читаємо десятковий дріб і записуємо звичайним:
- $0.7 =$ «сім десятих» $= \\frac{7}{10}$
- $2.3 =$ «дві цілих три десятих» $= 2\\frac{3}{10}$ (записуємо: `2 3/10`)
- $0.27 =$ «двадцять сім сотих» $= \\frac{27}{100}$
- $1.09 =$ «одна ціла дев'ять сотих» $= 1\\frac{9}{100}$
- $0.003 =$ «три тисячних» $= \\frac{3}{1000}$
"""

    fractions_sr3_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fractions-sr3").first()
    if not fractions_sr3_topic:
        fractions_sr3_topic = Topic(
            subject_id=subject.id,
            name="Звичайні дроби. Самостійна робота номер 3. Десяткові дроби",
            slug="math-6-fractions-sr3",
            room_code="math-6-fractions-sr3",
            description="Самостійна робота №3: перетворення звичайних та мішаних дробів зі знаменниками 10, 100, 1000... у десяткові дроби та перетворення десяткових дробів у звичайні й мішані числа.",
            theory_content=theory_fractions_sr3,
            sort_order=26
        )
        db.add(fractions_sr3_topic)
        db.commit()
        db.refresh(fractions_sr3_topic)
    else:
        fractions_sr3_topic.room_code = "math-6-fractions-sr3"
        fractions_sr3_topic.name = "Звичайні дроби. Самостійна робота номер 3. Десяткові дроби"
        fractions_sr3_topic.description = "Самостійна робота №3: перетворення звичайних та мішаних дробів зі знаменниками 10, 100, 1000... у десяткові дроби та перетворення десяткових дробів у звичайні й мішані числа."
        fractions_sr3_topic.theory_content = theory_fractions_sr3
        fractions_sr3_topic.sort_order = 26
        db.commit()

    fractions_sr3_tasks_data = [
        # Tasks 1-10: Convert fraction / mixed number with 10, 100, 1000, 1000000 to decimal
        {
            "task_order": 1,
            "question": "Запишіть звичайний дріб у вигляді десяткового дробу:\n\\frac{7}{10}",
            "task_type": "decimal_input",
            "correct_answer": "0.7|0,7",
            "options_json": None,
            "hint": "7/10 записується як десятковий дріб: 0.7."
        },
        {
            "task_order": 2,
            "question": "Запишіть мішане число у вигляді десяткового дробу:\n3\\frac{25}{100}",
            "task_type": "decimal_input",
            "correct_answer": "3.25|3,25",
            "options_json": None,
            "hint": "3 цілих 25 сотих записується як 3.25."
        },
        {
            "task_order": 3,
            "question": "Запишіть звичайний дріб у вигляді десяткового дробу:\n\\frac{19}{1000}",
            "task_type": "decimal_input",
            "correct_answer": "0.019|0,019",
            "options_json": None,
            "hint": "19 тисячних має три знаки після коми: 0.019."
        },
        {
            "task_order": 4,
            "question": "Запишіть мішане число у вигляді десяткового дробу:\n1\\frac{3}{10}",
            "task_type": "decimal_input",
            "correct_answer": "1.3|1,3",
            "options_json": None,
            "hint": "1 ціла 3 десятих записується як 1.3."
        },
        {
            "task_order": 5,
            "question": "Запишіть звичайний дріб у вигляді десяткового дробу:\n\\frac{83}{100}",
            "task_type": "decimal_input",
            "correct_answer": "0.83|0,83",
            "options_json": None,
            "hint": "83 сотих записується як 0.83."
        },
        {
            "task_order": 6,
            "question": "Запишіть мішане число у вигляді десяткового дробу:\n5\\frac{7}{100}",
            "task_type": "decimal_input",
            "correct_answer": "5.07|5,07",
            "options_json": None,
            "hint": "5 цілих 7 сотих (два знаки після коми): 5.07."
        },
        {
            "task_order": 7,
            "question": "Запишіть звичайний дріб у вигляді десяткового дробу:\n\\frac{4}{1000}",
            "task_type": "decimal_input",
            "correct_answer": "0.004|0,004",
            "options_json": None,
            "hint": "4 тисячних (три знаки після коми): 0.004."
        },
        {
            "task_order": 8,
            "question": "Запишіть мішане число у вигляді десяткового дробу:\n12\\frac{345}{1000}",
            "task_type": "decimal_input",
            "correct_answer": "12.345|12,345",
            "options_json": None,
            "hint": "12 цілих 345 тисячних записується як 12.345."
        },
        {
            "task_order": 9,
            "question": "Запишіть звичайний дріб у вигляді десяткового дробу:\n\\frac{9}{10000}",
            "task_type": "decimal_input",
            "correct_answer": "0.0009|0,0009",
            "options_json": None,
            "hint": "9 десятитисячних (чотири знаки після коми): 0.0009."
        },
        {
            "task_order": 10,
            "question": "Запишіть мішане число у вигляді десяткового дробу:\n2\\frac{17}{1000000}",
            "task_type": "decimal_input",
            "correct_answer": "2.000017|2,000017",
            "options_json": None,
            "hint": "2 цілих 17 мільйонних (шість знаків після коми): 2.000017."
        },

        # Tasks 11-20: Convert decimal to fraction / mixed number (dual input)
        {
            "task_order": 11,
            "question": "Запишіть десятковий дріб у вигляді звичайного дробу:\n0.7",
            "task_type": "mixed_fraction",
            "correct_answer": "7/10|0 7/10|0_7/10|7 / 10",
            "options_json": None,
            "hint": "0.7 читається як «сім десятих» і записується 7/10."
        },
        {
            "task_order": 12,
            "question": "Запишіть десятковий дріб у вигляді мішаного числа:\n2.3",
            "task_type": "mixed_fraction",
            "correct_answer": "2 3/10|2_3/10|23/10",
            "options_json": None,
            "hint": "2.3 — це 2 цілих 3 десятих, тобто 2 3/10."
        },
        {
            "task_order": 13,
            "question": "Запишіть десятковий дріб у вигляді звичайного дробу:\n0.27",
            "task_type": "mixed_fraction",
            "correct_answer": "27/100|0 27/100|0_27/100",
            "options_json": None,
            "hint": "0.27 — це 27 сотих (27/100)."
        },
        {
            "task_order": 14,
            "question": "Запишіть десятковий дріб у вигляді мішаного числа:\n1.09",
            "task_type": "mixed_fraction",
            "correct_answer": "1 9/100|1_9/100|109/100",
            "options_json": None,
            "hint": "1.09 — це 1 ціла 9 сотих (1 9/100)."
        },
        {
            "task_order": 15,
            "question": "Запишіть десятковий дріб у вигляді звичайного дробу:\n0.003",
            "task_type": "mixed_fraction",
            "correct_answer": "3/1000|0 3/1000|0_3/1000",
            "options_json": None,
            "hint": "0.003 — це 3 тисячних (3/1000)."
        },
        {
            "task_order": 16,
            "question": "Запишіть десятковий дріб у вигляді мішаного числа:\n4.17",
            "task_type": "mixed_fraction",
            "correct_answer": "4 17/100|4_17/100|417/100",
            "options_json": None,
            "hint": "4.17 — це 4 цілих 17 сотих (4 17/100)."
        },
        {
            "task_order": 17,
            "question": "Запишіть десятковий дріб у вигляді звичайного дробу:\n0.081",
            "task_type": "mixed_fraction",
            "correct_answer": "81/1000|0 81/1000|0_81/1000",
            "options_json": None,
            "hint": "0.081 — це 81 тисячна (81/1000)."
        },
        {
            "task_order": 18,
            "question": "Запишіть десятковий дріб у вигляді мішаного числа:\n5.007",
            "task_type": "mixed_fraction",
            "correct_answer": "5 7/1000|5_7/1000|5007/1000",
            "options_json": None,
            "hint": "5.007 — це 5 цілих 7 тисячних (5 7/1000)."
        },
        {
            "task_order": 19,
            "question": "Запишіть десятковий дріб у вигляді звичайного дробу:\n0.0009",
            "task_type": "mixed_fraction",
            "correct_answer": "9/10000|0 9/10000|0_9/10000",
            "options_json": None,
            "hint": "0.0009 — це 9 десятитисячних (9/10000)."
        },
        {
            "task_order": 20,
            "question": "Запишіть десятковий дріб у вигляді мішаного числа:\n7.1",
            "task_type": "mixed_fraction",
            "correct_answer": "7 1/10|7_1/10|71/10",
            "options_json": None,
            "hint": "7.1 — це 7 цілих 1 десята (7 1/10)."
        }
    ]
    upsert_topic_tasks(db, fractions_sr3_topic.id, fractions_sr3_tasks_data)

    # =========================================================================
    # 6th Grade Math: Fractions Topic 4 (Звичайні дроби. Складання і віднімання)
    # =========================================================================
    theory_fractions_add_sub = """### 📖 Теоретичний матеріал: Складання і віднімання звичайних дробів

#### 1. Додавання та віднімання дробів з однаковими знаменниками:
Щоб додати (відняти) дроби з однаковими знаменниками:
- Знаменник залишаємо без змін;
- Чисельники додаємо (віднімаємо).

$$\\frac{a}{c} + \\frac{b}{c} = \\frac{a + b}{c}, \\qquad \\frac{a}{c} - \\frac{b}{c} = \\frac{a - b}{c}$$

> **Приклад 1:** $\\frac{2}{7} + \\frac{3}{7} = \\frac{2+3}{7} = \\frac{5}{7}$  
> **Приклад 2:** $\\frac{8}{11} - \\frac{3}{11} = \\frac{8-3}{11} = \\frac{5}{11}$

---

#### 2. Виділення цілої частини при додаванні:
Якщо при додаванні сума чисельників **більша або дорівнює знаменнику** ($a + b \\ge c$), то у результаті отримуємо неправильний дріб, з якого обов'язково **виділяємо цілу частину** і додаємо до цілих:
- Якщо сума чисельників дорівнює знаменнику: $\\frac{4}{9} + \\frac{5}{9} = \\frac{9}{9} = 1$
- Якщо сума чисельників більша за знаменник: $2\\frac{4}{7} + 3\\frac{5}{7} = 5\\frac{9}{7} = 5 + 1\\frac{2}{7} = 6\\frac{2}{7}$

---

#### 3. Віднімання, коли чисельник зменшуваного менший або дорівнює чисельнику від'ємника:
Якщо дробова частина зменшуваного менша за дробову частину від'ємника ($n_1 < n_2$):
- **Позичаємо 1 у цілої частини** зменшуваного та перетворюємо її на дріб зі спільним знаменником:
  $$4\\frac{2}{7} = 3 + 1\\frac{2}{7} = 3\\frac{9}{7}$$
- Виконуємо віднімання:
  $$4\\frac{2}{7} - 1\\frac{5}{7} = 3\\frac{9}{7} - 1\\frac{5}{7} = (3 - 1) + \\left(\\frac{9 - 5}{7}\\right) = 2\\frac{4}{7}$$
- Віднімання від цілого числа:
  $$1 - \\frac{3}{7} = \\frac{7}{7} - \\frac{3}{7} = \\frac{4}{7}, \\qquad 5 - 2\\frac{3}{8} = 4\\frac{8}{8} - 2\\frac{3}{8} = 2\\frac{5}{8}$$
"""

    fractions_add_sub_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fractions-add-sub").first()
    if not fractions_add_sub_topic:
        fractions_add_sub_topic = Topic(
            subject_id=subject.id,
            name="Звичайні дроби. Складання і віднімання",
            slug="math-6-fractions-add-sub",
            room_code="math-6-fractions-add-sub",
            description="Складання та віднімання правильних та мішаних дробів з однаковими знаменниками. Результат завжди додатний.",
            theory_content=theory_fractions_add_sub,
            sort_order=27
        )
        db.add(fractions_add_sub_topic)
        db.commit()
        db.refresh(fractions_add_sub_topic)
    else:
        fractions_add_sub_topic.room_code = "math-6-fractions-add-sub"
        fractions_add_sub_topic.name = "Звичайні дроби. Складання і віднімання"
        fractions_add_sub_topic.description = "Складання та віднімання правильних та мішаних дробів з однаковими знаменниками. Результат завжди додатний."
        fractions_add_sub_topic.theory_content = theory_fractions_add_sub
        fractions_add_sub_topic.sort_order = 27
        db.commit()

    fractions_add_sub_tasks_data = [
        # Tasks 1-20: Addition and subtraction of proper and mixed fractions
        {
            "task_order": 1,
            "question": "Обчисліть: \\frac{2}{7} + \\frac{3}{7} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "5/7|0 5/7|0_5/7",
            "options_json": None,
            "hint": "Додаємо чисельники: (2 + 3)/7 = 5/7."
        },
        {
            "task_order": 2,
            "question": "Обчисліть: \\frac{8}{11} - \\frac{3}{11} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "5/11|0 5/11|0_5/11",
            "options_json": None,
            "hint": "Віднімаємо чисельники: (8 - 3)/11 = 5/11."
        },
        {
            "task_order": 3,
            "question": "Обчисліть: \\frac{4}{9} + \\frac{5}{9} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "1|9/9|1 0/9|1_0/9",
            "options_json": None,
            "hint": "Додаємо чисельники: (4 + 5)/9 = 9/9 = 1."
        },
        {
            "task_order": 4,
            "question": "Обчисліть: 1 - \\frac{3}{7} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "4/7|0 4/7|0_4/7",
            "options_json": None,
            "hint": "Запишемо 1 як 7/7: 7/7 - 3/7 = 4/7."
        },
        {
            "task_order": 5,
            "question": "Обчисліть: \\frac{5}{8} + \\frac{7}{8} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "1 4/8|1_4/8|12/8|1 1/2|1_1/2|3/2",
            "options_json": None,
            "hint": "(5 + 7)/8 = 12/8 = 1 4/8 (або 1 1/2)."
        },
        {
            "task_order": 6,
            "question": "Обчисліть: 4\\frac{5}{8} - 2\\frac{5}{8} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "2|2 0/8|2_0/8|16/8",
            "options_json": None,
            "hint": "Цілі: 4 - 2 = 2. Дроби: 5/8 - 5/8 = 0. Разом: 2."
        },
        {
            "task_order": 7,
            "question": "Обчисліть: 2\\frac{4}{7} + 3\\frac{5}{7} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "6 2/7|6_2/7|44/7|5 9/7|5_9/7",
            "options_json": None,
            "hint": "Цілі: 2 + 3 = 5. Дроби: 4/7 + 5/7 = 9/7 = 1 2/7. Разом: 5 + 1 2/7 = 6 2/7."
        },
        {
            "task_order": 8,
            "question": "Обчисліть: 4\\frac{2}{7} - 1\\frac{5}{7} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "2 4/7|2_4/7|18/7",
            "options_json": None,
            "hint": "Позичаємо 1 у 4: 4 2/7 = 3 9/7. Тоді 3 9/7 - 1 5/7 = 2 4/7."
        },
        {
            "task_order": 9,
            "question": "Обчисліть: 1\\frac{3}{10} + 4\\frac{7}{10} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "6|6 0/10|6_0/10|60/10|5 10/10|5_10/10",
            "options_json": None,
            "hint": "Цілі: 1 + 4 = 5. Дроби: 3/10 + 7/10 = 10/10 = 1. Разом: 5 + 1 = 6."
        },
        {
            "task_order": 10,
            "question": "Обчисліть: 5 - 2\\frac{3}{8} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "2 5/8|2_5/8|21/8",
            "options_json": None,
            "hint": "Позичаємо 1 у 5: 5 = 4 8/8. Тоді 4 8/8 - 2 3/8 = 2 5/8."
        },
        {
            "task_order": 11,
            "question": "Обчисліть: 3\\frac{5}{9} + 2\\frac{7}{9} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "6 3/9|6_3/9|57/9|6 1/3|6_1/3|19/3|5 12/9|5_12/9",
            "options_json": None,
            "hint": "Цілі: 3 + 2 = 5. Дроби: 5/9 + 7/9 = 12/9 = 1 3/9. Разом: 5 + 1 3/9 = 6 3/9."
        },
        {
            "task_order": 12,
            "question": "Обчисліть: 5\\frac{1}{6} - 2\\frac{5}{6} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "2 2/6|2_2/6|14/6|2 1/3|2_1/3|7/3",
            "options_json": None,
            "hint": "Позичаємо 1 у 5: 5 1/6 = 4 7/6. Тоді 4 7/6 - 2 5/6 = 2 2/6."
        },
        {
            "task_order": 13,
            "question": "Обчисліть: 4\\frac{5}{11} + 3\\frac{8}{11} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "8 2/11|8_2/11|90/11|7 13/11|7_13/11",
            "options_json": None,
            "hint": "Цілі: 4 + 3 = 7. Дроби: 5/11 + 8/11 = 13/11 = 1 2/11. Разом: 7 + 1 2/11 = 8 2/11."
        },
        {
            "task_order": 14,
            "question": "Обчисліть: 7\\frac{3}{14} - 2\\frac{9}{14} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "4 8/14|4_8/14|64/14|4 4/7|4_4/7|32/7",
            "options_json": None,
            "hint": "Позичаємо 1 у 7: 7 3/14 = 6 17/14. Тоді 6 17/14 - 2 9/14 = 4 8/14."
        },
        {
            "task_order": 15,
            "question": "Обчисліть: 2\\frac{11}{15} + 1\\frac{8}{15} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "4 4/15|4_4/15|64/15|3 19/15|3_19/15",
            "options_json": None,
            "hint": "Цілі: 2 + 1 = 3. Дроби: 11/15 + 8/15 = 19/15 = 1 4/15. Разом: 3 + 1 4/15 = 4 4/15."
        },
        {
            "task_order": 16,
            "question": "Обчисліть: 6\\frac{3}{20} - 1\\frac{11}{20} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "4 12/20|4_12/20|92/20|4 3/5|4_3/5|23/5",
            "options_json": None,
            "hint": "Позичаємо 1 у 6: 6 3/20 = 5 23/20. Тоді 5 23/20 - 1 11/20 = 4 12/20."
        },
        {
            "task_order": 17,
            "question": "Обчисліть: 5\\frac{7}{13} + 2\\frac{9}{13} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "8 3/13|8_3/13|107/13|7 16/13|7_16/13",
            "options_json": None,
            "hint": "Цілі: 5 + 2 = 7. Дроби: 7/13 + 9/13 = 16/13 = 1 3/13. Разом: 7 + 1 3/13 = 8 3/13."
        },
        {
            "task_order": 18,
            "question": "Обчисліть: 8\\frac{7}{23} - 3\\frac{7}{23} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "5|5 0/23|5_0/23|115/23",
            "options_json": None,
            "hint": "Цілі: 8 - 3 = 5. Дроби: 7/23 - 7/23 = 0. Разом: 5."
        },
        {
            "task_order": 19,
            "question": "Обчисліть: 3\\frac{9}{16} + 2\\frac{11}{16} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "6 4/16|6_4/16|100/16|6 1/4|6_1/4|25/4|5 20/16|5_20/16",
            "options_json": None,
            "hint": "Цілі: 3 + 2 = 5. Дроби: 9/16 + 11/16 = 20/16 = 1 4/16. Разом: 5 + 1 4/16 = 6 4/16."
        },
        {
            "task_order": 20,
            "question": "Обчисліть: 9\\frac{2}{21} - 4\\frac{10}{21} = ?",
            "task_type": "mixed_fraction",
            "correct_answer": "4 13/21|4_13/21|97/21",
            "options_json": None,
            "hint": "Позичаємо 1 у 9: 9 2/21 = 8 23/21. Тоді 8 23/21 - 4 10/21 = 4 13/21."
        }
    ]
    upsert_topic_tasks(db, fractions_add_sub_topic.id, fractions_add_sub_tasks_data)

    # =========================================================================
    # 6th Grade: Math Topic 28 - Fundamental Property of Fractions (Основна властивість дробу)
    # =========================================================================
    theory_fractions_prop = """### 📖 Математика 6 клас: Основна властивість дробу

---

#### 1. Звичайний дріб: чисельник і знаменник
- **Звичайний дріб** записують у вигляді $\\frac{a}{b}$, де:
  - $a$ — **чисельник дробу** (показує, скільки рівних частин узято);
  - $b$ — **знаменник дробу** (показує, на скільки рівних частин поділено ціле, $b \\neq 0$);
  - горизонтальна риска дробу означає арифметичну дію **ділення**: $\\frac{a}{b} = a : b$.

---

#### 2. Запис цілого числа у вигляді дробу із заданим знаменником або чисельником
Будь-яке ціле число можна записати у вигляді дробу зі знаменником $1$:
$$a = \\frac{a}{1}$$
Щоб записати число $a$ у вигляді дробу з новим знаменником $n$, потрібно помножити це число на $n$:
$$a = \\frac{a \\cdot n}{n}$$

**Приклади:**
- Записати число $1$ зі знаменником $7$: $1 = \\frac{1 \\cdot 7}{7} = \\frac{7}{7}$
- Записати число $3$ зі знаменником $4$: $3 = \\frac{3 \\cdot 4}{4} = \\frac{12}{4}$
- Записати число $5$ зі знаменником $6$: $5 = \\frac{5 \\cdot 6}{6} = \\frac{30}{6}$
- Записати число $2$ з чисельником $10$: знаменник дорівнює $10 : 2 = 5$, отже $2 = \\frac{10}{5}$

---

#### 3. Основна властивість дробу
> **Основна властивість дробу:**  
> Якщо чисельник і знаменник дробу помножити або поділити на одне й те саме натуральне число, відмінне від нуля, то одержимо дріб, що дорівнює даному:
> $$\\frac{a}{b} = \\frac{a \\cdot n}{b \\cdot n} \\quad \\text{та} \\quad \\frac{a}{b} = \\frac{a : k}{b : k} \\quad (n \\neq 0, k \\neq 0)$$

#### Дві головні дії на основі цієї властивості:
1. **Зведення дробу до нового знаменника (чисельника):**
   - Множимо чисельник і знаменник на додатковий множник.
   - **Приклад:** Звести дріб $\\frac{2}{3}$ до знаменника $12$:
     Додатковий множник: $12 : 3 = 4$.  
     $$\\frac{2}{3} = \\frac{2 \\cdot 4}{3 \\cdot 4} = \\frac{8}{12}$$
   - **Приклад:** Звести дріб $\\frac{3}{5}$ до чисельника $15$:
     Додатковий множник: $15 : 3 = 5$.  
     $$\\frac{3}{5} = \\frac{3 \\cdot 5}{5 \\cdot 5} = \\frac{15}{25}$$

2. **Скорочення дробу:**
   - Ділимо чисельник і знаменник на їх спільний дільник.
   - **Приклад:** Скоротити дріб $\\frac{18}{24}$ до знаменника $4$:
     Спільний дільник: $24 : 4 = 6$. Ділимо чисельник: $18 : 6 = 3$.  
     $$\\frac{18}{24} = \\frac{18 : 6}{24 : 6} = \\frac{3}{4}$$

---

#### 4. Запис звичайного дробу у вигляді десяткового дробу
Щоб перетворити звичайний дріб у десятковий, можна застосувати основну властивість дробу: помножити чисельник і знаменник на таке число, щоб у знаменнику отримати розрядну одиницю ($10, 100, 1000$ тощо).

**Таблиця зручних додаткових множників:**
- Знаменник $2 \\xrightarrow{\\times 5} 10$: $\\quad \\frac{1}{2} = \\frac{1 \\cdot 5}{2 \\cdot 5} = \\frac{5}{10} = 0.5$
- Знаменник $4 \\xrightarrow{\\times 25} 100$: $\\quad \\frac{1}{4} = \\frac{1 \\cdot 25}{4 \\cdot 25} = \\frac{25}{100} = 0.25, \\quad \\frac{3}{4} = \\frac{3 \\cdot 25}{4 \\cdot 25} = \\frac{75}{100} = 0.75$
- Знаменник $5 \\xrightarrow{\\times 2} 10$: $\\quad \\frac{1}{5} = \\frac{1 \\cdot 2}{5 \\cdot 2} = \\frac{2}{10} = 0.2, \\quad \\frac{4}{5} = \\frac{4 \\cdot 2}{5 \\cdot 2} = \\frac{8}{10} = 0.8$
- Знаменник $8 \\xrightarrow{\\times 125} 1000$: $\\quad \\frac{1}{8} = \\frac{1 \\cdot 125}{8 \\cdot 125} = \\frac{125}{1000} = 0.125, \\quad \\frac{3}{8} = \\frac{375}{1000} = 0.375$
- Знаменник $20 \\xrightarrow{\\times 5} 100$: $\\quad \\frac{7}{20} = \\frac{7 \\cdot 5}{20 \\cdot 5} = \\frac{35}{100} = 0.35$
- Знаменник $25 \\xrightarrow{\\times 4} 100$: $\\quad \\frac{9}{25} = \\frac{9 \\cdot 4}{25 \\cdot 4} = \\frac{36}{100} = 0.36$
- Знаменник $50 \\xrightarrow{\\times 2} 100$: $\\quad \\frac{13}{50} = \\frac{13 \\cdot 2}{50 \\cdot 2} = \\frac{26}{100} = 0.26$
"""

    fractions_prop_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fractions-prop").first()
    if not fractions_prop_topic:
        fractions_prop_topic = Topic(
            subject_id=subject.id,
            name="Звичайні дроби. Основна властивість дробу",
            slug="math-6-fractions-prop",
            room_code="math-6-fractions-prop",
            description="Практикум для 6 класу (30 завдань): подання цілого числа у вигляді дробу, застосування основної властивості дробу (зведення та скорочення) і запис звичайного дробу у вигляді десяткового дробу.",
            theory_content=theory_fractions_prop,
            sort_order=28
        )
        db.add(fractions_prop_topic)
        db.commit()
        db.refresh(fractions_prop_topic)
    else:
        fractions_prop_topic.room_code = "math-6-fractions-prop"
        fractions_prop_topic.name = "Звичайні дроби. Основна властивість дробу"
        fractions_prop_topic.description = "Практикум для 6 класу (30 завдань): подання цілого числа у вигляді дробу, застосування основної властивості дробу (зведення та скорочення) і запис звичайного дробу у вигляді десяткового дробу."
        fractions_prop_topic.theory_content = theory_fractions_prop
        fractions_prop_topic.sort_order = 28
        db.commit()

    fractions_prop_tasks_data = [
        # Tasks 1-10: Write whole number as fraction with given denominator / numerator
        {
            "task_order": 1,
            "question": "Запишіть число 1 у вигляді дробу зі знаменником 7:\n1 = \\frac{?}{7}",
            "task_type": "input",
            "correct_answer": "7",
            "options_json": None,
            "hint": "Число 1 можна подати як дріб з однаковим чисельником і знаменником: 1 = 7/7. Отже, ? = 7."
        },
        {
            "task_order": 2,
            "question": "Запишіть число 1 у вигляді дробу з чисельником 15:\n1 = \\frac{15}{?}",
            "task_type": "input",
            "correct_answer": "15",
            "options_json": None,
            "hint": "1 = 15/15, тому невідомий знаменник дорівнює 15."
        },
        {
            "task_order": 3,
            "question": "Запишіть число 3 у вигляді дробу зі знаменником 4:\n3 = \\frac{?}{4}",
            "task_type": "input",
            "correct_answer": "12",
            "options_json": None,
            "hint": "Множимо ціле число на знаменник: 3 · 4 = 12. Отже, 3 = 12/4."
        },
        {
            "task_order": 4,
            "question": "Запишіть число 5 у вигляді дробу зі знаменником 6:\n5 = \\frac{?}{6}",
            "task_type": "input",
            "correct_answer": "30",
            "options_json": None,
            "hint": "Множимо ціле число на знаменник: 5 · 6 = 30. Отже, 5 = 30/6."
        },
        {
            "task_order": 5,
            "question": "Запишіть число 2 у вигляді дробу з чисельником 10:\n2 = \\frac{10}{?}",
            "task_type": "input",
            "correct_answer": "5",
            "options_json": None,
            "hint": "Ділимо чисельник на ціле число: 10 : 2 = 5. Отже, 2 = 10/5."
        },
        {
            "task_order": 6,
            "question": "Запишіть число 4 у вигляді дробу зі знаменником 5:\n4 = \\frac{?}{5}",
            "task_type": "input",
            "correct_answer": "20",
            "options_json": None,
            "hint": "Множимо ціле число на знаменник: 4 · 5 = 20. Отже, 4 = 20/5."
        },
        {
            "task_order": 7,
            "question": "Запишіть число 6 у вигляді дробу з чисельником 42:\n6 = \\frac{42}{?}",
            "task_type": "input",
            "correct_answer": "7",
            "options_json": None,
            "hint": "Ділимо чисельник на ціле число: 42 : 6 = 7. Отже, 6 = 42/7."
        },
        {
            "task_order": 8,
            "question": "Запишіть число 7 у вигляді дробу зі знаменником 3:\n7 = \\frac{?}{3}",
            "task_type": "input",
            "correct_answer": "21",
            "options_json": None,
            "hint": "Множимо ціле число на знаменник: 7 · 3 = 21. Отже, 7 = 21/3."
        },
        {
            "task_order": 9,
            "question": "Запишіть число 8 у вигляді дробу з чисельником 32:\n8 = \\frac{32}{?}",
            "task_type": "input",
            "correct_answer": "4",
            "options_json": None,
            "hint": "Ділимо чисельник на ціле число: 32 : 8 = 4. Отже, 8 = 32/4."
        },
        {
            "task_order": 10,
            "question": "Запишіть число 9 у вигляді дробу зі знаменником 8:\n9 = \\frac{?}{8}",
            "task_type": "input",
            "correct_answer": "72",
            "options_json": None,
            "hint": "Множимо ціле число на знаменник: 9 · 8 = 72. Отже, 9 = 72/8."
        },

        # Tasks 11-20: Apply fundamental property of fractions (multiplication / division)
        {
            "task_order": 11,
            "question": "Застосуйте основну властивість дробу:\n\\frac{2}{3} = \\frac{?}{12}",
            "task_type": "input",
            "correct_answer": "8",
            "options_json": None,
            "hint": "Знаменник збільшився у 12 : 3 = 4 рази. Помножимо чисельник на 4: 2 · 4 = 8. Отже, 2/3 = 8/12."
        },
        {
            "task_order": 12,
            "question": "Застосуйте основну властивість дробу:\n\\frac{3}{5} = \\frac{15}{?}",
            "task_type": "input",
            "correct_answer": "25",
            "options_json": None,
            "hint": "Чисельник збільшився у 15 : 3 = 5 разів. Помножимо знаменник на 5: 5 · 5 = 25. Отже, 3/5 = 15/25."
        },
        {
            "task_order": 13,
            "question": "Застосуйте основну властивість дробу:\n\\frac{5}{7} = \\frac{?}{35}",
            "task_type": "input",
            "correct_answer": "25",
            "options_json": None,
            "hint": "Знаменник збільшився у 35 : 7 = 5 разів. Помножимо чисельник на 5: 5 · 5 = 25. Отже, 5/7 = 25/35."
        },
        {
            "task_order": 14,
            "question": "Застосуйте основну властивість дробу:\n\\frac{4}{9} = \\frac{24}{?}",
            "task_type": "input",
            "correct_answer": "54",
            "options_json": None,
            "hint": "Чисельник збільшився у 24 : 4 = 6 разів. Помножимо знаменник на 6: 9 · 6 = 54. Отже, 4/9 = 24/54."
        },
        {
            "task_order": 15,
            "question": "Застосуйте основну властивість дробу:\n\\frac{7}{8} = \\frac{?}{40}",
            "task_type": "input",
            "correct_answer": "35",
            "options_json": None,
            "hint": "Знаменник збільшився у 40 : 8 = 5 разів. Помножимо чисельник на 5: 7 · 5 = 35. Отже, 7/8 = 35/40."
        },
        {
            "task_order": 16,
            "question": "Скоротіть дріб (поділіть чисельник і знаменник на спільний дільник):\n\\frac{18}{24} = \\frac{?}{4}",
            "task_type": "input",
            "correct_answer": "3",
            "options_json": None,
            "hint": "Знаменник зменшився у 24 : 4 = 6 разів. Поділимо чисельник на 6: 18 : 6 = 3. Отже, 18/24 = 3/4."
        },
        {
            "task_order": 17,
            "question": "Скоротіть дріб (поділіть чисельник і знаменник на спільний дільник):\n\\frac{15}{45} = \\frac{1}{?}",
            "task_type": "input",
            "correct_answer": "3",
            "options_json": None,
            "hint": "Чисельник зменшився у 15 : 1 = 15 разів. Поділимо знаменник на 15: 45 : 15 = 3. Отже, 15/45 = 1/3."
        },
        {
            "task_order": 18,
            "question": "Скоротіть дріб (поділіть чисельник і знаменник на спільний дільник):\n\\frac{28}{35} = \\frac{4}{?}",
            "task_type": "input",
            "correct_answer": "5",
            "options_json": None,
            "hint": "Чисельник зменшився у 28 : 4 = 7 разів. Поділимо знаменник на 7: 35 : 7 = 5. Отже, 28/35 = 4/5."
        },
        {
            "task_order": 19,
            "question": "Скоротіть дріб (поділіть чисельник і знаменник на спільний дільник):\n\\frac{36}{48} = \\frac{?}{4}",
            "task_type": "input",
            "correct_answer": "3",
            "options_json": None,
            "hint": "Знаменник зменшився у 48 : 4 = 12 разів. Поділимо чисельник на 12: 36 : 12 = 3. Отже, 36/48 = 3/4."
        },
        {
            "task_order": 20,
            "question": "Скоротіть дріб (поділіть чисельник і знаменник на спільний дільник):\n\\frac{42}{70} = \\frac{?}{10}",
            "task_type": "input",
            "correct_answer": "6",
            "options_json": None,
            "hint": "Знаменник зменшився у 70 : 10 = 7 разів. Поділимо чисельник на 7: 42 : 7 = 6. Отже, 42/70 = 6/10."
        },

        # Tasks 21-30: Convert fraction to decimal
        {
            "task_order": 21,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{1}{2}",
            "task_type": "decimal_input",
            "correct_answer": "0.5|0,5",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 5: 1/2 = 5/10 = 0.5."
        },
        {
            "task_order": 22,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{1}{4}",
            "task_type": "decimal_input",
            "correct_answer": "0.25|0,25",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 25: 1/4 = 25/100 = 0.25."
        },
        {
            "task_order": 23,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{3}{4}",
            "task_type": "decimal_input",
            "correct_answer": "0.75|0,75",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 25: 3/4 = 75/100 = 0.75."
        },
        {
            "task_order": 24,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{1}{5}",
            "task_type": "decimal_input",
            "correct_answer": "0.2|0,2",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 2: 1/5 = 2/10 = 0.2."
        },
        {
            "task_order": 25,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{4}{5}",
            "task_type": "decimal_input",
            "correct_answer": "0.8|0,8",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 2: 4/5 = 8/10 = 0.8."
        },
        {
            "task_order": 26,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{1}{8}",
            "task_type": "decimal_input",
            "correct_answer": "0.125|0,125",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 125: 1/8 = 125/1000 = 0.125."
        },
        {
            "task_order": 27,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{3}{8}",
            "task_type": "decimal_input",
            "correct_answer": "0.375|0,375",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 125: 3/8 = 375/1000 = 0.375."
        },
        {
            "task_order": 28,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{7}{20}",
            "task_type": "decimal_input",
            "correct_answer": "0.35|0,35",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 5: 7/20 = 35/100 = 0.35."
        },
        {
            "task_order": 29,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{9}{25}",
            "task_type": "decimal_input",
            "correct_answer": "0.36|0,36",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 4: 9/25 = 36/100 = 0.36."
        },
        {
            "task_order": 30,
            "question": "Запишіть дріб у вигляді десяткового дробу:\n\\frac{13}{50}",
            "task_type": "decimal_input",
            "correct_answer": "0.26|0,26",
            "options_json": None,
            "hint": "Помножимо чисельник і знаменник на 2: 13/50 = 26/100 = 0.26."
        }
    ]
    upsert_topic_tasks(db, fractions_prop_topic.id, fractions_prop_tasks_data)

    # =========================================================================
    # 6th Grade: Mathematics Topic 29 - Fraction Reduction (Скорочення дробів)
    # =========================================================================
    theory_fraction_reduction_6 = """### 📖 Теоретичний матеріал: Скорочення звичайних дробів

---

#### 1. Що означає скоротити дріб?
**Скороченням дробу** називають ділення чисельника і знаменника на їхній спільний дільник, відмінний від 1.

> **Основна властивість дробу:** Якщо чисельник і знаменник дробу поділити на одне й те саме натуральне число, то отримаємо дріб, що дорівнює даному:
> $$\\frac{a}{b} = \\frac{a : k}{b : k}$$ (де $k > 1$ — спільний дільник чисел $a$ та $b$).

**Приклад:**
$$\\frac{12}{18} = \\frac{12 : 2}{18 : 2} = \\frac{6}{9}$$ *(поділили на 2)*
$$\\frac{6}{9} = \\frac{6 : 3}{9 : 3} = \\frac{2}{3}$$ *(поділили на 3)*

---

#### 2. Нескоротний дріб:
Дріб називають **нескоротним**, якщо його чисельник і знаменник є **взаємно простими числами**, тобто не мають інших спільних дільників, крім 1 (їхній $\\text{НСД}(a, b) = 1$).

> **Приклади нескоротних дробів:** $\\frac{2}{3}, \\frac{3}{4}, \\frac{5}{7}, \\frac{7}{10}, \\frac{11}{13}$.

---

#### 3. Як скоротити дріб на найбільше число (на НСД) за один крок?
Щоб одразу отримати нескоротний дріб:
1. **Розкладіть чисельник і знаменник на прості множники** за допомогою вертикальної схеми;
2. **Знайдіть найбільший спільний дільник (НСД)** чисельника та знаменника — перемножте всі спільні прості множники;
3. **Поділіть чисельник і знаменник на знайдений НСД**.

**Приклад знаходження НСД для скорочення $\\frac{24}{36}$:**
- $24 = 2 \\cdot 2 \\cdot 2 \\cdot 3$
- $36 = 2 \\cdot 2 \\cdot 3 \\cdot 3$
- Спільні множники: $2, 2, 3$
- $\\text{НСД}(24, 36) = 2 \\cdot 2 \\cdot 3 = 12$
- Скорочуємо: $\\frac{24 : 12}{36 : 12} = \\frac{2}{3}$.
"""

    fraction_reduction_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fraction-reduction").first()
    if not fraction_reduction_topic:
        fraction_reduction_topic = Topic(
            subject_id=subject.id,
            name="Звичайні дроби. Скорочення дробів",
            slug="math-6-fraction-reduction",
            room_code="math-6-fraction-reduction",
            description="Тренувальні завдання (20 завдань): скорочення звичайних дробів на будь-який спільний множник (1-10) та повне скорочення на НСД із розкладанням чисельника й знаменника на прості множники (11-20).",
            theory_content=theory_fraction_reduction_6,
            is_archived=False,
            sort_order=29
        )
        db.add(fraction_reduction_topic)
        db.commit()
        db.refresh(fraction_reduction_topic)
    else:
        fraction_reduction_topic.room_code = "math-6-fraction-reduction"
        fraction_reduction_topic.name = "Звичайні дроби. Скорочення дробів"
        fraction_reduction_topic.description = "Тренувальні завдання (20 завдань): скорочення звичайних дробів на будь-який спільний множник (1-10) та повне скорочення на НСД із розкладанням чисельника й знаменника на прості множники (11-20)."
        fraction_reduction_topic.theory_content = theory_fraction_reduction_6
        fraction_reduction_topic.is_archived = False
        fraction_reduction_topic.sort_order = 29
        db.commit()

    fraction_reduction_tasks_data = [
        # Tasks 1-10: Reduce fraction by any number (Answer format a/b)
        {
            "task_order": 1,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{4}{6}",
            "task_type": "fraction_input",
            "correct_answer": "2/3",
            "options_json": json.dumps({"original": "4/6", "numerator": 4, "denominator": 6}, ensure_ascii=False),
            "hint": "Поділіть чисельник 4 і знаменник 6 на 2: 4:2 / 6:2 = 2/3."
        },
        {
            "task_order": 2,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{6}{8}",
            "task_type": "fraction_input",
            "correct_answer": "3/4",
            "options_json": json.dumps({"original": "6/8", "numerator": 6, "denominator": 8}, ensure_ascii=False),
            "hint": "Поділіть чисельник 6 і знаменник 8 на 2: 6:2 / 8:2 = 3/4."
        },
        {
            "task_order": 3,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{10}{15}",
            "task_type": "fraction_input",
            "correct_answer": "2/3",
            "options_json": json.dumps({"original": "10/15", "numerator": 10, "denominator": 15}, ensure_ascii=False),
            "hint": "Поділіть чисельник 10 і знаменник 15 на 5: 10:5 / 15:5 = 2/3."
        },
        {
            "task_order": 4,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{12}{16}",
            "task_type": "fraction_input",
            "correct_answer": "3/4|6/8",
            "options_json": json.dumps({"original": "12/16", "numerator": 12, "denominator": 16}, ensure_ascii=False),
            "hint": "Можна скоротити на 2 (отримаємо 6/8) або на 4 (отримаємо 3/4)."
        },
        {
            "task_order": 5,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{14}{21}",
            "task_type": "fraction_input",
            "correct_answer": "2/3",
            "options_json": json.dumps({"original": "14/21", "numerator": 14, "denominator": 21}, ensure_ascii=False),
            "hint": "Поділіть чисельник 14 і знаменник 21 на 7: 14:7 / 21:7 = 2/3."
        },
        {
            "task_order": 6,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{15}{20}",
            "task_type": "fraction_input",
            "correct_answer": "3/4",
            "options_json": json.dumps({"original": "15/20", "numerator": 15, "denominator": 20}, ensure_ascii=False),
            "hint": "Поділіть чисельник 15 і знаменник 20 на 5: 15:5 / 20:5 = 3/4."
        },
        {
            "task_order": 7,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{12}{18}",
            "task_type": "fraction_input",
            "correct_answer": "2/3|6/9|4/6",
            "options_json": json.dumps({"original": "12/18", "numerator": 12, "denominator": 18}, ensure_ascii=False),
            "hint": "Можна скоротити на 2 (6/9), на 3 (4/6) або на 6 (2/3)."
        },
        {
            "task_order": 8,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{18}{24}",
            "task_type": "fraction_input",
            "correct_answer": "3/4|9/12|6/8",
            "options_json": json.dumps({"original": "18/24", "numerator": 18, "denominator": 24}, ensure_ascii=False),
            "hint": "Можна скоротити на 2 (9/12), на 3 (6/8) або на 6 (3/4)."
        },
        {
            "task_order": 9,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{20}{30}",
            "task_type": "fraction_input",
            "correct_answer": "2/3|10/15|4/6",
            "options_json": json.dumps({"original": "20/30", "numerator": 20, "denominator": 30}, ensure_ascii=False),
            "hint": "Можна скоротити на 10 (2/3), на 2 (10/15) або на 5 (4/6)."
        },
        {
            "task_order": 10,
            "question": "Скоротіть дріб на будь-яке число (у відповіді запишіть скорочений дріб a/b):\n\\frac{24}{36}",
            "task_type": "fraction_input",
            "correct_answer": "2/3|12/18|8/12|6/9|4/6",
            "options_json": json.dumps({"original": "24/36", "numerator": 24, "denominator": 36}, ensure_ascii=False),
            "hint": "Можна скоротити на 12 (2/3), на 2 (12/18), на 3 (8/12), на 4 (6/9) або на 6 (4/6)."
        },

        # Tasks 11-20: Reduce fraction by largest number (GCD). Factorize numerator & denominator into prime factors.
        {
            "task_order": 11,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{24}{36}\n1. Розкладіть чисельник 24 та знаменник 36 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(24, 36) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "12; 2/3 | 2, 2, 3; 2/3 | 2*2*3; 2/3 | 2/3 | 12 | 2, 2, 3 | 12, 2/3 | 2, 2, 3, 2/3",
            "options_json": json.dumps({"numbers": [24, 36], "mode": "fraction_reduce_gcd", "numerator": 24, "denominator": 36, "gcd_factors": [2, 2, 3], "gcd": 12, "simplified": "2/3"}, ensure_ascii=False),
            "hint": "24 = 2·2·2·3, 36 = 2·2·3·3. Спільні прості множники: 2, 2, 3. НСД(24, 36) = 12. Ділимо: 24:12 = 2, 36:12 = 3. Відповідь: НСД = 12, дріб = 2/3."
        },
        {
            "task_order": 12,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{28}{42}\n1. Розкладіть чисельник 28 та знаменник 42 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(28, 42) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "14; 2/3 | 2, 7; 2/3 | 2*7; 2/3 | 2/3 | 14 | 2, 7 | 14, 2/3 | 2, 7, 2/3",
            "options_json": json.dumps({"numbers": [28, 42], "mode": "fraction_reduce_gcd", "numerator": 28, "denominator": 42, "gcd_factors": [2, 7], "gcd": 14, "simplified": "2/3"}, ensure_ascii=False),
            "hint": "28 = 2·2·7, 42 = 2·3·7. Спільні множники: 2, 7. НСД(28, 42) = 14. Ділимо: 28:14 = 2, 42:14 = 3. Відповідь: НСД = 14, дріб = 2/3."
        },
        {
            "task_order": 13,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{36}{48}\n1. Розкладіть чисельник 36 та знаменник 48 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(36, 48) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "12; 3/4 | 2, 2, 3; 3/4 | 2*2*3; 3/4 | 3/4 | 12 | 2, 2, 3 | 12, 3/4 | 2, 2, 3, 3/4",
            "options_json": json.dumps({"numbers": [36, 48], "mode": "fraction_reduce_gcd", "numerator": 36, "denominator": 48, "gcd_factors": [2, 2, 3], "gcd": 12, "simplified": "3/4"}, ensure_ascii=False),
            "hint": "36 = 2·2·3·3, 48 = 2·2·2·2·3. Спільні множники: 2, 2, 3. НСД(36, 48) = 12. Ділимо: 36:12 = 3, 48:12 = 4. Відповідь: НСД = 12, дріб = 3/4."
        },
        {
            "task_order": 14,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{45}{60}\n1. Розкладіть чисельник 45 та знаменник 60 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(45, 60) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "15; 3/4 | 3, 5; 3/4 | 3*5; 3/4 | 3/4 | 15 | 3, 5 | 15, 3/4 | 3, 5, 3/4",
            "options_json": json.dumps({"numbers": [45, 60], "mode": "fraction_reduce_gcd", "numerator": 45, "denominator": 60, "gcd_factors": [3, 5], "gcd": 15, "simplified": "3/4"}, ensure_ascii=False),
            "hint": "45 = 3·3·5, 60 = 2·2·3·5. Спільні множники: 3, 5. НСД(45, 60) = 15. Ділимо: 45:15 = 3, 60:15 = 4. Відповідь: НСД = 15, дріб = 3/4."
        },
        {
            "task_order": 15,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{48}{72}\n1. Розкладіть чисельник 48 та знаменник 72 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(48, 72) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "24; 2/3 | 2, 2, 2, 3; 2/3 | 2*2*2*3; 2/3 | 2/3 | 24 | 2, 2, 2, 3 | 24, 2/3 | 2, 2, 2, 3, 2/3",
            "options_json": json.dumps({"numbers": [48, 72], "mode": "fraction_reduce_gcd", "numerator": 48, "denominator": 72, "gcd_factors": [2, 2, 2, 3], "gcd": 24, "simplified": "2/3"}, ensure_ascii=False),
            "hint": "48 = 2·2·2·2·3, 72 = 2·2·2·3·3. Спільні множники: 2, 2, 2, 3. НСД(48, 72) = 24. Ділимо: 48:24 = 2, 72:24 = 3. Відповідь: НСД = 24, дріб = 2/3."
        },
        {
            "task_order": 16,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{54}{90}\n1. Розкладіть чисельник 54 та знаменник 90 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(54, 90) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "18; 3/5 | 2, 3, 3; 3/5 | 2*3*3; 3/5 | 3/5 | 18 | 2, 3, 3 | 18, 3/5 | 2, 3, 3, 3/5",
            "options_json": json.dumps({"numbers": [54, 90], "mode": "fraction_reduce_gcd", "numerator": 54, "denominator": 90, "gcd_factors": [2, 3, 3], "gcd": 18, "simplified": "3/5"}, ensure_ascii=False),
            "hint": "54 = 2·3·3·3, 90 = 2·3·3·5. Спільні множники: 2, 3, 3. НСД(54, 90) = 18. Ділимо: 54:18 = 3, 90:18 = 5. Відповідь: НСД = 18, дріб = 3/5."
        },
        {
            "task_order": 17,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{42}{70}\n1. Розкладіть чисельник 42 та знаменник 70 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(42, 70) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "14; 3/5 | 2, 7; 3/5 | 2*7; 3/5 | 3/5 | 14 | 2, 7 | 14, 3/5 | 2, 7, 3/5",
            "options_json": json.dumps({"numbers": [42, 70], "mode": "fraction_reduce_gcd", "numerator": 42, "denominator": 70, "gcd_factors": [2, 7], "gcd": 14, "simplified": "3/5"}, ensure_ascii=False),
            "hint": "42 = 2·3·7, 70 = 2·5·7. Спільні множники: 2, 7. НСД(42, 70) = 14. Ділимо: 42:14 = 3, 70:14 = 5. Відповідь: НСД = 14, дріб = 3/5."
        },
        {
            "task_order": 18,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{60}{84}\n1. Розкладіть чисельник 60 та знаменник 84 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(60, 84) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "12; 5/7 | 2, 2, 3; 5/7 | 2*2*3; 5/7 | 5/7 | 12 | 2, 2, 3 | 12, 5/7 | 2, 2, 3, 5/7",
            "options_json": json.dumps({"numbers": [60, 84], "mode": "fraction_reduce_gcd", "numerator": 60, "denominator": 84, "gcd_factors": [2, 2, 3], "gcd": 12, "simplified": "5/7"}, ensure_ascii=False),
            "hint": "60 = 2·2·3·5, 84 = 2·2·3·7. Спільні множники: 2, 2, 3. НСД(60, 84) = 12. Ділимо: 60:12 = 5, 84:12 = 7. Відповідь: НСД = 12, дріб = 5/7."
        },
        {
            "task_order": 19,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{72}{108}\n1. Розкладіть чисельник 72 та знаменник 108 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(72, 108) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "36; 2/3 | 2, 2, 3, 3; 2/3 | 2*2*3*3; 2/3 | 2/3 | 36 | 2, 2, 3, 3 | 36, 2/3 | 2, 2, 3, 3, 2/3",
            "options_json": json.dumps({"numbers": [72, 108], "mode": "fraction_reduce_gcd", "numerator": 72, "denominator": 108, "gcd_factors": [2, 2, 3, 3], "gcd": 36, "simplified": "2/3"}, ensure_ascii=False),
            "hint": "72 = 2·2·2·3·3, 108 = 2·2·3·3·3. Спільні множники: 2, 2, 3, 3. НСД(72, 108) = 36. Ділимо: 72:36 = 2, 108:36 = 3. Відповідь: НСД = 36, дріб = 2/3."
        },
        {
            "task_order": 20,
            "question": "Скоротіть дріб на найбільше число (НСД):\n\\frac{80}{120}\n1. Розкладіть чисельник 80 та знаменник 120 на прості множники у схемі нижче.\n2. Знайдіть найбільший спільний дільник НСД(80, 120) (введіть спільні множники через кому або значення НСД).\n3. Запишіть скорочений нескоротний дріб (a/b):",
            "task_type": "prime_factorization",
            "correct_answer": "40; 2/3 | 2, 2, 2, 5; 2/3 | 2*2*2*5; 2/3 | 2/3 | 40 | 2, 2, 2, 5 | 40, 2/3 | 2, 2, 2, 5, 2/3",
            "options_json": json.dumps({"numbers": [80, 120], "mode": "fraction_reduce_gcd", "numerator": 80, "denominator": 120, "gcd_factors": [2, 2, 2, 5], "gcd": 40, "simplified": "2/3"}, ensure_ascii=False),
            "hint": "80 = 2·2·2·2·5, 120 = 2·2·2·3·5. Спільні множники: 2, 2, 2, 5. НСД(80, 120) = 40. Ділимо: 80:40 = 2, 120:40 = 3. Відповідь: НСД = 40, дріб = 2/3."
        }
    ]
    upsert_topic_tasks(db, fraction_reduction_topic.id, fraction_reduction_tasks_data)

    # =========================================================================
    # 6th Grade: Mathematics Topic 30 - Common Denominator & Comparison (Зведення дробів до спільного знаменника. Порівняння дробів)
    # =========================================================================
    theory_fraction_common_denom_6 = """### 📖 Теоретичний матеріал: Зведення дробів до спільного знаменника. Порівняння дробів

---

#### 1. Основна властивість дробу
Якщо чисельник і знаменник дробу помножити або поділити на одне й те саме натуральне число, відмінне від нуля, то отримаємо дріб, що дорівнює даному:
$$\\frac{a}{b} = \\frac{a \\cdot k}{b \\cdot k}$$
Число $k$ називають **додатковим множником**.

---

#### 2. Покроковий алгоритм зведення дробів до найменшого спільного знаменника та їх порівняння

Щоб порівняти два дроби $\\frac{a}{b}$ і $\\frac{c}{d}$ із різними знаменниками:

1. **Крок 1. Знайти найменший спільний знаменник:**
   - Знайти найменше спільне кратне (НСК) знаменників $b$ і $d$:
     $$\\text{Спільний знаменник} = \\text{НСК}(b, d)$$
   - Для знаходження НСК розкладаємо знаменники на прості множники (вертикальна схема).

2. **Крок 2. Знайти додаткові множники до кожного дробу:**
   - Поділити спільний знаменник на знаменник кожного дробу:
     $$k_1 = \\text{НСК}(b, d) : b$$
     $$k_2 = \\text{НСК}(b, d) : d$$

3. **Крок 3. Домножити чисельник і знаменник кожного дробу на відповідний додатковий множник:**
   - Перетворити перший дріб: $\\frac{a \\cdot k_1}{b \\cdot k_1} = \\frac{a_1}{\\text{НСК}}$
   - Перетворити другий дріб: $\\frac{c \\cdot k_2}{d \\cdot k_2} = \\frac{c_1}{\\text{НСК}}$

4. **Крок 4. Порівняти отримані дроби з однаковими знаменниками:**
   - З двох дробів з однаковими знаменниками більшим є той дріб, у якого чисельник більший.

---

#### 3. Приклад розв'язання
**Порівняти дроби $\\frac{5}{12}$ та $\\frac{7}{18}$:**

1. **Розкладаємо знаменники на прості множники:**
   - $12 = 2 \\cdot 2 \\cdot 3$
   - $18 = 2 \\cdot 3 \\cdot 3$
   - $\\text{НСК}(12, 18) = 2 \\cdot 2 \\cdot 3 \\cdot 3 = 36$ (спільний знаменник — $36$).

2. **Знаходимо додаткові множники:**
   - До першого дробу: $k_1 = 36 : 12 = 3$
   - До другого дробу: $k_2 = 36 : 18 = 2$

3. **Зводимо дроби до спільного знаменника 36:**
   - $\\frac{5 \\cdot 3}{12 \\cdot 3} = \\frac{15}{36}$
   - $\\frac{7 \\cdot 2}{18 \\cdot 2} = \\frac{14}{36}$

4. **Порівнюємо:**
   - Оскільки $15 > 14$, маємо $\\frac{15}{36} > \\frac{14}{36}$, отже:
     $$\\frac{5}{12} > \\frac{7}{18}$$
"""

    fraction_common_denom_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fraction-common-denom").first()
    if not fraction_common_denom_topic:
        fraction_common_denom_topic = Topic(
            subject_id=subject.id,
            name="Зведення дробів до спільного знаменника. Порівняння дробів",
            slug="math-6-fraction-common-denom",
            room_code="math-6-fraction-common-denom",
            description="Покроковий алгоритм зведення дробів до спільного знаменника та їх порівняння: розкладання знаменників на прості множники, знаходження НСК, розрахунок додаткових множників та порівняння дробів.",
            theory_content=theory_fraction_common_denom_6,
            is_archived=False,
            sort_order=30
        )
        db.add(fraction_common_denom_topic)
        db.commit()
        db.refresh(fraction_common_denom_topic)
    else:
        fraction_common_denom_topic.room_code = "math-6-fraction-common-denom"
        fraction_common_denom_topic.name = "Зведення дробів до спільного знаменника. Порівняння дробів"
        fraction_common_denom_topic.description = "Покроковий алгоритм зведення дробів до спільного знаменника та їх порівняння: розкладання знаменників на прості множники, знаходження НСК, розрахунок додаткових множників та порівняння дробів."
        fraction_common_denom_topic.theory_content = theory_fraction_common_denom_6
        fraction_common_denom_topic.is_archived = False
        fraction_common_denom_topic.sort_order = 30
        db.commit()

    fraction_common_denom_tasks_data = [
        # Task 1: 1/4 vs 1/6 (LCM = 12, k1 = 3, k2 = 2, 3/12 > 2/12, >)
        {
            "task_order": 1,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{1}{4} і \\frac{1}{6}\n1. Розкладіть знаменники 4 і 6 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "12; 3; 2; > | 2, 2, 3; 3; 2; > | 2*2*3; 3; 2; > | >",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 1, "den": 4},
                "frac2": {"num": 1, "den": 6},
                "denominators": [4, 6],
                "numbers": [4, 6],
                "lcm": 12,
                "lcm_factors": [2, 2, 3],
                "k1": 3,
                "k2": 2,
                "sign": ">"
            }, ensure_ascii=False),
            "hint": "4 = 2·2, 6 = 2·3. НСК(4, 6) = 12. Додаткові множники: k1 = 12:4 = 3, k2 = 12:6 = 2. Дроби: 3/12 > 2/12, тому 1/4 > 1/6."
        },
        # Task 2: 2/5 vs 3/10 (LCM = 10, k1 = 2, k2 = 1, 4/10 > 3/10, >)
        {
            "task_order": 2,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{2}{5} і \\frac{3}{10}\n1. Розкладіть знаменники 5 і 10 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "10; 2; 1; > | 2, 5; 2; 1; > | 2*5; 2; 1; > | >",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 2, "den": 5},
                "frac2": {"num": 3, "den": 10},
                "denominators": [5, 10],
                "numbers": [5, 10],
                "lcm": 10,
                "lcm_factors": [2, 5],
                "k1": 2,
                "k2": 1,
                "sign": ">"
            }, ensure_ascii=False),
            "hint": "5 = 5, 10 = 2·5. НСК(5, 10) = 10. Додаткові множники: k1 = 10:5 = 2, k2 = 10:10 = 1. Дроби: 4/10 > 3/10, тому 2/5 > 3/10."
        },
        # Task 3: 3/8 vs 5/12 (LCM = 24, k1 = 3, k2 = 2, 9/24 < 10/24, <)
        {
            "task_order": 3,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{3}{8} і \\frac{5}{12}\n1. Розкладіть знаменники 8 і 12 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "24; 3; 2; < | 2, 2, 2, 3; 3; 2; < | 2*2*2*3; 3; 2; < | <",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 3, "den": 8},
                "frac2": {"num": 5, "den": 12},
                "denominators": [8, 12],
                "numbers": [8, 12],
                "lcm": 24,
                "lcm_factors": [2, 2, 2, 3],
                "k1": 3,
                "k2": 2,
                "sign": "<"
            }, ensure_ascii=False),
            "hint": "8 = 2·2·2, 12 = 2·2·3. НСК(8, 12) = 24. Додаткові множники: k1 = 24:8 = 3, k2 = 24:12 = 2. Дроби: 9/24 < 10/24, тому 3/8 < 5/12."
        },
        # Task 4: 5/12 vs 7/18 (LCM = 36, k1 = 3, k2 = 2, 15/36 > 14/36, >)
        {
            "task_order": 4,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{5}{12} і \\frac{7}{18}\n1. Розкладіть знаменники 12 і 18 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "36; 3; 2; > | 2, 2, 3, 3; 3; 2; > | 2*2*3*3; 3; 2; > | >",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 5, "den": 12},
                "frac2": {"num": 7, "den": 18},
                "denominators": [12, 18],
                "numbers": [12, 18],
                "lcm": 36,
                "lcm_factors": [2, 2, 3, 3],
                "k1": 3,
                "k2": 2,
                "sign": ">"
            }, ensure_ascii=False),
            "hint": "12 = 2·2·3, 18 = 2·3·3. НСК(12, 18) = 36. Додаткові множники: k1 = 36:12 = 3, k2 = 36:18 = 2. Дроби: 15/36 > 14/36, тому 5/12 > 7/18."
        },
        # Task 5: 4/15 vs 7/20 (LCM = 60, k1 = 4, k2 = 3, 16/60 < 21/60, <)
        {
            "task_order": 5,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{4}{15} і \\frac{7}{20}\n1. Розкладіть знаменники 15 і 20 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "60; 4; 3; < | 2, 2, 3, 5; 4; 3; < | 2*2*3*5; 4; 3; < | <",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 4, "den": 15},
                "frac2": {"num": 7, "den": 20},
                "denominators": [15, 20],
                "numbers": [15, 20],
                "lcm": 60,
                "lcm_factors": [2, 2, 3, 5],
                "k1": 4,
                "k2": 3,
                "sign": "<"
            }, ensure_ascii=False),
            "hint": "15 = 3·5, 20 = 2·2·5. НСК(15, 20) = 60. Додаткові множники: k1 = 60:15 = 4, k2 = 60:20 = 3. Дроби: 16/60 < 21/60, тому 4/15 < 7/20."
        },
        # Task 6: 5/14 vs 8/21 (LCM = 42, k1 = 3, k2 = 2, 15/42 < 16/42, <)
        {
            "task_order": 6,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{5}{14} і \\frac{8}{21}\n1. Розкладіть знаменники 14 і 21 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "42; 3; 2; < | 2, 3, 7; 3; 2; < | 2*3*7; 3; 2; < | <",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 5, "den": 14},
                "frac2": {"num": 8, "den": 21},
                "denominators": [14, 21],
                "numbers": [14, 21],
                "lcm": 42,
                "lcm_factors": [2, 3, 7],
                "k1": 3,
                "k2": 2,
                "sign": "<"
            }, ensure_ascii=False),
            "hint": "14 = 2·7, 21 = 3·7. НСК(14, 21) = 42. Додаткові множники: k1 = 42:14 = 3, k2 = 42:21 = 2. Дроби: 15/42 < 16/42, тому 5/14 < 8/21."
        },
        # Task 7: 7/16 vs 11/24 (LCM = 48, k1 = 3, k2 = 2, 21/48 < 22/48, <)
        {
            "task_order": 7,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{7}{16} і \\frac{11}{24}\n1. Розкладіть знаменники 16 і 24 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "48; 3; 2; < | 2, 2, 2, 2, 3; 3; 2; < | 2*2*2*2*3; 3; 2; < | <",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 7, "den": 16},
                "frac2": {"num": 11, "den": 24},
                "denominators": [16, 24],
                "numbers": [16, 24],
                "lcm": 48,
                "lcm_factors": [2, 2, 2, 2, 3],
                "k1": 3,
                "k2": 2,
                "sign": "<"
            }, ensure_ascii=False),
            "hint": "16 = 2·2·2·2, 24 = 2·2·2·3. НСК(16, 24) = 48. Додаткові множники: k1 = 48:16 = 3, k2 = 48:24 = 2. Дроби: 21/48 < 22/48, тому 7/16 < 11/24."
        },
        # Task 8: 5/18 vs 7/24 (LCM = 72, k1 = 4, k2 = 3, 20/72 < 21/72, <)
        {
            "task_order": 8,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{5}{18} і \\frac{7}{24}\n1. Розкладіть знаменники 18 і 24 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "72; 4; 3; < | 2, 2, 2, 3, 3; 4; 3; < | 2*2*2*3*3; 4; 3; < | <",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 5, "den": 18},
                "frac2": {"num": 7, "den": 24},
                "denominators": [18, 24],
                "numbers": [18, 24],
                "lcm": 72,
                "lcm_factors": [2, 2, 2, 3, 3],
                "k1": 4,
                "k2": 3,
                "sign": "<"
            }, ensure_ascii=False),
            "hint": "18 = 2·3·3, 24 = 2·2·2·3. НСК(18, 24) = 72. Додаткові множники: k1 = 72:18 = 4, k2 = 72:24 = 3. Дроби: 20/72 < 21/72, тому 5/18 < 7/24."
        },
        # Task 9: 9/20 vs 13/30 (LCM = 60, k1 = 3, k2 = 2, 27/60 > 26/60, >)
        {
            "task_order": 9,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{9}{20} і \\frac{13}{30}\n1. Розкладіть знаменники 20 і 30 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "60; 3; 2; > | 2, 2, 3, 5; 3; 2; > | 2*2*3*5; 3; 2; > | >",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 9, "den": 20},
                "frac2": {"num": 13, "den": 30},
                "denominators": [20, 30],
                "numbers": [20, 30],
                "lcm": 60,
                "lcm_factors": [2, 2, 3, 5],
                "k1": 3,
                "k2": 2,
                "sign": ">"
            }, ensure_ascii=False),
            "hint": "20 = 2·2·5, 30 = 2·3·5. НСК(20, 30) = 60. Додаткові множники: k1 = 60:20 = 3, k2 = 60:30 = 2. Дроби: 27/60 > 26/60, тому 9/20 > 13/30."
        },
        # Task 10: 11/24 vs 17/36 (LCM = 72, k1 = 3, k2 = 2, 33/72 < 34/72, <)
        {
            "task_order": 10,
            "question": "Зведіть дроби до спільного знаменника та порівняйте їх:\n\\frac{11}{24} і \\frac{17}{36}\n1. Розкладіть знаменники 24 і 36 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Оберіть знак порівняння (<, >, =).",
            "task_type": "fraction_comparison_steps",
            "correct_answer": "72; 3; 2; < | 2, 2, 2, 3, 3; 3; 2; < | 2*2*2*3*3; 3; 2; < | <",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_compare",
                "frac1": {"num": 11, "den": 24},
                "frac2": {"num": 17, "den": 36},
                "denominators": [24, 36],
                "numbers": [24, 36],
                "lcm": 72,
                "lcm_factors": [2, 2, 2, 3, 3],
                "k1": 3,
                "k2": 2,
                "sign": "<"
            }, ensure_ascii=False),
            "hint": "24 = 2·2·2·3, 36 = 2·2·3·3. НСК(24, 36) = 72. Додаткові множники: k1 = 72:24 = 3, k2 = 72:36 = 2. Дроби: 33/72 < 34/72, тому 11/24 < 17/36."
        }
    ]
    upsert_topic_tasks(db, fraction_common_denom_topic.id, fraction_common_denom_tasks_data)

    # =========================================================================
    # 6th Grade Math: Addition and Subtraction of Fractions (with different denoms)
    # =========================================================================
    theory_fraction_add_sub_6 = """### ➕➖ Додавання і віднімання дробів з різними знаменниками (6 клас)

Щоб додати або відняти два дроби з різними знаменниками, їх спочатку потрібно **звести до спільного знаменника**, а потім виконати дію додавання чи віднімання над чисельниками.

---

#### 📌 Покроковий алгоритм розв'язання:

1. **Крок 1. Знайти найменший спільний знаменник:**
   - Розкладаємо знаменники обох дробів на прості множники.
   - Знаходимо найменше спільне кратне знаменників: $D = \\text{НСК}(b, d)$. Це і є найменший спільний знаменник.

2. **Крок 2. Знайти додаткові множники до кожного дробу:**
   - Для першого дробу: $k_1 = D : b$.
   - Для другого дробу: $k_2 = D : d$.

3. **Крок 3. Домножити чисельник і знаменник кожного дробу на його додатковий множник:**
   - Перший дріб: $\\frac{a \\cdot k_1}{b \\cdot k_1} = \\frac{a_1}{D}$.
   - Другий дріб: $\\frac{c \\cdot k_2}{d \\cdot k_2} = \\frac{c_1}{D}$.

4. **Крок 4. Додати або відняти чисельники:**
   - $\\frac{a_1}{D} + \\frac{c_1}{D} = \\frac{a_1 + c_1}{D}$ або $\\frac{a_1}{D} - \\frac{c_1}{D} = \\frac{a_1 - c_1}{D}$.
   - **Важливо:** Якщо результат є скоротним дробом — обов'язково **скорочуємо** його (ділимо чисельник і знаменник на їхній $\\text{НСД}$).
   - Якщо отримали неправильний дріб (чисельник більший за знаменник) — **виділяємо цілу частину** (записуємо у вигляді мішаного числа $W\\ \\frac{a}{b}$, наприклад `2 1/2` або `1 7/12`).

---

#### 💡 Приклад 1 (Додавання з виділенням цілої частини):
$$\\frac{3}{4} + \\frac{5}{6}$$

1. $4 = 2 \\cdot 2$, $6 = 2 \\cdot 3 \\implies \\text{НСК}(4, 6) = 2 \\cdot 2 \\cdot 3 = 12$.
2. Додаткові множники: $k_1 = 12 : 4 = 3$, $k_2 = 12 : 6 = 2$.
3. Зведення: $\\frac{3 \\cdot 3}{4 \\cdot 3} = \\frac{9}{12}$, $\\frac{5 \\cdot 2}{6 \\cdot 2} = \\frac{10}{12}$.
4. Додавання чисельників: $\\frac{9}{12} + \\frac{10}{12} = \\frac{19}{12} = 1\\frac{7}{12}$ (записуємо як `1 7/12`).

---

#### 💡 Приклад 2 (Віднімання):
$$\\frac{5}{12} - \\frac{1}{8}$$

1. $12 = 2 \\cdot 2 \\cdot 3$, $8 = 2 \\cdot 2 \\cdot 2 \\implies \\text{НСК}(12, 8) = 24$.
2. Додаткові множники: $k_1 = 24 : 12 = 2$, $k_2 = 24 : 8 = 3$.
3. Зведення: $\\frac{5 \\cdot 2}{12 \\cdot 2} = \\frac{10}{24}$, $\\frac{1 \\cdot 3}{8 \\cdot 3} = \\frac{3}{24}$.
4. Віднімання чисельників: $\\frac{10}{24} - \\frac{3}{24} = \\frac{7}{24}$.
"""

    fraction_add_sub_topic = db.query(Topic).filter_by(subject_id=subject.id, slug="math-6-fraction-add-sub").first()
    if not fraction_add_sub_topic:
        fraction_add_sub_topic = Topic(
            subject_id=subject.id,
            name="Додавання і віднімання дробів з різними знаменниками",
            slug="math-6-fraction-add-sub",
            room_code="math-6-fraction-add-sub",
            description="Покроковий алгоритм додавання і віднімання звичайних дробів з різними знаменниками: знаходження найменшого спільного знаменника (НСК), визначення додаткових множників, зведення дробів, обчислення суми чи різниці та скорочення або перетворення результату у мішане число.",
            theory_content=theory_fraction_add_sub_6,
            is_archived=False,
            sort_order=31
        )
        db.add(fraction_add_sub_topic)
        db.commit()
        db.refresh(fraction_add_sub_topic)
    else:
        fraction_add_sub_topic.room_code = "math-6-fraction-add-sub"
        fraction_add_sub_topic.name = "Додавання і віднімання дробів з різними знаменниками"
        fraction_add_sub_topic.description = "Покроковий алгоритм додавання і віднімання звичайних дробів з різними знаменниками: знаходження найменшого спільного знаменника (НСК), визначення додаткових множників, зведення дробів, обчислення суми чи різниці та скорочення або перетворення результату у мішане число."
        fraction_add_sub_topic.theory_content = theory_fraction_add_sub_6
        fraction_add_sub_topic.is_archived = False
        fraction_add_sub_topic.sort_order = 31
        db.commit()

    fraction_add_sub_tasks_data = [
        # Task 1: 1/4 + 1/6 (LCM = 12, k1 = 3, k2 = 2, 3/12 + 2/12 = 5/12)
        {
            "task_order": 1,
            "question": "Обчисліть суму дробів з різними знаменниками:\n\\frac{1}{4} + \\frac{1}{6}\n1. Розкладіть знаменники 4 і 6 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "12; 3; 2; 5/12 | 2, 2, 3; 3; 2; 5/12 | 2*2*3; 3; 2; 5/12 | 5/12",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "+",
                "frac1": {"num": 1, "den": 4},
                "frac2": {"num": 1, "den": 6},
                "denominators": [4, 6],
                "numbers": [4, 6],
                "lcm": 12,
                "lcm_factors": [2, 2, 3],
                "k1": 3,
                "k2": 2,
                "expanded1": {"num": 3, "den": 12},
                "expanded2": {"num": 2, "den": 12},
                "result_raw": "5/12",
                "result_mixed": "5/12"
            }, ensure_ascii=False),
            "hint": "4 = 2·2, 6 = 2·3. НСК(4, 6) = 12. k1 = 12:4 = 3, k2 = 12:6 = 2. 3/12 + 2/12 = 5/12."
        },
        # Task 2: 5/12 - 1/8 (LCM = 24, k1 = 2, k2 = 3, 10/24 - 3/24 = 7/24)
        {
            "task_order": 2,
            "question": "Обчисліть різницю дробів з різними знаменниками:\n\\frac{5}{12} - \\frac{1}{8}\n1. Розкладіть знаменники 12 і 8 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "24; 2; 3; 7/24 | 2, 2, 2, 3; 2; 3; 7/24 | 2*2*2*3; 2; 3; 7/24 | 7/24",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "-",
                "frac1": {"num": 5, "den": 12},
                "frac2": {"num": 1, "den": 8},
                "denominators": [12, 8],
                "numbers": [12, 8],
                "lcm": 24,
                "lcm_factors": [2, 2, 2, 3],
                "k1": 2,
                "k2": 3,
                "expanded1": {"num": 10, "den": 24},
                "expanded2": {"num": 3, "den": 24},
                "result_raw": "7/24",
                "result_mixed": "7/24"
            }, ensure_ascii=False),
            "hint": "12 = 2·2·3, 8 = 2·2·2. НСК(12, 8) = 24. k1 = 24:12 = 2, k2 = 24:8 = 3. 10/24 - 3/24 = 7/24."
        },
        # Task 3: 1/6 + 1/12 (LCM = 12, k1 = 2, k2 = 1, 2/12 + 1/12 = 3/12 = 1/4)
        {
            "task_order": 3,
            "question": "Обчисліть суму дробів з різними знаменниками:\n\\frac{1}{6} + \\frac{1}{12}\n1. Розкладіть знаменники 6 і 12 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "12; 2; 1; 1/4 | 12; 2; 1; 3/12 | 2, 2, 3; 2; 1; 1/4 | 2, 2, 3; 2; 1; 3/12 | 1/4 | 3/12",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "+",
                "frac1": {"num": 1, "den": 6},
                "frac2": {"num": 1, "den": 12},
                "denominators": [6, 12],
                "numbers": [6, 12],
                "lcm": 12,
                "lcm_factors": [2, 2, 3],
                "k1": 2,
                "k2": 1,
                "expanded1": {"num": 2, "den": 12},
                "expanded2": {"num": 1, "den": 12},
                "result_raw": "3/12",
                "result_mixed": "1/4"
            }, ensure_ascii=False),
            "hint": "6 = 2·3, 12 = 2·2·3. НСК(6, 12) = 12. k1 = 12:6 = 2, k2 = 12:12 = 1. 2/12 + 1/12 = 3/12 = 1/4."
        },
        # Task 4: 3/4 + 5/6 (LCM = 12, k1 = 3, k2 = 2, 9/12 + 10/12 = 19/12 = 1 7/12)
        {
            "task_order": 4,
            "question": "Обчисліть суму дробів з різними знаменниками:\n\\frac{3}{4} + \\frac{5}{6}\n1. Розкладіть знаменники 4 і 6 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "12; 3; 2; 1 7/12 | 12; 3; 2; 1_7/12 | 2, 2, 3; 3; 2; 1 7/12 | 1 7/12 | 1_7/12",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "+",
                "frac1": {"num": 3, "den": 4},
                "frac2": {"num": 5, "den": 6},
                "denominators": [4, 6],
                "numbers": [4, 6],
                "lcm": 12,
                "lcm_factors": [2, 2, 3],
                "k1": 3,
                "k2": 2,
                "expanded1": {"num": 9, "den": 12},
                "expanded2": {"num": 10, "den": 12},
                "result_raw": "19/12",
                "result_mixed": "1 7/12"
            }, ensure_ascii=False),
            "hint": "4 = 2·2, 6 = 2·3. НСК(4, 6) = 12. k1 = 12:4 = 3, k2 = 12:6 = 2. 9/12 + 10/12 = 19/12 = 1 7/12."
        },
        # Task 5: 7/10 - 2/15 (LCM = 30, k1 = 3, k2 = 2, 21/30 - 4/30 = 17/30)
        {
            "task_order": 5,
            "question": "Обчисліть різницю дробів з різними знаменниками:\n\\frac{7}{10} - \\frac{2}{15}\n1. Розкладіть знаменники 10 і 15 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "30; 3; 2; 17/30 | 2, 3, 5; 3; 2; 17/30 | 2*3*5; 3; 2; 17/30 | 17/30",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "-",
                "frac1": {"num": 7, "den": 10},
                "frac2": {"num": 2, "den": 15},
                "denominators": [10, 15],
                "numbers": [10, 15],
                "lcm": 30,
                "lcm_factors": [2, 3, 5],
                "k1": 3,
                "k2": 2,
                "expanded1": {"num": 21, "den": 30},
                "expanded2": {"num": 4, "den": 30},
                "result_raw": "17/30",
                "result_mixed": "17/30"
            }, ensure_ascii=False),
            "hint": "10 = 2·5, 15 = 3·5. НСК(10, 15) = 30. k1 = 30:10 = 3, k2 = 30:15 = 2. 21/30 - 4/30 = 17/30."
        },
        # Task 6: 5/6 + 7/8 (LCM = 24, k1 = 4, k2 = 3, 20/24 + 21/24 = 41/24 = 1 17/24)
        {
            "task_order": 6,
            "question": "Обчисліть суму дробів з різними знаменниками:\n\\frac{5}{6} + \\frac{7}{8}\n1. Розкладіть знаменники 6 і 8 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "24; 4; 3; 1 17/24 | 24; 4; 3; 1_17/24 | 2, 2, 2, 3; 4; 3; 1 17/24 | 1 17/24 | 1_17/24",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "+",
                "frac1": {"num": 5, "den": 6},
                "frac2": {"num": 7, "den": 8},
                "denominators": [6, 8],
                "numbers": [6, 8],
                "lcm": 24,
                "lcm_factors": [2, 2, 2, 3],
                "k1": 4,
                "k2": 3,
                "expanded1": {"num": 20, "den": 24},
                "expanded2": {"num": 21, "den": 24},
                "result_raw": "41/24",
                "result_mixed": "1 17/24"
            }, ensure_ascii=False),
            "hint": "6 = 2·3, 8 = 2·2·2. НСК(6, 8) = 24. k1 = 24:6 = 4, k2 = 24:8 = 3. 20/24 + 21/24 = 41/24 = 1 17/24."
        },
        # Task 7: 8/15 - 3/10 (LCM = 30, k1 = 2, k2 = 3, 16/30 - 9/30 = 7/30)
        {
            "task_order": 7,
            "question": "Обчисліть різницю дробів з різними знаменниками:\n\\frac{8}{15} - \\frac{3}{10}\n1. Розкладіть знаменники 15 і 10 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "30; 2; 3; 7/30 | 2, 3, 5; 2; 3; 7/30 | 2*3*5; 2; 3; 7/30 | 7/30",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "-",
                "frac1": {"num": 8, "den": 15},
                "frac2": {"num": 3, "den": 10},
                "denominators": [15, 10],
                "numbers": [15, 10],
                "lcm": 30,
                "lcm_factors": [2, 3, 5],
                "k1": 2,
                "k2": 3,
                "expanded1": {"num": 16, "den": 30},
                "expanded2": {"num": 9, "den": 30},
                "result_raw": "7/30",
                "result_mixed": "7/30"
            }, ensure_ascii=False),
            "hint": "15 = 3·5, 10 = 2·5. НСК(15, 10) = 30. k1 = 30:15 = 2, k2 = 30:10 = 3. 16/30 - 9/30 = 7/30."
        },
        # Task 8: 7/12 + 11/18 (LCM = 36, k1 = 3, k2 = 2, 21/36 + 22/36 = 43/36 = 1 7/36)
        {
            "task_order": 8,
            "question": "Обчисліть суму дробів з різними знаменниками:\n\\frac{7}{12} + \\frac{11}{18}\n1. Розкладіть знаменники 12 і 18 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "36; 3; 2; 1 7/36 | 36; 3; 2; 1_7/36 | 2, 2, 3, 3; 3; 2; 1 7/36 | 1 7/36 | 1_7/36",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "+",
                "frac1": {"num": 7, "den": 12},
                "frac2": {"num": 11, "den": 18},
                "denominators": [12, 18],
                "numbers": [12, 18],
                "lcm": 36,
                "lcm_factors": [2, 2, 3, 3],
                "k1": 3,
                "k2": 2,
                "expanded1": {"num": 21, "den": 36},
                "expanded2": {"num": 22, "den": 36},
                "result_raw": "43/36",
                "result_mixed": "1 7/36"
            }, ensure_ascii=False),
            "hint": "12 = 2·2·3, 18 = 2·3·3. НСК(12, 18) = 36. k1 = 36:12 = 3, k2 = 36:18 = 2. 21/36 + 22/36 = 43/36 = 1 7/36."
        },
        # Task 9: 11/24 - 5/36 (LCM = 72, k1 = 3, k2 = 2, 33/72 - 10/72 = 23/72)
        {
            "task_order": 9,
            "question": "Обчисліть різницю дробів з різними знаменниками:\n\\frac{11}{24} - \\frac{5}{36}\n1. Розкладіть знаменники 24 і 36 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "72; 3; 2; 23/72 | 2, 2, 2, 3, 3; 3; 2; 23/72 | 2*2*2*3*3; 3; 2; 23/72 | 23/72",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "-",
                "frac1": {"num": 11, "den": 24},
                "frac2": {"num": 5, "den": 36},
                "denominators": [24, 36],
                "numbers": [24, 36],
                "lcm": 72,
                "lcm_factors": [2, 2, 2, 3, 3],
                "k1": 3,
                "k2": 2,
                "expanded1": {"num": 33, "den": 72},
                "expanded2": {"num": 10, "den": 72},
                "result_raw": "23/72",
                "result_mixed": "23/72"
            }, ensure_ascii=False),
            "hint": "24 = 2·2·2·3, 36 = 2·2·3·3. НСК(24, 36) = 72. k1 = 72:24 = 3, k2 = 72:36 = 2. 33/72 - 10/72 = 23/72."
        },
        # Task 10: 7/10 + 4/5 (LCM = 10, k1 = 1, k2 = 2, 7/10 + 8/10 = 15/10 = 1 5/10 = 1 1/2)
        {
            "task_order": 10,
            "question": "Обчисліть суму дробів з різними знаменниками:\n\\frac{7}{10} + \\frac{4}{5}\n1. Розкладіть знаменники 10 і 5 на прості множники та знайдіть їх НСК.\n2. Знайдіть додаткові множники до кожного дробу.\n3. Зведіть дроби до спільного знаменника.\n4. Обчисліть результат (за потреби скоротіть дріб або запишіть мішане число, наприклад 1 1/2).",
            "task_type": "fraction_add_sub_steps",
            "correct_answer": "10; 1; 2; 1 1/2 | 10; 1; 2; 1_1/2 | 2, 5; 1; 2; 1 1/2 | 1 1/2 | 1_1/2",
            "options_json": json.dumps({
                "mode": "fraction_common_denom_add_sub",
                "operation": "+",
                "frac1": {"num": 7, "den": 10},
                "frac2": {"num": 4, "den": 5},
                "denominators": [10, 5],
                "numbers": [10, 5],
                "lcm": 10,
                "lcm_factors": [2, 5],
                "k1": 1,
                "k2": 2,
                "expanded1": {"num": 7, "den": 10},
                "expanded2": {"num": 8, "den": 10},
                "result_raw": "15/10",
                "result_mixed": "1 1/2"
            }, ensure_ascii=False),
            "hint": "10 = 2·5, 5 = 5. НСК(10, 5) = 10. k1 = 10:10 = 1, k2 = 10:5 = 2. 7/10 + 8/10 = 15/10 = 1 5/10 = 1 1/2."
        }
    ]
    upsert_topic_tasks(db, fraction_add_sub_topic.id, fraction_add_sub_tasks_data)

    # ==========================================
    # 8th Grade: Informatics (Subject & Topics)
    # ==========================================
    subject_info = db.query(Subject).filter_by(grade_id=grade8.id, slug="informatics").first()
    if not subject_info:
        subject_info = Subject(
            grade_id=grade8.id,
            name="Інформатика",
            slug="informatics",
            icon="laptop-code",
            sort_order=1
        )
        db.add(subject_info)
        db.commit()
        db.refresh(subject_info)

    theory_informatics = """### 💻 Інформатика 8 клас: Архіви даних. Стиснення даних

---

#### 📂 Навчальні матеріали та файли до уроку:
- 📊 **Презентація уроку (Слайди):** [Завантажити Informatyka_8_Stysnennia_danykh_i_arkhivuvannia.pptx](/static/materials/8class/compress_archive01/Informatyka_8_Stysnennia_danykh_i_arkhivuvannia.pptx)
- 📄 **Текстовий файл для практики 1:** [Завантажити archive_lesson1.txt (420 КБ)](/static/materials/8class/compress_archive01/archive_lesson1.txt)
- 📝 **Документ Word для практики 2:** [Завантажити franko-ivan-iakovych-farbovanyy-lys.docx (24 КБ)](/static/materials/8class/compress_archive01/franko-ivan-iakovych-farbovanyy-lys.docx)
- 🖼️ **Фотографія для практики 3 (Стиснення фото):** [Завантажити vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg (11.7 МБ)](/static/materials/8class/compress_archive01/vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg)

---

#### 📑 Короткий конспект уроку:

1. **Що таке стиснення даних?**
   - **Стиснення даних** — це процес перетворення інформації для зменшення її обсягу (розміру файлу) з метою економії місця на носії та прискорення передачі мережею.

2. **Два основні види стиснення:**
   - 🟢 **Стиснення БЕЗ ВТРАТ (Lossless):** Після розпакування дані відновлюються на 100% точно до кожного байту. Застосовується для: текстів, документів, програм, баз даних. Формати: `ZIP`, `7z`, `RAR`, `PNG`.
   - 🟡 **Стиснення З ВТРАТАМИ (Lossy):** Алгоритм відкидає деталі, які найменш помітні людському оку чи слуху. Дозволяє зменшити обсяг у десятки разів, але оригінал відновити неможливо. Застосовується для: фото, аудіо, відео. Формати: `JPEG`, `MP3`, `MP4`.

3. **Формули розрахунку стиснення:**
   - **Коефіцієнт стиснення ($K$):** $K = \frac{\\text{Початковий розмір}}{\\text{Стиснений розмір}}$ *(показує, у скільки разів зменшився файл)*.
   - **Відсоток економії:** $\\text{Економія (\\%)} = \\left(1 - \\frac{\\text{Стиснений розмір}}{\\text{Початковий розмір}}\\right) \\times 100\\%$.

4. **Чому різні файли стискаються по-різному?**
   - Файли з повторюваною структурою (`.txt`) стискаються у **сотні разів** ($K \\approx 327$).
   - Файли, що вже містять внутрішнє стиснення (`.docx`, `.jpeg`, `.mp3`), під час повторного архівування в ZIP майже не змінюють розмір ($K \\approx 1.0 - 1.1$).

5. **Безпека архівів:**
   - Пароль захищає від несанкціонованого доступу, але не робить невідомий файл безпечним. Пам'ятайте: **Архівування $\\neq$ Резервна копія $\\neq$ Антивірус**.
"""

    info_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-compress").first()
    if not info_topic:
        info_topic = Topic(
            subject_id=subject_info.id,
            name="Архіви даних. Стиснення даних",
            slug="info-8-compress",
            room_code="info-8-compress",
            description="Учбовий матеріал (слайди), практичні дослідження коефіцієнтів стиснення текстових файлів та візуальне стиснення зображень.",
            theory_content=theory_informatics,
            sort_order=1
        )
        db.add(info_topic)
        db.commit()
        db.refresh(info_topic)
    else:
        info_topic.room_code = "info-8-compress"
        info_topic.name = "Архіви даних. Стиснення даних"
        info_topic.description = "Учбовий матеріал (слайди), практичні дослідження коефіцієнтів стиснення текстових файлів та візуальне стиснення зображень."
        info_topic.theory_content = theory_informatics
        info_topic.sort_order = 1
        db.commit()

    # Seed 10 practical and theoretical tasks for informatics
    tasks_informatics_data = [
        {
            "task_order": 1,
            "question": "Що є головною метою стиснення даних?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Зменшення обсягу даних для економії пам'яті та прискорення передавання мережею"},
                {"key": "B", "text": "Збільшення розміру файлу для кращого збереження"},
                {"key": "C", "text": "Автоматичне видалення вірусів з комп'ютера"},
                {"key": "D", "text": "Переклад тексту файлу іншими мовами"}
            ], ensure_ascii=False),
            "hint": "Стиснення даних зменшує їх обсяг, щоб файли займали менше місця і швидше завантажувалися."
        },
        {
            "task_order": 2,
            "question": "Який вид стиснення використовується для текстових файлів, програм і баз даних, де неприпустима втрата жодного байта чи символу?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Стиснення без втрат (Lossless) — після розпакування відновлюється 100% точна копія"},
                {"key": "B", "text": "Стиснення з втратами (Lossy) — відкидається частина символів для економії"},
                {"key": "C", "text": "Візуальне стиснення з розмиттям тексту"},
                {"key": "D", "text": "Часткове видалення випадкових слів"}
            ], ensure_ascii=False),
            "hint": "Для програм і документів застосовують тільки стиснення БЕЗ втрат (ZIP, 7z)."
        },
        {
            "task_order": 3,
            "question": "Практика з файлом archive_lesson1.txt: Початковий розмір файлу становить 430 000 байт (~420 КБ). Заархівуйте цей файл у формат ZIP (через архіватор або вбудовану лабораторію). Розмір отриманого архіву становить приблизно 1 315 байт (~1.3 КБ). Обчисліть, у скільки разів зменшився файл (коефіцієнт стиснення K = 430000 / 1315). Введіть округлене ціле число (у скільки разів):",
            "task_type": "input_number",
            "correct_answer": "327|327x|327х|327 разів|320-335",
            "options_json": None,
            "hint": "Поділіть 430 000 на 1 315: 430000 / 1315 ≈ 327 разів!"
        },
        {
            "task_order": 4,
            "question": "Практика з документом franko-ivan-iakovych-farbovanyy-lys.docx: Початковий розмір файлу становить 24 318 байт (~23.7 КБ). Спробуйте заархівувати цей файл у ZIP. Отриманий архів займає приблизно 21 536 байт (~21 КБ). Обчисліть коефіцієнт стиснення K (K = 24318 / 21536). Введіть число з точністю до десятих або сотих (наприклад 1.1 або 1.13):",
            "task_type": "text",
            "correct_answer": "1.13|1.1|1.13x|1.13х|1.1x",
            "options_json": None,
            "hint": "Поділіть 24318 на 21536: вийде приблизно 1.13 (обсяг зменшився лише в 1.13 раза)."
        },
        {
            "task_order": 5,
            "question": "Чому звичайний текстовий файл .txt стиснувся в ~327 разів, а документ .docx — лише в ~1.13 раза?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Файл .docx вже сам по собі є внутрішнім ZIP-архівом XML-документів, тому повторне стиснення майже не дає ефекту"},
                {"key": "B", "text": "Архіватори не вміють працювати з українським текстом казок"},
                {"key": "C", "text": "Файл .txt містить віруси, які видаляються при архівації"},
                {"key": "D", "text": "У документах .docx заборонено зменшення розміру"}
            ], ensure_ascii=False),
            "hint": "Файли .docx, .xlsx, .pptx є архівами ZIP, усередині яких уже запаковано XML-структури та ресурси."
        },
        {
            "task_order": 6,
            "question": "Практика з фотографією vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg: Початковий розмір становить 11 735 063 байт (~11.74 МБ). Стисніть якість зображення (за допомогою лабораторії або графічного редактора) так, щоб на камінцях з'явилися помітні артефакти стиснення, а розмір зменшився приблизно до 1 173 500 байт (~1.17 МБ). У скільки разів було стиснуто зображення (11.74 / 1.17)?",
            "task_type": "input_number",
            "correct_answer": "10|10x|10х|10 разів",
            "options_json": None,
            "hint": "11.74 МБ / 1.17 МБ = 10 разів (розмір зменшився в 10 разів при помітній втраті дрібних деталей)."
        },
        {
            "task_order": 7,
            "question": "Якщо ми стиснемо зображення максимально низькою якістю до розміру 60 КБ (0.06 МБ), воно стане сильно розмитим та пікселізованим. У скільки приблизно разів зменшився розмір від початкових 11 740 КБ до 60 КБ (11740 / 60)?",
            "task_type": "input_number",
            "correct_answer": "195|196|200|190-200|195.6",
            "options_json": None,
            "hint": "11740 КБ / 60 КБ ≈ 195-200 разів!"
        },
        {
            "task_order": 8,
            "question": "Практика: спробуйте заархівувати фотографію JPEG (11.74 МБ) архіватором ZIP. Розмір ZIP-архіву вийшов 11.68 МБ. Який коефіцієнт стиснення (у скільки разів зменшився файл: 11.74 / 11.68)?",
            "task_type": "text",
            "correct_answer": "1|1.0|1.00|1x|1х",
            "options_json": None,
            "hint": "11.74 / 11.68 ≈ 1.0 (файл майже не змінив свій розмір, оскільки JPEG уже містить стиснені дані)."
        },
        {
            "task_order": 9,
            "question": "Для яких типів файлів доцільно застосовувати стиснення З ВТРАТАМИ (Lossy), а для яких — виключно БЕЗ ВТРАТ (Lossless)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "З втратами — для фото, відео та аудіо; без втрат — для тексту, програм, таблиць та баз даних"},
                {"key": "B", "text": "З втратами — для програм і коду; без втрат — для фотографій"},
                {"key": "C", "text": "Для всіх типів даних використовується лише стиснення з втратами"},
                {"key": "D", "text": "Для всіх файлів завжди використовується однаковий алгоритм"}
            ], ensure_ascii=False),
            "hint": "Людське око чи слух не помічають незначних втрат у фото/аудіо, але в програмі чи тексті втрата навіть одного символу призведе до помилки."
        },
        {
            "task_order": 10,
            "question": "Чи гарантує встановлення пароля на ZIP/7z архів, що файли всередині не містять комп'ютерних вірусів, якщо архів завантажено з ненадійного сайту?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Ні, пароль лише захищає від стороннього перегляду, але не робить невідомий файл безпечним"},
                {"key": "B", "text": "Так, пароль автоматично знищує всі віруси всередині архіву"},
                {"key": "C", "text": "Так, антивіруси не потрібні, якщо на файлі є пароль"},
                {"key": "D", "text": "Пароль змінює тип файлу на безпечний"}
            ], ensure_ascii=False),
            "hint": "Пам'ятайте правило зі слайдів: Архівування ≠ Резервна копія ≠ Антивірус. Пароль захищає від відкриття, а не від вірусів."
        }
    ]

    upsert_topic_tasks(db, info_topic.id, tasks_informatics_data)

    theory_archives_8 = """### 💻 Практична робота: «Операції з архівами даних» (8 клас)

**Тема:** Операції з архівами даних (перегляд вмісту, розархівація, створення нових архівів).  
**Мета:** Набути практичних навичок роботи з архівами для оптимізації збереження дискового простору та ефективної передачі даних мережею; навчитися досліджувати вміст стиснених папок, видобувати файли та створювати власні архіви за допомогою сучасних архіваторів (`7-Zip`, `WinRAR`) або системних засобів ОС.  
**Обладнання та програмне забезпечення:** Персональний комп'ютер, файловий менеджер (Провідник), встановлені програми-архіватори (`7-Zip`, `WinRAR` або вбудовані засоби Windows/Linux).

---

#### 📁 Вихідні матеріали для практичної роботи:
- 📦 **Архів для дослідження та розпакування:** [Завантажити compress_archive01.zip (11.7 МБ)](/static/materials/8class/operation_with_archives/compress_archive01.zip)
- 🖼️ **Зображення 1:** [Завантажити 6711626.png (4.4 КБ)](/static/materials/8class/operation_with_archives/6711626.png)
- 🖼️ **Зображення 2:** [Завантажити 742940.png (5.2 КБ)](/static/materials/8class/operation_with_archives/742940.png)
- 📝 **Текстовий документ:** [Завантажити franko-ivan-iakovych-kameniari647.docx (9.5 КБ)](/static/materials/8class/operation_with_archives/franko-ivan-iakovych-kameniari647.docx)
- 📑 **Комплексний документ із малюнками:** [Завантажити тексти з малюнками.docx (16.3 МБ)](/static/materials/8class/operation_with_archives/тексти%20з%20малюнками.docx)

---

#### 📋 Покроковий хід виконання практичної роботи:

##### Етап 1. Підготовка робочого простору
1. На Робочому столі або у своїй робочій папці створіть нову папку з назвою у форматі: `Практична_Архіви_Прізвище_Клас` (наприклад, `Практична_Архіви_Шевченко_8Б`).
2. Завантажте всі 5 вихідних файлів у вашу новостворену робочу папку.

---

##### Етап 2. Дослідження та розпакування архіву `compress_archive01.zip`
1. **Перегляд вмісту без видобування:**
   - Відкрийте файл `compress_archive01.zip` подвійним кліком миші або через контекстне меню за допомогою архіватора (`7-Zip` ➔ `Відкрити архів` або `WinRAR`).
   - Дослідіть перелік файлів, які зберігаються всередині архіву:
     - `franko-ivan-iakovych-farbovanyy-lys.docx`
     - `vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg`
     - `Informatyka_8_Stysnennia_danykh_i_arkhivuvannia.pptx`
     - `archive_lesson1.txt`
   - Зверніть увагу на колонки `Розмір` (початковий) та `Стиснений розмір` у вікні архіватора. Зверніть увагу, як значно скорочується розмір текстових файлів порівняно з уже стисненими зображеннями.
2. **Розпакування (видобування) даних:**
   - Виконайте розпакування архіву:
     - **Через контекстне меню:** Клікніть правою кнопкою миші на `compress_archive01.zip` ➔ виберіть `7-Zip` / `WinRAR` ➔ `Видобути до "compress_archive01\"` (або `Видобути все...`).
     - **З вікна програми:** Натисніть кнопку `Видобути` (`Extract`) на панелі інструментів архіватора та вкажіть вашу робочу папку.
   - Переконайтеся, що всі 4 файли успішно розархівовано та вони доступні для відкриття.

---

##### Етап 3. Створення нового архіву з окремих файлів
1. Поверніться до робочої папки.
2. Виділіть **всі інші 4 вихідні файли** (крім архіву `compress_archive01.zip` та створеної папки з розпакованими файлами):
   - `6711626.png`
   - `742940.png`
   - `franko-ivan-iakovych-kameniari647.docx`
   - `тексти з малюнками.docx`
3. Натисніть правою кнопкою миші на виділених файлах та запакуйте їх в один спільний архів, використовуючи доступний архіватор:
   - **Якщо встановлено 7-Zip:** `7-Zip` ➔ `Додати до архіву...` ➔ задайте ім'я: `Мій_Архів_Прізвище.7z` або `Мій_Архів_Прізвище.zip` ➔ натисніть `OK`.
   - **Якщо встановлено WinRAR:** `Додати до архіву...` (`Add to archive...`) ➔ ім'я: `Мій_Архів_Прізвище.rar` (або `.zip`) ➔ натисніть `OK`.
   - **Вбудовані засоби Windows:** `Надіслати` ➔ `Стиснута ZIP-папка` ➔ перейменуйте створений файл на `Мій_Архів_Прізвище.zip`.

---

##### Етап 4. Аналіз ефективності стиснення (Звіт та тестування)
1. Порівняйте сумарний розмір 4 початкових файлів із розміром створеного вами архіву.
2. Дайте відповіді на контрольні запитання та завдання у вкладці «Завдання».
"""

    archives_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-archive-operations").first()
    if not archives_topic:
        archives_topic = Topic(
            subject_id=subject_info.id,
            name="Практична робота. Операції з архівами",
            slug="info-8-archive-operations",
            room_code="info-8-archive-operations",
            description="Практична робота: завантаження вихідних файлів, перегляд вмісту та розпакування ZIP-архіву, створення власного архіву (WinRAR, 7-Zip, засоби ОС).",
            theory_content=theory_archives_8,
            sort_order=2
        )
        db.add(archives_topic)
        db.commit()
        db.refresh(archives_topic)
    else:
        archives_topic.name = "Практична робота. Операції з архівами"
        archives_topic.room_code = "info-8-archive-operations"
        archives_topic.description = "Практична робота: завантаження вихідних файлів, перегляд вмісту та розпакування ZIP-архіву, створення власного архіву (WinRAR, 7-Zip, засоби ОС)."
        archives_topic.theory_content = theory_archives_8
        archives_topic.sort_order = 2
        db.commit()

    archives_tasks = [
        (1, "Скільки всього вихідних файлів необхідно завантажити для початку практичної роботи з теми «Операції з архівами»?", "choice", "A", [
            {"key": "A", "text": "5 файлів (1 zip-архів, 2 зображення png, 2 документи docx)"},
            {"key": "B", "text": "Тільки 1 файл"},
            {"key": "C", "text": "10 файлів"},
            {"key": "D", "text": "3 файли"}
        ], "У папці матеріалів міститься 5 файлів: compress_archive01.zip, 6711626.png, 742940.png, franko-ivan-iakovych-kameniari647.docx та тексти з малюнками.docx."),

        (2, "Які файли містяться всередині архіву compress_archive01.zip при перегляді без розархівації?", "choice", "A", [
            {"key": "A", "text": "4 файли: презентація pptx, казка «Фарбований лис» docx, фото jpeg та текстовий файл txt"},
            {"key": "B", "text": "Лише один порожній текстовий документ"},
            {"key": "C", "text": "Тільки вірш «Каменярі»"},
            {"key": "D", "text": "Виключно відеофайли"}
        ], "Всередині compress_archive01.zip знаходяться: franko-ivan-iakovych-farbovanyy-lys.docx, vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg, Informatyka_8_Stysnennia_danykh_i_arkhivuvannia.pptx та archive_lesson1.txt."),

        (3, "Яка дія виконує видобування (розпакування) всіх файлів з compress_archive01.zip на комп'ютері?", "choice", "A", [
            {"key": "A", "text": "Контекстне меню ➔ 7-Zip / WinRAR ➔ «Видобути до...» (або «Видобути все...» у Провіднику)"},
            {"key": "B", "text": "Перейменування розширення .zip на .txt"},
            {"key": "C", "text": "Відкриття файлу у Microsoft Word"},
            {"key": "D", "text": "Видалення архіву в Кошик"}
        ], "Для розархівації використовують команди видобування (Extract) в архіваторах 7-Zip/WinRAR або стандартному Провіднику."),

        (4, "Скільки інших окремих файлів (крім compress_archive01.zip) потрібно запакувати в один спільний архів на Етапі 3 практичної роботи?", "choice", "A", [
            {"key": "A", "text": "4 файли (6711626.png, 742940.png, franko-ivan-iakovych-kameniari647.docx та тексти з малюнками.docx)"},
            {"key": "B", "text": "Тільки 2 файли зображень"},
            {"key": "C", "text": "1 файл"},
            {"key": "D", "text": "5 файлів"}
        ], "Потрібно запакувати 4 файли: 6711626.png, 742940.png, franko-ivan-iakovych-kameniari647.docx та тексти з малюнками.docx."),

        (5, "Які програми-архіватори або засоби операційної системи можна використати для створення нового архіву на комп'ютері?", "choice", "A", [
            {"key": "A", "text": "7-Zip, WinRAR або вбудовані засоби Windows («Надіслати ➔ Стиснута ZIP-папка»)"},
            {"key": "B", "text": "Блокнот (Notepad) та Калькулятор"},
            {"key": "C", "text": "Google Chrome або Mozilla Firefox"},
            {"key": "D", "text": "Paint та Фотографії"}
        ], "Для створення архівів призначені спеціалізовані програми-архіватори (7-Zip, WinRAR) або засоби ОС."),

        (6, "Документ «тексти з малюнками.docx» має початковий розмір ~16.3 МБ (16 325 789 байт). Після додавання до ZIP-архіву його розмір зменшився лише до ~16.2 МБ. Чому ступінь стиснення такий малий?", "choice", "A", [
            {"key": "A", "text": "Формат .docx уже сам по собі є ZIP-контейнером зі стисненими малюнками та XML, тому повторне стиснення майже не дає ефекту"},
            {"key": "B", "text": "Архіватори не вміють працювати з документами Word"},
            {"key": "C", "text": "Всі малюнки у документі були автоматично видалені архіватором"},
            {"key": "D", "text": "Це заборонено операційною системою"}
        ], "Сучасні формати MS Office (.docx, .xlsx, .pptx) вже використовують внутрішнє ZIP-стиснення, тому повторна архівація істотно не зменшує їхній розмір."),

        (7, "Два графічні файли (6711626.png ~ 4.4 КБ та 742940.png ~ 5.2 КБ) разом із віршем «Каменярі» (~ 9.5 КБ) мають сумарний розмір близько 19.1 КБ. Скільки це приблизно у байтах? (19.1 × 1024 байт):", "choice", "A", [
            {"key": "A", "text": "Близько 19 558 байт (~19.1 × 1024)"},
            {"key": "B", "text": "Рівно 1 024 байти"},
            {"key": "C", "text": "Близько 1 910 байт"},
            {"key": "D", "text": "Понад 191 000 байт"}
        ], "19.1 КБ × 1024 байт ≈ 19 558 байт (в 1 кілобайті міститься 1024 байти)."),

        (8, "У чому полягає головна перевага створення одного спільного архіву з групи файлів, навіть якщо їхній загальний розмір зменшився незначно?", "choice", "A", [
            {"key": "A", "text": "Об'єднання багатьох різних файлів у єдиний пакет для швидкого надсилання електронною поштою / месенджером та збереження цілісності"},
            {"key": "B", "text": "Автоматичне покращення якості всіх зображень"},
            {"key": "C", "text": "Перетворення всіх файлів на формат PDF"},
            {"key": "D", "text": "Видалення всіх помилок у текстах документів"}
        ], "Архівування дозволяє передавати групу файлів як один зручний файл, зберігаючи їх структуру та назви."),

        (9, "Що обов'язково необхідно перевірити після виконання операції розпакування (видобування) архіву?", "choice", "A", [
            {"key": "A", "text": "Що всі файли успішно видобуто, їхня кількість збігається з вмістом архіву та вони коректно відкриваються"},
            {"key": "B", "text": "Що початковий архів автоматично стерся з диска"},
            {"key": "C", "text": "Що розширення всіх файлів змінилося на .exe"},
            {"key": "D", "text": "Що всі файли стали однакового розміру"}
        ], "Після розпакування завжди перевіряють повноту й працездатність отриманих файлів.")
    ]

    arch_tasks = [
        {
            "task_order": order,
            "question": question,
            "task_type": task_type,
            "correct_answer": answer,
            "options_json": json.dumps(options, ensure_ascii=False) if options else None,
            "hint": hint
        }
        for order, question, task_type, answer, options, hint in archives_tasks
    ]
    upsert_topic_tasks(db, archives_topic.id, arch_tasks)

    # =========================================================================
    # 8th Grade: Informatics Topic 3 - Final Lesson on Compression & Archives
    # =========================================================================
    theory_final_archives_8 = """### 💻 Підсумковий урок: Стиснення даних і операції з архівами (8 клас)

**Тема:** Узагальнення та систематизація знань з теми «Стиснення даних та операції з архівами».  
**Мета:** Закріпити теоретичні поняття стиснення без втрат і з втратами, формули розрахунку коефіцієнта стиснення $K$ та відсотка економії, практичні навички дослідження, розпакування та створення архівів у програмах 7-Zip, WinRAR і засобах операційної системи.

---

#### 📂 Вихідні матеріали для практичного блоку:
Вихідні файли практичної роботи доступні для завантаження:
- 📦 **Початковий архів:** [Завантажити compress_archive01.zip (11.7 МБ)](/static/materials/8class/operation_with_archives/compress_archive01.zip)
- 🖼️ **Зображення 1:** [Завантажити 6711626.png (4.4 КБ)](/static/materials/8class/operation_with_archives/6711626.png)
- 🖼️ **Зображення 2:** [Завантажити 742940.png (5.2 КБ)](/static/materials/8class/operation_with_archives/742940.png)
- 📝 **Документ «Каменярі»:** [Завантажити franko-ivan-iakovych-kameniari647.docx (9.5 КБ)](/static/materials/8class/operation_with_archives/franko-ivan-iakovych-kameniari647.docx)
- 📑 **Комплексний документ:** [Завантажити тексти з малюнками.docx (16.3 МБ)](/static/materials/8class/operation_with_archives/тексти%20з%20малюнками.docx)

---

#### 📋 Покроковий практичний план:
1. **Перегляд вмісту архіву:** Відкрийте `compress_archive01.zip` без видобування та перегляньте його вміст (містить 4 файли: презентацію `Informatyka_8_Stysnennia_danykh_i_arkhivuvannia.pptx`, казку `franko-ivan-iakovych-farbovanyy-lys.docx`, фото `vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg` та текстовий файл `archive_lesson1.txt`).
2. **Розпакування:** Видобудьте всі файли з архіву в окрему робочу папку (`Видобути до...`).
3. **Створення власного архіву:** Виділіть інші 4 окремі файли (`6711626.png`, `742940.png`, `franko-ivan-iakovych-kameniari647.docx`, `тексти з малюнками.docx`) та запакуйте їх в один спільний архів (`Мій_Архів_Прізвище.zip` або `.7z` / `.rar`).
4. **Аналіз ефективності:** Порівняйте початковий сумарний розмір файлів і розмір створеного архіву.

---

#### 📑 Підсумковий теоретичний довідник:
1. **Стиснення БЕЗ втрат (Lossless):** Забезпечує 100% точне відновлення даних байт у байт. Застосовується для програм, текстів, баз даних. Формати: `ZIP`, `7z`, `RAR`, `PNG`.
2. **Стиснення З втратами (Lossy):** Відкидає малопомітні для ока/слуху деталі задля зменшення обсягу в 10–50 разів. Оригінал відновити неможливо. Формати: `JPEG`, `MP3`, `MP4`.
3. **Формули:**
   - Коефіцієнт стиснення: $K = \\frac{\\text{Початковий розмір}}{\\text{Стиснений розмір}}$.
   - Відсоток економії: $\\text{Економія (\\%)} = \\left(1 - \\frac{\\text{Стиснений розмір}}{\\text{Початковий розмір}}\\right) \\times 100\\%$.
4. **Ступінь стиснення файлів:**
   - Чистий текст (`.txt`) стискається у сотні разів ($K \\approx 300+$).
   - Файли, що вже містять внутрішнє стиснення (`.docx`, `.xlsx`, `.jpeg`), під час повторного архівування майже не змінюють розмір ($K \\approx 1.0 - 1.1$).
5. **Безпека та паролі:** Пароль захищає вміст від сторонніх осіб (шифрування AES-256), але не захищає комп'ютер від вірусів усередині невідомих архівів.
"""

    final_archives_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-final-archives").first()
    if not final_archives_topic:
        final_archives_topic = Topic(
            subject_id=subject_info.id,
            name="Підсумковий урок по стисненню даних і операціях з архівами",
            slug="info-8-final-archives",
            room_code="info-8-final-archives",
            description="Підсумковий урок для 8 класу: теоретичні основи стиснення даних без втрат і з втратами, практичний блок операцій з архівами (розпакування та створення архівів WinRAR/7-Zip), виконання 20 контрольних тестових завдань.",
            theory_content=theory_final_archives_8,
            sort_order=3
        )
        db.add(final_archives_topic)
        db.commit()
        db.refresh(final_archives_topic)
    else:
        final_archives_topic.name = "Підсумковий урок по стисненню даних і операціях з архівами"
        final_archives_topic.room_code = "info-8-final-archives"
        final_archives_topic.description = "Підсумковий урок для 8 класу: теоретичні основи стиснення даних без втрат і з втратами, практичний блок операцій з архівами (розпакування та створення архівів WinRAR/7-Zip), виконання 20 контрольних тестових завдань."
        final_archives_topic.theory_content = theory_final_archives_8
        final_archives_topic.sort_order = 3
        db.commit()

    final_archives_tasks = [
        (1, "Що являє собою процес стиснення (компресії) даних у комп'ютерній системі?", "choice", "A", [
            {"key": "A", "text": "Перетворення даних за спеціальними алгоритмами для зменшення обсягу їхнього збереження та передачі мережею"},
            {"key": "B", "text": "Фізичне стиснення пластин жорсткого диска або мікросхем пам'яті"},
            {"key": "C", "text": "Видалення половини тексту та графіки з документа без можливості відновлення"},
            {"key": "D", "text": "Зміна розширення файлу без зміни його внутрішнього вмісту"}
        ], "Стиснення даних — це алгоритмічне зменшення розміру файлу для економії простору та прискорення передачі."),

        (2, "У чому полягає принципова відмінність стиснення БЕЗ втрат (Lossless) від стиснення З втратами (Lossy)?", "choice", "A", [
            {"key": "A", "text": "Стиснення без втрат дозволяє відновити початкові дані на 100% точно до кожного біта, тоді як стиснення з втратами необоротно відкидає частину інформації"},
            {"key": "B", "text": "Стиснення без втрат працює тільки на операційній системі Windows, а з втратами — на macOS"},
            {"key": "C", "text": "Стиснення без втрат завжди зменшує файл рівно в 100 разів, а з втратами — в 2 рази"},
            {"key": "D", "text": "Різниці немає, це синоніми одного і того ж методу архівації"}
        ], "Метод без втрат гарантує абсолютну точність відновлення оригінального файлу."),

        (3, "Для яких типів комп'ютерних файлів допустимо використовувати ВИКЛЮЧНО стиснення без втрат?", "choice", "A", [
            {"key": "A", "text": "Програмний виконуваний код (.exe), текстові документи (.docx, .txt), бази даних та вихідні тексти програм"},
            {"key": "B", "text": "Тільки для фотографій JPEG високої роздільної здатності"},
            {"key": "C", "text": "Виключно для звукових файлів формату MP3"},
            {"key": "D", "text": "Для потокового відео на YouTube"}
        ], "У програмах, документах та базах даних втрата навіть одного біта робить файл непрацездатним."),

        (4, "Які з наведених форматів належать до алгоритмів стиснення З ВТРАТАМИ даних?", "choice", "A", [
            {"key": "A", "text": "JPEG, MP3, AAC, MP4, WebP"},
            {"key": "B", "text": "ZIP, RAR, 7z, GZ, TAR"},
            {"key": "C", "text": "DOCX, XLSX, PPTX, ODT"},
            {"key": "D", "text": "TXT, PNG, FLAC, BMP"}
        ], "Мультимедійні формати JPEG, MP3 та MP4 використовують стиснення з втратами, видаляючи непомітні для очей/вух деталі."),

        (5, "Які формати файлів є найпопулярнішими архівами стиснення БЕЗ втрат?", "choice", "A", [
            {"key": "A", "text": ".zip, .7z, .rar, .tar.gz"},
            {"key": "B", "text": ".mp3, .aac, .ogg"},
            {"key": "C", "text": ".jpg, .jpeg, .webp"},
            {"key": "D", "text": ".mp4, .avi, .mkv"}
        ], "Стандартними форматами стиснених архівів є ZIP, 7z, RAR."),

        (6, "За якою формулою розраховується коефіцієнт стиснення даних (K)?", "choice", "A", [
            {"key": "A", "text": "K = Початковий розмір файлу / Стиснений розмір файлу"},
            {"key": "B", "text": "K = Початковий розмір файлу + Стиснений розмір файлу"},
            {"key": "C", "text": "K = Стиснений розмір файлу / Початковий розмір файлу"},
            {"key": "D", "text": "K = Початковий розмір файлу × 100%"}
        ], "Коефіцієнт K показує, у скільки разів початковий розмір більший за стиснений."),

        (7, "Текстовий файл розміром 400 КБ після архівації у ZIP зменшився до 100 КБ. Який коефіцієнт стиснення K та відсоток економії місця?", "choice", "A", [
            {"key": "A", "text": "K = 4.0×, економія = 75%"},
            {"key": "B", "text": "K = 2.0×, економія = 50%"},
            {"key": "C", "text": "K = 0.25×, економія = 25%"},
            {"key": "D", "text": "K = 10.0×, економія = 90%"}
        ], "400 / 100 = 4.0; економія = (1 - 100/400) * 100% = 75%."),

        (8, "Чому чистий текстовий файл (.txt) стискається архіватором ZIP у сотні разів краще, ніж документ Word (.docx) чи фотографія (.jpeg)?", "choice", "A", [
            {"key": "A", "text": "Текстовий файл містить багато повторюваних символів і слів, тоді як .docx уже стиснений ZIP-контейнер, а .jpeg — уже стиснене зображення"},
            {"key": "B", "text": "Текстові файли мають меншу кількість літер"},
            {"key": "C", "text": "Архіватори спеціально видаляють текст з файлу .txt"},
            {"key": "D", "text": "Формати docx та jpeg заборонено стискати законом"}
        ], "Повторювані текстові фрагменти легко замінюються короткими словниковими посиланнями за алгоритмом Deflate."),

        (9, "Що відбудеться з розміром файлу, якщо вже стиснений ZIP-архів повторно заархівувати в інший ZIP або RAR архів?", "choice", "A", [
            {"key": "A", "text": "Розмір практично не зміниться або навіть трохи збільшиться через службові заголовки нового архіву"},
            {"key": "B", "text": "Розмір зменшиться ще рівно вдвічі"},
            {"key": "C", "text": "Архів стиснеться до 1 байта"},
            {"key": "D", "text": "Файл автоматично розпакується"}
        ], "Дані в архіві вже мають високу ентропію (не містять простих повторів), тому повторне стиснення неефективне."),

        (10, "У чому полягає головна практична користь від створення одного спільного архіву з 50 окремих файлів, навіть якщо їхній загальний розмір зменшився лише на 2%?", "choice", "A", [
            {"key": "A", "text": "Зручність передавання єдиним пакетом електронною поштою чи месенджером, збереження структури папок і цілісності файлів"},
            {"key": "B", "text": "Автоматичне підвищення роздільної здатності графічних файлів"},
            {"key": "C", "text": "Конвертація всіх документів у формат PDF"},
            {"key": "D", "text": "Збільшення швидкості роботи монітора"}
        ], "Головна перевага архівування — пакетування та зручність транспортування множини файлів."),

        (11, "Які програми-архіватори є найвідомішими та підтримують роботу з різними форматами архівів (ZIP, 7z, RAR)?", "choice", "A", [
            {"key": "A", "text": "7-Zip, WinRAR, WinZip"},
            {"key": "B", "text": "Microsoft Word, Google Docs, LibreOffice"},
            {"key": "C", "text": "Paint, Adobe Photoshop, GIMP"},
            {"key": "D", "text": "VLC Player, Windows Media Player"}
        ], "7-Zip і WinRAR — класичні потужні програми-архіватори."),

        (12, "Як переглянути список файлів усередині ZIP-архіву без їх попереднього видобування на жорсткий диск?", "choice", "A", [
            {"key": "A", "text": "Відкрити файл архіву подвійним кліком у Провіднику або через програму 7-Zip / WinRAR"},
            {"key": "B", "text": "Перейменувати файл архіву з .zip на .txt"},
            {"key": "C", "text": "Запустити файл як виконувану програму"},
            {"key": "D", "text": "Роздрукувати файл архіву на принтері"}
        ], "Архіватори дозволяють переглядати дерево файлів і їх параметри безпосередньо у вікні програми."),

        (13, "Яка команда контекстного меню найшвидше розпаковує архів в окрему однойменну папку поруч із архівом?", "choice", "A", [
            {"key": "A", "text": "7-Zip / WinRAR ➔ «Видобути до \"назва_архіву\\\"»"},
            {"key": "B", "text": "«Надіслати ➔ Стиснута ZIP-папка»"},
            {"key": "C", "text": "«Видалити в Кошик»"},
            {"key": "D", "text": "«Створити ярлик»"}
        ], "Команда «Видобути до [папка]\\» створює нову папку з іменем архіву та складає всі видобуті файли туди."),

        (14, "Що забезпечує опція «Встановити пароль» під час створення нового архіву в 7-Zip чи WinRAR?", "choice", "A", [
            {"key": "A", "text": "Шифрування вмісту архіву, щоб доступ до файлів мали лише користувачі, які знають пароль"},
            {"key": "B", "text": "Збільшення швидкості завантаження файлів з інтернету в 10 разів"},
            {"key": "C", "text": "Автоматичний переклад тексту архіву українською мовою"},
            {"key": "D", "text": "Автоматичне видалення вірусів з комп'ютера"}
        ], "Пароль активує криптографічний захист (наприклад, AES-256), унеможливлюючи несанкціоноване відкриття."),

        (15, "Чи гарантує завантаження ZIP-архіву з невідомого джерела в інтернеті безпеку комп'ютера від вірусів?", "choice", "A", [
            {"key": "A", "text": "Ні, файли всередині архіву можуть містити шкідливі програми, тому їх обов'язково треба перевіряти антивірусом перед відкриттям"},
            {"key": "B", "text": "Так, архівування автоматично знищує всі можливі комп'ютерні віруси"},
            {"key": "C", "text": "Так, якщо архів має формат .7z"},
            {"key": "D", "text": "Так, тому що архіви ніколи не містять шкідливого коду"}
        ], "Архівація лише стискає байти і не перевіряє файли на наявність загроз."),

        (16, "Що таке саморозпаковуваний архів (SFX-архів, файл з розширенням .exe)?", "choice", "A", [
            {"key": "A", "text": "Архів, який містить невеликий вбудований програмний модуль розпакування, завдяки чому його можна розархівувати на комп'ютері без встановленого архіватора"},
            {"key": "B", "text": "Архів, який видаляє себе після першого перегляду"},
            {"key": "C", "text": "Архів, призначений виключно для смартфонів Android"},
            {"key": "D", "text": "Архів, що працює лише за наявності доступу до інтернету"}
        ], "SFX (SelF-eXtracting) архів є виконуваним файлом, якому для розпакування не потрібні сторонні програми."),

        (17, "Які вихідні матеріали використовувалися у практичному блоці уроку з теми «Операції з архівами»?", "choice", "A", [
            {"key": "A", "text": "5 файлів: compress_archive01.zip, 2 зображення (6711626.png, 742940.png) та 2 документи Word"},
            {"key": "B", "text": "Тільки один відеофайл MP4"},
            {"key": "C", "text": "100 музичних файлів"},
            {"key": "D", "text": "Жодного файлу, робота виконувалася тільки на папері"}
        ], "У практичній роботі учні опрацьовують архів compress_archive01.zip та 4 окремі файли (2 png та 2 docx)."),

        (18, "Які 4 файли з вихідних матеріалів практичної роботи потрібно було об'єднати в один спільний архів на Етапі 3?", "choice", "A", [
            {"key": "A", "text": "6711626.png, 742940.png, franko-ivan-iakovych-kameniari647.docx та тексти з малюнками.docx"},
            {"key": "B", "text": "Тільки архів compress_archive01.zip"},
            {"key": "C", "text": "Тільки текстовий файл з віршем «Каменярі»"},
            {"key": "D", "text": "Всі ярлики з Робочого столу"}
        ], "Всі вихідні файли, крім початкового zip-архіву, пакуються в новий архів учня."),

        (19, "Що являє собою багатотомний архів у програмах 7-Zip та WinRAR?", "choice", "A", [
            {"key": "A", "text": "Розбиття одного великого архіву на кілька частин фіксованого розміру (наприклад, по 100 МБ) для зручності перенесення чи надсилання"},
            {"key": "B", "text": "Архів, який містить більше ніж 1000 томів художньої літератури"},
            {"key": "C", "text": "Архів, який можна відкрити лише одночасно на трьох моніторах"},
            {"key": "D", "text": "Звичайний текстовий документ Word"}
        ], "Багатотомні архіви (.part1.rar, .z01, .001) дозволяють ділити гігабайтні файли на частини."),

        (20, "Чому під час архівації документа «тексти з малюнками.docx» розміром ~16.3 МБ розмір отриманого ZIP-архіву становить близько ~16.2 МБ?", "choice", "A", [
            {"key": "A", "text": "Сучасні формати MS Office (.docx, .xlsx, .pptx) самі є контейнерами зі стисненими XML-файлами та упакованими зображеннями, тому повторне стиснення дає незначний ефект (~0.5-1%)"},
            {"key": "B", "text": "Архіватор ZIP пошкодив документ під час обробки"},
            {"key": "C", "text": "Документ містить помилки в орфографії"},
            {"key": "D", "text": "Операційна система заблокувала запис файлу на диск"}
        ], "Формат docx — це вже внутрішньо стиснений zip-контейнер, тому його повторне стиснення майже не зменшує обсяг.")
    ]

    final_arch_tasks = [
        {
            "task_order": order,
            "question": question,
            "task_type": task_type,
            "correct_answer": answer,
            "options_json": json.dumps(options, ensure_ascii=False) if options else None,
            "hint": hint
        }
        for order, question, task_type, answer, options, hint in final_archives_tasks
    ]
    upsert_topic_tasks(db, final_archives_topic.id, final_arch_tasks)

    # =========================================================================
    # 8th Grade: Informatics Topic 4 - Coding and Decoding, Units of Information
    # =========================================================================
    theory_coding_8 = """### 💻 Інформатика 8 клас: Кодування та декодування даних. Двійкове кодування та одиниці інформації

---

#### 📑 Теоретичний довідник до уроку:

1. **Кодування та декодування повідомлень:**
   - **Кодування** — це процес подання повідомлення (інформації) за допомогою певної системи знаків (коду) за встановленими правилами для зручності збереження, передавання чи автоматизованого опрацювання.
   - **Декодування** — це зворотний процес перетворення закодованого повідомлення у форму, зрозумілу адресату або системі (наприклад: читання азбуки Морзе, сканування QR-коду камерою смартфона, перетворення двійкового коду у графічне зображення на екрані).
   - Вибір способу кодування визначається технічними засобами передавання та опрацювання, вимогами до швидкості, надійності зв'язку та захисту даних від несанкціонованого доступу.

2. **Кодування текстових, графічних і звукових даних. Колірні моделі:**
   - **Текстові дані:**
     - **ASCII** — стандартна 8-бітна таблиця кодів (256 символів), призначена переважно для латиниці, цифр та керуючих символів.
     - **Unicode (UTF-8, UTF-16)** — універсальний стандарт кодування, що використовує більше бітів на символ (до 4 байтів) і дозволяє закодувати знаки практично всіх писемностей світу.
   - **Колірні моделі та растрова графіка:**
     - **RGB (Red, Green, Blue)** — адитивна модель кольору, побудована на випромінюванні світла (використовується в моніторах, екранах смартфонів, телевізорах). Змішування трьох базових кольорів максимальної яскравості утворює білий колір.
     - **CMYK (Cyan, Magenta, Yellow, Key/Black)** — субтрактивна модель кольору, яка використовується переважно у поліграфії для друку на папері.
     - **Глибина кольору ($I$):** кількість бітів, що виділяється на кодування кольору одного пікселя. Кількість можливих кольорів: $N = 2^I$. (Наприклад, при $8\\text{ бітах}$ $N = 2^8 = 256$ кольорів; при 24 бітах True Color — $2^{24} = 16\\,777\\,216$ кольорів).
   - **Мультимедійні (звукові) дані:**
     - Цифрове кодування звуку базується на **дискретизації** неперервного аналогового сигналу за часом та **квантуванні** амплітуди коливань за рівнем.

3. **Двійкове кодування та одиниці вимірювання:**
   - **Біт (bit)** — мінімальна неподільна одиниця інформації (один двійковий розряд `0` або `1`).
   - $1\\text{ байт} = 8\\text{ бітів}$.
   - $1\\text{ Кбайт (кілобайт)} = 1024\\text{ байти} = 2^{10}\\text{ байтів}$.
   - $1\\text{ Мбайт (мегабайт)} = 1024\\text{ Кбайти} = 2^{20}\\text{ байтів}$.
   - $1\\text{ Гбайт (гігабайт)} = 1024\\text{ Мбайти} = 2^{30}\\text{ байтів}$.
   - **Обчислення обсягу текстового повідомлення:** $V = K \\times i$, де $K$ — кількість символів, $i$ — інформаційна вага одного символу в бітах або байтах (наприклад: $512\\text{ символів} \\times 16\\text{ біт (2 байти)} = 1024\\text{ байти} = 1\\text{ Кбайт}$).
   - **Обчислення обсягу растрового зображення:** $V = X \\times Y \\times i$, де $X \\times Y$ — загальна кількість пікселів, $i$ — глибина кольору в байтах (наприклад: $100 \\times 100 = 10\\,000\\text{ пікселів} \\times 3\\text{ байти (24 біти)} = 30\\,000\\text{ байтів}$).
"""

    coding_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-data-coding").first()
    if not coding_topic:
        coding_topic = Topic(
            subject_id=subject_info.id,
            name="Кодування та декодування повідомлень. Одиниці інформації",
            slug="info-8-data-coding",
            room_code="info-8-data-coding",
            description="Тестовий контроль знань для 8 класу: кодування/декодування повідомлень, кодування тексту (ASCII, Unicode), графіки (RGB, CMYK, глибина кольору), звуку та двійкові одиниці вимірювання довжини коду.",
            theory_content=theory_coding_8,
            sort_order=4
        )
        db.add(coding_topic)
        db.commit()
        db.refresh(coding_topic)
    else:
        coding_topic.name = "Кодування та декодування повідомлень. Одиниці інформації"
        coding_topic.room_code = "info-8-data-coding"
        coding_topic.description = "Тестовий контроль знань для 8 класу: кодування/декодування повідомлень, кодування тексту (ASCII, Unicode), графіки (RGB, CMYK, глибина кольору), звуку та двійкові одиниці вимірювання довжини коду."
        coding_topic.theory_content = theory_coding_8
        coding_topic.sort_order = 4
        db.commit()

    coding_tasks = [
        (1, "Що є головною метою процесу кодування повідомлення?", "choice", "B", [
            {"key": "A", "text": "Повне знищення первинного змісту інформації"},
            {"key": "B", "text": "Подання повідомлення у формі, зручній для його збереження, передавання або опрацювання"},
            {"key": "C", "text": "Виправлення граматичних помилок у тексті"},
            {"key": "D", "text": "Виключно зменшення фізичного розміру носія даних"}
        ], "Кодування оптимізує форму подання інформації для ефективної взаємодії технічних систем або користувачів."),

        (2, "Які дії належать до процесу декодування? (Оберіть усі правильні варіанти)", "multichoice", "A, C, D", [
            {"key": "A", "text": "Читання закодованого азбукою Морзе повідомлення"},
            {"key": "B", "text": "Переклад тексту на мову жестів для сприйняття людиною з порушенням слуху"},
            {"key": "C", "text": "Перетворення двійкового коду у зображення на екрані монітора"},
            {"key": "D", "text": "Розпізнавання QR-коду за допомогою камери смартфона"}
        ], "Декодування — це відновлення повідомлення у форму, зрозумілу для адресата чи системи (варіант B є процесом кодування/перекодування)."),

        (3, "Учень закодував слово за правилом: кожна літера замінюється наступною за алфавітом (для останньої — першою). Отримано код: К П М П (в українському алфавіті). Яке вихідне слово було закодовано?", "choice", "C", [
            {"key": "A", "text": "КОЛО"},
            {"key": "B", "text": "КЛАС"},
            {"key": "C", "text": "ЙОЛО"},
            {"key": "D", "text": "ЛРНР"}
        ], "Зворотний процес декодування вимагає зсуву на одну позицію назад в українському алфавіті: перед К — Й, перед П — О, перед М — Л, перед П — О → ЙОЛО."),

        (4, "Які фактори визначають вибір способу кодування повідомлення? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C", [
            {"key": "A", "text": "Технічні засоби, якими планується передавати або опрацьовувати дані"},
            {"key": "B", "text": "Необхідність захисту даних від несанкціонованого доступу"},
            {"key": "C", "text": "Швидкість та надійність передавання каналом зв'язку"},
            {"key": "D", "text": "Особисті художні вподобання розробника комп'ютерного кабелю"}
        ], "Спосіб кодування обирається з огляду на максимальну продуктивність, безпеку та сумісність пристроїв."),

        (5, "Чому кодова таблиця Unicode є ефективнішою та більш універсальною за стандартну таблицю ASCII?", "choice", "B", [
            {"key": "A", "text": "ASCII не підтримує англійські літери"},
            {"key": "B", "text": "Unicode використовує більше бітів на символ і дозволяє закодувати знаки майже всіх писемностей світу"},
            {"key": "C", "text": "Unicode зменшує розмір файлів у 10 разів порівняно з ASCII"},
            {"key": "D", "text": "ASCII застосовується лише для кодування графічних файлів"}
        ], "8-бітна таблиця ASCII обмежена 256 символами, тоді як стандарти Unicode (UTF-8, UTF-16 тощо) усувають інформаційні бар'єри між різними мовами."),

        (6, "Які твердження щодо колірної моделі RGB є правильними? (Оберіть усі правильні варіанти)", "multichoice", "A, B, D", [
            {"key": "A", "text": "Базовими кольорами є червоний (Red), зелений (Green), синій (Blue)"},
            {"key": "B", "text": "Це адитивна модель: змішування всіх трьох компонентів максимальної яскравості утворює білий колір"},
            {"key": "C", "text": "Вона використовується переважно у поліграфії для друку на папері"},
            {"key": "D", "text": "Вона використовується в моніторах, екранах смартфонів і телевізорах"}
        ], "RGB генерує світлові промені (екрани). Для друку на матеріалах застосовується субтрактивна модель CMYK."),

        (7, "Скільки різних кольорів можна закодувати за глибини кольору 8 біт на один піксель?", "choice", "C", [
            {"key": "A", "text": "8"},
            {"key": "B", "text": "16"},
            {"key": "C", "text": "256"},
            {"key": "D", "text": "65536"}
        ], "Кількість можливих станів обчислюється за формулою N = 2^I, отже N = 2^8 = 256."),

        (8, "Що лежить в основі цифрового кодування звукових коливань (аудіо)?", "choice", "B", [
            {"key": "A", "text": "Вимірювання кількості символів у тексті пісні"},
            {"key": "B", "text": "Дискретизація аналогового сигналу за часом та квантування за амплітудою"},
            {"key": "C", "text": "Заміна високих частот кольоровими точками моделі CMYK"},
            {"key": "D", "text": "Запис виключно тривалості звучання у байтах"}
        ], "Неперервний звуковий сигнал перетворюється на дискретну послідовність двійкових чисел через фіксацію значень амплітуди через рівні проміжки часу."),

        (9, "Який мінімальний обсяг інформації несе один розряд двійкового коду (0 або 1)?", "choice", "C", [
            {"key": "A", "text": "1 байт"},
            {"key": "B", "text": "1 бод"},
            {"key": "C", "text": "1 біт"},
            {"key": "D", "text": "1 кілобіт"}
        ], "Біт (binary digit) — найменша базова неподільна одиниця вимірювання двійкових даних."),

        (10, "Які співвідношення між одиницями інформації є правильними? (Оберіть усі правильні варіанти)", "multichoice", "A, B, D", [
            {"key": "A", "text": "1 байт = 8 бітів"},
            {"key": "B", "text": "1 Кбайт = 1024 байти"},
            {"key": "C", "text": "1 Мбайт = 1000 Кбайтів"},
            {"key": "D", "text": "1 Гбайт = 1024 Мбайти"}
        ], "У двійковій системі кратні префікси базуються на степенях двійки (2^10 = 1024)."),

        (11, "Текстове повідомлення містить 512 символів. Кожен символ закодовано за допомогою 16-бітного кодування (UTF-16). Який інформаційний обсяг цього повідомлення в байтах?", "choice", "B", [
            {"key": "A", "text": "512 байтів"},
            {"key": "B", "text": "1024 байти"},
            {"key": "C", "text": "2048 байтів"},
            {"key": "D", "text": "8192 байти"}
        ], "16 бітів = 2 байти. Загальний обсяг: 512 × 2 = 1024 байти (або 1 Кбайт)."),

        (12, "Растрове зображення розміром 100 × 100 пікселів збережено у 24-бітному кольорі (True Color). Скільки байтів становить інформаційний обсяг цього зображення без урахування стиснення?", "choice", "B", [
            {"key": "A", "text": "24 000 байтів"},
            {"key": "B", "text": "30 000 байтів"},
            {"key": "C", "text": "10 000 байтів"},
            {"key": "D", "text": "240 000 байтів"}
        ], "1. Кількість пікселів: 100 × 100 = 10 000. 2. Глибина кольору: 24 біти = 3 байти. 3. Обсяг: 10 000 × 3 = 30 000 байтів.")
    ]

    coding_tasks_data = [
        {
            "task_order": order,
            "question": question,
            "task_type": task_type,
            "correct_answer": answer,
            "options_json": json.dumps(options, ensure_ascii=False) if options else None,
            "hint": hint
        }
        for order, question, task_type, answer, options, hint in coding_tasks
    ]
    upsert_topic_tasks(db, coding_topic.id, coding_tasks_data)

    # =========================================================================
    # 8th Grade: Informatics Topic 5 - Modern PC, Processor, Internal & External Memory
    # =========================================================================
    theory_pc_hardware_8 = """### 💻 Інформатика 8 клас: Сучасний персональний комп’ютер, його основні складові. Процесор. Пам’ять комп’ютера

---

#### 📂 Навчальні презентації до уроків:
- 📊 **Презентація 1 (ПК та процесор):** [Завантажити Informatyka_9_Suchasnyi_PK_Protsesor_Kharakterystyky_v2.pptx](/static/materials/8class/proc/Informatyka_9_Suchasnyi_PK_Protsesor_Kharakterystyky_v2.pptx)
- 📊 **Презентація 2 (Внутрішня пам’ять):** [Завантажити Informatyka_8_Pamiat_kompiutera_Vnutrishnia_pamiat.pptx](/static/materials/8class/proc/Informatyka_8_Pamiat_kompiutera_Vnutrishnia_pamiat.pptx)
- 📊 **Презентація 3 (Зовнішня пам’ять):** [Завантажити Informatyka_8_Zovnishnia_pamiat.pptx](/static/materials/8class/proc/Informatyka_8_Zovnishnia_pamiat.pptx)

---

#### 📑 Теоретичний довідник та конспект уроку:

### 1. 🖥️ Сучасний персональний комп’ютер (ПК) та його складові
- **Персональний комп’ютер (ПК)** — універсальний електронний пристрій, призначений для індивідуальної роботи одного користувача з опрацювання, зберігання та передавання інформації.
- **Види сучасних ПК:**
  - *Настільні комп’ютери (десктопи)* — системний блок із можливістю заміни та модернізації компонентів.
  - *Ноутбуки (лептопи)* — портативні мобільні комп’ютери з інтегрованим екраном, клавіатурою та акумулятором.
  - *Моноблоки (All-in-One)* — системні компоненти вбудовано безпосередньо в корпус монітора.
  - *Неттопи / міні-ПК* — компактні енергоефективні настільні системи.
- **Основні складові системного блоку:**
  1. **Центральний процесор (CPU)** — «мозок» комп’ютера, що здійснює всі обчислення та виконує машинний код програм.
  2. **Материнська (системна) плата** — головна друкована плата, що фізично об’єднує всі складові (CPU, RAM, накопичувачі, відеокарту) та забезпечує обмін сигналами через системні шини.
  3. **Оперативна пам’ять (RAM)** — швидка тимчасова пам'ять для утримання відкритих програм та активних даних.
  4. **Накопичувач (SSD / HDD)** — пристрій для довготривалого надійного збереження файлів та ОС.
  5. **Відеокарта / графічний процесор (GPU)** — пристрій опрацювання відеосигналу та рендерингу графіки на екран.
  6. **Блок живлення (БЖ)** — перетворює напругу електромережі на постійний струм низької напруги для всіх компонентів.
  7. **Система охолодження** — радіатори та кулери (вентилятори) або рідинне охолодження для запобігання перегріву CPU та GPU.

---

### 2. ⚡ Центральний процесор (CPU) та його характеристики
**Центральний процесор (Central Processing Unit)** — головний мікропроцесорний блок ПК, який зчитує команди програм з пам'яті, дешифрує їх, здійснює арифметичні й логічні операції та керує взаємодією всіх пристроїв.

#### Ключові характеристики CPU:
- **Тактова частота (вимірюється в ГГц — гігагерцах):**
  - Кількість базових операцій (тактів), які процесор виконує за одну секунду ($1\\text{ ГГц} = 10^9\\text{ тактів/с}$). Наприклад, частота $3.6\\text{ ГГц}$ означає $3.6\\text{ мільярда тактів за секунду}$.
- **Кількість ядер (Cores):**
  - Сучасні процесори є багатоядерними (2, 4, 6, 8, 16 і більше ядер). Кожне ядро здатне незалежно й одночасно виконувати окремий потік обчислень, що забезпечує багатозадачність і високу швидкодію.
- **Розрядність процесора (32 або 64 біти):**
  - Визначається шириною внутрішніх регістрів і шин даних. 64-розрядні процесори обробляють 64-бітові двійкові числа за один такт та підтримують адресацію оперативної пам'яті понад 4 ГБ.
- **Кеш-пам'ять процесора (L1, L2, L3):**
  - Вбудована надшвидка пам'ять для зберігання копій найбільш затребуваних даних та інструкцій.

---

### 3. 🧠 Пристрої пам’яті комп’ютера: Внутрішня пам’ять
Пам'ять комп'ютера поділяють на **внутрішню** (безпосередньо пов'язану з процесором) та **зовнішню** (довготривалу).

| Вид внутрішньої пам'яті | Призначення | Енергозалежність (без живлення) | Швидкість доступу |
| :--- | :--- | :---: | :---: |
| **Регістри процесора** | Комірки всередині ядер CPU для поточних чисел і проміжних результатів ($5 + 3 = 8$) | ❌ Дані зникають | ⚡ Найшвидша (частки нс) |
| **Кеш-пам'ять (L1, L2, L3)** | Буфер між CPU та RAM для часто повторюваних інструкцій | ❌ Дані зникають | ⚡ Надшвидка |
| **Оперативна пам'ять (RAM)** | Зберігає код запущених програм, операційної системи та відкритих документів | ❌ Дані зникають | 🚀 Дуже швидка |
| **Постійна пам'ять / Flash UEFI/BIOS (ROM)** | Зберігає базову мікропрограму тестування обладнання (POST) та первинного завантаження ПК | ✅ Дані зберігаються | ⏱️ Середня |

---

### 4. 💽 Зовнішня пам’ять комп’ютера (Накопичувачі)
Зовнішня пам'ять призначена для довготривалого збереження операційної системи, програм, документів, фото- та відеоматеріалів без необхідності постійного електроживлення.

#### Класифікація зовнішніх носіїв:
1. **Магнітні накопичувачі:**
   - **HDD (Hard Disk Drive, жорсткий магнітний диск):**
     - Працює завдяки обертанню магнітних пластин (5400–7200 об/хв) та позиціонуванню магнітних голівок.
     - *Переваги:* доступна ціна за терабайт, велика місткість (2–20 ТБ).
     - *Недоліки:* механічний шум, чутливість до ударів і струсів під час роботи, нижча швидкість читання/запису.
2. **Напівпровідникові (Flash-накопичувачі):**
   - **SSD (Solid-State Drive, твердотільний накопичувач):**
     - Побудований на енергонезалежних мікросхемах Flash-пам'яті без рухомих механічних деталей.
     - *Переваги:* колосальна швидкість читання/запису (у 5–50 разів швидше за HDD), безшумність, стійкість до струсів, низьке енергоспоживання.
   - **USB-флешнакопичувачі та карти пам'яті (SD / microSD):**
     - Компактні змінні носії для перенесення файлів між ПК, фотоапаратами та смартфонами.
3. **Оптичні диски (Laser Discs):**
   - **CD (Compact Disc):** місткість близько $700\\text{ МБ}$.
   - **DVD (Digital Versatile Disc):** одношаровий диск вміщує $4.7\\text{ ГБ}$.
   - **Blu-ray (BD):** одношаровий диск вміщує $25\\text{ ГБ}$ (для відео Ultra HD).

---

### 5. 🔄 Ланцюжок руху даних у комп’ютері (Приклад)
$$\\text{SSD / HDD (Збережений файл)} \\longrightarrow \\text{RAM (Завантаження програми)} \\longrightarrow \\text{Кеш та Регістри CPU (Обчислення)} \\longrightarrow \\text{Екран (Показ)} \\xrightarrow{\\text{Зберегти}} \\text{SSD / HDD}$$
"""

    pc_hardware_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-pc-hardware").first()
    if not pc_hardware_topic:
        pc_hardware_topic = Topic(
            subject_id=subject_info.id,
            name="Сучасний персональний комп’ютер, його основні складові. Процесор. Пам’ять комп’ютера",
            slug="info-8-pc-hardware",
            room_code="info-8-pc-hardware",
            description="Тестовий контроль знань для 8 класу (20 завдань): архітектура та складові ПК, характеристики процесора (CPU), внутрішня пам'ять (RAM, ROM, кеш, регістри) та пристрої зовнішньої пам'яті (SSD, HDD, оптичні диски).",
            theory_content=theory_pc_hardware_8,
            sort_order=5
        )
        db.add(pc_hardware_topic)
        db.commit()
        db.refresh(pc_hardware_topic)
    else:
        pc_hardware_topic.name = "Сучасний персональний комп’ютер, його основні складові. Процесор. Пам’ять комп’ютера"
        pc_hardware_topic.room_code = "info-8-pc-hardware"
        pc_hardware_topic.description = "Тестовий контроль знань для 8 класу (20 завдань): архітектура та складові ПК, характеристики процесора (CPU), внутрішня пам'ять (RAM, ROM, кеш, регістри) та пристрої зовнішньої пам'яті (SSD, HDD, оптичні диски)."
        pc_hardware_topic.theory_content = theory_pc_hardware_8
        pc_hardware_topic.sort_order = 5
        db.commit()

    pc_hardware_tasks = [
        (1, "Що таке персональний комп’ютер (ПК)?", "choice", "B", [
            {"key": "A", "text": "Обчислювальний центр виключно для великих заводів"},
            {"key": "B", "text": "Комп’ютер універсального призначення, розрахований на індивідуальну роботу одного користувача"},
            {"key": "C", "text": "Електронний пристрій без процесора та оперативної пам'яті"},
            {"key": "D", "text": "Спеціальний прилад тільки для вимірювання напруги в електромережі"}
        ], "Персональний комп’ютер (ПК) призначений для індивідуального використання людиною на робочому місці або вдома."),

        (2, "Які з наведених компонентів належать до основних апаратних складових системного блоку ПК? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C, D", [
            {"key": "A", "text": "Центральний процесор (CPU)"},
            {"key": "B", "text": "Материнська (системна) плата"},
            {"key": "C", "text": "Оперативна пам’ять (RAM)"},
            {"key": "D", "text": "Блок живлення"}
        ], "Усі перелічені компоненти є базовими апаратними складовими будь-якого сучасного персонального комп'ютера."),

        (3, "Яку головну роль виконує материнська (системна) плата комп’ютера?", "choice", "B", [
            {"key": "A", "text": "Забезпечує довготривале зберігання файлів без електричного струму"},
            {"key": "B", "text": "Фізично об’єднує всі складові комп’ютера та забезпечує швидкий обмін даними й живленням між ними"},
            {"key": "C", "text": "Виконує математичні операції замість центрального процесора"},
            {"key": "D", "text": "Перетворює звуковий сигнал на відеозображення"}
        ], "Материнська плата містить розніми та системні шини, що з'єднують процесор, пам'ять, накопичувачі та карти розширення."),

        (4, "Що таке центральний процесор (CPU, Central Processing Unit)?", "choice", "B", [
            {"key": "A", "text": "Пристрій для підключення комп'ютера до мережі Інтернет"},
            {"key": "B", "text": "Головний обчислювальний центр («мозок») ПК, який виконує інструкції програм, здійснює математичні та логічні операції"},
            {"key": "C", "text": "Лазерний дисковод для зчитування дисків"},
            {"key": "D", "text": "Корпус комп'ютера з кнопкою ввімкнення"}
        ], "Центральний процесор є головним виконавчим елементом ПК, який опрацьовує всі команди програм."),

        (5, "Які параметри є основними технічними характеристиками процесора? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C", [
            {"key": "A", "text": "Тактова частота (ГГц)"},
            {"key": "B", "text": "Кількість обчислювальних ядер"},
            {"key": "C", "text": "Розрядність (наприклад, 64 біти)"},
            {"key": "D", "text": "Діагональ і роздільна здатність екрана"}
        ], "Основними характеристиками процесора є тактова частота, кількість ядер, розрядність та обсяг кеш-пам'яті."),

        (6, "Що визначає тактова частота процесора, яка вимірюється в гігагерцах (ГГц)?", "choice", "B", [
            {"key": "A", "text": "Максимальну місткість жорсткого диска"},
            {"key": "B", "text": "Кількість елементарних операцій (тактів), які процесор виконує за одну секунду (1 ГГц = 1 млрд тактів/с)"},
            {"key": "C", "text": "Швидкість обертання кулера охолодження"},
            {"key": "D", "text": "Рівень енергоспоживання комп'ютера за добу"}
        ], "Тактова частота задає темп роботи: 1 ГГц відповідає одному мільярду тактів за секунду."),

        (7, "У чому полягає основна перевага багатоядерного процесора (наприклад, 4, 6 або 8 ядер)?", "choice", "A", [
            {"key": "A", "text": "Можливість паралельно й одночасно виконувати декілька обчислювальних потоків або різних програм без затримок"},
            {"key": "B", "text": "Повна відмова від необхідності використання оперативної пам'яті"},
            {"key": "C", "text": "Збільшення обсягу файлів на жорсткому диску"},
            {"key": "D", "text": "Автоматичний захист від перепадів напруги в електромережі"}
        ], "Багатоядерність дозволяє операційній системі розподіляти потоки задач паралельно між незалежними обчислювальними ядрами."),

        (8, "Що означає характеристика «64-розрядний процесор»?", "choice", "B", [
            {"key": "A", "text": "Процесор має 64 вентилятори охолодження"},
            {"key": "B", "text": "Ширина основних цілочисельних регістрів становить 64 біти, що дозволяє за один такт обробляти 64-розрядні двійкові числа та адресувати великі обсяги RAM"},
            {"key": "C", "text": "Процесор виготовлено з 64 окремих мікросхем"},
            {"key": "D", "text": "Процесор може працювати не довше 64 хвилин"}
        ], "Розрядність вказує на кількість двійкових розрядів (бітів), які процесор здатний опрацювати за одну базову операцію."),

        (9, "Яка принципова різниця між внутрішньою (оперативною) та зовнішньою пам’яттю комп’ютера?", "choice", "B", [
            {"key": "A", "text": "Внутрішня пам'ять значно повільніша за зовнішню"},
            {"key": "B", "text": "Внутрішня пам'ять (RAM) забезпечує надшвидкий тимчасовий доступ під час роботи програм (енергозалежна), а зовнішня призначена для тривалого зберігання файлів без живлення (енергонезалежна)"},
            {"key": "C", "text": "Внутрішня пам'ять зберігає дані тільки після вимкнення ПК"},
            {"key": "D", "text": "Зовнішня пам'ять розташована виключно всередині ядра процесора"}
        ], "RAM безпосередньо взаємодіє з CPU та очищується після знеструмлення, а зовнішні накопичувачі надійно утримують файли тривалий час."),

        (10, "Які з наведених видів пам’яті належать до ВНУТРІШНЬОЇ пам’яті комп’ютера? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C, D", [
            {"key": "A", "text": "Оперативна пам’ять (RAM)"},
            {"key": "B", "text": "Кеш-пам’ять процесора (L1, L2, L3)"},
            {"key": "C", "text": "Регістри процесора"},
            {"key": "D", "text": "Постійна пам’ять прошивки (Flash UEFI/BIOS / ROM)"}
        ], "До внутрішньої пам'яті належать регістри CPU, кеш-пам'ять, оперативна пам'ять (RAM) та постійна пам'ять прошивки (UEFI/BIOS)."),

        (11, "Що станеться з даними у відкритому текстовому документі, який знаходиться лише в оперативній пам’яті (RAM), якщо раптово вимкнеться живлення комп’ютера?", "choice", "A", [
            {"key": "A", "text": "Усі незбережені зміни в RAM будуть безповоротно втрачені, оскільки RAM є енергозалежною пам’яттю"},
            {"key": "B", "text": "Дані автоматично перенесуться в постійну пам'ять ROM"},
            {"key": "C", "text": "Дані назавжди закарбуються в мікросхемах RAM без живлення"},
            {"key": "D", "text": "Операційна система роздрукує документ на принтері"}
        ], "RAM є енергозалежною (volatile) пам'яттю: без електроживлення збережена в ній інформація втрачається."),

        (12, "Для чого процесору потрібна кеш-пам’ять (Cache levels L1, L2, L3)?", "choice", "B", [
            {"key": "A", "text": "Для тривалого архівування фотоальбомів"},
            {"key": "B", "text": "Для зберігання копій найбільш затребуваних інструкцій і даних поруч із ядрами CPU, що кардинально скорочує затримки звернення до повільнішої RAM"},
            {"key": "C", "text": "Для живлення материнської плати"},
            {"key": "D", "text": "Для охолодження транзисторів"}
        ], "Кеш є надшвидкою буферною пам'яттю, що усуває простої процесора при очікуванні даних з RAM."),

        (13, "Що являють собою регістри процесора?", "choice", "B", [
            {"key": "A", "text": "Знімні картки microSD у телефоні"},
            {"key": "B", "text": "Надшвидкі комірки пам’яті всередині самого ядра CPU, де безпосередньо утримуються поточні операнди, адреси та проміжні результати команд (наприклад: 5 + 3 = 8)"},
            {"key": "C", "text": "Доріжки на оптичному лазерному диску"},
            {"key": "D", "text": "Кабелі для підключення монітора"}
        ], "Регістри розміщені безпосередньо у ядрі CPU та забезпечують миттєвий доступ до оброблюваних значень."),

        (14, "Яке головне призначення має мікропрограма UEFI/BIOS, що зберігається в постійній енергонезалежній пам’яті (Flash ROM) материнської плати?", "choice", "B", [
            {"key": "A", "text": "Зберігання ігор та музичних треків"},
            {"key": "B", "text": "Початкове тестування апаратних компонентів комп’ютера (POST) та передача керування для завантаження операційної системи"},
            {"key": "C", "text": "Малювання графіки у 3D-іграх"},
            {"key": "D", "text": "Стиснення файлів у формат ZIP"}
        ], "UEFI/BIOS перевіряє справність апаратних компонентів та ініціює старт завантажувача ОС з накопичувача."),

        (15, "Які з наведених пристроїв належать до ЗОВНІШНЬОЇ (довготривалої) пам’яті комп’ютера? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C, D", [
            {"key": "A", "text": "Твердотільний накопичувач (SSD)"},
            {"key": "B", "text": "Жорсткий магнітний диск (HDD)"},
            {"key": "C", "text": "USB-флешнакопичувач та карти пам'яті (SD/microSD)"},
            {"key": "D", "text": "Оптичні диски (CD, DVD, Blu-ray)"}
        ], "Усі перелічені пристрої є носіями зовнішньої пам'яті, що забезпечують енергонезалежне збереження файлів."),

        (16, "Як зберігаються та зчитуються дані в традиційному жорсткому диску (HDD — Hard Disk Drive)?", "choice", "A", [
            {"key": "A", "text": "Дані записуються за допомогою намагнічування феромагнітного шару на пластинах, що швидко обертаються, за участю рухомих магнітних голівок"},
            {"key": "B", "text": "Дані випалюються лазером на кремнієвих кристалах"},
            {"key": "C", "text": "Дані передаються виключно через радіохвилі без фізичного запису"},
            {"key": "D", "text": "HDD не має рухомих частин і побудований на flash-пам'яті"}
        ], "HDD є магнітно-механічним пристроєм, де магнітна головка позиціонується над обертовими пластинами."),

        (17, "Які переваги мають твердотільні накопичувачі (SSD) порівняно з жорсткими магнітними дисками (HDD)? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C", [
            {"key": "A", "text": "Значно вища швидкість читання та запису даних (система та програми завантажуються в рази швидше)"},
            {"key": "B", "text": "Повна безшумність під час роботи"},
            {"key": "C", "text": "Стійкість до механічних струсів і вібрацій через відсутність рухомих деталей"},
            {"key": "D", "text": "Суттєво нижча вартість за 1 ТБ обсягу порівняно з HDD"}
        ], "SSD не мають рухомих частин, працюють безшумно та у багато разів швидше за HDD, хоча ціна за гігабайт залишається вищою."),

        (18, "Розташуйте види пам’яті комп’ютера за ЗБІЛЬШЕННЯМ їхньої швидкості доступу (від найповільнішої до найшвидшої):", "choice", "B", [
            {"key": "A", "text": "Регістри CPU ➔ Кеш L1 ➔ RAM ➔ SSD / HDD"},
            {"key": "B", "text": "HDD / SSD ➔ Оперативна пам’ять (RAM) ➔ Кеш-пам’ять CPU ➔ Регістри процесора"},
            {"key": "C", "text": "RAM ➔ Зовнішній диск ➔ Регістри CPU ➔ Кеш-пам’ять"},
            {"key": "D", "text": "Кеш L3 ➔ Регістри CPU ➔ RAM ➔ Flash-пам'ять"}
        ], "Ієрархія швидкості пам'яті: накопичувачі (SSD/HDD) ➔ RAM ➔ Кеш ➔ Регістри процесора (найшвидші)."),

        (19, "Які типові обсяги даних можуть зберігати стандартні одношарові оптичні диски CD, DVD та Blu-ray?", "choice", "A", [
            {"key": "A", "text": "CD: ~700 МБ; DVD: ~4,7 ГБ; Blu-ray: ~25 ГБ"},
            {"key": "B", "text": "CD: ~4,7 ГБ; DVD: ~700 МБ; Blu-ray: ~100 МБ"},
            {"key": "C", "text": "CD: ~10 ГБ; DVD: ~50 ГБ; Blu-ray: ~1 ТБ"},
            {"key": "D", "text": "Усі три типи дисків мають однаковий обсяг 1 ГБ"}
        ], "Стандартний CD вміщує близько 700 МБ, DVD — 4,7 ГБ, а диск Blu-ray — 25 ГБ на один робочий шар."),

        (20, "Який покроковий ланцюжок передачі даних відбувається при відкритті, редагуванні та збереженні презентації?", "choice", "A", [
            {"key": "A", "text": "1. SSD/HDD (зберігання) ➔ 2. RAM (завантаження в пам'ять) ➔ 3. CPU, кеш і регістри (виконання команд) ➔ 4. Монітор (показ слайдів) ➔ 5. SSD/HDD (запис після натискання «Зберегти»)"},
            {"key": "B", "text": "1. SSD ➔ 2. Монітор ➔ 3. RAM (тільки після вимкнення ПК)"},
            {"key": "C", "text": "1. Регістри CPU ➔ 2. Оптичний диск ➔ 3. Клавіатура"},
            {"key": "D", "text": "1. Блок живлення ➔ 2. BIOS ➔ 3. Відеокарта без участі процесора"}
        ], "Дані завантажуються з довготривалого носія у RAM, обробляються CPU, виводяться на екран, а після збереження записуються назад на диск.")
    ]

    pc_hardware_tasks_data = [
        {
            "task_order": order,
            "question": question,
            "task_type": task_type,
            "correct_answer": answer,
            "options_json": json.dumps(options, ensure_ascii=False) if options else None,
            "hint": hint
        }
        for order, question, task_type, answer, options, hint in pc_hardware_tasks
    ]
    upsert_topic_tasks(db, pc_hardware_topic.id, pc_hardware_tasks_data)

    # =========================================================================
    # 8th Grade: Informatics - Modern Computer Types and Applications
    # =========================================================================
    theory_modern_computers_8 = """### 💻 Види сучасних комп’ютерів та їх застосування (8 клас)

**Тема:** Види сучасних комп’ютерів та їх застосування. Перспективні напрями вдосконалення.

**Джерела:** підручник з інформатики для 8 класу за редакцією Ривкінда, § 3.4, та презентація до уроку.

#### 📊 Матеріали до уроку
- Інтерактивні слайди доступні у переглядачі цього кабінету.
- [Завантажити презентацію «Види сучасних комп’ютерів та їх застосування»](/static/materials/8class/modern_computers/Informatyka_Vydy_suchasnykh_kompiuteriv_zastosuvannia.pptx)

#### 1. Основні види сучасних комп’ютерів
- **Персональні комп’ютери (ПК)** призначені переважно для роботи одного користувача. Стаціонарні ПК використовують удома, в офісах та для ігор; до мобільних належать ноутбуки, планшети й смартфони.
- **Сервери** зберігають дані, надають мережеві послуги та відповідають на запити багатьох користувачів. Наприклад, сервер вебсайту надсилає сторінки у відповідь на запити браузерів.
- **Суперкомп’ютери** об’єднують велику кількість обчислювальних ресурсів для надскладних задач: прогнозування погоди, наукового моделювання та аналізу великих масивів даних.
- **Вбудовані комп’ютери** керують окремими пристроями або системами: побутовою технікою, автомобілями, роботами та виробничими механізмами. Вони не обов’язково мають екран чи клавіатуру.

#### 2. Продуктивність і сфери застосування
Для оцінювання продуктивності обчислень із числами з рухомою крапкою використовують **FLOPS** — кількість таких операцій за секунду. **1 exaFLOPS (EFLOPS) = 10¹⁸ FLOPS**. Рейтинги суперкомп’ютерів швидко змінюються: презентація наводить дані про Frontier станом на середину 2024 року, а не як незмінний сучасний рекорд.

Комп’ютери використовують у науці й медицині (моделювання, томографія, аналіз даних), промисловості (проєктування й керування роботами), освіті, бізнесі та фінансах, транспорті, точному землеробстві, державних і повсякденних онлайн-послугах, створенні медіа та розвагах.

#### 3. Перспективні напрями вдосконалення
Ці напрями доповнюють матеріал презентації про застосування комп’ютерів:
- **Штучний інтелект і спеціалізовані прискорювачі** — ефективніше опрацювання зображень, мовлення та великих наборів даних.
- **Паралельні й розподілені обчислення** — спільна робота багатьох процесорів, серверів або комп’ютерів над однією задачею.
- **Хмарні сервіси та периферійні (edge) обчислення** — оброблення даних у центрах обробки даних або ближче до пристрою, що їх створює.
- **Інтернет речей (IoT)** — взаємодія вбудованих комп’ютерів і датчиків у транспорті, будівлях, побутовій техніці та сільському господарстві.
- **Квантові обчислення** досліджують для окремих класів задач; вони не є універсальною заміною звичайним комп’ютерам.
- **Енергоефективність і надійність** — більше обчислень на одиницю енергії, менше тепловиділення, безпечніше зберігання даних і продовження строку служби пристроїв.

> Добираючи комп’ютер, враховують задачі, потрібну продуктивність, мобільність, обсяг пам’яті, енергоспоживання та вартість. Найпотужніший пристрій не завжди є найдоцільнішим.
"""

    modern_computers_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-modern-computers").first()
    if not modern_computers_topic:
        modern_computers_topic = Topic(
            subject_id=subject_info.id,
            name="Види сучасних комп’ютерів та їх застосування. Перспективні напрями вдосконалення",
            slug="info-8-modern-computers",
            room_code="info-8-modern-computers",
            description="Теорія та 12 тестових завдань для 8 класу: персональні комп’ютери, сервери, суперкомп’ютери, вбудовані системи, сфери застосування та перспективи розвитку обчислювальної техніки.",
            theory_content=theory_modern_computers_8,
            sort_order=7
        )
        db.add(modern_computers_topic)
        db.commit()
        db.refresh(modern_computers_topic)
    else:
        modern_computers_topic.name = "Види сучасних комп’ютерів та їх застосування. Перспективні напрями вдосконалення"
        modern_computers_topic.room_code = "info-8-modern-computers"
        modern_computers_topic.description = "Теорія та 12 тестових завдань для 8 класу: персональні комп’ютери, сервери, суперкомп’ютери, вбудовані системи, сфери застосування та перспективи розвитку обчислювальної техніки."
        modern_computers_topic.theory_content = theory_modern_computers_8
        modern_computers_topic.sort_order = 7
        db.commit()

    modern_computers_tasks = [
        (1, "Які чотири основні види сучасних комп’ютерів розглядаються в темі?", "A", [
            {"key": "A", "text": "Персональні комп’ютери, сервери, суперкомп’ютери та вбудовані комп’ютери"},
            {"key": "B", "text": "Лише настільні комп’ютери, ноутбуки, принтери та сканери"},
            {"key": "C", "text": "Текстові, графічні, музичні та мережеві комп’ютери"},
            {"key": "D", "text": "Монітори, клавіатури, миші та накопичувачі"}
        ], "Основні групи відрізняються призначенням: персональна робота, мережеві послуги, надскладні обчислення або керування пристроєм."),
        (2, "Яке основне призначення сервера в мережі?", "B", [
            {"key": "A", "text": "Керувати тільки одним побутовим приладом без мережевого з’єднання"},
            {"key": "B", "text": "Зберігати дані й надавати послуги або відповідати на запити багатьох користувачів"},
            {"key": "C", "text": "Виконувати винятково комп’ютерні ігри одного користувача"},
            {"key": "D", "text": "Перетворювати електричний струм на мережевий сигнал"}
        ], "Сервер надає мережеві послуги: наприклад, зберігає файли чи передає сторінки вебсайту у відповідь на запити."),
        (3, "Який комп’ютер зазвичай керує пральною машиною або системою автомобіля?", "C", [
            {"key": "A", "text": "Суперкомп’ютер"},
            {"key": "B", "text": "Офісний персональний комп’ютер"},
            {"key": "C", "text": "Вбудований комп’ютер"},
            {"key": "D", "text": "Сервер вебсайту"}
        ], "Комп’ютер, інтегрований у пристрій і призначений для керування ним, називають вбудованим."),
        (4, "Для якої задачі найдоцільніше залучити суперкомп’ютер?", "A", [
            {"key": "A", "text": "Для складного моделювання погоди на великій території"},
            {"key": "B", "text": "Для набору короткого повідомлення на смартфоні"},
            {"key": "C", "text": "Для відтворення одного аудіофайлу"},
            {"key": "D", "text": "Для керування однією лампою в кімнаті"}
        ], "Суперкомп’ютери застосовують для масштабних наукових обчислень, зокрема моделювання природних процесів."),
        (5, "Що означає одиниця FLOPS?", "D", [
            {"key": "A", "text": "Кількість файлів, які зберігаються на сервері"},
            {"key": "B", "text": "Швидкість передавання даних у локальній мережі"},
            {"key": "C", "text": "Обсяг оперативної пам’яті комп’ютера"},
            {"key": "D", "text": "Кількість операцій із числами з рухомою крапкою за секунду"}
        ], "FLOPS — скорочення від Floating Point Operations Per Second."),
        (6, "Скільки FLOPS становить один ексафлопс (EFLOPS)?", "A", [
            {"key": "A", "text": "10¹⁸ операцій за секунду"},
            {"key": "B", "text": "10⁶ операцій за секунду"},
            {"key": "C", "text": "10⁹ байтів за секунду"},
            {"key": "D", "text": "10³ операцій за хвилину"}
        ], "Префікс «екса» відповідає множнику 10¹⁸, а FLOPS рахують саме за секунду."),
        (7, "Яке застосування комп’ютерів у медицині наведено в навчальних матеріалах?", "C", [
            {"key": "A", "text": "Автоматичне призначення лікування без участі медичних фахівців"},
            {"key": "B", "text": "Керування роботою всіх лікарень одним персональним комп’ютером"},
            {"key": "C", "text": "Комп’ютерна томографія, дистанційні консультації та аналіз результатів обстежень"},
            {"key": "D", "text": "Заміна медичних досліджень комп’ютерними іграми"}
        ], "Комп’ютери допомагають лікарям зберігати записи, проводити дистанційні консультації та аналізувати результати обстежень."),
        (8, "Що відбувається під час роботи сервера з вебзапитом?", "B", [
            {"key": "A", "text": "Користувач передає серверу монітор, а сервер повертає клавіатуру"},
            {"key": "B", "text": "Сервер знаходить дані або виконує обчислення й надсилає відповідь через мережу"},
            {"key": "C", "text": "Сервер вимикає інтернет після отримання кожного запиту"},
            {"key": "D", "text": "Сервер завжди друкує запит на папері"}
        ], "Загальна схема взаємодії: запит користувача передається мережею серверу, а результат повертається користувачу."),
        (9, "Датчики на полі передають вологість ґрунту, а система аналізує дані й автоматично керує поливом. Які напрями тут поєднано?", "A", [
            {"key": "A", "text": "Інтернет речей (IoT) та аналіз даних або штучний інтелект"},
            {"key": "B", "text": "Лише оптичне зберігання даних на DVD"},
            {"key": "C", "text": "Тільки ручне опрацювання паперових журналів"},
            {"key": "D", "text": "Виключно суперкомп’ютерне прогнозування галактик"}
        ], "IoT з’єднує датчики й пристрої, а алгоритми опрацьовують їхні дані для точного землеробства."),
        (10, "Яке твердження про квантові комп’ютери є коректним?", "D", [
            {"key": "A", "text": "Вони вже швидші за звичайні комп’ютери для будь-якої задачі"},
            {"key": "B", "text": "Вони є різновидом серверів, що не потребують електроенергії"},
            {"key": "C", "text": "Вони зберігають усі дані лише в хмарі"},
            {"key": "D", "text": "Це перспективний напрям досліджень для окремих класів задач, а не універсальна заміна звичайним комп’ютерам"}
        ], "Квантові обчислення можуть бути корисними для певних задач, однак не прискорюють автоматично всі програми."),
        (11, "У чому полягає перевага периферійних (edge) обчислень?", "C", [
            {"key": "A", "text": "Усі дані обов’язково зберігаються тільки на оптичних дисках"},
            {"key": "B", "text": "Комп’ютер не використовує жодних мережевих з’єднань"},
            {"key": "C", "text": "Частину даних опрацьовують близько до пристрою або датчика, що їх створює"},
            {"key": "D", "text": "Кожен користувач отримує окремий суперкомп’ютер"}
        ], "Оброблення даних ближче до джерела може зменшити затримку та обсяг даних, які треба передати до хмари."),
        (12, "Яка мета енергоефективного вдосконалення комп’ютерів?", "B", [
            {"key": "A", "text": "Збільшити енергоспоживання без зміни обсягу виконаних обчислень"},
            {"key": "B", "text": "Виконувати більше корисної роботи за ту саму кількість енергії або споживати менше для тієї самої задачі"},
            {"key": "C", "text": "Повністю відмовитися від програмного забезпечення"},
            {"key": "D", "text": "Зробити всі комп’ютери однакового розміру й призначення"}
        ], "Енергоефективність оцінюють співвідношенням продуктивності до енергоспоживання; вона зменшує витрати й тепловиділення.")
    ]
    modern_computers_tasks_data = [
        {
            "task_order": order,
            "question": question,
            "task_type": "choice",
            "correct_answer": answer,
            "options_json": json.dumps(options, ensure_ascii=False),
            "hint": hint
        }
        for order, question, answer, options, hint in modern_computers_tasks
    ]
    upsert_topic_tasks(db, modern_computers_topic.id, modern_computers_tasks_data)

    # =========================================================================
    # 8th Grade: Informatics Topic 6 - Practical PC Investigation (Дослідження характеристик власного ПК)
    # =========================================================================
    theory_pc_investigation_8 = """### 🔬 Практична робота: Дослідження характеристик власного пристрою
#### Тема: Процесор. Внутрішня і зовнішня пам'ять (8 клас)

---

#### 📂 Навчальні матеріали та презентації до практичної роботи:
- 📊 **Презентація 1 (Сучасний ПК, процесор та його характеристики):** [Завантажити Informatyka_9_Suchasnyi_PK_Protsesor_Kharakterystyky_v2.pptx](/static/materials/8class/proc/Informatyka_9_Suchasnyi_PK_Protsesor_Kharakterystyky_v2.pptx)
- 📊 **Презентація 2 (Внутрішня пам’ять комп'ютера: RAM, ROM, Кеш):** [Завантажити Informatyka_8_Pamiat_kompiutera_Vnutrishnia_pamiat.pptx](/static/materials/8class/proc/Informatyka_8_Pamiat_kompiutera_Vnutrishnia_pamiat.pptx)
- 📊 **Презентація 3 (Зовнішня пам’ять: SSD, HDD, флешнакопичувачі):** [Завантажити Informatyka_8_Zovnishnia_pamiat.pptx](/static/materials/8class/proc/Informatyka_8_Zovnishnia_pamiat.pptx)

---

#### 📋 Покроковий алгоритм дослідження характеристик ПК:

### Крок 1. Швидкий огляд системи (Параметри Windows)
1. Натисніть комбінацію клавіш `Win + I` або відкрийте меню **Пуск ➔ Параметри ➔ Система ➔ Про систему** (About).
2. Зафіксуйте базові параметри:
   - **Назва та модель процесора** (наприклад: *Intel Core i5-12400F* або *AMD Ryzen 5 5600X*).
   - **Обсяг встановленої оперативної пам'яті (RAM)** (наприклад: *16,0 ГБ*).
   - **Тип системи та розрядність** (наприклад: *64-розрядна операційна система, процесор на базі архітектури x64*).
   - **Випуск та версія Windows** (наприклад: *Windows 11 Pro, версія 23H2*).

---

### Крок 2. Глибокий аналіз CPU та RAM у «Диспетчері завдань» (Task Manager)
1. Відкрийте Диспетчер завдань натисканням комбінації клавіш `Ctrl + Shift + Esc` (або правою кнопкою миші на панелі завдань ➔ «Диспетчер завдань»).
2. Перейдіть на вкладку **«Продуктивність» (Performance)**:
   - **Вкладка «Процесор» (CPU):**
     - *Базова швидкість / тактова частота* (у ГГц).
     - *Кількість фізичних ядер (Cores)* та *Логічних процесорів (Threads)*.
     - *Обсяги кеш-пам'яті:* **L1** (найшвидший, сотні КБ), **L2** (швидкий, кілька МБ), **L3** (спільний буфер, десятки МБ).
     - *Поточне завантаження (%)* та *Час роботи системи*.
   - **Вкладка «Пам'ять» (RAM):**
     - *Загальний обсяг* та *Поточний обсяг використання* (наприклад: *Використовується 4,8 ГБ з 16,0 ГБ*).
     - *Швидкість / частота пам'яті* (наприклад: *3200 МГц* або *5600 МТ/с*).
     - *Використано гнізд (слотів):* (наприклад: *2 з 4*, що означає двоканальний режим Dual-channel).
     - *Форм-фактор:* **DIMM** (для настільних ПК) або **SODIMM** (для ноутбуків).
   - **Вкладка «Диск» (SSD / HDD):**
     - *Тип носія:* **SSD** (твердотільний) або **HDD** (жорсткий диск).
     - *Інтерфейс підключення:* **NVMe (PCIe)** чи **SATA**.
     - *Місткість накопичувача* та *середній час відгуку* (для SSD: 0,1–1 мс, для HDD: 10–20 мс).

---

### Крок 3. Дослідження материнської плати та BIOS/UEFI через `msinfo32`
1. Натисніть `Win + R`, введіть `msinfo32` та натисніть Enter (утиліта **«Відомості про систему»**).
2. Знайдіть параметри:
   - **Виробник та модель основної (материнської) плати** (*BaseBoard Manufacturer / Product*).
   - **Версія та дата BIOS/UEFI** (*BIOS Version/Date*).
   - **Режим BIOS** (*UEFI* або застарілий *Legacy*).
   - **Встановлена та доступна фізична пам'ять**.

---

### Крок 4. Дослідження дисків та вільного місця у Провіднику
1. Відкрийте **Провідник ➔ Цей ПК** (або комбінація `Win + E`).
2. Перегляньте локальні диски (`C:`, `D:`):
   - Загальний розмір розділу.
   - Обсяг вільного місця.
   - Розрахунок зайнятого простору: $\\text{Зайнято} = \\text{Загальний обсяг} - \\text{Вільно}$.

---

### Крок 5. Спеціалізовані діагностичні програми (CPU-Z та CrystalDiskInfo)
- **CPU-Z:**
  - Детальна мікроархітектура, техпроцес (нм), сокет процесора (LGA1700, AM4, AM5), напруга живлення (Core Voltage), точні таймінги оперативної пам'яті (CL).
- **CrystalDiskInfo:**
  - Оцінка стану здоров'я накопичувача (технологія **S.M.A.R.T.**, статус *«Добрий 100%»*).
  - Поточна температура накопичувача (норма для SSD під навантаженням: до 60–70 °C).
  - Загальний час роботи (годин) та сумарний обсяг записаних терабайтів (**TBW**).

---

### 📝 Зразок заповненого технічного паспорта ПК:
| Компонент ПК | Параметр | Значення з дослідження |
| :--- | :--- | :--- |
| **Процесор (CPU)** | Модель, ядра, частота | *Intel Core i5-12400F, 6 ядер / 12 потоків, 2.5–4.4 ГГц* |
| **Кеш-пам'ять CPU** | Обсяг L1 / L2 / L3 | *L1: 384 КБ, L2: 7.5 МБ, L3: 18 МБ* |
| **Внутрішня пам'ять** | Обсяг, тип, частота RAM | *16 ГБ DDR4-3200 МГц (2 слоти з 4, Dual-Channel)* |
| **Постійна пам'ять** | Прошивка материнської плати | *UEFI BIOS v1.80 (American Megatrends)* |
| **Зовнішня пам'ять** | Тип та обсяг накопичувача | *SSD M.2 NVMe PCIe 4.0 на 500 ГБ (C: 476 ГБ, вільно 186 ГБ)* |
| **Стан накопичувача** | Температура та здоров'я | *CrystalDiskInfo: Стан добрий (100%), 38 °C* |

---

## Якщо ви використовуєте іншу операційну систему або телефон

### macOS (комп'ютер Mac)
1. Відкрийте меню Apple  → **Про цей Mac**. Тут можна знайти модель Mac, тип/модель чипа або процесора та встановлену пам'ять.
2. Натисніть **Докладніше** → **Звіт про систему**. У розділах **Апаратне забезпечення** та **Пам'ять** уточніть модель процесора/чипа, кількість ядер, доступний обсяг RAM та її тип, якщо він показується.
3. Відкрийте **Моніторинг системи** (Activity Monitor) і перейдіть на вкладку **Пам'ять**, щоб побачити використання RAM. Для накопичувачів відкрийте **Дискова утиліта** → виберіть фізичний диск → перегляньте його назву, тип і місткість.
4. Якщо частота або розрядність не відображається, перевірте точну модель на сайті виробника. Для Mac із Apple silicon вкажіть модель чипа (наприклад, Apple M1/M2), а не назву окремого процесора.

### Android (телефон)
1. Відкрийте **Налаштування → Про телефон** (інколи **Про пристрій**) і запишіть точну назву моделі та місткість вбудованого сховища. Назви пунктів меню можуть відрізнятися залежно від виробника.
2. У цьому розділі або в **Налаштування → Пам'ять** знайдіть обсяг RAM та загальний обсяг сховища. Не плутайте RAM (оперативну пам'ять для запущених програм) із вбудованим сховищем для фотографій, програм і файлів.
3. Якщо модель процесора, кількість ядер, частота чи тип RAM не показані, знайдіть характеристики за точною моделлю на офіційному сайті виробника. За потреби можна скористатися CPU-Z або AIDA64, завантаженими з офіційного магазину застосунків.
4. Для зовнішньої (довготривалої) пам'яті запишіть тип і місткість вбудованого сховища телефона (наприклад, UFS 128 ГБ). Якщо встановлена картка microSD, зазначте її в полі типу разом із місткістю; не залишайте обсяг порожнім.

### iOS (iPhone)
1. Відкрийте **Параметри → Основні → Про пристрій**. Запишіть назву моделі та місткість пристрою; за потреби торкніться номера моделі, щоб побачити код моделі.
2. iOS зазвичай не показує напряму обсяг RAM, точну частоту процесора чи його розрядність. Знайдіть дані за точною моделлю iPhone на сайті Apple або в надійному технічному джерелі та зазначте джерело у звіті.
3. Для назви чипа, кількості ядер і типу пам'яті використовуйте офіційні технічні характеристики Apple, якщо вони доступні. Не вгадуйте значення: якщо достовірно встановити його не вдалося, позначте «не відображається/невідомо».
4. У цій роботі «зовнішня пам'ять» означає довготривале сховище, яке зберігає файли після вимкнення пристрою. Вкажіть тип флешпам'яті та місткість iPhone за сторінкою Apple; це не означає, що сховище має бути знімною карткою.

### Що потрібно записати в технічний паспорт
| Компонент | Що знайти | Якщо система не показує |
| :--- | :--- | :--- |
| Процесор | Точна модель, кількість фізичних ядер, частота в ГГц, розрядність 32/64 біти | Перевірте характеристики за точною моделлю пристрою на сайті виробника або у надійному довіднику |
| Оперативна пам'ять (RAM) | Модель/тип (наприклад, DDR4, LPDDR5) та обсяг у ГБ | Для телефона чи Mac шукайте за точною моделлю; невідомий тип можна позначити як такий, що не відображається |
| Зовнішня пам'ять | Тип носія (SSD, HDD, microSD або «немає») та його обсяг у ГБ | Не записуйте вбудоване сховище телефона як знімний накопичувач |

> Одна й та сама модель пристрою може продаватися з різними обсягами RAM і сховища або з різними процесорами залежно від ринку. Записуйте дані саме свого пристрою; це практична робота, а не тест на єдину «правильну» конфігурацію.
"""

    pc_investigation_topic = db.query(Topic).filter_by(subject_id=subject_info.id, slug="info-8-pc-investigation").first()
    if not pc_investigation_topic:
        pc_investigation_topic = Topic(
            subject_id=subject_info.id,
            name="Практична робота. Процесор, внутрішня і зовнішня пам'ять",
            slug="info-8-pc-investigation",
            room_code="info-8-pc-investigation",
            description="Практичний технічний паспорт комп'ютера або телефона: процесор, оперативна та зовнішня пам'ять із докладними інструкціями для Windows, macOS, Android та iOS.",
            theory_content=theory_pc_investigation_8,
            sort_order=6
        )
        db.add(pc_investigation_topic)
        db.commit()
        db.refresh(pc_investigation_topic)
    else:
        pc_investigation_topic.name = "Практична робота. Процесор, внутрішня і зовнішня пам'ять"
        pc_investigation_topic.room_code = "info-8-pc-investigation"
        pc_investigation_topic.description = "Практичний технічний паспорт комп'ютера або телефона: процесор, оперативна та зовнішня пам'ять із докладними інструкціями для Windows, macOS, Android та iOS."
        pc_investigation_topic.theory_content = theory_pc_investigation_8
        pc_investigation_topic.sort_order = 6
        db.commit()

    pc_investigation_tasks = [
        (1, "Яку комбінацію клавіш у Windows найшвидше натиснути для запуску «Диспетчера завдань» (Task Manager) з метою перевірки завантаженості та характеристик процесора і пам'яті?", "choice", "B", [
            {"key": "A", "text": "Alt + F4"},
            {"key": "B", "text": "Ctrl + Shift + Esc (або через меню Ctrl + Alt + Del)"},
            {"key": "C", "text": "Win + L"},
            {"key": "D", "text": "Ctrl + P"}
        ], "Комбінація Ctrl + Shift + Esc миттєво відкриває системний Диспетчер завдань."),

        (2, "У вікні «Про систему» (Параметри Windows) вказано: «Intel(R) Core(TM) i5-12400F CPU @ 2.50GHz». Що означає число «12» на початку числового коду моделі 12400F?", "choice", "B", [
            {"key": "A", "text": "12 гігабайт встановленої оперативної пам'яті"},
            {"key": "B", "text": "12-те покоління мікроархітектури процесорів сімейства Intel Core"},
            {"key": "C", "text": "Максимальну робочу температуру 12 °C"},
            {"key": "D", "text": "Гарантійний термін експлуатації 12 місяців"}
        ], "У процесорах Intel Core перші цифри модельного номера (наприклад, 12 у 12400F чи 13 у 13400) позначають покоління архітектури CPU."),

        (3, "Під час дослідження процесора у вкладці «Продуктивність» Диспетчера завдань зазначено: «Ядер: 6, Логічних процесорів: 12». Скільки потоків обчислень здатне одночасно виконувати кожне фізичне ядро процесора?", "choice", "B", [
            {"key": "A", "text": "1 потік"},
            {"key": "B", "text": "2 потоки на ядро (12 : 6 = 2 завдяки Hyper-Threading / SMT)"},
            {"key": "C", "text": "6 потоків"},
            {"key": "D", "text": "12 потоків"}
        ], "Співвідношення кількості логічних процесорів до фізичних ядер: 12 / 6 = 2 потоки на кожне ядро."),

        (4, "У параметрах процесора у Диспетчері завдань відображаються обсяги рівнів кешу: L1: 384 КБ, L2: 7.5 МБ, L3: 18.0 МБ. Який рівень кеш-пам'яті є НАЙШВИДШИМ за швидкістю доступу для обчислювальних ядер?", "choice", "A", [
            {"key": "A", "text": "Кеш L1 (першого рівня)"},
            {"key": "B", "text": "Кеш L2 (другого рівня)"},
            {"key": "C", "text": "Кеш L3 (третього рівня)"},
            {"key": "D", "text": "Усі рівні кешу мають однакову швидкість із RAM"}
        ], "Кеш L1 інтегровано найближче до конвеєрів ядра, тому він забезпечує найвищу швидкість доступу."),

        (5, "У вікні Диспетчера завдань у розділі «Пам'ять» зазначено: «16,0 ГБ, Швидкість: 3200 МГц, Використано гнізд: 2 з 4». Які висновки можна зробити про цю конфігурацію RAM? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C", [
            {"key": "A", "text": "Загальний обсяг встановленої оперативної пам'яті становить 16 ГБ"},
            {"key": "B", "text": "Модулі RAM працюють на ефективній тактовій частоті 3200 МГц"},
            {"key": "C", "text": "На материнській платі є ще 2 вільні слоти для майбутнього розширення пам'яті (зайнято 2 з 4)"},
            {"key": "D", "text": "На комп'ютері встановлено жорсткий диск місткістю 16 ГБ"}
        ], "Параметри свідчать про встановлення 16 ГБ RAM з частотою 3200 МГц у двох гніздах з чотирьох наявних."),

        (6, "Учень відкрив вкладку «Пам'ять» і бачить: «Використовується: 4,8 ГБ, Доступно: 11,2 ГБ (всього 16,0 ГБ)». Скільки відсотків оперативної пам'яті зараз зайнято запущеними програмами та системою?", "choice", "B", [
            {"key": "A", "text": "15%"},
            {"key": "B", "text": "30% (4,8 / 16,0 · 100% = 30%)"},
            {"key": "C", "text": "48%"},
            {"key": "D", "text": "70%"}
        ], "Частка зайнятої пам'яті: (4,8 / 16,0) * 100% = 0,30 * 100% = 30%."),

        (7, "У Диспетчері завдань у розділі «Диск 0» тип носія зазначено як «SSD», а інтерфейс — «NVMe». Чим такий накопичувач принципово відрізняється від традиційного HDD?", "choice", "B", [
            {"key": "A", "text": "NVMe SSD має магнітні пластини, що обертаються зі швидкістю 10000 об/хв"},
            {"key": "B", "text": "NVMe SSD побудований на швидкісній Flash-пам'яті, підключається через шину PCIe та працює безшумно у 10–35 разів швидше за HDD"},
            {"key": "C", "text": "NVMe SSD повністю очищається після вимкнення живлення комп'ютера"},
            {"key": "D", "text": "NVMe SSD призначений виключно для читання компакт-дисків"}
        ], "NVMe SSD використовує лінії шини PCI Express та мікросхеми Flash-пам'яті, що забезпечує колосальну швидкість без механічних рухомих деталей."),

        (8, "У Провіднику (Цей ПК) системний диск (C:) має загальний розмір 480 ГБ, а вільний простір становить 120 ГБ. Скільки гігабайтів займають операційна система, встановлені програми та файли?", "choice", "B", [
            {"key": "A", "text": "600 ГБ"},
            {"key": "B", "text": "360 ГБ (480 - 120 = 360 ГБ)"},
            {"key": "C", "text": "240 ГБ"},
            {"key": "D", "text": "120 ГБ"}
        ], "Зайнятий простір = Загальний розмір - Вільне місце = 480 ГБ - 120 ГБ = 360 ГБ."),

        (9, "Яку системну команду слід ввести у вікні «Виконати» (Win + R), щоб відкрити утиліту «Відомості про систему» (System Information) для дослідження моделі материнської плати та версії BIOS/UEFI?", "choice", "A", [
            {"key": "A", "text": "msinfo32"},
            {"key": "B", "text": "calc"},
            {"key": "C", "text": "notepad"},
            {"key": "D", "text": "mspaint"}
        ], "Команда msinfo32 запускає системну утиліту System Information з повним звітом про апаратну конфігурацію."),

        (10, "Яку команду у вікні «Виконати» (Win + R) використовують для перевірки параметрів відеоадаптера, відеопам'яті та Direct3D через Засіб діагностики DirectX?", "choice", "B", [
            {"key": "A", "text": "cmd"},
            {"key": "B", "text": "dxdiag"},
            {"key": "C", "text": "regedit"},
            {"key": "D", "text": "explorer"}
        ], "Команда dxdiag запускає DirectX Diagnostic Tool."),

        (11, "Які детальні технічні параметри процесора та материнської плати можна дослідити за допомогою утиліти CPU-Z? (Оберіть усі правильні варіанти)", "multichoice", "A, B, C, D", [
            {"key": "A", "text": "Точну назву моделі, кодове ім'я архітектури та тип розніму (Socket)"},
            {"key": "B", "text": "Техпроцес виготовлення напівпровідникового кристала (в нанометрах, нм) та напругу живлення"},
            {"key": "C", "text": "Поточну тактову частоту, множник шини та розміри кешу L1/L2/L3"},
            {"key": "D", "text": "Тип оперативної пам'яті (DDR4/DDR5), поточну частоту та первинні таймінги (CL)"}
        ], "CPU-Z є потужною утилітою, яка відображає всі перелічені низькорівневі характеристики процесора, пам'яті та материнської плати."),

        (12, "Які параметри накопичувача SSD/HDD досліджують за допомогою утиліти CrystalDiskInfo?", "choice", "B", [
            {"key": "A", "text": "Роздільну здатність екрана комп'ютера"},
            {"key": "B", "text": "Стан здоров'я за даними S.M.A.R.T., поточну температуру, загальний час роботи (годин) та сумарний обсяг записаних даних (TBW)"},
            {"key": "C", "text": "Кількість клавіш на клавіатурі"},
            {"key": "D", "text": "Швидкість друку на принтері"}
        ], "CrystalDiskInfo опитує систему самодіагностики S.M.A.R.T. накопичувача, контролює температуру та сигналізує про знос пам'яті чи пошкоджені сектори."),

        (13, "Учень відкрив «Диспетчер пристроїв» (Device Manager) і розгорнув розділ «Процесори». Там зазначено 8 однакових пунктів моделі CPU. Що це означає?", "choice", "B", [
            {"key": "A", "text": "У корпусі комп'ютера фізично встановлено 8 окремих процесорів"},
            {"key": "B", "text": "Операційна система бачить 8 логічних обчислювальних процесорів (потоків), наприклад 4 ядра з 8 потоками або 8 фізичних ядер"},
            {"key": "C", "text": "До комп'ютера підключено 8 моніторів"},
            {"key": "D", "text": "Процесор перегрівся і розділився на частини"}
        ], "У розділі «Процесори» Диспетчера пристроїв відображається кожен доступний логічний потік (логічний процесор)."),

        (14, "У дослідженому ПК встановлено 8 ГБ оперативної пам'яті одним модулем (Single-Channel, зайнято 1 слот із 2 на платі). Який апгрейд (модернізація) є найбільш доцільним для покращення швидкодії?", "choice", "A", [
            {"key": "A", "text": "Встановити у другий вільний слот ще одну планку 8 ГБ з аналогічною частотою для активації двоканального режиму (Dual-Channel 16 ГБ)"},
            {"key": "B", "text": "Вийняти модуль пам'яті й залишити слоти порожніми"},
            {"key": "C", "text": "Замінити мишу на бездротову"},
            {"key": "D", "text": "Збільшити яскравість підсвічування системного блоку"}
        ], "Додавання другого однакового модуля пам'яті вмикає двоканальний режим (Dual-Channel), що подвоює пропускну здатність шини RAM."),

        (15, "Який діапазон робочих температур для процесора сучасного ПК вважається нормальним у режимі спокою та офісної роботи?", "choice", "B", [
            {"key": "A", "text": "Нижче -30 °C"},
            {"key": "B", "text": "Від 35 °C до 55 °C (під значним навантаженням — до 75–85 °C)"},
            {"key": "C", "text": "Від 110 °C до 140 °C"},
            {"key": "D", "text": "Температура процесора завжди дорівнює точно 0 °C"}
        ], "У режимі спокою та легких задач нормальна температура процесора становить 35–55 °C. Температури понад 95–100 °C викликають тротлінг (захисне скидання частот)."),

        (16, "Чим відрізняється постійна пам'ять материнської плати (Flash UEFI/BIOS) від постійної пам'яті SSD-накопичувача під час дослідження пристроїв ПК?", "choice", "B", [
            {"key": "A", "text": "UEFI/BIOS зберігає файли користувача (фільми та ігри), а SSD лише вмикає живлення"},
            {"key": "B", "text": "Flash ROM (кілька МБ) зберігає службову мікропрограму первинної ініціалізації заліза, а SSD (сотні ГБ) слугує основним довготривалим сховищем для ОС та файлів"},
            {"key": "C", "text": "SSD є енергозалежною пам'яттю, а Flash ROM — ні"},
            {"key": "D", "text": "Між ними немає жодної технічної відмінності"}
        ], "Flash ROM містить вбудовану мікропрограму UEFI/BIOS для початкового запуску апаратного забезпечення, тоді як SSD є масивом довготривалого зберігання файлів."),

        (17, "Учень копіює архів із навчальними проєктами розміром 4800 МБ на швидкісний USB-накопичувач. Швидкість стабільного запису становить 80 МБ/с. Скільки секунд триватиме процес копіювання?", "choice", "B", [
            {"key": "A", "text": "20 секунд"},
            {"key": "B", "text": "60 секунд (4800 : 80 = 60 с = 1 хвилина)"},
            {"key": "C", "text": "120 секунд"},
            {"key": "D", "text": "480 секунд"}
        ], "Час копіювання: Час = Розмір / Швидкість = 4800 МБ / 80 МБ/с = 60 секунд (1 хвилина)."),

        (18, "Порівняйте два ПК однакової вартості для щоденного навчання та вебсерфінгу: ПК №1 (Процесор 4 ядра, 8 ГБ RAM, накопичувач NVMe SSD 512 ГБ) та ПК №2 (Процесор 4 ядра, 8 ГБ RAM, жорсткий диск HDD 1000 ГБ). Який ПК працюватиме помітно швидше та чому?", "choice", "A", [
            {"key": "A", "text": "ПК №1 з SSD, оскільки твердотільний накопичувач забезпечує миттєвий відгук системи та швидкість читання/запису у десятки разів вищу за HDD"},
            {"key": "B", "text": "ПК №2 з HDD, оскільки 1000 ГБ завжди працює швидше за 512 ГБ"},
            {"key": "C", "text": "Обидва ПК працюватимуть з абсолютно однаковою швидкістю"},
            {"key": "D", "text": "Швидкість залежить виключно від розміру системного блоку"}
        ], "SSD усуває механічні затримки позиціонування голівок і забезпечує швидкість запуску програм у рази вищу порівняно з HDD."),

        (19, "Яку команду в терміналі ОС Linux або командному рядку Windows можна використати для швидкого виведення текстового звіту про апаратні характеристики процесора та системи?", "choice", "A", [
            {"key": "A", "text": "systeminfo (у Windows) або lscpu / inxi (у Linux)"},
            {"key": "B", "text": "delete system"},
            {"key": "C", "text": "format c:"},
            {"key": "D", "text": "exit"}
        ], "Команда systeminfo у Windows та утиліти lscpu / inxi у Linux генерують вичерпний звіт про процесор, пам'ять і материнську плату."),

        (20, "Учень підготував підсумковий технічний паспорт дослідженого комп'ютера. Який варіант містить абсолютно правильне співвідношення параметрів і пристроїв?", "choice", "A", [
            {"key": "A", "text": "Процесор: AMD Ryzen 5 (6 ядер, 12 потоків, 3.6 ГГц); Внутрішня пам'ять: 16 ГБ DDR4-3200 RAM; Зовнішня пам'ять: 500 ГБ NVMe SSD"},
            {"key": "B", "text": "Процесор: 500 ГБ SSD; Внутрішня пам'ять: AMD Ryzen 5; Зовнішня пам'ять: 16 ГБ RAM"},
            {"key": "C", "text": "Процесор: 16 ГБ RAM; Внутрішня пам'ять: 500 ГБ SSD; Зовнішня пам'ять: 6 ядер"},
            {"key": "D", "text": "Процесор: Монітор 24\"; Внутрішня пам'ять: Клавіатура; Зовнішня пам'ять: Комп'ютерна миша"}
        ], "Технічний паспорт чітко розмежовує процесор (модель/ядра/частота), оперативну пам'ять (обсяг/тип) та накопичувач зовнішньої пам'яті (тип/місткість).")
    ]

    pc_investigation_tasks = [
        (1, "Практична робота: заповніть технічний паспорт процесора, внутрішньої та зовнішньої пам'яті власного комп'ютера або телефона за інструкцією вище.", "device_spec_report", "device_spec_report", None,
         "Оберіть тип свого пристрою, знайдіть характеристики за інструкцією для його операційної системи та запишіть значення. Якщо параметр не відображається, скористайтеся джерелом виробника або позначте його як невідомий."),
    ]

    pc_investigation_tasks_data = [
        {
            "task_order": order,
            "question": question,
            "task_type": task_type,
            "correct_answer": answer,
            "options_json": json.dumps(options, ensure_ascii=False) if options else None,
            "hint": hint
        }
        for order, question, task_type, answer, options, hint in pc_investigation_tasks
    ]
    upsert_topic_tasks(db, pc_investigation_topic.id, pc_investigation_tasks_data)

    # ==========================================
    # 9th Grade: Informatics (Subject & Topics)
    # ==========================================
    subject_info9 = db.query(Subject).filter_by(grade_id=grade9.id, slug="informatics").first()
    if not subject_info9:
        subject_info9 = Subject(
            grade_id=grade9.id,
            name="Інформатика",
            slug="informatics",
            icon="laptop-code",
            sort_order=1
        )
        db.add(subject_info9)
        db.commit()
        db.refresh(subject_info9)

    theory_informatics_9 = """### 💻 Інформатика 9 клас: Формати файлів текстових документів. Режими роботи в середовищі текстового процесора

---

#### 📂 Навчальні матеріали та файли до уроку:
- 📊 **Презентація уроку (Слайди):** [Завантажити Informatyka_9_Formaty_faіliv_Rezhymy_Google_Docs_v2.pptx](/static/materials/9class/text_formats/Informatyka_9_Formaty_faіliv_Rezhymy_Google_Docs_v2.pptx)
- 📝 **Текстовий файл для практичної роботи:** [Завантажити тексти з малюнками.docx (12.8 МБ)](/static/materials/9class/text_formats/тексти%20з%20малюнками.docx)
- 🌐 **Спільний документ Google Docs для онлайн-практики:** [Відкрити спільний Google Документ](https://docs.google.com/document/d/1s-QvJ74JqI3qunfwcdKrfA5jNia4RnxBip7eElOfZ1s/edit?usp=sharing)

---

#### 📋 Покроковий план практичної роботи:
1. **Завантажити вихідний файл:** скачайте файл `тексти з малюнками.docx` (12.8 МБ, містить текст та 110 ілюстрацій).
2. **Завантажити в Google Docs:** відкрийте [Google Диск / Google Docs](https://docs.google.com) та завантажте цей документ.
3. **Вивантажити з Google Docs у 5 різних форматах:** у меню *«Файл» ➔ «Завантажити»* збережіть документ у таких форматах:
   - 📄 **Звичайний текст (.txt)**
   - 📑 **Формат OpenDocument (.odt)**
   - 📝 **Microsoft Word (.docx)**
   - 📕 **Документ PDF (.pdf)**
   - 📄 **Збагачений текст (.rtf)**
4. **Роздивитись отримані файли:**
   - Відкрийте кожен збережений файл і порівняйте: де збереглося повне форматування та всі 110 малюнків, а де залишився виключно текст?
5. **Дослідити розміри файлів та заповнити форму в кабінеті:**
   - Перевірте у провіднику розмір кожного файлу (наприклад: `.txt` ~ 8–12 КБ, `.odt` ~ 12.8 МБ, `.docx` ~ 12.8 МБ, `.pdf` ~ 14–16 МБ, `.rtf` ~ 120–160 МБ).
6. **Спільна онлайн-робота в документі:**
   - Перейдіть за посиланням [Спільний документ Google Docs](https://docs.google.com/document/d/1s-QvJ74JqI3qunfwcdKrfA5jNia4RnxBip7eElOfZ1s/edit?usp=sharing).
   - Ознайомтеся з режимами: **«Редагування»**, **«Пропонування»**, **«Перегляд»**.
   - Додайте коментар до фрагмента тексту та запропонуйте правку в режимі пропозицій.

---

#### 📑 Короткий конспект уроку:
1. **Що таке формат файлу?**
   - Формат визначає структуру кодування даних у файлі та те, які програми можуть коректно відкривати й змінювати його.
2. **Основні формати текстових документів:**
   - 📄 **TXT (.txt):** простий текст без оформлення, таблиць та графіки. Універсальний, займає мінімальний розмір.
   - 📝 **DOCX (.docx):** основний формат MS Word. Внутрішньо є ZIP-архівом з XML-структурою та стисненими медіа.
   - 📑 **ODT (.odt):** відкритий міжнародний формат (LibreOffice Writer / OpenOffice).
   - 📕 **PDF (.pdf):** збереження фіксованого вигляду сторінок, не залежить від встановлених шрифтів на пристрої.
   - 📄 **RTF (.rtf):** Rich Text Format. Зберігає стилі, але вбудовує растрові картинки у нестисненому шістнадцятковому текстовому вигляді.
3. **Три режими роботи в Google Docs:**
   - ✏️ **Редагування (Editing):** пряма зміна документа без підтверджень.
   - 💬 **Пропонування (Suggesting):** зміни пропонуються у вигляді коментарів/виправлень, які автор може прийняти (✓) або відхилити (✕).
   - 👁️ **Перегляд (Viewing):** захист від випадкових змін під час читання.
4. **Права доступу користувачів:**
   - **Читач:** тільки перегляд без коментарів.
   - **Коментатор:** перегляд + коментарі та пропонування змін.
   - **Редактор:** повні права редагування.
5. **Історія версій:** фіксація авторів, часу змін і можливість відкату до попереднього варіанта.
"""

    info9_topic = db.query(Topic).filter_by(subject_id=subject_info9.id, slug="info-9-formats").first()
    if not info9_topic:
        info9_topic = Topic(
            subject_id=subject_info9.id,
            name="Формати файлів текстових документів. Режими роботи в середовищі текстового процесора.",
            slug="info-9-formats",
            room_code="info-9-formats",
            description="Слайди уроку, покроковий план практики з Google Docs, дослідження розмірів 5 форматів файлів та спільна робота.",
            theory_content=theory_informatics_9,
            sort_order=1
        )
        db.add(info9_topic)
        db.commit()
        db.refresh(info9_topic)
    else:
        info9_topic.room_code = "info-9-formats"
        info9_topic.name = "Формати файлів текстових документів. Режими роботи в середовищі текстового процесора."
        info9_topic.description = "Слайди уроку, покроковий план практики з Google Docs, дослідження розмірів 5 форматів файлів та спільна робота."
        info9_topic.theory_content = theory_informatics_9
        info9_topic.sort_order = 1
        db.commit()

    # Seed 10 practical and theoretical tasks for 9th grade informatics
    info9_tasks_count = db.query(Task).filter_by(topic_id=info9_topic.id).count()
    if info9_tasks_count < 10:
        db.query(Task).filter_by(topic_id=info9_topic.id).delete()
        db.commit()

        tasks_informatics_9_data = [
            {
                "task_order": 1,
                "question": "Що визначає формат файлу текстового документа?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "Спосіб збереження і кодування даних у файлі та те, які програми можуть із ним працювати"},
                    {"key": "B", "text": "Тільки кількість слів та літер у тексті документа"},
                    {"key": "C", "text": "Колір монітора або яскравість екрана користувача"},
                    {"key": "D", "text": "Швидкість інтернет-з'єднання автора документа"}
                ], ensure_ascii=False),
                "hint": "Формат файлу визначає структуру даних та сумісні програми для його читання й редагування."
            },
            {
                "task_order": 2,
                "question": "Який формат текстового документа зберігає виключно простий неформатований текст без шрифтів, кольорів, таблиць та зображень?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "TXT (.txt) — простий текст"},
                    {"key": "B", "text": "DOCX (.docx) — документ Word"},
                    {"key": "C", "text": "PDF (.pdf) — фіксований макет"},
                    {"key": "D", "text": "ODT (.odt) — документ OpenDocument"}
                ], ensure_ascii=False),
                "hint": "Формат .txt зберігає лише символи тексту без будь-яких елементів оформлення чи картинок."
            },
            {
                "task_order": 3,
                "question": "Практична робота з файлом «тексти з малюнками.docx»: Початковий файл займав ~12.8 МБ і містив 110 малюнків. Ви експортували документ із Google Docs у формат простого тексту (.txt). Оскільки .txt відкидає всі зображення та стилі, розмір файлу різко зменшився. Скільки приблизно кілобайт (КБ) займає отриманий файл .txt? (Введіть значення в КБ, наприклад від 8 до 12):",
                "task_type": "text",
                "correct_answer": "8|8.5|9|10|11|12|8.2|8-12|8-15|8 КБ|8 KB|9 КБ|10 КБ|8-12 КБ|8-12 KB",
                "options_json": None,
                "hint": "Текст без зображень займає близько 8–12 КБ (у понад 1000 разів менше за початковий документ з малюнками!)."
            },
            {
                "task_order": 4,
                "question": "Практика: Чому файл у форматі RTF (.rtf), експортований для документа з 110 малюнками, займає величезний обсяг (понад 120-150 МБ) у порівнянні з .docx (~12.8 МБ)?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "Формат RTF зберігає растрові малюнки у нестисненому шістнадцятковому текстовому коді, а DOCX і ODT є внутрішніми ZIP-архівами"},
                    {"key": "B", "text": "RTF автоматично додає комп'ютерні віруси до файлу"},
                    {"key": "C", "text": "У форматі RTF весь текст дублюється 100 разів"},
                    {"key": "D", "text": "Google Docs навмисно збільшує розмір файлів формату RTF"}
                ], ensure_ascii=False),
                "hint": "Формат RTF вбудовує картинки у нестисненому вигляді (hex-текст), тому файли з малюнками стають велетенськими."
            },
            {
                "task_order": 5,
                "question": "Який формат файлу найкраще підходить для надсилання вчителю готового реферату або для друку, коли необхідно гарантувати збереження точного вигляду сторінок на будь-якому пристрої?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "PDF (.pdf) — фіксує точний вигляд сторінок незалежно від пристрою"},
                    {"key": "B", "text": "TXT (.txt) — простий текст"},
                    {"key": "C", "text": "RTF (.rtf) — збагачений текст"},
                    {"key": "D", "text": "CSV (.csv) — табличні дані"}
                ], ensure_ascii=False),
                "hint": "Формат PDF (Portable Document Format) фіксує макет, шрифти та положення об'єктів для друку й перегляду."
            },
            {
                "task_order": 6,
                "question": "Які три режими роботи доступні користувачу в середовищі Google Документів?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "Редагування, Пропонування, Перегляд"},
                    {"key": "B", "text": "Друк, Сканування, Форматування"},
                    {"key": "C", "text": "Запуск, Зупинка, Перезавантаження"},
                    {"key": "D", "text": "Аудіо, Відео, Анімація"}
                ], ensure_ascii=False),
                "hint": "Google Docs має 3 режими: Редагування (прямі правки), Пропонування (пропозиції) та Перегляд (читання)."
            },
            {
                "task_order": 7,
                "question": "У якому режимі Google Docs внесені виправлення не змінюють текст остаточно, а відображаються як кольорові пропозиції, які автор може прийняти (✓) або відхилити (✕)?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "Режим «Пропонування» (Suggesting)"},
                    {"key": "B", "text": "Режим «Перегляд» (Viewing)"},
                    {"key": "C", "text": "Режим «Редагування» (Editing)"},
                    {"key": "D", "text": "Режим «Автозбереження»"}
                ], ensure_ascii=False),
                "hint": "У режимі «Пропонування» всі зміни зберігаються у вигляді пропозицій для автора документа."
            },
            {
                "task_order": 8,
                "question": "Чим відрізняється право доступу «Коментатор» від права «Редактор» під час надання спільного доступу до Google Документа?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "Коментатор може читати, залишати коментарі та пропонувати зміни, але не може безпосередньо змінювати оригінал"},
                    {"key": "B", "text": "Коментатор має право безповоротно видалити файл з Google Диска"},
                    {"key": "C", "text": "Коментатор не має доступу навіть для читання тексту"},
                    {"key": "D", "text": "Коментатор і Редактор мають абсолютно однакові права"}
                ], ensure_ascii=False),
                "hint": "Коментатор може лише обговорювати та пропонувати правки, тоді як Редактор змінює текст напряму."
            },
            {
                "task_order": 9,
                "question": "Практична робота: За яким посиланням організовано спільний документ Google Docs для виконання завдань учнями?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "https://docs.google.com/document/d/1s-QvJ74JqI3qunfwcdKrfA5jNia4RnxBip7eElOfZ1s/edit?usp=sharing"},
                    {"key": "B", "text": "https://www.google.com"},
                    {"key": "C", "text": "https://uk.wikipedia.org"},
                    {"key": "D", "text": "https://mail.google.com"}
                ], ensure_ascii=False),
                "hint": "Посилання на спільний документ доступне на панелі кабінету та в плані практичної роботи."
            },
            {
                "task_order": 10,
                "question": "Яка функція Google Документів дозволяє побачити, хто і коли вносив зміни до спільного файлу, та відновити попередній стан документа без створення багатьох копій («реферат_1», «реферат_фінал»)?",
                "task_type": "choice",
                "correct_answer": "A",
                "options_json": json.dumps([
                    {"key": "A", "text": "Історія версій (Version history)"},
                    {"key": "B", "text": "Буфер обміну (Clipboard)"},
                    {"key": "C", "text": "Перевірка правопису"},
                    {"key": "D", "text": "Лічильник слів"}
                ], ensure_ascii=False),
                "hint": "Історія версій автоматично фіксує хронологію всіх змін документа з авторами."
            }
        ]

        for t_info in tasks_informatics_9_data:
            task = Task(
                topic_id=info9_topic.id,
                task_order=t_info["task_order"],
                question=t_info["question"],
                task_type=t_info["task_type"],
                correct_answer=t_info["correct_answer"],
                options_json=t_info["options_json"],
                hint=t_info["hint"]
            )
            db.add(task)
        db.commit()
        print(f"Seeded 10 practical tasks for topic: {info9_topic.name}")

    # =========================================================================
    # 9th Grade: Informatics Topic 2 - Document Layout, Columns & Headers
    # =========================================================================
    theory_document_layout_9 = """### 📄 Практична робота: Макети та структура текстового документа (розриви, колонки, колонтитули)

**Тема:** Форматування сторінок текстового документа: розриви сторінок та стовпців, багатошпальтовий текст (колонки) з розділювачем, нумерація сторінок, налаштування верхнього колонтитула з текстом та графічними елементами.  
**Мета:** Навчитися керувати структурою та композицією багатосторінкового текстового документа в сучасних текстових процесорах (Microsoft Word, Google Docs / LibreOffice Writer).

---

#### 📂 Вихідні навчальні матеріали:
- 📝 **Вихідний текстовий документ (Казка «Фарбований лис»):** [Завантажити franko-ivan-iakovych-farbovanyy-lys.docx (24.3 КБ)](/static/materials/9class/document_layout/franko-ivan-iakovych-farbovanyy-lys.docx)  
  *(Резервне посилання: [/static/materials/8class/compress_archive01/franko-ivan-iakovych-farbovanyy-lys.docx](/static/materials/8class/compress_archive01/franko-ivan-iakovych-farbovanyy-lys.docx))*
- 🖼️ **Графічний елемент для колонтитула:** [Завантажити franko_logo.png (4.4 КБ)](/static/materials/9class/document_layout/franko_logo.png) або [header_icon.png (5.2 КБ)](/static/materials/9class/document_layout/header_icon.png)

---

#### 📋 Покроковий план виконання практичного завдання:

##### Крок 1. Завантаження та відкриття документа
1. Завантажте вихідний файл `franko-ivan-iakovych-farbovanyy-lys.docx`.
2. Відкрийте його у встановленій програмі **Microsoft Word** або завантажте на Google Диск і відкрийте в **Google Docs**.

---

##### Крок 2. Перенесення тексту після першого абзацу на наступну сторінку
1. Знайдіть у тексті кінець першого абзацу (закінчується словами: *«...не було смілішого, вигадливішого та спритнішого злодія над нього.»*).
2. Встановіть текстовий курсор безпосередньо після крапки першого абзацу (перед другим абзацом).
3. Вставте **розрив сторінки**:
   - **У Microsoft Word:** вкладка **«Вставлення»** ➔ **«Розрив сторінки»** (або комбінація клавіш `Ctrl + Enter` / вкладка *«Макет»* ➔ *«Розриви»* ➔ *«Сторінка»*).
   - **У Google Docs:** меню **«Вставити»** ➔ **«Розрив»** ➔ **«Розрив сторінки»** (або `Ctrl + Enter`).
4. *Результат:* перший абзац залишається на 1-й сторінці, а весь подальший текст автоматично переходить на початок 2-ї сторінки.

---

##### Крок 3. Розбиття тексту на сторінках від 2-ї до кінця на 3 стовпці з розділювачем
1. Перейдіть на 2-гу сторінку та виділіть весь текст від початку 2-ї сторінки до самого кінця документа (1-шу сторінку не виділяємо!).
2. Розбийте виділений фрагмент на **3 стовпці з лінією-розділювачем**:
   - **У Microsoft Word:** вкладка **«Макет»** (Layout) ➔ кнопка **«Стовпці»** (Columns) ➔ пункт **«Інші стовпці...»** ➔ оберіть шаблон **«Три»** (3 стовпці) ➔ встановіть прапорець **«Розділювач»** (Line between) ➔ переконайтеся, що в полі *«Застосувати»* обрано *«до виділеного тексту»* ➔ натисніть **OK**.
   - **У Google Docs:** меню **«Формат»** ➔ **«Стовпці»** ➔ **«Інші параметри»** ➔ Кількість стовпців: **3**, поставте прапорець **«Лінія між стовпцями»** ➔ натисніть **«Застосувати»**.

---

##### Крок 4. Перенесення тексту на 2-й сторінці у 3-й стовпчик (1-й і 2-й стовпчики залишаються порожніми)
1. Встановіть курсор на самому початку тексту на 2-й сторінці (в першому стовпчику).
2. Вставте перший **розрив стовпця**:
   - **У Microsoft Word:** вкладка **«Макет»** ➔ **«Розриви»** ➔ **«Стовпець»** (або комбінація `Ctrl + Shift + Enter`).
   - **У Google Docs:** меню **«Вставити»** ➔ **«Розрив»** ➔ **«Розрив стовпця»**.
   - *Результат:* текст перейшов у 2-й стовпчик, 1-й стовпчик став порожнім.
3. Встановіть курсор на початку тексту у 2-му стовпчику та знову вставте **розрив стовпця**:
   - *Результат:* текст перемістився у 3-й стовпчик, а перший та другий стовпчики на 2-й сторінці залишилися порожніми.

---

##### Крок 5. Додавання нумерації сторінок внизу посередині
1. Додайте номери сторінок:
   - **У Microsoft Word:** вкладка **«Вставлення»** ➔ **«Номер сторінки»** ➔ **«Унизу сторінки»** ➔ оберіть **«Простий номер 2»** (по центру).
   - **У Google Docs:** меню **«Вставити»** ➔ **«Номери сторінок»** ➔ оберіть варіант із розміщенням номера внизу сторінки (або двічі клацніть у зоні нижнього колонтитула і вирівняйте номер по центру).

---

##### Крок 6. Додавання верхнього колонтитула з текстом «Іван Франко» та закріпленим зображенням
1. Відкрийте режим редагування верхнього колонтитула (подвійний клік мишею у верхньому полі сторінки або меню *«Вставлення» ➔ «Верхній колонтитул»*).
2. Введіть текст: **`Іван Франко`**.
3. Вирівняйте текст по центру (комбінація клавіш `Ctrl + E` або кнопка «По центру» на панелі інструментів).
4. Вставте графічне зображення в колонтитул:
   - Меню **«Вставлення»** ➔ **«Зображення»** (оберіть файл `franko_logo.png` або інше зображення).
   - Налаштуйте обтікання / закріплення зображення:
     - *У Word:* виберіть макет обтікання **«Перед текстом»** / **«У тексті»** і закріпіть розташування у верхній зоні.
     - *У Google Docs:* оберіть **«Обтікання текстом»** або **«Перед текстом»** (Закріпити положення на сторінці).
5. Закрийте редагування колонтитулів (подвійний клік на основному тексті).

---

#### 💡 Корисні комбінації клавіш:
- `Ctrl + Enter` — Швидкий розрив сторінки.
- `Ctrl + Shift + Enter` — Швидкий розрив стовпця (у MS Word).
- `Ctrl + E` — Вирівнювання абзацу / тексту по центру.
"""

    layout_topic = db.query(Topic).filter_by(subject_id=subject_info9.id, slug="info-9-document-layout").first()
    if not layout_topic:
        layout_topic = Topic(
            subject_id=subject_info9.id,
            name="Практична робота. Структура та макет текстового документа (розриви, колонки, колонтитули)",
            slug="info-9-document-layout",
            room_code="info-9-document-layout",
            description="Практична робота для 9 класу: скачування документа «Фарбований лис», розрив сторінки, 3 стовпці з розділювачем, розриви стовпців, нумерація та колонтитул із зображенням і назвою.",
            theory_content=theory_document_layout_9,
            sort_order=2
        )
        db.add(layout_topic)
        db.commit()
        db.refresh(layout_topic)
    else:
        layout_topic.name = "Практична робота. Структура та макет текстового документа (розриви, колонки, колонтитули)"
        layout_topic.room_code = "info-9-document-layout"
        layout_topic.description = "Практична робота для 9 класу: скачування документа «Фарбований лис», розрив сторінки, 3 стовпці з розділювачем, розриви стовпців, нумерація та колонтитул із зображенням і назвою."
        layout_topic.theory_content = theory_document_layout_9
        layout_topic.sort_order = 2
        db.commit()

    # Seed interactive check tasks for layout_topic
    tasks_document_layout_9 = [
        (1, "Який текстовий документ використовується як вихідний матеріал для виконання практичної роботи?", "choice", "A", [
            {"key": "A", "text": "franko-ivan-iakovych-farbovanyy-lys.docx (Казка «Фарбований лис»)"},
            {"key": "B", "text": "archive_lesson1.txt"},
            {"key": "C", "text": "trade-object.pdf"},
            {"key": "D", "text": "blank_empty.docx"}
        ], "Вихідним документом є файл «franko-ivan-iakovych-farbovanyy-lys.docx»."),

        (2, "Яку комбінацію клавіш найшвидше використати для вставки розриву сторінки після першого абзацу?", "choice", "A", [
            {"key": "A", "text": "Ctrl + Enter"},
            {"key": "B", "text": "Ctrl + C"},
            {"key": "C", "text": "Shift + Delete"},
            {"key": "D", "text": "Alt + F4"}
        ], "Комбінація Ctrl + Enter миттєво вставляє розрив сторінки в MS Word та Google Docs."),

        (3, "Де в інтерфейсі Microsoft Word знаходиться команда для вставки розриву сторінки через панель інструментів?", "choice", "A", [
            {"key": "A", "text": "Вкладка «Вставлення» ➔ «Розрив сторінки» (або вкладка «Макет» ➔ «Розриви» ➔ «Сторінка»)"},
            {"key": "B", "text": "Вкладка «Файл» ➔ «Друк»"},
            {"key": "C", "text": "Вкладка «Рецензування» ➔ «Правопис»"},
            {"key": "D", "text": "Вкладка «Вигляд» ➔ «Масштаб»"}
        ], "Розрив сторінки розташований на вкладці «Вставлення» або на вкладці «Макет» (Розриви)."),

        (4, "Як розбити текст на сторінках від 2-ї до кінця саме на 3 стовпці з лінією-розділювачем у Microsoft Word?", "choice", "A", [
            {"key": "A", "text": "Виділити потрібний текст ➔ вкладка «Макет» ➔ «Стовпці» ➔ «Інші стовпці...» ➔ обрати 3 стовпці та встановити прапорець «Розділювач»"},
            {"key": "B", "text": "Намалювати 3 таблиці за допомогою олівця"},
            {"key": "C", "text": "Збільшити розмір шрифту втричі"},
            {"key": "D", "text": "Натиснути клавішу Tab тричі на кожному рядку"}
        ], "Для налаштування стовпців з розділювачем використовують вікно «Макет» ➔ «Стовпці» ➔ «Інші стовпці...» з прапорцем «Розділювач»."),

        (5, "Яку дію потрібно виконати двічі, щоб на 2-й сторінці текст перемістився у 3-й стовпчик, залишивши 1-й та 2-й стовпчики порожніми?", "choice", "A", [
            {"key": "A", "text": "Вставити послідовно два розриви стовпця («Вставити» / «Макет» ➔ «Розриви» ➔ «Стовпець» або Ctrl + Shift + Enter)"},
            {"key": "B", "text": "Натиснути клавішу Enter 100 разів"},
            {"key": "C", "text": "Видалити перші дві сторінки документа"},
            {"key": "D", "text": "Змінити колір фону сторінки на білий"}
        ], "Кожен розрив стовпця (Column Break) переносить наступний текст у наступну шпальту, тому два розриви стовпця звільняють перші два стовпчики."),

        (6, "Де в документі згідно із завданням потрібно розмістити нумерацію сторінок?", "choice", "A", [
            {"key": "A", "text": "Унизу сторінки посередині"},
            {"key": "B", "text": "Угорі сторінки праворуч"},
            {"key": "C", "text": "У лівому полі вертикально"},
            {"key": "D", "text": "По діагоналі по центру сторінки"}
        ], "Завдання вимагає додати нумерацію сторінок унизу посередині сторінки."),

        (7, "Який текст необхідно розмістити по центру у верхньому колонтитулі документа?", "choice", "A", [
            {"key": "A", "text": "Іван Франко"},
            {"key": "B", "text": "Тарас Шевченко"},
            {"key": "C", "text": "Леся Українка"},
            {"key": "D", "text": "Фарбований лис"}
        ], "Згідно з 6-м пунктом завдання у верхній колонтитул додається текст «Іван Франко» по центру."),

        (8, "Що являє собою колонтитул (Header / Footer) у текстовому документі?", "choice", "A", [
            {"key": "A", "text": "Спеціальна область у верхньому або нижньому полі сторінки, інформація з якої автоматично повторюється на сторінках документа"},
            {"key": "B", "text": "Звичайна таблиця з одним рядком і двома клітинками"},
            {"key": "C", "text": "Спливаюча підказка під час наведення курсору миші"},
            {"key": "D", "text": "Звуковий файл, прикріплений до тексту"}
        ], "Колонтитул — це постійний заголовок або елемент оформлення на полях сторінки, що дублюється по всьому документу."),

        (9, "Як відкрити режим редагування верхнього колонтитула на сторінці?", "choice", "A", [
            {"key": "A", "text": "Подвійним кліком лівою кнопкою миші у верхньому полі сторінки (або меню «Вставлення» ➔ «Верхній колонтитул»)"},
            {"key": "B", "text": "Натиснути клавішу Escape п'ять разів"},
            {"key": "C", "text": "Перезавантажити комп'ютер"},
            {"key": "D", "text": "Зберегти файл як простий текст .txt"}
        ], "Для входу в колонтитул достатньо двічі клацнути на верхньому полі аркуша або вибрати команду на вкладці «Вставлення»."),

        (10, "Як закріпити вставлене зображення у верхньому колонтитулі, щоб воно коректно розташовувалося разом із текстом заголовка?", "choice", "A", [
            {"key": "A", "text": "У параметрах макета / обтікання зображення обрати «Перед текстом» або «Обтікання текстом» і виставити його по центру поряд із назвою"},
            {"key": "B", "text": "Склеїти зображення з монітором"},
            {"key": "C", "text": "Перевести документ у формат без малюнків (.txt)"},
            {"key": "D", "text": "Зменшити яскравість екрана"}
        ], "Налаштування обтікання («Перед текстом» / «Обтікання») дозволяє вільно закріплювати та позиціонувати малюнок у колонтитулі.")
    ]

    layout_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": t_type,
            "correct_answer": ans,
            "options_json": json.dumps(opts, ensure_ascii=False) if opts else None,
            "hint": h_text
        }
        for order, q_text, t_type, ans, opts, h_text in tasks_document_layout_9
    ]
    upsert_topic_tasks(db, layout_topic.id, layout_tasks)

    # =========================================================================
    # 9th Grade: Informatics Topic 3 - Styles and Document Structure
    # =========================================================================
    theory_styles_and_structure_9 = """### 📄 Практична робота: Використання стилів у текстових документах. Структура текстового документа

**Клас:** 9 клас  
**Тема:** Текстовий процесор. Стильове оформлення та логічна структура документів.  
**Вихідний файл:** `Praktychna_robota_9_Stili_struktura_Ukrainska_poeziia.docx`  
**Підсумковий файл:** `вправа 2.4.docx`

---

#### 📂 Навчальні матеріали та інструкції до практичної роботи:
- 📝 **Вихідний документ для опрацювання (Українська поезія):** [Завантажити Praktychna_robota_9_Stili_struktura_Ukrainska_poeziia.docx (2.6 МБ)](/static/materials/9class/styles/Praktychna_robota_9_Stili_struktura_Ukrainska_poeziia.docx)
- 📘 **Інструкція для Microsoft Word 2016 / 2019 / 365:** [Завантажити Instruktsiia_uchnia_Word_2016_Stili.docx (38.9 КБ)](/static/materials/9class/styles/Instruktsiia_uchnia_Word_2016_Stili.docx)
- 📗 **Інструкція для Chromebook / Google Документів:** [Завантажити Instruktsiia_uchnia_Chromebook_Google_Docs_Stili.docx (38.7 КБ)](/static/materials/9class/styles/Instruktsiia_uchnia_Chromebook_Google_Docs_Stili.docx)

---

### 💡 Теоретичний блок: Чому стилі та структура є ключовими для ефективної роботи

#### 1. Для чого потрібні стилі?
У повсякденній та професійній діяльності головною цінністю є раціональне використання часу та ресурсів. Ручне форматування кожного окремого абзацу (вибір шрифту, розміру, відступів) забирає багато сил і часто призводить до помилок та візуальної неоднорідності.

* **Економія часу та зусиль:** Застосування стилю дозволяє змінити вигляд десятків елементів в один клік.
* **Централізоване оновлення:** Якщо ви вирішите змінити шрифт усіх підзаголовків у 100-сторінковому документі, достатньо змінити параметри одного стилю, і зміни миттєво застосуються до всього документа.
* **Єдність оформлення:** Забезпечує стандартизований вигляд, що підвищує читабельність і швидкість сприйняття інформації аудиторією.

#### 2. Для чого потрібна структура документа?
Структура документа — це його логічна ієрархія (розділи, підрозділи, пункти), яка будується на основі стилів заголовків (`Заголовок 1`, `Заголовок 2`, `Заголовок 3`).

* **Швидка навігація:** Дозволяє миттєво переходити між потрібними розділами через панель навігації або схему документа.
* **Автоматичний зміст:** Документ зі структурою дозволяє згенерувати інтерактивний зміст за кілька секунд.
* **Гнучке керування змістом:** У режимі структури можна легко переміщувати цілі розділи разом із їхнім вмістом без копіювання та вставляння.

#### 3. Де знаходяться інструменти стилів і структури?

* **У Microsoft Word:**
  * **Стилі тексту:** вкладка `Основне` ➔ група `Стилі`.
  * **Стилі таблиць:** виділити таблицю ➔ вкладка `Конструктор` (Знаряддя для таблиць) ➔ група `Стилі таблиць`.
  * **Стилі зображень:** виділити рисунок ➔ вкладка `Формат` (Знаряддя для зображень) ➔ група `Стилі рисунків`.
  * **Структура документа:** вкладка `Подання` ➔ група `Подання` ➔ кнопка `Структура` (або `Подання` ➔ прапорець `Область переходів`).

* **У Google Документах (Chromebook / Web):**
  * **Стилі тексту:** панель інструментів ➔ спадне меню вибору стилю (за замовчуванням `Звичайний текст`).
  * **Форматування таблиць:** контекстне меню (правий клік) ➔ `Властивості таблиці`.
  * **Структура документа:** верхнє меню `Перегляд` ➔ `Показати структуру` (відкриває бічну панель навігації ліворуч).

---

### 📋 Практичне завдання: Покроковий план виконання

**Мета роботи:** Оптимізувати та стандартизувати вигляд навчального документа з української поезії, налаштувати дворівневу ієрархію заголовків, оформити таблиці, ілюстрації та перевірити навігацію за структурою.

---

#### 🅰️ Варіант А. Інструкція для Microsoft Word 2016 / 2019 / 365

##### Крок 1. Підготовка робочого простору
1. Відкрийте вихідний файл `Praktychna_robota_9_Stili_struktura_Ukrainska_poeziia.docx`.
2. Збережіть власну копію: виберіть `Файл` ➔ `Зберегти як` ➔ `Огляд` ➔ виберіть свою робочу папку ➔ задайте ім'я файлу `вправа 2.4.docx` ➔ натисніть `Зберегти`.
3. Увімкніть відображення недрукованих знаків: на вкладці `Основне` у групі `Абзац` натисніть кнопку `¶` (`Відобразити всі знаки`).

##### Крок 2. Побудова ієрархії заголовків
1. Знайдіть рядок `Тарас Шевченко`, клацніть у ньому і на вкладці `Основне` у групі `Стилі` застосуйте стиль `Заголовок 1`.
2. Застосуйте стиль `Заголовок 1` до рядка `Леся Українка`.
3. Застосуйте стиль `Заголовок 2` до назв віршів:
   * `Садок вишневий коло хати`
   * `Заповіт`
   * `Стояла я і слухала весну`
   * `Хотіла б я піснею стати`
4. Переконайтеся, що рівні заголовків чітко розрізняються візуально.

##### Крок 3. Стильове форматування тексту віршів
1. Виділіть перший абзац вірша «Садок вишневий коло хати» (без назви).
2. На вкладці `Основне` у групі `Стилі` розкрийте повний список кнопкою `Додатково` (стрілка вниз).
3. Виберіть стиль `Слабке виокремлення`.
4. Застосуйте цей стиль до решти абзаців віршів Шевченка та Лесі Українки.

##### Крок 4. Стилі таблиць
1. Клацніть у будь-якій клітинці таблиці з відомостями про вірші Тараса Шевченка.
2. Перейдіть на вкладку `Конструктор` (Знаряддя для таблиць).
3. У групі `Стилі таблиць` розкрийте галерею та виберіть `Таблиця-сітка 1 (світла) — акцент 3`.
4. Застосуйте аналогічний стиль до таблиці з віршами Лесі Українки.

##### Крок 5. Стилі графічних об’єктів
1. Клацніть на портреті Тараса Шевченка.
2. Перейдіть на вкладку `Формат` (Знаряддя для зображень).
3. У групі `Стилі рисунків` розкрийте галерею та виберіть стиль `Повернута біла`.
4. Застосуйте стиль `Повернута біла` до портрета Лесі Українки.

##### Крок 6. Дослідження та керування структурою документа
1. Перейдіть на вкладку `Подання` та натисніть кнопку `Структура`.
2. У полі `Показати рівень` оберіть `Рівень 1` (перегляньте лише авторів).
3. Змініть на `Рівень 3` (відобразяться автори та назви віршів).
4. Оберіть `Усі рівні` для повернення повного вмісту.
5. Увімкніть параметр `Показувати лише перший рядок`, оцініть компактність подання, після чого вимкніть його.
6. Двічі клацніть на значку плюса/мінуса біля `Тарас Шевченко`, щоб згорнути/розгорнути розділ.
7. Виділіть заголовок `Заповіт`, скористайтеся кнопками `Підвищити рівень` та `Знизити рівень` для зміни ієрархії, а потім кнопками `Вгору` / `Вниз` для переміщення розділу (поверніть його на початкове місце).
8. Натисніть `Закрити режим структури`.

##### Крок 7. Завершення
1. Вимкніть недруковані знаки кнопкою `¶`.
2. Збережіть документ комбінацією клавіш `Ctrl + S` і закрийте програму.

---

#### 🅱️ Варіант Б. Інструкція для Chromebook / Google Документів

##### Крок 1. Завантаження та відкриття документа
1. Відкрийте браузер Google Chrome і перейдіть на `drive.google.com`.
2. Натисніть `Створити` ➔ `Завантажити файл` ➔ оберіть `Praktychna_robota_9_Stili_struktura_Ukrainska_poeziia.docx`.
3. Відкрийте завантажений файл у середовищі Google Документів.
4. Оберіть `Файл` ➔ `Зберегти як Google Документи`.
5. У верхньому лівому куті змініть назву документа на `вправа 2.4`.

##### Крок 2. Застосування стилів заголовків
1. Поставте курсор у рядок `Тарас Шевченко`.
2. На панелі інструментів у списку стилів (де вказано `Звичайний текст`) оберіть `Заголовок 1`.
3. Застосуйте `Заголовок 1` для рядка `Леся Українка`.
4. Для назв віршів (`Садок вишневий коло хати`, `Заповіт`, `Стояла я і слухала весну`, `Хотіла б я піснею стати`) застосуйте стиль `Заголовок 2`.

##### Крок 3. Оформлення тексту віршів
1. Виділіть текст першого вірша (без заголовка).
2. На панелі інструментів натисніть кнопку `Курсив` (`I` або `Ctrl + I`).
3. Повторіть дію для всіх строф решти віршів, забезпечуючи чітке візуальне відокремлення поетичного тексту від прози та заголовків.

##### Крок 4. Оформлення таблиць
1. Клацніть у першій таблиці та виділіть перший рядок (шапку таблиці).
2. Зробіть шрифт заголовків таблиці жирним (`B`).
3. Клацніть правою кнопкою миші ➔ `Властивості таблиці` ➔ встановіть світло-блакитний колір тла для клітинок шапки.
4. Повторіть для другої таблиці.

##### Крок 5. Оформлення портретів
1. Клацніть на портреті Тараса Шевченка.
2. Пропорційно зменшіть розмір за кутовий маркер (приблизно до 5 см завширшки).
3. На панелі інструментів встановіть вирівнювання `По центру`.
4. Виконайте аналогічні дії для портрета Лесі Українки.

##### Крок 6. Робота зі структурою документа
1. У верхньому меню перейдіть: `Перегляд` ➔ `Показати структуру`.
2. У бічній панелі зліва перевірте побудоване дерево документа.
3. Клацайте по заголовках `Тарас Шевченко`, `Леся Українка` та назвах віршів для швидкого переходу між розділами.

##### Крок 7. Експорт результату
1. Натисніть `Файл` ➔ `Завантажити` ➔ `Microsoft Word (.docx)`.
2. Переконайтеся, що файл збережено під назвою `вправа 2.4.docx`.

---

### 🎯 Критерії оцінювання результатів роботи (12-бальна шкала)

| Критерій | Показник ефективності та правильності | Бали |
| :--- | :--- | :---: |
| **Логічна структура** | Правильно призначено `Заголовок 1` (2 автори) та `Заголовок 2` (4 вірші); структура коректно відображається на навігаційній панелі | 3 |
| **Стильове оформлення тексту** | Тексти віршів стандартизовані (стиль або однакове накреслення) без порушення стилів заголовків | 2 |
| **Оформлення таблиць** | Обидві таблиці приведені до єдиного стильового стандарту з виділенням шапки | 2 |
| **Оформлення ілюстрацій** | Портрети відформатовані однаково (стиль рамки або розмір та центрування) | 2 |
| **Навігація та тестування** | Продемонстровано навички переходу за структурою або керування рівнями | 2 |
| **Культура файлової роботи** | Файл збережено у правильному форматі з точною назвою `вправа 2.4.docx` | 1 |
| **Разом** | | **12** |

---

### ❓ Питання для самоперевірки:
1. Яка різниця між зміною кольору тексту через панель «Шрифт» та зміною через налаштування «Стилю»? Що з цього економить більше часу при роботі з великими звітами?
2. Чому без використання стилів заголовків текстовий процесор не може автоматично створити зміст документа?
3. Як навігація за структурою допомагає оптимізувати процес редагування багатосторінкового документа?
"""

    styles_topic = db.query(Topic).filter_by(subject_id=subject_info9.id, slug="info-9-styles-and-structure").first()
    if not styles_topic:
        styles_topic = Topic(
            subject_id=subject_info9.id,
            name="Практична робота. Використання стилів у текстових документах. Структура документа",
            slug="info-9-styles-and-structure",
            room_code="info-9-styles-and-structure",
            description="Практична робота для 9 класу: застосування стилів Заголовок 1 і Заголовок 2, стилізація тексту віршів, таблиць та портретів, навігація та робота зі структурою документа у Word та Google Docs.",
            theory_content=theory_styles_and_structure_9,
            sort_order=3
        )
        db.add(styles_topic)
        db.commit()
        db.refresh(styles_topic)
    else:
        styles_topic.name = "Практична робота. Використання стилів у текстових документах. Структура документа"
        styles_topic.room_code = "info-9-styles-and-structure"
        styles_topic.description = "Практична робота для 9 класу: застосування стилів Заголовок 1 і Заголовок 2, стилізація тексту віршів, таблиць та портретів, навігація та робота зі структурою документа у Word та Google Docs."
        styles_topic.theory_content = theory_styles_and_structure_9
        styles_topic.sort_order = 3
        db.commit()

    # Seed interactive check tasks for styles_topic
    tasks_styles_structure_9 = [
        (1, "Яке головне призначення використання стилів у текстовому процесорі?", "choice", "A", [
            {"key": "A", "text": "Швидке та одноманітне оформлення тексту з можливістю централізованої зміни параметрів в один клік"},
            {"key": "B", "text": "Автоматичний переклад тексту всіма мовами світу"},
            {"key": "C", "text": "Повне стиснення файлу до розміру 1 КБ"},
            {"key": "D", "text": "Видалення всіх графічних об'єктів з документа"}
        ], "Стилі дозволяють швидко застосовувати набір параметрів форматування та оновлювати весь документ централізовано."),
        (2, "На основі яких елементів текстовий процесор автоматично будує структуру та схему документа?", "choice", "A", [
            {"key": "A", "text": "На основі стилів заголовків (Заголовок 1, Заголовок 2, Заголовок 3 тощо)"},
            {"key": "B", "text": "На основі кольору ліній таблиць"},
            {"key": "C", "text": "На основі розміру полів сторінки"},
            {"key": "D", "text": "На основі кількості пробілів між словами"}
        ], "Структура та автоматичний зміст створюються виключно на базі рівнів заголовків (Заголовок 1, 2, 3...)."),
        (3, "Який стиль заголовка необхідно застосувати до імен авторів («Тарас Шевченко», «Леся Українка») згідно з практичною роботою?", "choice", "A", [
            {"key": "A", "text": "Заголовок 1 (Heading 1)"},
            {"key": "B", "text": "Заголовок 2 (Heading 2)"},
            {"key": "C", "text": "Звичайний текст (Normal)"},
            {"key": "D", "text": "Назва книги (Book Title)"}
        ], "Автори є розділами першого рівня, тому до них застосовується стиль «Заголовок 1»."),
        (4, "Який стиль заголовка потрібно призначити назвам віршів («Садок вишневий коло хати», «Заповіт» тощо)?", "choice", "B", [
            {"key": "A", "text": "Заголовок 1"},
            {"key": "B", "text": "Заголовок 2 (Heading 2)"},
            {"key": "C", "text": "Підзаголовок таблиці"},
            {"key": "D", "text": "Цитата"}
        ], "Вірші підпорядковані авторам і представляють другий рівень ієрархії — «Заголовок 2»."),
        (5, "Який експрес-стиль тексту застосовується до строф віршів в інструкції для Microsoft Word?", "choice", "A", [
            {"key": "A", "text": "Слабке виокремлення (Subtle Emphasis)"},
            {"key": "B", "text": "Строгий заголовок"},
            {"key": "C", "text": "Гіперпосилання"},
            {"key": "D", "text": "Верхній індекс"}
        ], "Для тексту поезії в інструкції Word призначається стиль «Слабке виокремлення»."),
        (6, "Який стиль оформлення таблиць з відомостями про вірші використовується у Word?", "choice", "A", [
            {"key": "A", "text": "Таблиця-сітка 1 (світла) — акцент 3"},
            {"key": "B", "text": "Чорно-біла сітка без ліній"},
            {"key": "C", "text": "Темна суцільна заливка 5"},
            {"key": "D", "text": "Тривимірна діаграма"}
        ], "У вкладці Конструктор таблиць застосовується «Таблиця-сітка 1 (світла) — акцент 3»."),
        (7, "Який стиль рисунка застосовується до портретів поетів у Microsoft Word?", "choice", "C", [
            {"key": "A", "text": "Металевий овал"},
            {"key": "B", "text": "Розмита рамка"},
            {"key": "C", "text": "Повернута біла (Rotated White)"},
            {"key": "D", "text": "Тінь з перспективою"}
        ], "Для портретів поетів у меню «Стилі рисунків» обирається стиль «Повернута біла»."),
        (8, "Де в Microsoft Word знаходиться інструмент для перегляду та керування ієрархічною структурою документа?", "choice", "A", [
            {"key": "A", "text": "Вкладка «Подання» ➔ кнопка «Структура» (або прапорець «Область переходів»)"},
            {"key": "B", "text": "Вкладка «Рецензування» ➔ «Правопис»"},
            {"key": "C", "text": "Вкладка «Макет» ➔ «Колонки»"},
            {"key": "D", "text": "Вкладка «Вставлення» ➔ «Символ»"}
        ], "Режим «Структура» та «Область переходів» розміщені на вкладці «Подання»."),
        (9, "Як увімкнути панель структури та навігації документа в Google Документах (Chromebook)?", "choice", "B", [
            {"key": "A", "text": "Меню «Файл» ➔ «Друк»"},
            {"key": "B", "text": "Верхнє меню «Перегляд» ➔ «Показати структуру»"},
            {"key": "C", "text": "Меню «Вставити» ➔ «Діаграма»"},
            {"key": "D", "text": "Меню «Формат» ➔ «Очистити форматування»"}
        ], "Панель структури Google Docs вмикається через меню «Перегляд» ➔ «Показати структуру»."),
        (10, "Під якою назвою учень повинен зберегти відформатований підсумковий файл практичної роботи?", "choice", "A", [
            {"key": "A", "text": "вправа 2.4.docx"},
            {"key": "B", "text": "документ_без_назви.txt"},
            {"key": "C", "text": "вірші_шеіченко.pdf"},
            {"key": "D", "text": "новий_файл_1.odt"}
        ], "Згідно з вимогами практичної роботи, результат зберігається у файлі «вправа 2.4.docx».")
    ]

    styles_tasks = [
        {
            "task_order": order,
            "question": q_text,
            "task_type": t_type,
            "correct_answer": ans,
            "options_json": json.dumps(opts, ensure_ascii=False) if opts else None,
            "hint": h_text
        }
        for order, q_text, t_type, ans, opts, h_text in tasks_styles_structure_9
    ]
    upsert_topic_tasks(db, styles_topic.id, styles_tasks)

    # =========================================================================
    # 9th Grade: Informatics Topic 4 - Comprehensive Test: Text Processing Systems
    # =========================================================================
    theory_text_processing_test_9 = """### 💻 Інформатика 9 клас: Системи опрацювання текстів (Тематичне тестування)

---

#### 📑 Короткий конспект для підготовки до тесту:

1. **Системи опрацювання текстів. Об’єкти текстового документа та їх властивості:**
   - **Текстовий процесор** — прикладна програма для створення, редагування, форматування, збереження та друку складних текстових документів (Microsoft Word, Google Документи, LibreOffice Writer).
   - **Основні об'єкти документа:**
     - **Символ:** мінімальна одиниця тексту. *Властивості:* гарнітура (шрифт), розмір (кегль), накреслення (прямий, напівжирний, курсив, підкреслений), колір тексту, колір виділення, видозміна (індекси, закреслення).
     - **Слово, речення, рядок.**
     - **Абзац:** фрагмент тексту між двома натисканнями клавіші `Enter`. *Властивості:* вирівнювання (за лівим/правим краєм, по центру, за шириною), відступи зліва і справа, відступ першого рядка («червоний рядок»), міжрядковий інтервал, інтервали перед та після абзацу.
     - **Сторінка:** *Властивості:* розмір аркуша (A4, A5, Letter), орієнтація (книжкова, альбомна), розміри полів (верхнє, нижнє, ліве, праве).
     - **Розділ, таблиця, графічні об'єкти** (малюнки, схеми SmartArt, фігури).

2. **Формати файлів текстових документів та режими роботи:**
   - 📄 **TXT (.txt):** простий неформатований текст, мінімальний розмір, максимальна сумісність.
   - 📝 **DOCX (.docx):** відкритий формат XML/ZIP Microsoft Word з підтримкою повного форматування, таблиць і медіа.
   - 📑 **ODT (.odt):** міжнародний відкритий стандарт OpenDocument (LibreOffice Writer).
   - 📕 **PDF (.pdf):** збереження фіксованого макета сторінок для перегляду та друку на будь-яких пристроях.
   - 📄 **RTF (.rtf):** Rich Text Format (растрові малюнки зберігаються у шістнадцятковому текстовому вигляді без стиснення).
   - **Режими роботи в середовищі:**
     - *Редагування (Editing)* — безпосередня зміна вмісту документа.
     - *Пропонування (Suggesting / Відстеження виправлень)* — зміни фіксуються як пропозиції з коментарями, які автор може затвердити (✓) або відхилити (✕).
     - *Перегляд (Viewing / Тільки читання)* — захист від випадкових змін під час читання.
     - *Режими перегляду в MS Word:* «Розмітка сторінки», «Режим читання», «Веб-документ», «Структура».

3. **Робота з кількома документами:**
   - Перемикання між відкритими вікнами: `Alt + Tab`, `Ctrl + F6` або меню *«Вигляд» ➔ «Перейти до іншого вікна»*.
   - Інструмент **«Розділити» (Split):** розбиває вікно поточного документа на дві панелі для одночасного перегляду різних частин одного довгого тексту.
   - Режим **«Поруч» (View Side by Side):** розміщує два різні документи на екрані поруч із підтримкою синхронного прокручування для порівняння.
   - Обмін даними між документами здійснюється через системний **буфер обміну** (`Ctrl + C`, `Ctrl + X`, `Ctrl + V`).

4. **Створення багаторівневих списків:**
   - **Багаторівневий список** — список з ієрархічною структурою підпорядкування (наприклад: 1 ➔ 1.1 ➔ 1.1.1 або A ➔ a) ➔ •).
   - **Знизити рівень (перейти на рівень глибше / збільшити відступ):** клавіша `Tab` або кнопка *«Збільшити відступ»*.
   - **Підвищити рівень (повернутися на вищий рівень / зменшити відступ):** комбінація `Shift + Tab`, клавіша `Backspace` на початку рядка або кнопка *«Зменшити відступ»*.

5. **Спеціальні символи та формули:**
   - **Спеціальні символи:** вкладка *«Вставлення» ➔ «Символи» ➔ «Символ»* (знаки копірайту ©, торговельної марки ™, валют €, грецькі літери $\alpha, \beta, \pi$, математичні стрілки).
   - **Редактор формул (Equation Editor):** вкладка *«Вставлення» ➔ «Рівняння» (або «Формула»)*.
   - Дозволяє конструювати звичайні дроби, степені, індекси, радикали ($\sqrt{x}$, $\sqrt[n]{x}$), інтеграли ($\int$), знаки сум ($\sum$), матриці та дужки.

6. **Стовпці, розділи та колонтитули:**
   - **Колонки (шпальти):** вкладка *«Макет» ➔ «Стовпці»* (можливість розбиття тексту на 2, 3 стовпці та встановлення розділювача між ними).
   - **Розриви розділів (Section Breaks):** дозволяють розділити документ на автономні частини з різними параметрами сторінок (різна орієнтація аркуша, інша кількість колонок, незалежні колонтитули).
   - **Колонтитули (Header & Footer):** спеціальні області на верхньому чи нижньому полі аркуша, що повторюються на сторінках.
   - **Особливий колонтитул для першої сторінки (Different First Page):** дозволяє приховати колонтитул та номер сторінки на титульному аркуші.
"""

    text_test_topic = db.query(Topic).filter_by(subject_id=subject_info9.id, slug="info-9-text-processing-test").first()
    if not text_test_topic:
        text_test_topic = Topic(
            subject_id=subject_info9.id,
            name="Тестування. Системи опрацювання текстів",
            slug="info-9-text-processing-test",
            room_code="info-9-text-processing-test",
            description="Підсумковий тематичний тест для 9 класу (20 завдань): об'єкти документа, формати файлів, режими роботи, багаторівневі списки, символи та формули, стовпці, розділи й колонтитули.",
            theory_content=theory_text_processing_test_9,
            sort_order=4
        )
        db.add(text_test_topic)
        db.commit()
        db.refresh(text_test_topic)
    else:
        text_test_topic.name = "Тестування. Системи опрацювання текстів"
        text_test_topic.room_code = "info-9-text-processing-test"
        text_test_topic.description = "Підсумковий тематичний тест для 9 класу (20 завдань): об'єкти документа, формати файлів, режими роботи, багаторівневі списки, символи та формули, стовпці, розділи й колонтитули."
        text_test_topic.theory_content = theory_text_processing_test_9
        text_test_topic.sort_order = 4
        db.commit()

    test_20_tasks_data = [
        # Theme 1: Системи опрацювання текстів. Об’єкти текстового документа та їх властивості (1-4)
        {
            "task_order": 1,
            "question": "Яке основне призначення систем опрацювання текстів (текстових процесорів, таких як Microsoft Word, Google Документи, LibreOffice Writer)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Створення, введення, редагування, комплексне форматування, збереження та друк текстових документів"},
                {"key": "B", "text": "Розробка 3D-ігор та низькорівнева компіляція програмного коду"},
                {"key": "C", "text": "Автоматичне сканування мережі та видалення комп'ютерних вірусів"},
                {"key": "D", "text": "Багатоканальний монтаж аудіо та рендеринг відеороликів"}
            ], ensure_ascii=False),
            "hint": "Текстові процесори призначені для створення, редагування, комплексного форматування та друку документів."
        },
        {
            "task_order": 2,
            "question": "Які з наведених елементів є основними об’єктами текстового документа? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D, E",
            "options_json": json.dumps([
                {"key": "A", "text": "Символ"},
                {"key": "B", "text": "Слово та речення"},
                {"key": "C", "text": "Абзац"},
                {"key": "D", "text": "Сторінка та розділ"},
                {"key": "E", "text": "Графічний об'єкт (малюнок, фігура, таблиця)"},
                {"key": "F", "text": "Системний реєстр Windows"}
            ], ensure_ascii=False),
            "hint": "Об'єктами текстового документа є: символ, слово, речення, абзац, сторінка, розділ, а також вбудовані таблиці й графічні об'єкти."
        },
        {
            "task_order": 3,
            "question": "Які властивості характеризують об'єкт текстового документа «Символ»?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Шрифт (гарнітура), розмір (кегль), накреслення (прямий, напівжирний, курсив), колір тексту та виділення"},
                {"key": "B", "text": "Вирівнювання (за лівим краєм, по центру, за шириною) та міжрядковий інтервал"},
                {"key": "C", "text": "Розміри полів сторінки та орієнтація аркуша (книжкова / альбомна)"},
                {"key": "D", "text": "Кількість колонок у розділі та лінія-розділювач між ними"}
            ], ensure_ascii=False),
            "hint": "Шрифт, розмір (кегль), накреслення та колір є властивостями символу. Вирівнювання та міжрядковий інтервал належать абзацу."
        },
        {
            "task_order": 4,
            "question": "Які з перелічених параметрів є властивостями об'єкта «Абзац»? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Спосіб вирівнювання тексту (за лівим краєм, по центру, за правим краєм, за шириною)"},
                {"key": "B", "text": "Міжрядковий інтервал (одинарний, 1.15, полуторний, подвійний)"},
                {"key": "C", "text": "Відступ першого рядка («червоний рядок» / відступ абзацу)"},
                {"key": "D", "text": "Інтервали перед абзацом та після абзацу (відбивка)"},
                {"key": "E", "text": "Роздільна здатність матриці дисплея (DPI)"}
            ], ensure_ascii=False),
            "hint": "До властивостей абзацу належать: вирівнювання, відступи зліва/справа, відступ першого рядка, міжрядковий інтервал та інтервали перед/після абзацу."
        },

        # Theme 2: Формати файлів текстових документів. Режими роботи в середовищі текстового процесора (5-8)
        {
            "task_order": 5,
            "question": "Які розширення файлів належать до форматів текстових документів? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D, E",
            "options_json": json.dumps([
                {"key": "A", "text": ".docx (документ Microsoft Word)"},
                {"key": "B", "text": ".odt (документ OpenDocument Text)"},
                {"key": "C", "text": ".txt (звичайний простий текст)"},
                {"key": "D", "text": ".pdf (Portable Document Format)"},
                {"key": "E", "text": ".rtf (Rich Text Format)"},
                {"key": "F", "text": ".mp3 (звуковий файл)"}
            ], ensure_ascii=False),
            "hint": ".docx, .odt, .txt, .pdf, .rtf — це формати текстових документів. .mp3 є аудіоформатом."
        },
        {
            "task_order": 6,
            "question": "У чому полягає головна особливість формату простого тексту (.txt)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Зберігає виключно послідовність символів кодування без шрифтів, кольорів, таблиць та малюнків, завдяки чому має мінімальний розмір"},
                {"key": "B", "text": "Автоматично шифрує документ паролем при збереженні"},
                {"key": "C", "text": "Займає значно більше пам'яті, ніж документ .docx з малюнками"},
                {"key": "D", "text": "Може відкриватися виключно на комп'ютерах компанії Apple"}
            ], ensure_ascii=False),
            "hint": "Формат .txt не зберігає жодного оформлення чи графіки, тому є універсальним і займає мінімальний обсяг пам'яті."
        },
        {
            "task_order": 7,
            "question": "У якому режимі роботи в Google Docs внесені правки не змінюють текст остаточно, а відображаються у вигляді кольорових пропозицій для підтвердження автором?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Режим «Пропонування» (Suggesting)"},
                {"key": "B", "text": "Режим «Редагування» (Editing)"},
                {"key": "C", "text": "Режим «Перегляд» (Viewing)"},
                {"key": "D", "text": "Режим «Друк»"}
            ], ensure_ascii=False),
            "hint": "У режимі «Пропонування» всі зміни зберігаються як пропозиції, які власник документа може прийняти (✓) або відхилити (✕)."
        },
        {
            "task_order": 8,
            "question": "Які режими перегляду документа доступні в середовищі Microsoft Word на вкладці «Вигляд»? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Розмітка сторінки (Print Layout) — відображення документа у вигляді друкованих аркушів"},
                {"key": "B", "text": "Режим читання (Read Mode) — оптимізований вигляд для зручного читання тексту"},
                {"key": "C", "text": "Веб-документ (Web Layout) — вигляд сторінки як у веб-браузері без поділу на аркуші"},
                {"key": "D", "text": "Структура (Outline) — перегляд ієрархічної структури заголовків документа"},
                {"key": "E", "text": "Режим дефрагментації диска"}
            ], ensure_ascii=False),
            "hint": "Microsoft Word підтримує режими: Розмітка сторінки, Режим читання, Веб-документ, Структура та Чернетка."
        },

        # Theme 3: Робота з кількома документами (9-11)
        {
            "task_order": 9,
            "question": "Яку комбінацію клавіш або команду меню найзручніше використати для швидкого перемикання між кількома відкритими вікнами документів Microsoft Word?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Комбінацію Ctrl + F6 (або Alt + Tab) чи меню «Вигляд» ➔ «Перейти до іншого вікна»"},
                {"key": "B", "text": "Закрити текстовий процесор та відкрити його знову"},
                {"key": "C", "text": "Комбінацію Ctrl + Shift + Esc"},
                {"key": "D", "text": "Натиснути клавішу живлення комп'ютера"}
            ], ensure_ascii=False),
            "hint": "Швидке перемикання між відкритими вікнами Word виконується через Ctrl + F6 або меню «Вигляд» ➔ «Перейти до іншого вікна»."
        },
        {
            "task_order": 10,
            "question": "Які можливості надає користувачеві режим одночасної роботи з кількома документами чи вікнами в текстовому процесорі? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C",
            "options_json": json.dumps([
                {"key": "A", "text": "Перегляд двох документів поруч на екрані для їх візуального порівняння («Поруч» / View Side by Side)"},
                {"key": "B", "text": "Швидке копіювання або переміщення фрагментів тексту й таблиць між документами через буфер обміну"},
                {"key": "C", "text": "Синхронне прокручування двох документів одночасно для зіставлення тексту"},
                {"key": "D", "text": "Автоматичний переклад тексту на всі мови світу без інтернету"}
            ], ensure_ascii=False),
            "hint": "Робота з кількома вікнами дозволяє копіювати дані, розташовувати вікна поруч та синхронно їх прокручувати для порівняння."
        },
        {
            "task_order": 11,
            "question": "Яке призначення має інструмент «Розділити» (Split) на вкладці «Вигляд» у текстовому процесорі?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Розділяє вікно поточного документа на дві робочі області для одночасного перегляду та редагування різних сторінок того самого файлу"},
                {"key": "B", "text": "Фізично розрізає файл на два окремі файли на диску"},
                {"key": "C", "text": "Видаляє всі парні сторінки з документа"},
                {"key": "D", "text": "Перетворює текстовий документ на слайди презентації PowerPoint"}
            ], ensure_ascii=False),
            "hint": "Команда «Розділити» (Split) розбиває одне вікно документа на дві частини, щоб бачити, наприклад, початок і кінець великого тексту одночасно."
        },

        # Theme 4: Створення в текстовому документі багаторівневих списків (12-14)
        {
            "task_order": 12,
            "question": "Що являє собою багаторівневий список у текстовому документі?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Список із деревоподібною ієрархічною структурою, де елементи підпорядковані один одному з різними рівнями вкладеності (наприклад: 1 ➔ 1.1 ➔ 1.1.1)"},
                {"key": "B", "text": "Звичайний список, де кожен рядок розфарбовано іншим кольором шрифту"},
                {"key": "C", "text": "Таблиця з двома стовпцями без видимих меж"},
                {"key": "D", "text": "Текст, розміщений у п'ять вузьких колонок на сторінці"}
            ], ensure_ascii=False),
            "hint": "Багаторівневий список організовує пункти за рівнями підпорядкування та ієрархії."
        },
        {
            "task_order": 13,
            "question": "Яку клавішу найшвидше натиснути на початку рядка елемента списку, щоб понизити його рівень (збільшити відступ / перевести в підпункт)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Клавішу Tab"},
                {"key": "B", "text": "Клавішу Esc"},
                {"key": "C", "text": "Клавішу Caps Lock"},
                {"key": "D", "text": "Клавішу Delete"}
            ], ensure_ascii=False),
            "hint": "Натискання клавіші Tab на початку рядка списку збільшує відступ і переводить пункт на один рівень глибше (понижує рівень)."
        },
        {
            "task_order": 14,
            "question": "Якими способами можна підвищити рівень елемента в багаторівневому списку (зменшити відступ / повернути на вищий рівень ієрархії)? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C",
            "options_json": json.dumps([
                {"key": "A", "text": "Натиснути комбінацію клавіш Shift + Tab"},
                {"key": "B", "text": "Натиснути клавішу Backspace на початку рядка пункту списку"},
                {"key": "C", "text": "Натиснути кнопку «Зменшити відступ» (Decrease Indent) на вкладці «Основне»"},
                {"key": "D", "text": "Натиснути комбінацію Ctrl + Alt + Delete"}
            ], ensure_ascii=False),
            "hint": "Підвищити рівень пункту списку можна за допомогою Shift + Tab, Backspace або кнопки «Зменшити відступ»."
        },

        # Theme 5: Створення в текстовому документі спеціальних символів та формул (15-17)
        {
            "task_order": 15,
            "question": "За допомогою якого інструмента у текстових процесорах (Word, Google Docs) створюють складні математичні формули з дробами, радикалами, матрицями та інтегралами?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Вбудованого редактора формул (вкладка «Вставлення» ➔ «Рівняння» / «Формула»)"},
                {"key": "B", "text": "Стандартної програми Блокнот"},
                {"key": "C", "text": "Графічного редактора Paint шляхом малювання формули олівцем"},
                {"key": "D", "text": "Інструмента фігурного тексту «WordArt»"}
            ], ensure_ascii=False),
            "hint": "Для математичних виразів використовується вбудований конструктор/редактор формул (Equation Editor)."
        },
        {
            "task_order": 16,
            "question": "Де в меню Microsoft Word знаходиться команда для вставки спеціальних символів, відсутніх на клавіатурі (наприклад: ©, ®, €, ™, грецькі літери α, β, π, стрілки →)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Вкладка «Вставлення» ➔ група «Символи» ➔ кнопка «Символ» (пункт «Інші символи...»)"},
                {"key": "B", "text": "Вкладка «Файл» ➔ «Друк»"},
                {"key": "C", "text": "Вкладка «Макет» ➔ «Поля»"},
                {"key": "D", "text": "Вкладка «Вигляд» ➔ «Масштаб»"}
            ], ensure_ascii=False),
            "hint": "Спеціальні символи вставляються через вкладку «Вставлення» ➔ «Символ»."
        },
        {
            "task_order": 17,
            "question": "Які типи математичних конструкцій можна створити за допомогою панелі конструктора формул (Equation Tools)? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Звичайні дроби (вертикальні, косі)"},
                {"key": "B", "text": "Верхні та нижні індекси (степені x², індекси aₙ)"},
                {"key": "C", "text": "Радикали (квадратні √x та корені довільного степеня ⁿ√x)"},
                {"key": "D", "text": "Знаки інтегралів (∫), сум (∑) та математичні дужки різних типів"},
                {"key": "E", "text": "Автоматичний звуковий супровід виразу"}
            ], ensure_ascii=False),
            "hint": "Редактор формул містить шаблони дробів, індексів, коренів, інтегралів, сум, тригонометричних функцій та дужок."
        },

        # Theme 6: Створення в текстовому документі стовпців, розділів, колонтитулів (18-20)
        {
            "task_order": 18,
            "question": "Для чого в текстовому процесорі використовують розриви розділів («З наступної сторінки», «Поточний/неперервний»)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Щоб застосувати різні параметри форматування (орієнтацію сторінки, поля, колонтитули, кількість шпальт) до окремих частин одного документа"},
                {"key": "B", "text": "Щоб автоматично виправити всі граматичні помилки в тексті"},
                {"key": "C", "text": "Щоб видалити весь текст документа"},
                {"key": "D", "text": "Щоб змінити колір корпусу монітора"}
            ], ensure_ascii=False),
            "hint": "Розриви розділів дозволяють задавати різні параметри сторінок (наприклад, альбомну орієнтацію для однієї сторінки, різні колонтитули або стовпці) у межах одного файлу."
        },
        {
            "task_order": 19,
            "question": "Яку інформацію традиційно розміщують у верхньому або нижньому колонтитулі сторінок документа? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D, E",
            "options_json": json.dumps([
                {"key": "A", "text": "Номери сторінок (автоматична нумерація)"},
                {"key": "B", "text": "Назву книги, документа або поточного розділу"},
                {"key": "C", "text": "Прізвище та ініціали автора чи назву організації"},
                {"key": "D", "text": "Логотип навчального закладу або герб"},
                {"key": "E", "text": "Поточну дату чи версію документа"}
            ], ensure_ascii=False),
            "hint": "У колонтитулах розміщують номери сторінок, заголовки, автора, дату, логотипи тощо."
        },
        {
            "task_order": 20,
            "question": "Як налаштувати колонтитули так, щоб на першій (титульній) сторінці документа не відображалися верхній колонтитул та номер сторінки?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Увімкнути параметр «Особливий для першої сторінки» (Different First Page) на вкладці «Конструктор колонтитулів»"},
                {"key": "B", "text": "Стерти перший аркуш гумкою"},
                {"key": "C", "text": "Закрити вкладку «Вставлення»"},
                {"key": "D", "text": "Зберегти документ як файл без оформлення .txt"}
            ], ensure_ascii=False),
            "hint": "Опція «Особливий для першої сторінки» (Different First Page) робить колонтитул титульної сторінки незалежним (порожнім)."
        }
    ]

    upsert_topic_tasks(db, text_test_topic.id, test_20_tasks_data)

    # =========================================================================
    # 9th Grade: Informatics Topic 4 - Software, Licensing, OS & Accessibility
    # =========================================================================
    theory_software_and_os_9 = """### 💻 Інформатика 9 клас: Програмне забезпечення ПК, ліцензії, операційні системи та цифрова доступність

---

#### 📑 Короткий конспект для підготовки до тестування:

1. **Програмне забезпечення персонального комп’ютера (ПЗ / Software) та його класифікація:**
   - **Програмне забезпечення** — сукупність програм і правил, призначених для керування апаратною складовою комп'ютера та виконання завдань користувача.
   - **Основні рівні/категорії ПЗ:**
     - ⚙️ **Системне програмне забезпечення (System Software):** базовий комплекс програм, що організовує роботу всіх пристроїв комп'ютера, керує оперативною пам'яттю, файлами та створює середовище для функціонування інших програм (Операційні системи, драйвери апаратних пристроїв, базові системні утиліти).
     - 📱 **Прикладне програмне забезпечення (Application Software):** програми, створені для виконання конкретних практичних завдань користувача:
       - *Загального призначення:* офісні пакети (Microsoft Office, LibreOffice, Google Docs), веб-браузери (Chrome, Firefox), медіаплеєри (VLC), графічні редактори (GIMP, Paint, Photoshop).
       - *Спеціального (професійного) призначення:* системи автоматизованого проектування (САПР / AutoCAD), бухгалтерські та облікові системи, медичні експертні комплекси, поліграфічні пакети верстки.
     - 🛠️ **Системи програмування / Інструментальне ПЗ (Development Software):** набори інструментів розробника для створення, компіляції та тестування нових програм (середовища розробки IDE: PyCharm, Visual Studio, VS Code; компілятори й транслятори GCC, Clang; налагоджувачі / Debuggers).

---

2. **Ліцензії на програмне забезпечення, їх типи та правові аспекти:**
   - **Ліцензія на ПЗ (EULA — End User License Agreement):** правовий договір між правовласником (автором/компанією) та кінцевим користувачем, який встановлює умови, правила та обмеження щодо встановлення, використання, модифікації та поширення програми.
   - **Основні типи ліцензій:**
     - 🔒 **Комерційне (Пропрієтарне / Proprietary) ПЗ:** програмне забезпечення з закритим вихідним кодом. Користувач сплачує за право використання (одноразова ліцензія або підписка: Microsoft Windows, Adobe Photoshop). Декомпіляція та модифікація заборонені.
     - 🆓 **Безкоштовне ПЗ (Freeware):** поширюється безкоштовно для некомерційного використання, проте автор зберігає всі права, вихідний код залишається закритим, а внесення змін заборонено (наприклад, Google Chrome, Skype).
     - ⏳ **Умовно-безкоштовне ПЗ (Shareware / Trial / Freemium):** надається користувачам безоплатно на обмежений ознайомчий період (наприклад, 30 днів) або з обмеженим набором функцій; після завершення тріалу вимагається придбання повної ліцензії (наприклад, WinRAR).
     - 🌐 **Вільне програмне забезпечення та ПЗ з відкритим кодом (Free and Open Source Software — FOSS):** ліцензії GNU GPL, MIT, Apache, BSD. Надає користувачам 4 ключові свободи: вільно запускати програму, вивчати та модифікувати відкритий вихідний код, поширювати копії та публікувати свої покращення (наприклад, ОС Linux, LibreOffice, GIMP, Python, Blender).
     - 🏛️ **Суспільне надбання (Public Domain):** програми, авторські права на які не захищені або закінчився строк їх дії; будь-які юридичні обмеження відсутні.
   - ⚠️ **Комп'ютерне піратство:** нелегальне використання, копіювання, злам («кряки», генератори ключів) чи поширення захищеного авторським правом комерційного ПЗ без сплати ліцензії. Несе юридичну відповідальність і високі ризики зараження вірусами.

---

3. **Операційні системи (ОС). Сумісність програмного забезпечення:**
   - **Операційна система (ОС):** фундаментальний набір системних програм, що забезпечує узгоджене керування всіма апаратними ресурсами комп'ютера (процесорний час, ОЗП, зовнішні накопичувачі, порти введення-виведення), координує файлову систему, керує процесами та надає інтерфейс користувача (графічний GUI або текстовий інтерфейс командного рядка CLI).
   - **Приклади ОС:** сімейство Microsoft Windows, дистрибутиви Linux (Ubuntu, Debian, Fedora), Apple macOS, мобільні ОС Android та iOS.
   - **Сумісність програмного забезпечення (Software Compatibility):**
     - *Розрядність (32-bit / x86 та 64-bit / x64):* 32-розрядна ОС здатна адресувати щонайбільше ~4 ГБ оперативної пам'яті. 64-розрядна ОС здатна адресувати терабайти пам'яті та одночасно запускати як сучасні 64-розрядні, так і старіші 32-розрядні програми. 32-розрядна ОС не може виконувати 64-розрядні програми.
     - *Зворотна сумісність (Backward Compatibility):* здатність нової версії ОС або програми запускати файли та програми попередніх версій (наприклад, «Режим сумісності» у Windows).
     - *Кросплатформність (Cross-platform software):* властивість програми працювати на різних ОС та архітектурах без переписування коду (наприклад, браузер Firefox, плеєр VLC, додатки на мовах Python, Java).

---

4. **Службове програмне забезпечення (Утиліти). Драйвери:**
   - **Службове ПЗ (System Utilities):** спеціалізовані програми, що обслуговують та оптимізують роботу комп'ютера:
     - 🗜️ *Архіватори* (7-Zip, WinRAR) — стиснення файлів у компактні архіви для економії пам'яті та передавання мережею.
     - 🛡️ *Антивірусні програми* (Windows Defender) — захист системи, моніторинг файлів у реальному часі, сканування та знешкодження шкідливого коду.
     - 🧹 *Утиліти обслуговування дисків* — очищення тимчасових файлів («сміття»), дефрагментація та оптимізація накопичувачів (HDD/SSD), перевірка цілісності файлової системи (`chkdsk`).
     - 📊 *Діагностика та моніторинг* (Диспетчер завдань, AIDA64) — моніторинг завантаження процесора, температури, споживання пам'яті.
     - 💾 *Засоби резервного копіювання (Backup)* — автоматичне створення резервних копій важливих документів.
   - 🔌 **Драйвери пристроїв (Device Drivers):** спеціальні системні службові модулі, що виступають інтерпретатором/посередником між ОС та конкретною апаратною моделлю пристрою (відеокарта, звуковий адаптер, принтер, Wi-Fi модуль, материнська плата). Своєчасне оновлення драйверів виправляє апаратні помилки та підвищує продуктивність.

---

5. **Поняття інсталяції та деінсталяції програмного забезпечення:**
   - **Інсталяція (встановлення / Installation):** процес підготовки та розгортання програми на комп'ютері. Під час інсталяції майстер установки:
     1. Розпаковує стиснені програмні файли;
     2. Копіює виконувані модулі та бібліотеки у системні директорії (наприклад, `C:\\Program Files`);
     3. Реєструє компоненти, служби та параметри в системному реєстрі (Windows Registry);
     4. Створює ярлики на робочому столі та в меню «Пуск», реєструє розширення асоційованих файлів.
   - **Формати інсталяційних пакетів:** `Setup.exe`, інсталятори Microsoft Installer (`.msi`), пакети `.deb` / `.rpm` у Linux, інсталятори через магазини Microsoft Store або App Store.
   - **Портативні програми (Portable Software):** програми, які не потребують установки в систему, не модифікують реєстр і готові до запуску безпосередньо з будь-якого накопичувача або USB-флешки.
   - **Деінсталяція (видалення / Uninstallation):** коректний процес повного вилучення програми за допомогою штатної системної панелі («Налаштування» ➔ «Програми» ➔ «Встановлені програми») або файлу `uninstall.exe`. Просте видалення папки програми вручну через клавішу `Delete` є грубою помилкою, оскільки в системному реєстрі та автозавантаженні залишаються залишкові зв'язки й «сміття».

---

6. **Особливості цифрових технологій для користувачів з особливими потребами (Accessibility / Цифрова доступність):**
   - **Цифрова інклюзія та асистивні технології (Assistive Technologies):** набір апаратних і програмних рішень, створених для забезпечення рівного доступу до комп'ютерів особам з інвалідністю та порушеннями здоров'я.
   - 👁️ **Для осіб з порушеннями зору:**
     - *Екранні зчитувачі / диктори (Screen Readers):* програми синтезу мовлення, що озвучують текст і навігаційні елементи інтерфейсу (NVDA, JAWS, вбудований «Екранний диктор» / Narrator у Windows, VoiceOver в Apple, TalkBack в Android).
     - *Екранна лупа (Magnifier):* оптичне збільшення обраної ділянки екрана.
     - *Режими високої контрастності та колірні фільтри:* оптимізація кольорової гами, інверсія кольорів для осіб із дальтонізмом або слабким зором.
     - *Дисплеї шрифту Брайля (Braille Displays):* тактильні пристрої введення-виведення.
     - *Атрибут `alt` (альтернативний текст):* текстовий опис зображень на сайтах для читання скрінрідерами.
   - 👂 **Для осіб з порушеннями слуху:**
     - *Субтитри (Closed Captions / Live Captions):* текстовий супровід мови у реальному часі під час перегляду відео або уроків.
     - *Візуальні сповіщення:* дублювання системних аудіосигналів миготінням вікна або екрана.
   - 🦾 **Для осіб з порушеннями опорно-рухового апарату:**
     - *Голосове керування та розпізнавання мови (Voice Access / Speech Recognition)*.
     - *Екранна віртуальна клавіатура* для введення мишею.
     - *Функції доступності клавіатури:* «Залипання клавіш» (Sticky Keys) для послідовного натискання комбінацій клавіш однією рукою, «Фільтрація вводу» (Filter Keys).
     - *Айтрекінг (Eye Tracking):* керування курсором миші поглядом через спеціальні датчики.
   - 🧠 **Для осіб з дислексією та когнітивними порушеннями:**
     - Спеціальні адаптивні шрифти (наприклад, OpenDyslexic), режим спрощеного читання вебсторінок без реклами (Reader View).
"""

    software_os_topic = db.query(Topic).filter_by(subject_id=subject_info9.id, slug="info-9-software-and-os").first()
    if not software_os_topic:
        software_os_topic = Topic(
            subject_id=subject_info9.id,
            name="Тестування. Програмне забезпечення ПК, ліцензії, операційні системи та цифрова доступність",
            slug="info-9-software-and-os",
            room_code="info-9-software-and-os",
            description="Підсумковий тематичний тест для 9 класу (20 завдань): класифікація ПЗ, типи ліцензій, операційні системи, драйвери, службове ПЗ, інсталяція та деінсталяція, технології цифрової доступності (Accessibility).",
            theory_content=theory_software_and_os_9,
            sort_order=5
        )
        db.add(software_os_topic)
        db.commit()
        db.refresh(software_os_topic)
    else:
        software_os_topic.name = "Тестування. Програмне забезпечення ПК, ліцензії, операційні системи та цифрова доступність"
        software_os_topic.room_code = "info-9-software-and-os"
        software_os_topic.description = "Підсумковий тематичний тест для 9 класу (20 завдань): класифікація ПЗ, типи ліцензій, операційні системи, драйвери, службове ПЗ, інсталяція та деінсталяція, технології цифрової доступності (Accessibility)."
        software_os_topic.theory_content = theory_software_and_os_9
        software_os_topic.sort_order = 5
        db.commit()

    software_os_tasks_data = [
        # Subtopic 1: Програмне забезпечення персонального комп’ютера (1-3)
        {
            "task_order": 1,
            "question": "Що з наведеного належить до системного програмного забезпечення (System Software)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Операційна система (наприклад, Windows або Linux) та драйвери пристроїв"},
                {"key": "B", "text": "Текстовий процесор Microsoft Word"},
                {"key": "C", "text": "Комп'ютерна гра та графічний редактор Photoshop"},
                {"key": "D", "text": "Середовище програмування PyCharm"}
            ], ensure_ascii=False),
            "hint": "Системне ПЗ керує апаратною частиною комп'ютера та створює середовище для роботи прикладних програм."
        },
        {
            "task_order": 2,
            "question": "Які з перелічених програм є прикладним програмним забезпеченням загального призначення? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C",
            "options_json": json.dumps([
                {"key": "A", "text": "Веб-браузери (Google Chrome, Mozilla Firefox)"},
                {"key": "B", "text": "Текстові редактори та процесори (LibreOffice Writer, Microsoft Word)"},
                {"key": "C", "text": "Медіаплеєри для перегляду відео та прослуховування музики (VLC Player)"},
                {"key": "D", "text": "Драйвер відеокарти"},
                {"key": "E", "text": "Базова система введення-виведення (BIOS / UEFI)"}
            ], ensure_ascii=False),
            "hint": "Прикладне ПЗ загального призначення використовується більшістю користувачів для повсякденних завдань (текст, інтернет, мультимедіа)."
        },
        {
            "task_order": 3,
            "question": "До якої категорії програмного забезпечення належать середовища розробки (IDE), компілятори, інтерпретатори та налагоджувачі (Debuggers)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Системи програмування (інструментальне програмне забезпечення)"},
                {"key": "B", "text": "Прикладне програмне забезпечення спеціального призначення"},
                {"key": "C", "text": "Службові програми для дефрагментації дисків"},
                {"key": "D", "text": "Драйвери периферійних пристроїв"}
            ], ensure_ascii=False),
            "hint": "Інструментальне ПЗ (системи програмування) використовується програмістами для створення, тестування та налагодження нових програм."
        },

        # Subtopic 2: Ліцензії на програмне забезпечення, їх типи (4-7)
        {
            "task_order": 4,
            "question": "Що таке ліцензія на програмне забезпечення (EULA)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Правова угода між автором (правовласником) і користувачем, що визначає правила, умови та межі використання програми"},
                {"key": "B", "text": "Технічний паспорт системного блоку комп'ютера"},
                {"key": "C", "text": "Сертифікат про успішне закінчення комп'ютерних курсів"},
                {"key": "D", "text": "Інструкція користувача щодо налаштування материнської плати"}
            ], ensure_ascii=False),
            "hint": "Ліцензія регулює юридичні права та обов'язки користувача щодо використання, копіювання чи модифікації ПЗ."
        },
        {
            "task_order": 5,
            "question": "Як називається тип ліцензії, за якої програма надається користувачеві безкоштовно на обмежений термін (наприклад, 30 днів) або з обмеженими можливостями для ознайомлення перед покупкою?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Shareware (умовно-безкоштовне / Trial / Freemium)"},
                {"key": "B", "text": "Freeware (повністю безкоштовне без обмежень)"},
                {"key": "C", "text": "Public Domain (суспільне надбання)"},
                {"key": "D", "text": "Пропрієтарне комерційне ПЗ без пробного періоду"}
            ], ensure_ascii=False),
            "hint": "Shareware (Trial) дозволяє безкоштовно спробувати програму перед прийняттям рішення про купівлю повної версії."
        },
        {
            "task_order": 6,
            "question": "Які основні свободи надає користувачам вільне програмне забезпечення з відкритим вихідним кодом (Open Source / Free Software за ліцензіями GPL, MIT, Apache)? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Свобода запускати програму з будь-якою метою"},
                {"key": "B", "text": "Свобода вивчати, як працює програма, і модифікувати її вихідний код"},
                {"key": "C", "text": "Свобода розповсюджувати копії програми іншим користувачам"},
                {"key": "D", "text": "Свобода вдосконалювати програму та публікувати свої покращення у відкритому доступі"},
                {"key": "E", "text": "Обов'язкова вимога приховувати будь-які зміни коду та продавати програму виключно за валюту"}
            ], ensure_ascii=False),
            "hint": "Чотири базові свободи вільного ПЗ включають запуск, вивчення/зміну коду, поширення та публікацію вдосконалень."
        },
        {
            "task_order": 7,
            "question": "Які дії вважаються комп’ютерним піратством (порушенням авторських прав на програмне забезпечення)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Нелегальне копіювання, зламування, завантаження з торентів та використання комерційних платних програм без придбання ліцензії"},
                {"key": "B", "text": "Завантаження вільного ПЗ (Linux, LibreOffice, GIMP) з офіційного сайту розробників"},
                {"key": "C", "text": "Придбання підписки на ліцензійний антивірус або офісний пакет"},
                {"key": "D", "text": "Використання безкоштовних веб-сервісів через браузер"}
            ], ensure_ascii=False),
            "hint": "Використання неліцензійного комерційного ПЗ (зламаних копій, «кряків») є порушенням закону про авторське право."
        },

        # Subtopic 3: Операційні системи. Сумісність програмного забезпечення (8-11)
        {
            "task_order": 8,
            "question": "Які з перелічених функцій виконує операційна система (ОС)? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Керування апаратними ресурсами комп'ютера (процесор, оперативна пам'ять, диски)"},
                {"key": "B", "text": "Забезпечення зручного інтерфейсу взаємодії користувача з комп'ютером (графічного GUI або командного рядка CLI)"},
                {"key": "C", "text": "Організація файлової системи (збереження, пошук, копіювання, доступ до файлів і папок)"},
                {"key": "D", "text": "Керування процесами та розподіл ресурсів між одночасно запущеними програмами"},
                {"key": "E", "text": "Фізичне охолодження мікросхем системної плати без використання кулерів"}
            ], ensure_ascii=False),
            "hint": "ОС керує процесором, пам'яттю, файлами, пристроями, процесами та забезпечує інтерфейс користувача."
        },
        {
            "task_order": 9,
            "question": "Яка головна перевага 64-розрядної (64-bit / x64) операційної системи порівняно з 32-розрядною (32-bit / x86)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Здатність адресувати та ефективно використовувати понад 4 ГБ оперативної пам'яті (RAM)"},
                {"key": "B", "text": "Зменшення фізичної ваги системного блока комп'ютера"},
                {"key": "C", "text": "Повна відсутність потреби в електроживленні"},
                {"key": "D", "text": "Здатність працювати без монітора та клавіатури"}
            ], ensure_ascii=False),
            "hint": "32-бітні системи обмежені адресним простором ~4 ГБ ОЗП, тоді як 64-бітні ОС можуть використовувати сотні гігабайтів і терабайтів оперативної пам'яті."
        },
        {
            "task_order": 10,
            "question": "Як називається властивість програмного забезпечення працювати на різних апаратних платформах та під керуванням різних операційних систем (наприклад, одночасно на Windows, macOS, Linux, Android)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Кросплатформність (багатоплатформність)"},
                {"key": "B", "text": "Пропрієтарність"},
                {"key": "C", "text": "Дефрагментація"},
                {"key": "D", "text": "Однозадачність"}
            ], ensure_ascii=False),
            "hint": "Кросплатформні програми (наприклад, браузер Chrome, плеєр VLC, середовища Java/Python) здатні працювати на різних ОС."
        },
        {
            "task_order": 11,
            "question": "У чому полягає призначення спеціального «Режиму сумісності» (Compatibility Mode) в операційних системах сімейства Windows?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Емуляція середовища попередніх версій ОС (наприклад, Windows 7 або XP) для коректного запуску застарілих програм та ігор"},
                {"key": "B", "text": "Автоматичне збільшення швидкості інтернет-з'єднання"},
                {"key": "C", "text": "Очищення комп'ютера від пилу"},
                {"key": "D", "text": "Зміна роздільної здатності дисплея під час друку на принтері"}
            ], ensure_ascii=False),
            "hint": "Режим сумісності допомагає запускати старіші програми, розроблені для попередніх випусків Windows."
        },

        # Subtopic 4: Службове програмне забезпечення. Драйвери (12-14)
        {
            "task_order": 12,
            "question": "Які з наведених програм належать до службового програмного забезпечення (утиліт)? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Програми-архіватори (7-Zip, WinRAR)"},
                {"key": "B", "text": "Антивірусне програмне забезпечення (Windows Defender)"},
                {"key": "C", "text": "Утиліти діагностики та очищення диска (Очищення диска, Перевірка диска chkdsk)"},
                {"key": "D", "text": "Програми для дефрагментації та оптимізації накопичувачів"},
                {"key": "E", "text": "Графічний редактор для професійного малювання художніх портретів"}
            ], ensure_ascii=False),
            "hint": "Службові утиліти обслуговують файлову систему, диски, безпеку та оптимізують роботу комп'ютера."
        },
        {
            "task_order": 13,
            "question": "Яка головна роль драйвера пристрою (Device Driver) у роботі комп'ютерної системи?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Це службова програма, що виступає посередником і передає команди від операційної системи до конкретного апаратного пристрою (відеокарти, принтера, аудіокарти)"},
                {"key": "B", "text": "Це кабель живлення, що з'єднує материнську плату з розеткою"},
                {"key": "C", "text": "Це програма для написання музичних творів"},
                {"key": "D", "text": "Це мікросхема оперативної пам'яті"}
            ], ensure_ascii=False),
            "hint": "Драйвер навчає операційну систему керувати конкретною моделлю апаратного пристрою."
        },
        {
            "task_order": 14,
            "question": "Чому важливо своєчасно оновлювати драйвери пристроїв та системні утиліти?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Для покращення стабільності, підвищення продуктивності, виправлення помилок сумісності та закриття вразливостей безпеки"},
                {"key": "B", "text": "Щоб змінити колір корпусу принтера або сканера"},
                {"key": "C", "text": "Щоб зменшити кількість літер в алфавіті клавіатури"},
                {"key": "D", "text": "Оновлювати драйвери суворо заборонено, оскільки це призводить до стирання фотографій"}
            ], ensure_ascii=False),
            "hint": "Оновлення драйверів виправляють апаратні збої, оптимізують швидкодію та підвищують безпеку системи."
        },

        # Subtopic 5: Поняття інсталяції та деінсталяції програмного забезпечення (15-17)
        {
            "task_order": 15,
            "question": "Які операції виконуються під час процесу повної інсталяції (встановлення) програмного забезпечення на комп'ютер?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Розпакування файлів програми, копіювання їх у системні каталоги (Program Files), реєстрація компонентів у системному реєстрі та створення ярликів"},
                {"key": "B", "text": "Фізичне припаювання нового чипа до материнської плати"},
                {"key": "C", "text": "Видалення всіх попередньо збережених документів користувача"},
                {"key": "D", "text": "Автоматичне вимкнення монітора до перезавантаження"}
            ], ensure_ascii=False),
            "hint": "Інсталяція інтегрує програму в операційну систему, розміщує файли та налаштовує параметри запуску."
        },
        {
            "task_order": 16,
            "question": "Чому для видалення програми слід використовувати штатний деінсталятор («Програми та засоби» / Uninstall), а не просто видаляти її папку клавішею Delete?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Деінсталятор коректно видаляє системні бібліотеки, фонові служби та очищає записи в системному реєстрі, тоді як просте видалення папки залишає сміття й може спричинити збої ОС"},
                {"key": "B", "text": "Просте видалення папки клавішею Delete фізично пошкоджує сектори жорсткого диска"},
                {"key": "C", "text": "Операційна система не дозволяє створювати нові файли після натискання Delete"},
                {"key": "D", "text": "Деінсталятор обов'язково зберігає програму на флеш-накопичувач"}
            ], ensure_ascii=False),
            "hint": "Спеціальний модуль деінсталяції коректно очищає реєстр та пов'язані системні файли."
        },
        {
            "task_order": 17,
            "question": "У чому полягає головна особливість портативних версій програм (Portable Software)?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Вони не потребують попередньої інсталяції в систему, не записують системні налаштування в реєстр і можуть запускатися безпосередньо з USB-флешки чи будь-якої папки"},
                {"key": "B", "text": "Вони працюють виключно на смартфонах і не запускаються на комп'ютерах"},
                {"key": "C", "text": "Вони вимагають обов'язкового підключення до супутника"},
                {"key": "D", "text": "Вони не мають інтерфейсу користувача"}
            ], ensure_ascii=False),
            "hint": "Portable програми є автономними, запускаються без інсталяції та не змінюють системний реєстр комп'ютера."
        },

        # Subtopic 6: Цифрові технології для користувачів з особливими потребами (18-20)
        {
            "task_order": 18,
            "question": "Які спеціальні цифрові технології (Accessibility tools) допомагають користувачам із порушеннями зору комфортно працювати за комп'ютером? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Екранні зчитувачі / диктори (Screen Readers: NVDA, JAWS, Windows Narrator, VoiceOver)"},
                {"key": "B", "text": "Екранна лупа (Magnifier) для збільшення масштабу потрібної ділянки екрана"},
                {"key": "C", "text": "Режим високої контрастності та колірні фільтри для осіб з порушеннями колірного сприйняття (дальтонізмом)"},
                {"key": "D", "text": "Підключення тактильного дисплея зі шрифтом Брайля"},
                {"key": "E", "text": "Повне вимкнення звуку динаміків для економії трафіку"}
            ], ensure_ascii=False),
            "hint": "Для осіб із порушеннями зору застосовують скрінрідери, екранну лупу, колірні фільтри, контрастність та дисплеї Брайля."
        },
        {
            "task_order": 19,
            "question": "Яка технологія цифрової доступності є ключовою для сприйняття відеоматеріалів та аудіоуроків користувачами з порушеннями слуху?",
            "task_type": "choice",
            "correct_answer": "A",
            "options_json": json.dumps([
                {"key": "A", "text": "Субтитри (Closed Captions) та візуальні сповіщення замість звукових сигналів"},
                {"key": "B", "text": "Збільшення гучності в 100 разів без регулювання"},
                {"key": "C", "text": "Автоматичне вимкнення монітора"},
                {"key": "D", "text": "Зміна кольору миші"}
            ], ensure_ascii=False),
            "hint": "Субтитри та візуальна сигналізація дозволяють людям із порушеннями слуху повноцінно сприймати інформацію."
        },
        {
            "task_order": 20,
            "question": "Які апаратні та програмні рішення створені для полегшення взаємодії з комп'ютером особам з порушеннями функцій опорно-рухового апарату? (Оберіть усі правильні варіанти)",
            "task_type": "multichoice",
            "correct_answer": "A, B, C, D",
            "options_json": json.dumps([
                {"key": "A", "text": "Голосове керування комп'ютером та голосове введення тексту (Voice Control / Speech-to-Text)"},
                {"key": "B", "text": "Системи відстеження погляду (Eye Tracking) для керування курсором миші"},
                {"key": "C", "text": "Екранна віртуальна клавіатура та функції «Залипання клавіш» (Sticky Keys) / «Фільтрація вводу»"},
                {"key": "D", "text": "Адаптивні джойстики, спеціальні перемикачі та трекболи великого розміру"},
                {"key": "E", "text": "Обов'язкова вимога швидко набирати не менше 300 символів за хвилину обома руками"}
            ], ensure_ascii=False),
            "hint": "Голосове керування, айтрекінг, залипання клавіш, екранна клавіатура та адаптивні джойстики компенсують порушення дрібної моторики."
        }
    ]

    upsert_topic_tasks(db, software_os_topic.id, software_os_tasks_data)

    # =========================================================================
    # 9th Grade: Informatics Topic 6 - Hyperlinks & Collaboration (Гіперпосилання та спільна робота)
    # =========================================================================
    theory_hyperlinks_9 = """### 🌐 Практична робота: Гіперпосилання в текстовому документі. Спільна робота над документом
#### Тема: Структура документа, гіперпосилання, закладки та організація спільного доступу (9 клас)

---

#### 📂 Навчальні матеріали та файли до практичної роботи:
- 📄 **Вихідний документ («Українська поезія»):** [Завантажити Vykhidnyi_dokument_Ukrainska_poeziia.docx](/static/materials/9class/hyperlinks/Vykhidnyi_dokument_Ukrainska_poeziia.docx)
- 📋 **Інструкційна картка (Google Документи):** [Завантажити Instruktsiia_9_Google_Docs_tilky_meniu.docx](/static/materials/9class/hyperlinks/Instruktsiia_9_Google_Docs_tilky_meniu.docx)
- 📋 **Інструкційна картка (Microsoft Word 2016):** [Завантажити Instruktsiia_9_Word2016_tilky_meniu.docx](/static/materials/9class/hyperlinks/Instruktsiia_9_Word2016_tilky_meniu.docx)

---

#### 🎯 Мета практичної роботи:
1. Навчитися структурувати текстовий документ за допомогою стилів заголовків (**Заголовок 1**, **Заголовок 2**).
2. Створити дворівневий автоматичний або ручний зміст на першій сторінці.
3. Додати **внутрішні гіперпосилання** зі змісту до відповідних розділів і віршів у документі (через закладки / посилання на заголовки).
4. Додати **зовнішні вебпосилання** на біографії поетів (у Вікіпедії) та тексти творів (у Вікіджерелах).
5. Налаштувати **спільний доступ** до створеного Google Документа (режим «Коментатор» або «Редактор») та надіслати посилання на перевірку вчителю.

---

#### 📋 Покроковий алгоритм виконання в Google Документах:

### Крок 1. Підготовка документа в Google Drive
1. Завантажте вихідний файл `Vykhidnyi_dokument_Ukrainska_poeziia.docx` на свій **Google Диск**.
2. Відкрийте файл за допомогою **Google Документів** (файл автоматично сконвертується у хмарний формат).
3. Збережіть файл під назвою: **«Вправа 2.5 Прізвище_Ім'я»**.

### Крок 2. Форматування заголовків стилями
1. Заголовки вже відформатовані

### Крок 3. Створення змісту на 1-й сторінці
1. Вставте розрив сторінки перед основним текстом: **Вставка ➔ Розрив ➔ Розрив сторінки** (`Ctrl + Enter`).
2. На першій сторінці напишіть заголовок **«ЗМІСТ»** (вирівняйте по центру, напівжирний).
3. Оформіть структуру змісту з іменами поетів та назвами творів.

### Крок 4. Створення внутрішніх гіперпосилань
1. Виділіть пункт у змісті (наприклад, назву поезії або ім'я автора).
2. Натисніть **Вставка ➔ Посилання** (або комбінація `Ctrl + K`).
3. У вікні посилання виберіть **«Заголовки та закладки»** ➔ оберіть відповідний заголовок у тексті документа.
4. Перевірте роботу: клік на посилання має переміщувати курсор до потрібного фрагмента тексту.

### Крок 5. Створення зовнішніх гіперпосилань (Інтернет-джерела)
Виділіть імена авторів і назви віршів у тексті та додайте відповідні зовнішні посилання через `Ctrl + K`:

| Елемент у документі | Призначення посилання | URL-адреса |
| :--- | :--- | :--- |
| **Тарас Шевченко** | Стаття у Вікіпедії | `https://uk.wikipedia.org/wiki/Тарас_Шевченко` |
| **Садок вишневий...** | Текст у Вікіджерелах | `https://uk.wikisource.org/wiki/Садок_вишневий_коло_хати` |
| **Заповіт** | Текст у Вікіджерелах | `https://uk.wikisource.org/wiki/Заповіт` |
| **Леся Українка** | Стаття у Вікіпедії | `https://uk.wikipedia.org/wiki/Леся_Українка` |
| **Стояла я і слухала...** | Текст у Вікіджерелах | `https://uk.wikisource.org/wiki/Стояла_я_і_слухала_весну` |
| **Хотіла б я піснею...** | Текст у Вікіджерелах | `https://uk.wikisource.org/wiki/Хотіла_б_я_піснею_стати` |

---

### Крок 6. Налаштування спільного доступу та здача роботи:
1. Угорі праворуч у Google Документі натисніть синю кнопку **«Поділитися» (Share)**.
2. У розділі **«Загальний доступ»** змініть значення з *«Обмежений доступ»* на **«Усі, хто має посилання»**.
3. Встановіть права доступу: **«Коментатор»** (або **«Редактор»**), щоб вчитель міг залишити коментарі та перевірити структуру.
4. Натисніть **«Копіювати посилання»**.
5. Вставте скопійоване посилання у форму нижче на цій сторінці та натисніть **«Надіслати на перевірку»**!
"""

    hyperlinks_topic = db.query(Topic).filter_by(subject_id=subject_info9.id, slug="info-9-hyperlinks").first()
    if not hyperlinks_topic:
        hyperlinks_topic = Topic(
            subject_id=subject_info9.id,
            name="Практична робота. Гіперпосилання в документі. Спільна робота над документом",
            slug="info-9-hyperlinks",
            room_code="info-9-hyperlinks",
            description="Практична робота для 9 класу: створення дворівневого змісту, додавання внутрішніх посилань на заголовки/закладки, зовнішніх вебпосилань на твори та авторів, організація спільного доступу в Google Docs.",
            theory_content=theory_hyperlinks_9,
            is_archived=False,
            sort_order=6
        )
        db.add(hyperlinks_topic)
        db.commit()
        db.refresh(hyperlinks_topic)
    else:
        hyperlinks_topic.room_code = "info-9-hyperlinks"
        hyperlinks_topic.name = "Практична робота. Гіперпосилання в документі. Спільна робота над документом"
        hyperlinks_topic.description = "Практична робота для 9 класу: створення дворівневого змісту, додавання внутрішніх посилань на заголовки/закладки, зовнішніх вебпосилань на твори та авторів, організація спільного доступу в Google Docs."
        hyperlinks_topic.theory_content = theory_hyperlinks_9
        hyperlinks_topic.is_archived = False
        hyperlinks_topic.sort_order = 6
        db.commit()

    hyperlinks_tasks_data = [
        {
            "task_order": 1,
            "question": "Здача практичної роботи: вставте посилання на ваш Google Документ зі створеним змістом, гіперпосиланнями та відкритим доступом (режим коментатора або редактора):",
            "task_type": "google_doc_url",
            "correct_answer": "ANY_URL",
            "options_json": json.dumps({"type": "google_doc_submission", "placeholder": "https://docs.google.com/document/d/..."}, ensure_ascii=False),
            "hint": "Переконайтеся, що ви надали доступ до документа за посиланням (кнопка 'Поділитися' ➔ 'Усі, хто має посилання' ➔ 'Коментатор' або 'Редактор')."
        }
    ]
    upsert_topic_tasks(db, hyperlinks_topic.id, hyperlinks_tasks_data)

    def upsert_new_topic(subject_id, slug, name, room_code, description, theory_content, sort_order, is_archived=False):
        topic = db.query(Topic).filter_by(subject_id=subject_id, slug=slug).first()
        if not topic:
            topic = Topic(
                subject_id=subject_id,
                slug=slug,
                name=name,
                room_code=room_code,
                description=description,
                theory_content=theory_content,
                is_archived=is_archived,
                sort_order=sort_order
            )
            db.add(topic)
        else:
            topic.name = name
            topic.room_code = room_code
            topic.description = description
            topic.theory_content = theory_content
            topic.is_archived = is_archived
            topic.sort_order = sort_order
        db.commit()
        db.refresh(topic)
        return topic

    joint_work = upsert_new_topic(
        subject.id, "math-6-joint-work", "Задачі на спільну роботу", "math-6-joint-work",
        "Шість задач на продуктивність і час спільної роботи.",
        """### Як розв’язувати задачі на спільну роботу

Позначимо весь обсяг роботи через **A**, час кожного виконавця через **t1** і **t2**, а їхню продуктивність — через **p1** і **p2**. Продуктивність показує, скільки роботи виконавець робить за годину. Вважаємо, що обоє працюють одночасно та з постійною продуктивністю.

1. Запиши дано: обсяг **A**, час першого **t1** і час другого **t2**. Знайти треба час спільної роботи **T**.
2. Сплануй розв’язання: **T = A / P**, де **P** — спільна продуктивність.
3. Запиши формули для проміжних величин: **p1 = A / t1**, **p2 = A / t2**, **P = p1 + p2**.
4. Обчисли продуктивності, додай їх і поділи весь обсяг на отриману суму.

#### Розібраний приклад

Одна машина пакує 120 коробок за 6 год, інша — за 3 год. За скільки годин вони запакують 120 коробок разом?

- Дано: A = 120 коробок, t1 = 6 год, t2 = 3 год. Знайти T.
- p1 = 120 / 6 = 20 коробок за годину.
- p2 = 120 / 3 = 40 коробок за годину.
- P = 20 + 40 = 60 коробок за годину.
- T = 120 / 60 = 2 год. **Відповідь: 2 години.**

Якщо йдеться про одне замовлення, один басейн чи іншу цілу роботу, бери **A = 1**. Наприклад, якщо виконавець робить усе за 6 год, то за 1 год він виконує **1/6** роботи. Для обчислень використовуй точні дроби. Перевір, чи спільний час менший за час кожного виконавця окремо.
""",
        36,
    )
    joint_work_examples = [
        ("Перша піч випікає 500 пирогів за 5 год, друга — за 20 год. За скільки годин вони випечуть 500 пирогів разом?", 500, 5, 20, "пирогів"),
        ("Перший насос набирає 300 л води за 6 год, другий — за 3 год. За скільки годин вони наберуть 300 л разом?", 300, 6, 3, "л"),
        ("Перша бригада викопує 15 ям за 3 год, друга — за 5 год. За скільки годин вони викопають 15 ям разом?", 15, 3, 5, "ям"),
        ("Перша майстриня виконує одне замовлення за 6 год, друга — за 12 год. За скільки годин вони виконають це замовлення разом?", 1, 6, 12, "замовлення"),
        ("Перша труба наповнює один басейн за 4 год, друга — за 6 год. За скільки годин вони наповнять басейн разом?", 1, 4, 6, "басейну"),
        ("Перший принтер друкує один тираж за 8 год, другий — за 12 год. За скільки годин вони надрукують тираж разом?", 1, 8, 12, "тиражу"),
    ]
    upsert_topic_tasks(db, joint_work.id, [
        {
            "task_order": order, "question": question, "task_type": "joint_work",
            "correct_answer": "JOINT_WORK_STEPS",
            "options_json": json.dumps({"amount": amount, "time1": time1, "time2": time2, "unit": unit}, ensure_ascii=False),
            "hint": "Спочатку обчисли, скільки роботи кожен виконавець робить за годину.",
        }
        for order, (question, amount, time1, time2, unit) in enumerate(joint_work_examples, start=1)
    ])

    fraction_of_number_topic = upsert_new_topic(
        subject.id, "math-6-fraction-of-number", "Знаходження дробу від числа і числа за його відомим дробом",
        "math-6-fraction-of-number", "10 обчислень і 5 текстових задач зі схемою та рівнянням.",
        """### Як знайти дріб від числа або число за його дробом

Щоб знайти дріб від числа, помнож число на дріб. Щоб знайти ціле за відомою частиною, поділи значення частини на дріб.

У текстовій задачі запиши ціле число ліворуч, а значення його частини — праворуч. Над стрілкою запиши дріб, який показує, яку частину беруть від цілого. Невідоме познач через **x**. Рівняння складається за правилом **ціле × дріб = частина**.

**Приклад 1.** Знайди 3/4 від 20. Схема: 20 → (3/4) → x. Рівняння: 20 × 3/4 = x. Відповідь: 15.

**Приклад 2.** 15 становить 3/4 від невідомого числа. Схема: x → (3/4) → 15. Рівняння: x × 3/4 = 15. На чернетці ділимо 15 на 3/4 і отримуємо 20. Відповідь: 20.
""",
        37,
    )
    fraction_of_number_tasks = []
    for order, (numerator, denominator, whole) in enumerate([
        (2, 3, 18), (3, 5, 40), (5, 8, 64), (7, 10, 90), (4, 9, 54),
        (3, 4, 48), (2, 7, 63), (5, 6, 42), (7, 12, 60), (5, 9, 81),
    ], start=1):
        part = whole * numerator // denominator
        direct = order <= 5
        fraction = f"\\frac{{{numerator}}}{{{denominator}}}"
        fraction_of_number_tasks.append({
            "task_order": order, "task_type": "fraction_input",
            "question": f"Скільки становить {fraction} від числа {whole}?" if direct else
                        f"Число {part} становить {fraction} від числа a. Чому дорівнює a?",
            "correct_answer": str(part if direct else whole),
            "hint": "Помнож число на дріб." if direct else "Поділи значення частини на дріб.",
        })
    for order, (question, numerator, denominator, known, find_whole, unit) in enumerate([
        ("У книжці 120 сторінок. Оленка прочитала 3/5 усіх сторінок. Скільки сторінок вона прочитала?", 3, 5, 120, False, "сторінок"),
        ("За перший день велосипедист проїхав 24 км. Це 2/3 усього маршруту. Яка довжина маршруту?", 2, 3, 24, True, "км"),
        ("У коробці 56 олівців. Сині олівці становлять 3/8 від усіх олівців. Скільки синіх олівців у коробці?", 3, 8, 56, False, "олівців"),
        ("У бак налили 35 л води. Це 5/7 його місткості. Яка місткість бака?", 5, 7, 35, True, "л"),
        ("У саду росте 48 дерев. Яблуні становлять 5/12 від усіх дерев. Скільки яблунь росте в саду?", 5, 12, 48, False, "яблунь"),
    ], start=11):
        fraction_of_number_tasks.append({
            "task_order": order, "task_type": "fraction_word_equation",
            "question": question, "correct_answer": "FRACTION_WORD_EQUATION",
            "options_json": json.dumps(dict(numerator=numerator, denominator=denominator,
                                            known=known, find_whole=find_whole, unit=unit), ensure_ascii=False),
            "hint": "Ціле число помнож на дріб, щоб отримати значення частини.",
        })
    upsert_topic_tasks(db, fraction_of_number_topic.id, fraction_of_number_tasks)

    pc_configuration_theory = """### Практична робота: конфігурація комп’ютера під потребу

У цій роботі потрібно підібрати **системний блок і монітор** для трьох різних сценаріїв. Загальна ціна обох товарів не повинна перевищувати бюджет завдання. Скористайся [локальним каталогом](/catalog/pc) або картками товарів українських магазинів. У форму вставляй прямі посилання саме на обрані моделі.

#### Загальний алгоритм підбору
1. Спочатку визнач призначення комп’ютера та найважливіші для нього характеристики.
2. Відклади частину бюджету на монітор, а решту — на системний блок. Не витрачай весь бюджет на один компонент.
3. Перевір сумісність і збалансованість складників системного блока: процесор, RAM, накопичувач і відеоадаптер повинні відповідати задачам.
4. Перевір точну комплектацію готового системного блока. Однакова назва серії може мати різні процесори, обсяг RAM, SSD і відеокарти.
5. Для монітора звір діагональ, роздільну здатність і частоту оновлення. Вища частота особливо важлива для ігор, а роздільна здатність має відповідати можливостям відеокарти.
6. Перенеси характеристики й ціни в таблицю. Загальна ціна обчислюється як ціна системного блока плюс ціна монітора; залишок — бюджет мінус загальна ціна.

#### 1. Офісний ПК — бюджет до 20 000 грн
Призначення: документи, електронні таблиці, браузер, відеозв’язок і навчальні сервіси.

- Процесор: достатньо сучасного енергоефективного процесора від 4 ядер.
- RAM: мінімум 8 ГБ, бажано 16 ГБ для багатьох вкладок і кількох програм одночасно.
- SSD: від 256 ГБ, краще 512 ГБ. Наявність SSD важливіша за великий, але повільний HDD.
- Відеоадаптер: інтегрованої графіки зазвичай достатньо; дорога дискретна відеокарта недоцільна.
- Монітор: приблизно 21,5–24 дюйми, Full HD, 60–75 Гц; зверни увагу на зручність для тривалої роботи.

#### 2. Домашній універсальний ПК — бюджет до 30 000 грн
Призначення: навчання, мультимедіа, багато вкладок, нескладне редагування фото й відео та невибагливі ігри.

- Процесор: доцільно 6 продуктивних ядер або близький за можливостями сучасний процесор.
- RAM: 16 ГБ; перевір можливість майбутнього розширення.
- SSD: 512 ГБ або 1 ТБ залежно від кількості файлів та програм.
- Відеоадаптер: потужна інтегрована графіка або недорога дискретна карта — залежно від реальних задач.
- Монітор: 23,8–27 дюймів, Full HD або QHD; частота від 75 Гц зробить роботу й відео плавнішими.

#### 3. Ігровий ПК — бюджет до 50 000 грн
Призначення: сучасні ігри. Найважливіше — баланс процесора, дискретної відеокарти та монітора.

- Процесор: від 6 продуктивних ядер; надто дорогий процесор не повинен залишити недостатньо коштів на відеокарту.
- RAM: мінімум 16 ГБ, бажано двоканальний режим; 32 ГБ доречні, якщо вкладаються в бюджет.
- SSD: бажано 1 ТБ, оскільки сучасні ігри займають багато місця.
- Відеоадаптер: обов’язково дискретний; перевір точну модель і обсяг власної відеопам’яті.
- Монітор: 24–27 дюймів, від 120–144 Гц. Для QHD потрібна продуктивніша відеокарта, ніж для Full HD.
- Додатково в описі системного блока перевір блок живлення, охолодження та вентиляцію корпусу, навіть якщо цих полів немає в таблиці.

> Ціна має бути взята з тієї самої сторінки, посилання на яку внесено в таблицю. Не використовуй ціну іншої комплектації або товару, якого немає в наявності, без відповідної позначки.
"""
    pc_configuration_topic = upsert_new_topic(
        subject_info.id,
        "info-8-pc-configuration",
        "Конфігурація комп’ютера під потребу",
        "info-8-pc-configuration",
        "Практична робота: підбір офісного, домашнього й ігрового ПК разом із монітором у межах бюджетів 20 000, 30 000 і 50 000 грн.",
        pc_configuration_theory,
        9
    )
    pc_configuration_variants = [
        (1, "office", "Офісний ПК", 20000, "Підбери офісний системний блок і монітор для документів, браузера, відеозв’язку та навчання."),
        (2, "home", "Домашній універсальний ПК", 30000, "Підбери домашній системний блок і монітор для навчання, мультимедіа, творчих задач і невибагливих ігор."),
        (3, "gaming", "Ігровий ПК", 50000, "Підбери збалансований ігровий системний блок із дискретною відеокартою та монітором із підвищеною частотою оновлення.")
    ]
    pc_configuration_tasks = [
        {
            "task_order": order,
            "question": f"{instruction}\nБюджет на системний блок і монітор разом: не більше {budget:,} грн.".replace(",", " "),
            "task_type": "pc_configuration",
            "correct_answer": "PC_CONFIGURATION_TABLE",
            "options_json": json.dumps({
                "computer_class": computer_class,
                "class_name": class_name,
                "budget": budget
            }, ensure_ascii=False),
            "hint": "Заповни всі характеристики за сторінками обраних товарів і не перевищуй установлений бюджет."
        }
        for order, computer_class, class_name, budget, instruction in pc_configuration_variants
    ]
    upsert_topic_tasks(db, pc_configuration_topic.id, pc_configuration_tasks)

    computer_evolution_theory = """### Практична робота «Еволюція комп’ютерної техніки»

**Мета:** дослідити розвиток обчислювальних пристроїв і порівняти характеристики комп’ютерів різних технологічних поколінь.

#### Завдання 1. Пошук інформації
Знайди в інтернеті п’ять комп’ютерів — по одному представнику кожної елементної бази:

1. **Електромеханічні реле:** Zuse Z3, Harvard Mark I або інша відповідна модель.
2. **Електронні лампи:** ENIAC, МЕОМ, UNIVAC I або інша лампова ЕОМ.
3. **Транзистори:** TRADIC, IBM 1401 або інший транзисторний комп’ютер.
4. **Інтегральні схеми:** Apollo Guidance Computer, PDP-8/I або інша модель на інтегральних схемах.
5. **Мікропроцесори:** Micral N, Altair 8800, Apple I або інший ранній мікропроцесорний комп’ютер.

Можна обрати інші історичні моделі, але вони мають справді належати до вказаної технологічної категорії. Для кожного комп’ютера використовуй надійні джерела: музейні колекції, університетські матеріали, офіційні архіви, енциклопедії або якісні історичні публікації. Якщо різні джерела наводять різні числа, зазнач це у відповідній клітинці або обери значення з найнадійнішого джерела.

#### Завдання 2. Порівняльна таблиця
Створи порівняльну таблицю в Microsoft Word або Google Документах, а потім внеси дані у п’ять окремих інтерактивних форм кабінету для надсилання вчителю.

Для кожної моделі потрібно вказати:
- назву, рік і країну створення;
- розробників та елементну базу;
- кількість реле, ламп, транзисторів або мікросхем;
- модель мікропроцесора;
- масу, розміри й займану площу;
- швидкодію, пам’ять і споживану потужність;
- основне призначення;
- посилання на фотографію та джерело інформації.

> Якщо характеристику не вдалося знайти в джерелах, напиши **«Немає даних»**. Якщо характеристика не застосовується до цього комп’ютера, постав **«—»**. Наприклад, модель мікропроцесора для релейної або лампової машини позначається знаком «—».
"""
    computer_evolution_topic = upsert_new_topic(
        subject_info.id,
        "info-8-computer-evolution",
        "Практична робота. Еволюція комп’ютерної техніки",
        "info-8-computer-evolution",
        "Дослідження п’яти комп’ютерів різних технологічних поколінь і заповнення порівняльної таблиці з характеристиками та джерелами.",
        computer_evolution_theory,
        10
    )
    computer_evolution_categories = [
        ("Електромеханічні реле", "Zuse Z3, Harvard Mark I"),
        ("Електронні лампи", "ENIAC, МЕОМ, UNIVAC I"),
        ("Транзистори", "TRADIC, IBM 1401"),
        ("Інтегральні схеми", "Apollo Guidance Computer, PDP-8/I"),
        ("Мікропроцесори", "Micral N, Altair 8800, Apple I")
    ]
    computer_evolution_tasks = [
        {
            "task_order": index,
            "question": f"Досліди один історичний комп’ютер категорії «{element_base}» та заповни форму. Приклади для пошуку: {examples}.",
            "task_type": "computer_evolution_form",
            "correct_answer": "COMPUTER_EVOLUTION_FORM",
            "options_json": json.dumps({
                "computer_index": index - 1,
                "element_base": element_base,
                "examples": examples
            }, ensure_ascii=False),
            "hint": "Заповни всі поля форми та додай повне посилання на джерело. Після надсилання переходь до наступної категорії."
        }
        for index, (element_base, examples) in enumerate(computer_evolution_categories, start=1)
    ]
    upsert_topic_tasks(db, computer_evolution_topic.id, computer_evolution_tasks)

    fraction_factor_reduction_topic = upsert_new_topic(
        subject.id,
        "math-6-fraction-factor-reduction",
        "Скорочення дробів за множниками",
        "math-6-fraction-factor-reduction",
        "10 інтерактивних завдань: вибирай множники чисельника й знаменника, скорочуй на спільний дільник і продовжуй до нескоротного дробу.",
        """### Скорочення дробів за множниками

У чисельнику й знаменнику подані множники. Натисни по одному множнику в кожній частині дробу, введи спільний дільник і скороти їх на одне й те саме число. Множник, що став одиницею, зникає. Повторюй, доки в добутках не залишиться спільних дільників, крім 1.
""",
        33
    )
    fraction_factor_reduction_tasks = [
        ((6, 35), (12, 7)),
        ((20, 7), (10, 49)),
        ((8, 25), (75, 16)),
        ((15, 17), (51, 45)),
        ((9, 25), (18, 75)),
        ((12, 17), (36, 51)),
        ((11, 24), (99, 36)),
        ((12, 7), (4, 21)),
        ((7, 44), (14, 11)),
        ((28, 15), (7, 45))
    ]
    fraction_factor_reduction_data = []
    for order, (numerator_factors, denominator_factors) in enumerate(fraction_factor_reduction_tasks, start=1):
        fraction_text = (
            "\\frac{" + " · ".join(map(str, numerator_factors)) + "}{"
            + " · ".join(map(str, denominator_factors)) + "}"
        )
        fraction_factor_reduction_data.append({
            "task_order": order,
            "question": f"Скороти дріб, послідовно ділячи вибрані множники на спільні дільники:\n{fraction_text}",
            "task_type": "fraction_factor_reduction",
            "correct_answer": "FACTOR_REDUCTION_FINAL_STATE",
            "options_json": json.dumps({
                "mode": "fraction_factor_reduction",
                "numerator_factors": list(numerator_factors),
                "denominator_factors": list(denominator_factors)
            }, ensure_ascii=False),
            "hint": "Знайди спільний дільник серед множників чисельника й знаменника та діли обидва на те саме число."
        })
    upsert_topic_tasks(db, fraction_factor_reduction_topic.id, fraction_factor_reduction_data)

    fraction_multiplication_topic = upsert_new_topic(
        subject.id,
        "math-6-fraction-multiplication",
        "Звичайні дроби. Множення дробів",
        "math-6-fraction-multiplication",
        "10 інтерактивних завдань: у 1–5 перемнож дроби й скороти результат через НСД; у 6–10 спочатку скороти множники навхрест, а потім запиши добуток.",
        """### Множення звичайних дробів

Щоб помножити дроби, перемнож чисельники та окремо знаменники. Отриманий дріб обов’язково скороти.

Обчислення можна спростити: до множення скороти спільні множники в будь-якому чисельнику та знаменнику, а потім перемнож числа, що залишилися.
""",
        34
    )
    multiplication_examples = [
        ((2, 3), (3, 4)), ((4, 5), (5, 8)), ((3, 7), (14, 15)),
        ((5, 6), (9, 10)), ((7, 12), (8, 21)), ((2, 3), (9, 8)),
        ((5, 7), (14, 15)), ((6, 22), (11, 9)), ((8, 20), (15, 21)),
        ((14, 35), (25, 18))
    ]
    fraction_multiplication_data = []
    for order, ((a, b), (c, d)) in enumerate(multiplication_examples, start=1):
        product_numerator, product_denominator = a * c, b * d
        mode = "multiply_then_reduce" if order <= 5 else "cross_cancel_then_multiply"
        options = {
            "mode": mode,
            "product_numerator": product_numerator,
            "product_denominator": product_denominator
        }
        if order <= 5:
            options.update({
                "numbers": [product_numerator, product_denominator],
                "numerator": product_numerator,
                "denominator": product_denominator
            })
        else:
            options.update({"numerator_factors": [a, c], "denominator_factors": [b, d]})
        instruction = (
            "Перемнож дроби. Запиши отриманий дріб, знайди НСД і скороти його:"
            if order <= 5 else
            "Перед множенням скороти множники чисельників і знаменників, потім запиши результат:"
        )
        fraction_multiplication_data.append({
            "task_order": order,
            "question": f"{instruction}\n\\frac{{{a}}}{{{b}}} × \\frac{{{c}}}{{{d}}}",
            "task_type": "fraction_multiplication",
            "correct_answer": "FRACTION_MULTIPLICATION_STEPS",
            "options_json": json.dumps(options, ensure_ascii=False),
            "hint": "Перемнож чисельники й знаменники та скороти дріб." if order <= 5 else "Шукай спільні дільники навхрест до виконання множення."
        })
    upsert_topic_tasks(db, fraction_multiplication_topic.id, fraction_multiplication_data)

    factor_out_topic = upsert_new_topic(
        subject.id,
        "math-6-factor-out",
        "Винесення спільного множника за дужки",
        "math-6-factor-out",
        "10 суто числових завдань: знайди спільний множник у сумі добутків і запиши результат у вигляді добутку з дужками.",
        """### Винесення спільного множника за дужки

У цих завданнях усі вирази складаються лише з чисел. Кожен доданок записаний як добуток двох чисел. Знайди множник, що повторюється в обох добутках, запиши його перед дужками, а інші множники — у дужках. Перевір себе, розкривши дужки множенням.
""",
        35
    )
    factor_out_examples = [
        ("14 * 43 + 7 * 14", "14", "43+7"),
        ("6 * 25 + 13 * 6", "6", "25+13"),
        ("9 * 18 + 18 * 12", "18", "9+12"),
        ("24 * 5 + 7 * 24", "24", "5+7"),
        ("11 * 15 + 15 * 4", "15", "11+4"),
        ("8 * 17 + 3 * 8", "8", "17+3"),
        ("21 * 6 + 6 * 19", "6", "21+19"),
        ("12 * 13 + 5 * 12", "12", "13+5"),
        ("7 * 32 + 32 * 9", "32", "7+9"),
        ("16 * 8 + 5 * 16", "16", "8+5")
    ]
    factor_out_data = []
    for order, (expression, common_factor, inside) in enumerate(factor_out_examples, start=1):
        factor_out_data.append({
            "task_order": order,
            "question": f"Винеси спільний множник за дужки: {expression}",
            "task_type": "factor_out_common",
            "correct_answer": "FACTOR_OUT_COMMON",
            "options_json": json.dumps({
                "mode": "factor_out_common",
                "expression": expression,
                "expected_inside": inside,
                "expected_result": f"{common_factor} * ({inside})"
            }, ensure_ascii=False),
            "hint": "Знайди число, що повторюється в обох добутках, і запиши інші множники в дужках."
        })
    upsert_topic_tasks(db, factor_out_topic.id, factor_out_data)

    output_devices_theory = """### Практична робота: Пристрої виведення — монітори

Монітор — пристрій виведення, який відображає текст, зображення та відео. Властивості моделей можна порівняти в інтернет-магазинах і каталогах техніки.

#### Як знайти відомості
1. Відкрий [каталог моніторів EK.ua](https://ek.ua/ua/).
2. Переглянь нові надходження або моделі, позначені як новинки, що нещодавно з'явилися у продажу в магазинах України.
3. Обери три різні моделі та відкрий сторінку кожної. Перевір, що характеристики стосуються саме цієї моделі, а не іншої діагоналі чи комплектації.
4. Перенеси значення у таблицю текстового процесора та заповни таку саму таблицю нижче, щоб надіслати роботу вчителю.

#### Що означають стовпці
- **Модель** — точне позначення монітора з картки товару.
- **Виробник** — компанія, яка виготовила пристрій.
- **Довжина діагоналі, дюйми** — розмір екрана по діагоналі.
- **Технологія** — тип матриці, наприклад IPS, VA, TN або OLED.
- **Максимальна роздільність, пікселів** — кількість пікселів по горизонталі та вертикалі, наприклад `1920 × 1080`.
- **Час реакції, мс** — час відгуку пікселя, указаний виробником або магазином.

Якщо магазин не вказує значення, звір його з офіційною сторінкою виробника. Не підставляй характеристики схожої, але іншої моделі.
"""
    output_devices_topic = upsert_new_topic(
        subject_info.id,
        "info-8-output-devices",
        "Пристрої виведення",
        "info-8-output-devices",
        "Практична робота для 8 класу: порівняння характеристик трьох нових моделей моніторів, доступних у продажу в Україні.",
        output_devices_theory,
        8
    )
    output_devices_tasks_data = [
        {
            "task_order": 1,
            "question": "Використовуючи дані одного із сайтів з відомостями про сучасні комп’ютерні пристрої, наприклад https://ek.ua/ua/, визначте значення властивостей трьох різних моніторів, що надійшли останнім часом у продаж у магазини України. Створіть у текстовому процесорі таблицю та заповніть її. Внесіть ті самі дані в таблицю нижче, щоб надіслати роботу вчителю.",
            "task_type": "monitor_comparison_table",
            "correct_answer": "MONITOR_COMPARISON_TABLE",
            "options_json": json.dumps({
                "fields": ["model", "manufacturer", "diagonal", "technology", "resolution", "response_time"],
                "rows": 3,
                "source_url": "https://ek.ua/ua/"
            }, ensure_ascii=False),
            "hint": "Перевіряй характеристики на сторінці саме тієї моделі та заповни всі шість стовпців для трьох різних моніторів."
        }
    ]
    upsert_topic_tasks(db, output_devices_topic.id, output_devices_tasks_data)

    coordinate_plane_theory = """### Координатна площина

На координатній площині кожна точка задається двома числами — координатами `(x; y)`.
- Перше число `x` показує, на скільки клітинок рухатися вправо або вліво від початку координат.
- Друге число `y` показує, на скільки клітинок рухатися вгору або вниз.

У перших 10 завданнях знайди координати позначеної точки та введи їх через крапку з комою, наприклад `2; -1`.
У завданнях 11–20 прочитай координати з умови й натисни на відповідний перетин ліній сітки, щоб поставити точку.
"""
    coordinate_plane_topic = upsert_new_topic(
        subject.id,
        "math-6-coordinate-plane",
        "Координатна площина",
        "math-6-coordinate-plane",
        "20 завдань: у перших 10 потрібно знайти координати позначеної точки, у наступних 10 — поставити точку за заданими координатами.",
        coordinate_plane_theory,
        32,
        is_archived=True
    )

    coordinate_read_points = [
        ("A", -4, 3), ("B", 2, 4), ("C", -1, -3), ("D", 5, -2), ("E", 0, 4),
        ("F", -5, 0), ("G", 3, -4), ("H", 6, 2), ("I", -2, 1), ("J", 4, -5)
    ]
    coordinate_plot_points = [
        ("K", 1, 2), ("L", -2, 3), ("M", 4, -1), ("N", -5, -4), ("O", 0, -3),
        ("P", 6, 5), ("Q", -6, 1), ("R", 3, 0), ("S", 2, -5), ("T", -3, -2)
    ]
    coordinate_tasks_data = []
    for order, (name, x, y) in enumerate(coordinate_read_points, start=1):
        coordinate_tasks_data.append({
            "task_order": order,
            "question": f"Знайди координати точки {name} на координатній площині. Запиши відповідь у форматі x; y:",
            "task_type": "coordinate_plane_read",
            "correct_answer": f"{x};{y}",
            "options_json": json.dumps({"mode": "read", "point": {"name": name, "x": x, "y": y}}, ensure_ascii=False),
            "hint": "Спочатку прочитай координату x по горизонталі, потім координату y по вертикалі."
        })
    for order, (name, x, y) in enumerate(coordinate_plot_points, start=11):
        coordinate_tasks_data.append({
            "task_order": order,
            "question": f"Постав точку {name} у координатах ({x}; {y}) на координатній площині:",
            "task_type": "coordinate_plane_point",
            "correct_answer": f"{x};{y}",
            "options_json": json.dumps({"mode": "point", "point": {"name": name, "x": x, "y": y}}, ensure_ascii=False),
            "hint": "Від початку координат спочатку рухайся по горизонталі на x, потім по вертикалі на y."
        })
    upsert_topic_tasks(db, coordinate_plane_topic.id, coordinate_tasks_data)

    preschool_addition_topic = upsert_new_topic(
        subject_grade0.id,
        "math-0-addition-to-10",
        "Складання чисел у межах 10",
        "math-0-addition-to-10",
        "20 прикладів на додавання чисел із результатом не більше 10.",
        "### Додаємо числа до 10\n\nПорахуйте предмети разом або почніть з першого числа й відрахуйте вперед стільки кроків, скільки показує друге число. Сума в кожному прикладі не перевищує 10.",
        1
    )
    addition_examples = [
        (0, 1), (1, 1), (2, 1), (2, 2), (3, 2), (4, 2), (3, 4), (5, 2), (4, 4), (6, 2),
        (5, 4), (6, 3), (7, 2), (5, 5), (6, 4), (7, 3), (8, 2), (9, 1), (10, 0), (0, 10)
    ]
    addition_tasks_data = [
        {
            "task_order": order,
            "question": f"Обчисли: {first} + {second} = ?",
            "task_type": "input_number",
            "correct_answer": str(first + second),
            "options_json": None,
            "hint": "Порахуй, скільки буде разом."
        }
        for order, (first, second) in enumerate(addition_examples, start=1)
    ]
    upsert_topic_tasks(db, preschool_addition_topic.id, addition_tasks_data)

    preschool_subtraction_topic = upsert_new_topic(
        subject_grade0.id,
        "math-0-subtraction-to-10",
        "Віднімання чисел від 0 до 10",
        "math-0-subtraction-to-10",
        "20 прикладів на віднімання чисел від 0 до 10 без від'ємного результату.",
        "### Віднімаємо числа від 0 до 10\n\nВіднімання показує, скільки залишилося. Почніть із першого числа й відрахуйте назад стільки кроків, скільки показує друге число. У кожному прикладі зменшуване й від'ємник не більші за 10.",
        2
    )
    subtraction_examples = [
        (10, 10), (9, 8), (8, 6), (7, 4), (9, 5), (10, 5), (8, 2), (10, 3), (9, 1), (10, 1),
        (10, 0), (7, 7), (6, 5), (5, 3), (10, 7), (8, 4), (9, 4), (9, 2), (10, 2), (9, 0)
    ]
    subtraction_tasks_data = [
        {
            "task_order": order,
            "question": f"Обчисли: {minuend} - {subtrahend} = ?",
            "task_type": "input_number",
            "correct_answer": str(minuend - subtrahend),
            "options_json": None,
            "hint": "Відрахуй назад стільки кроків, скільки показує від'ємник."
        }
        for order, (minuend, subtrahend) in enumerate(subtraction_examples, start=1)
    ]
    upsert_topic_tasks(db, preschool_subtraction_topic.id, subtraction_tasks_data)

    # =========================================================================
    # Archive Status Configuration:
    # Grade 6: Fraction topics and joint work are active.
    # Other grades: All topics are active (not archived).
    # =========================================================================
    all_topics = db.query(Topic).all()
    for top in all_topics:
        if top.subject and top.subject.grade and top.subject.grade.slug == "grade-6":
            if "fraction" in top.slug or "дроб" in top.name.lower() or top.slug == "math-6-joint-work":
                top.is_archived = False
            else:
                top.is_archived = True
        else:
            top.is_archived = False
    db.commit()

    print("Database seeding completed successfully.")
