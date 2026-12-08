import asyncio
import unittest
import uuid
import json
import re
import math
from pathlib import Path
from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app.database import engine, Base, SessionLocal
from app.seed_data import seed_database
from app.models import Grade, Subject, Topic, Task, User, TaskAttempt, StudentPresence
from app.services.phone_specs import PhoneSpecsError, PhoneSpecsService

class TestSchoolPlatform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        seed_database(db)
        db.close()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        db = SessionLocal()
        try:
            db.query(User).filter(User.device_id.like("test-%")).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()

    def test_01_hierarchy_and_tasks_count(self):
        resp = self.client.get("/api/hierarchy")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        grades = data["grades"]
        self.assertGreaterEqual(len(grades), 2)

        grade6 = next((g for g in grades if "6" in g["name"]), None)
        self.assertIsNotNone(grade6)
        
        math = next((s for s in grade6["subjects"] if s["slug"] == "math"), None)
        self.assertIsNotNone(math)
        self.assertEqual(len(math["topics"]), 37)

        expected_room_codes = {
            "math-6-add", "math-6-add-2", "math-6-add-3",
            "math-6-sub", "math-6-sub-2", "math-6-sub-3",
            "math-6-mixed", "math-6-mixed-2", "math-6-mixed-3",
            "math-6-mul-1", "math-6-mul-2",
            "math-6-div-1", "math-6-div-2",
            "math-6-abs", "math-6-opp",
            "math-6-coefficient", "math-6-brackets-signs",
            "math-6-combining-like-terms", "math-6-divisibility",
            "math-6-prime-factorization", "math-6-gcd-lcm",
            "math-6-control-1", "math-6-control-2",
            "math-6-fractions-sr1", "math-6-fractions-sr2",
            "math-6-fractions-sr3", "math-6-fractions-add-sub",
            "math-6-fractions-prop", "math-6-fraction-reduction",
            "math-6-fraction-common-denom", "math-6-fraction-add-sub",
            "math-6-coordinate-plane", "math-6-fraction-factor-reduction",
            "math-6-fraction-multiplication",
            "math-6-factor-out", "math-6-joint-work", "math-6-fraction-of-number"
        }
        actual_room_codes = {t["room_code"] for t in math["topics"]}
        self.assertTrue(expected_room_codes.issubset(actual_room_codes))

        for topic in math["topics"]:
            if topic["room_code"] == "math-6-prime-factorization":
                self.assertEqual(topic["tasks_count"], 5)
            elif topic["room_code"] == "math-6-gcd-lcm":
                self.assertEqual(topic["tasks_count"], 14)
            elif topic["room_code"] == "math-6-control-1":
                self.assertEqual(topic["tasks_count"], 17)
            elif topic["room_code"] == "math-6-control-2":
                self.assertEqual(topic["tasks_count"], 23)
            elif topic["room_code"] == "math-6-fractions-sr1":
                self.assertEqual(topic["tasks_count"], 25)
            elif topic["room_code"] == "math-6-fractions-prop":
                self.assertEqual(topic["tasks_count"], 30)
            elif topic["room_code"] in ("math-6-fraction-common-denom", "math-6-fraction-add-sub"):
                self.assertEqual(topic["tasks_count"], 10)
            elif topic["room_code"] == "math-6-fraction-factor-reduction":
                self.assertEqual(topic["tasks_count"], 10)
            elif topic["room_code"] == "math-6-fraction-multiplication":
                self.assertEqual(topic["tasks_count"], 10)
            elif topic["room_code"] == "math-6-joint-work":
                self.assertEqual(topic["tasks_count"], 6)
            elif topic["room_code"] == "math-6-fraction-of-number":
                self.assertEqual(topic["tasks_count"], 15)
            elif topic["room_code"] == "math-6-factor-out":
                self.assertEqual(topic["tasks_count"], 10)
            else:
                self.assertEqual(topic["tasks_count"], 20)

    def test_02_task_constraints_and_correctness(self):
        db = SessionLocal()
        math_subject = db.query(Subject).filter_by(slug="math").first()
        arithmetic_topics = [
            "math-6-add", "math-6-add-2", "math-6-add-3",
            "math-6-sub", "math-6-sub-2", "math-6-sub-3",
            "math-6-mixed", "math-6-mixed-2", "math-6-mixed-3",
            "math-6-mul-1", "math-6-mul-2",
            "math-6-div-1", "math-6-div-2",
            "math-6-abs", "math-6-opp"
        ]
        tasks = db.query(Task).join(Topic).filter(Topic.subject_id == math_subject.id, Topic.room_code.in_(arithmetic_topics)).all()
        self.assertEqual(len(tasks), 300)

        for t in tasks:
            correct_ans = int(t.correct_answer)
            q = t.question

            if "Знайдіть число, протилежне до" in q:
                num_str = q.replace("Знайдіть число, протилежне до ", "").replace("(", "").replace(")", "").strip()
                val = int(num_str)
                self.assertTrue(-20 <= val <= 20 and val != 0)
                self.assertEqual(correct_ans, -val)
            elif "|" in q:
                num_str = q.replace("Обчисліть: |", "").replace("| = ?", "").strip()
                val = int(num_str)
                self.assertTrue(-20 <= val <= 20 and val != 0)
                self.assertEqual(correct_ans, abs(val))
            elif "·" in q:
                expr = q.replace("Обчисліть: ", "").replace(" = ?", "").replace("·", "*")
                eval_ans = eval(expr)
                self.assertEqual(correct_ans, eval_ans)
            elif ":" in q:
                expr = q.replace("Обчисліть: ", "").replace(" = ?", "").replace(":", "//")
                eval_ans = eval(expr)
                self.assertEqual(correct_ans, eval_ans)
            else:
                expr = q.replace("Обчисліть: ", "").replace(" = ?", "")
                eval_ans = eval(expr)
                self.assertEqual(correct_ans, eval_ans, f"Answer mismatch for {expr}: expected {correct_ans}, calculated {eval_ans}")
        db.close()

    def test_03_student_auth_and_flow(self):
        device_id = f"test-dev-{uuid.uuid4()}"
        # 1. Student login with grade and letter
        resp = self.client.post("/api/auth/student-session", json={
            "name": "Тестовий Учень",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "Б"
        })
        self.assertEqual(resp.status_code, 200)
        student = resp.json()
        self.assertEqual(student["name"], "Тестовий Учень")
        self.assertEqual(student["role"], "student")
        self.assertEqual(student["grade_level"], 6)
        self.assertEqual(student["class_letter"], "Б")
        self.assertEqual(student["class_name"], "6-Б")
        user_id = student["user_id"]

        # 2. Get tasks for student in new room
        resp = self.client.get(f"/api/tasks/topic/math-6-mul-1?user_id={user_id}")
        self.assertEqual(resp.status_code, 200)
        topic_data = resp.json()
        tasks = topic_data["tasks"]
        self.assertEqual(len(tasks), 20)
        first_task = tasks[0]

        # 3. Submit wrong answer
        resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": first_task["id"],
            "submitted_answer": "9999", # definitely wrong
            "room_code": "math-6-mul-1"
        })
        self.assertEqual(resp.status_code, 200)
        wrong_res = resp.json()
        self.assertFalse(wrong_res["is_correct"])
        self.assertEqual(wrong_res["attempt_number"], 1)
        self.assertIsNotNone(wrong_res["hint"])

        # 4. Submit correct answer
        db = SessionLocal()
        task_in_db = db.query(Task).filter_by(id=first_task["id"]).first()
        actual_ans = task_in_db.correct_answer
        db.close()

        resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": first_task["id"],
            "submitted_answer": actual_ans,
            "room_code": "math-6-mul-1"
        })
        self.assertEqual(resp.status_code, 200)
        correct_res = resp.json()
        self.assertTrue(correct_res["is_correct"])
        self.assertEqual(correct_res["attempt_number"], 2)

    def test_04_teacher_auth_and_dashboard(self):
        # 1. Wrong teacher password
        resp = self.client.post("/api/auth/teacher-login", json={
            "name": "Вчитель",
            "password": "wrong-password",
            "device_id": "teacher-dev-1"
        })
        self.assertEqual(resp.status_code, 401)

        # 2. Correct teacher password
        resp = self.client.post("/api/auth/teacher-login", json={
            "name": "Марія Іванівна",
            "password": "123456",
            "device_id": "teacher-dev-1"
        })
        self.assertEqual(resp.status_code, 200)
        teacher_data = resp.json()
        self.assertEqual(teacher_data["role"], "teacher")

        # 3. Create students with different classes for monitoring
        student_a_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6-А Класу",
            "device_id": f"test-monitor-a-{uuid.uuid4()}",
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(student_a_resp.status_code, 200)
        student_a_id = student_a_resp.json()["user_id"]

        student_b_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6-Б Класу",
            "device_id": f"test-monitor-b-{uuid.uuid4()}",
            "grade_level": 6,
            "class_letter": "Б"
        })
        self.assertEqual(student_b_resp.status_code, 200)
        student_b_id = student_b_resp.json()["user_id"]

        # 4. Heartbeat student presences in math-6-mul-1
        self.client.post("/api/presence/heartbeat", json={
            "user_id": student_a_id,
            "room_code": "math-6-mul-1",
            "is_tab_active": True,
            "is_online": True,
            "current_task_order": 1
        })
        self.client.post("/api/presence/heartbeat", json={
            "user_id": student_b_id,
            "room_code": "math-6-mul-1",
            "is_tab_active": True,
            "is_online": True,
            "current_task_order": 1
        })

        # 5. Check Teacher Dashboard (all classes)
        resp = self.client.get("/api/teacher/rooms/math-6-mul-1/dashboard")
        self.assertEqual(resp.status_code, 200)
        dash = resp.json()
        self.assertEqual(dash["room"]["room_code"], "math-6-mul-1")
        self.assertGreaterEqual(len(dash["students"]), 2)

        # 6. Check Teacher Dashboard filtered by 6-А
        resp_6a = self.client.get("/api/teacher/rooms/math-6-mul-1/dashboard?class_name=6-А")
        self.assertEqual(resp_6a.status_code, 200)
        dash_6a = resp_6a.json()
        student_names_6a = [s["name"] for s in dash_6a["students"]]
        self.assertIn("Учень 6-А Класу", student_names_6a)
        self.assertNotIn("Учень 6-Б Класу", student_names_6a)

    def test_05_html_routes(self):
        routes = ["/", "/hierarchy", "/room/math-6-add", "/teacher/room/math-6-add"]
        for r in routes:
            resp = self.client.get(r)
            self.assertEqual(resp.status_code, 200, f"Route {r} failed with status {resp.status_code}")

    def test_06_student_frontend_uses_api_user_id(self):
        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("currentUser.user_id", student_js)
        self.assertNotIn("currentUser.id", student_js)

    def test_07_informatics_8class_topic_and_tasks(self):
        # 1. Check Grade 8 in hierarchy
        resp = self.client.get("/api/hierarchy")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        grade8 = next((g for g in data["grades"] if "8" in g["name"]), None)
        self.assertIsNotNone(grade8)

        info_subject = next((s for s in grade8["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(info_subject)
        self.assertGreaterEqual(len(info_subject["topics"]), 2)

        info_topic = next(t for t in info_subject["topics"] if t["room_code"] == "info-8-compress")
        self.assertEqual(info_topic["room_code"], "info-8-compress")
        self.assertEqual(info_topic["tasks_count"], 10)

        # 2. Check Static Files Downloadability
        materials = [
            "/static/materials/8class/compress_archive01/Informatyka_8_Stysnennia_danykh_i_arkhivuvannia.pptx",
            "/static/materials/8class/compress_archive01/archive_lesson1.txt",
            "/static/materials/8class/compress_archive01/franko-ivan-iakovych-farbovanyy-lys.docx",
            "/static/materials/8class/compress_archive01/vecteezy_background-of-pebbles-and-tree-branches_25771406.jpeg",
            "/static/materials/8class/compress_archive01/preview_orig.jpg",
            "/static/materials/8class/compress_archive01/preview_low_quality.jpg"
        ]
        for m in materials:
            file_resp = self.client.get(m)
            self.assertEqual(file_resp.status_code, 200, f"Static material {m} returned {file_resp.status_code}")

        # 3. Student 8th Grade login and room join
        dev_id = f"test-info8-{uuid.uuid4()}"
        login_resp = self.client.post("/api/auth/student-session", json={
            "name": "Олексій 8-А",
            "device_id": dev_id,
            "grade_level": 8,
            "class_letter": "А"
        })
        self.assertEqual(login_resp.status_code, 200)
        st_data = login_resp.json()
        self.assertEqual(st_data["grade_level"], 8)
        self.assertEqual(st_data["class_name"], "8-А")
        user_id = st_data["user_id"]

        # 4. Fetch tasks
        topic_resp = self.client.get(f"/api/tasks/topic/info-8-compress?user_id={user_id}")
        self.assertEqual(topic_resp.status_code, 200)
        t_data = topic_resp.json()
        tasks = t_data["tasks"]
        self.assertEqual(len(tasks), 10)

        # 5. Test Practical Answers Submission
        # Task 3: archive_lesson1.txt compression ratio: 327
        task_3 = next(t for t in tasks if t["task_order"] == 3)
        sub_3 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_3["id"],
            "submitted_answer": "327",
            "room_code": "info-8-compress"
        })
        self.assertEqual(sub_3.status_code, 200)
        self.assertTrue(sub_3.json()["is_correct"])

        # Task 4: docx ratio: 1.13
        task_4 = next(t for t in tasks if t["task_order"] == 4)
        sub_4 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_4["id"],
            "submitted_answer": "1,13", # test comma support
            "room_code": "info-8-compress"
        })
        self.assertEqual(sub_4.status_code, 200)
        self.assertTrue(sub_4.json()["is_correct"])

        # Task 6: image compression ratio: 10
        task_6 = next(t for t in tasks if t["task_order"] == 6)
        sub_6 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_6["id"],
            "submitted_answer": "10 разів",
            "room_code": "info-8-compress"
        })
        self.assertEqual(sub_6.status_code, 200)
        self.assertTrue(sub_6.json()["is_correct"])

        # Task 1: choice A
        task_1 = next(t for t in tasks if t["task_order"] == 1)
        sub_1 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_1["id"],
            "submitted_answer": "A",
            "room_code": "info-8-compress"
        })
        self.assertEqual(sub_1.status_code, 200)
        self.assertTrue(sub_1.json()["is_correct"])

        # 6. Verify HTML Room page for Informatics
        room_page = self.client.get("/room/info-8-compress")
        self.assertEqual(room_page.status_code, 200)

        teacher_room_page = self.client.get("/teacher/room/info-8-compress")
        self.assertEqual(teacher_room_page.status_code, 200)

    def test_08_archive_operations_cabinet(self):
        response = self.client.get("/api/hierarchy")
        self.assertEqual(response.status_code, 200)
        grade8 = next(g for g in response.json()["grades"] if g["slug"] == "grade-8")
        informatics = next(s for s in grade8["subjects"] if s["slug"] == "informatics")
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-8-archive-operations"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 9)

        for material in (
            "/static/materials/8class/operation_with_archives/compress_archive01.zip",
            "/static/materials/8class/operation_with_archives/6711626.png",
            "/static/materials/8class/operation_with_archives/742940.png",
            "/static/materials/8class/operation_with_archives/franko-ivan-iakovych-kameniari647.docx",
            "/static/materials/8class/operation_with_archives/тексти%20з%20малюнками.docx",
        ):
            resp = self.client.get(material)
            self.assertEqual(resp.status_code, 200)
            self.assertGreater(len(resp.content), 0)

        room_page = self.client.get("/room/info-8-archive-operations")
        self.assertEqual(room_page.status_code, 200)
        self.assertIn("archive-sizes-form", room_page.text)
        self.assertIn("compress_archive01.zip", room_page.text)
        self.assertIn("Каменярі", room_page.text)

        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("function handleArchiveSizesForm", student_js)
        self.assertIn("info-8-archive-sizes", student_js)

    def test_09_informatics_9class_text_formats_cabinet(self):
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade9 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-9"), None)
        self.assertIsNotNone(grade9)

        informatics = next((s for s in grade9["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-9-formats"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 10)

        for material in (
            "/static/materials/9class/text_formats/Informatyka_9_Formaty_faіliv_Rezhymy_Google_Docs_v2.pptx",
            "/static/materials/9class/text_formats/тексти%20з%20малюнками.docx",
        ):
            response = self.client.get(material)
            self.assertEqual(response.status_code, 200)
            self.assertGreater(len(response.content), 0)

        room_page = self.client.get("/room/info-9-formats")
        self.assertEqual(room_page.status_code, 200)
        html = room_page.text
        self.assertIn("file-formats-size-form", html)
        self.assertIn("1s-QvJ74JqI3qunfwcdKrfA5jNia4RnxBip7eElOfZ1s", html)

        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("const slidesData9", student_js)
        self.assertIn("function handleFormatsSizeForm", student_js)
        self.assertIn("info-9-formats-file-sizes", student_js)

    def test_10_offline_vendor_assets(self):
        # 1. Verify all vendor files are served locally
        vendor_assets = [
            "/static/vendor/tailwindcss/tailwind.js",
            "/static/vendor/fontawesome/css/all.min.css",
            "/static/vendor/fontawesome/webfonts/fa-solid-900.woff2",
            "/static/vendor/fontawesome/webfonts/fa-brands-400.woff2",
            "/static/vendor/fontawesome/webfonts/fa-regular-400.woff2",
            "/static/vendor/marked/marked.min.js",
            "/static/vendor/confetti/confetti.browser.min.js",
        ]
        for asset in vendor_assets:
            resp = self.client.get(asset)
            self.assertEqual(resp.status_code, 200, f"Asset failed to load: {asset}")
            self.assertGreater(len(resp.content), 0, f"Asset empty: {asset}")

        # 2. Verify base.html and topic_student.html do not use external CDN scripts/styles
        home_page = self.client.get("/")
        self.assertEqual(home_page.status_code, 200)
        self.assertIn("/static/vendor/tailwindcss/tailwind.js", home_page.text)
        self.assertIn("/static/vendor/fontawesome/css/all.min.css", home_page.text)
        self.assertNotIn("cdn.tailwindcss.com", home_page.text)
        self.assertNotIn("cdnjs.cloudflare.com", home_page.text)

        room_page = self.client.get("/room/info-8-archive-operations")
        self.assertEqual(room_page.status_code, 200)
        self.assertIn("/static/vendor/marked/marked.min.js", room_page.text)
        self.assertIn("/static/vendor/confetti/confetti.browser.min.js", room_page.text)
        self.assertNotIn("cdn.jsdelivr.net", room_page.text)

    def test_11_informatics_9class_document_layout_cabinet(self):
        # 1. Verify Hierarchy API has Grade 9 -> Informatics -> Document Layout topic
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade9 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-9"), None)
        self.assertIsNotNone(grade9)

        informatics = next((s for s in grade9["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-9-document-layout"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 10)

        # 2. Verify static materials are served correctly
        for material in (
            "/static/materials/9class/document_layout/franko-ivan-iakovych-farbovanyy-lys.docx",
            "/static/materials/9class/document_layout/franko_logo.png",
            "/static/materials/9class/document_layout/header_icon.png",
        ):
            resp = self.client.get(material)
            self.assertEqual(resp.status_code, 200)
            self.assertGreater(len(resp.content), 0)

        # 3. Verify HTML Room page
        room_page = self.client.get("/room/info-9-document-layout")
        self.assertEqual(room_page.status_code, 200)
        html = room_page.text
        self.assertIn("lab-9-layout-content", html)
        self.assertIn("franko-...farbovanyy-lys.docx", html)
        self.assertIn("Іван Франко", html)

        # 4. Verify JS handles topic room
        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("info-9-document-layout", student_js)
        self.assertIn("lab9Layout", student_js)

        # 5. Verify Student can fetch and answer tasks
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 9 класу",
            "device_id": device_id,
            "grade_level": 9,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/info-9-document-layout?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 10)

        # Submit answer to Task 1 (A)
        task_1 = next(t for t in tasks if t["task_order"] == 1)
        sub_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_1["id"],
            "submitted_answer": "A",
            "room_code": "info-9-document-layout"
        })
        self.assertEqual(sub_resp.status_code, 200)
        self.assertTrue(sub_resp.json()["is_correct"])

    def test_12_grade_8_final_archives_and_reset_progress(self):
        # 1. Verify Topic & 20 tasks exist for info-8-final-archives
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade8 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-8"), None)
        self.assertIsNotNone(grade8)
        informatics = next((s for s in grade8["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-8-final-archives"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 20)

        # 2. Authenticate student
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Підсумковий)",
            "device_id": device_id,
            "grade_level": 8,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 3. Fetch topic tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/info-8-final-archives?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 20)

        # 4. Submit answers for first 3 tasks
        for t in tasks[:3]:
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": "A",
                "room_code": "info-8-final-archives"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"])

        # Check dashboard shows solved_count = 3
        dash_resp = self.client.get("/api/teacher/rooms/info-8-final-archives/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        student_data = next((s for s in dash_resp.json()["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_data)
        self.assertEqual(student_data["solved_count"], 3)

        # 5. Teacher resets progress for this student
        reset_resp = self.client.post(f"/api/teacher/rooms/info-8-final-archives/students/{user_id}/reset")
        self.assertEqual(reset_resp.status_code, 200)
        self.assertTrue(reset_resp.json()["success"])
        self.assertEqual(reset_resp.json()["deleted_attempts"], 3)

        # 6. Verify dashboard and student task list are reset
        dash_resp_after = self.client.get("/api/teacher/rooms/info-8-final-archives/dashboard")
        student_data_after = next((s for s in dash_resp_after.json()["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_data_after)
        self.assertEqual(student_data_after["solved_count"], 0)
        self.assertEqual(student_data_after["total_attempts"], 0)

        tasks_resp_after = self.client.get(f"/api/tasks/topic/info-8-final-archives?user_id={user_id}")
        self.assertFalse(any(t["is_solved"] for t in tasks_resp_after.json()["tasks"]))

    def test_13_grade_6_advanced_math_cabinets(self):
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Математика)",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "В"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 1. Topic: Coefficient of Expression (math-6-coefficient)
        t1_resp = self.client.get(f"/api/tasks/topic/math-6-coefficient?user_id={user_id}")
        self.assertEqual(t1_resp.status_code, 200)
        t1_tasks = t1_resp.json()["tasks"]
        self.assertEqual(len(t1_tasks), 20)
        sub1 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t1_tasks[0]["id"],
            "submitted_answer": "-5",
            "room_code": "math-6-coefficient"
        })
        self.assertTrue(sub1.json()["is_correct"])

        # 2. Topic: Opening Brackets Signs (math-6-brackets-signs)
        t2_resp = self.client.get(f"/api/tasks/topic/math-6-brackets-signs?user_id={user_id}")
        self.assertEqual(t2_resp.status_code, 200)
        t2_tasks = t2_resp.json()["tasks"]
        self.assertEqual(len(t2_tasks), 20)
        sub2 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t2_tasks[0]["id"],
            "submitted_answer": "---",
            "room_code": "math-6-brackets-signs"
        })
        self.assertTrue(sub2.json()["is_correct"])

        # 3. Topic: Combining Like Terms (math-6-combining-like-terms)
        t3_resp = self.client.get(f"/api/tasks/topic/math-6-combining-like-terms?user_id={user_id}")
        self.assertEqual(t3_resp.status_code, 200)
        t3_tasks = t3_resp.json()["tasks"]
        self.assertEqual(len(t3_tasks), 20)
        sub3 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t3_tasks[0]["id"],
            "submitted_answer": "-7a",
            "room_code": "math-6-combining-like-terms"
        })
        self.assertTrue(sub3.json()["is_correct"])

        # 4. Topic: Divisibility Rules (math-6-divisibility)
        t4_resp = self.client.get(f"/api/tasks/topic/math-6-divisibility?user_id={user_id}")
        self.assertEqual(t4_resp.status_code, 200)
        t4_tasks = t4_resp.json()["tasks"]
        self.assertEqual(len(t4_tasks), 20)
        sub4 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t4_tasks[0]["id"],
            "submitted_answer": "A, C",
            "room_code": "math-6-divisibility"
        })
        self.assertTrue(sub4.json()["is_correct"])

        # 5. Topic: Prime Factorization (math-6-prime-factorization)
        t5_resp = self.client.get(f"/api/tasks/topic/math-6-prime-factorization?user_id={user_id}")
        self.assertEqual(t5_resp.status_code, 200)
        t5_tasks = t5_resp.json()["tasks"]
        self.assertEqual(len(t5_tasks), 5)
        sub5 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t5_tasks[0]["id"],
            "submitted_answer": "2, 2, 2, 3, 3, 7",
            "room_code": "math-6-prime-factorization"
        })
        self.assertTrue(sub5.json()["is_correct"])

    def test_14_prime_factorization_incorrect_factor_monitoring(self):
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Петрик П'яточкин",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # Fetch prime factorization tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-prime-factorization?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        task_504 = tasks_resp.json()["tasks"][0]

        # 1. Student selects an incorrect prime factor (e.g. 5 for 504 or 5 for 63)
        err_msg = "Невірний множник: 5 для числа 63 (не ділиться націло)"
        err_sub = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_504["id"],
            "submitted_answer": err_msg,
            "room_code": "math-6-prime-factorization"
        })
        self.assertEqual(err_sub.status_code, 200)
        self.assertFalse(err_sub.json()["is_correct"])
        self.assertEqual(err_sub.json()["attempt_number"], 1)

        # 2. Check that teacher dashboard reflects the incorrect factor attempt immediately
        dash_resp = self.client.get("/api/teacher/rooms/math-6-prime-factorization/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["total_attempts"], 1)
        self.assertEqual(student_entry["solved_count"], 0)

        task_progress = next((tp for tp in student_entry["tasks_progress"] if tp["task_id"] == task_504["id"]), None)
        self.assertIsNotNone(task_progress)
        self.assertFalse(task_progress["is_solved"])
        self.assertEqual(task_progress["attempt_count"], 1)
        self.assertFalse(task_progress["last_is_correct"])
        self.assertEqual(task_progress["last_answer"], err_msg)
        self.assertEqual(len(task_progress["history"]), 1)
        self.assertEqual(task_progress["history"][0]["submitted_answer"], err_msg)
        self.assertFalse(task_progress["history"][0]["is_correct"])

        # 3. Student selects another factor violating order (e.g. 7 before 3)
        err_order_msg = "Невірний порядок: обрано множник 7 для числа 63 (найменший дільник: 3)"
        err_order_sub = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_504["id"],
            "submitted_answer": err_order_msg,
            "room_code": "math-6-prime-factorization"
        })
        self.assertEqual(err_order_sub.status_code, 200)
        self.assertFalse(err_order_sub.json()["is_correct"])
        self.assertEqual(err_order_sub.json()["attempt_number"], 2)

        # 4. Student now provides the correct full factorization
        correct_sub = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task_504["id"],
            "submitted_answer": "2, 2, 2, 3, 3, 7",
            "room_code": "math-6-prime-factorization"
        })
        self.assertEqual(correct_sub.status_code, 200)
        self.assertTrue(correct_sub.json()["is_correct"])
        self.assertEqual(correct_sub.json()["attempt_number"], 3)

        # 5. Teacher dashboard shows solved task with full attempt history
        dash_resp2 = self.client.get("/api/teacher/rooms/math-6-prime-factorization/dashboard")
        student_entry2 = next((s for s in dash_resp2.json()["students"] if s["user_id"] == user_id), None)
        self.assertEqual(student_entry2["solved_count"], 1)
        self.assertEqual(student_entry2["total_attempts"], 3)
        tp2 = next((tp for tp in student_entry2["tasks_progress"] if tp["task_id"] == task_504["id"]), None)
        self.assertTrue(tp2["is_solved"])
        self.assertEqual(len(tp2["history"]), 3)
        self.assertEqual(tp2["history"][0]["submitted_answer"], err_msg)
        self.assertEqual(tp2["history"][1]["submitted_answer"], err_order_msg)
        self.assertEqual(tp2["history"][2]["submitted_answer"], "2, 2, 2, 3, 3, 7")

    def test_15_math_6_control_work_flow(self):
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Оксана Коваленко",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # Fetch control work tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-control-1?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 17)

        # Task 1: Multichoice integers (10 options)
        t1 = tasks[0]
        self.assertEqual(t1["task_type"], "multichoice")
        sub1 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t1["id"],
            "submitted_answer": "A, C, D, F, H, J",
            "room_code": "math-6-control-1"
        })
        self.assertTrue(sub1.json()["is_correct"])

        # Tasks 2-4: Number line point placement (3 tasks: -4, 3, -6)
        t2, t3, t4 = tasks[1], tasks[2], tasks[3]
        for t, expected in [(t2, "-4"), (t3, "3"), (t4, "-6")]:
            self.assertEqual(t["task_type"], "number_line_point")
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": expected,
                "room_code": "math-6-control-1"
            })
            self.assertTrue(sub.json()["is_correct"])

        # Tasks 5-7: What is the coordinate of point (3 tasks: -5, 4, -2)
        t5, t6, t7 = tasks[4], tasks[5], tasks[6]
        for t, expected in [(t5, "-5"), (t6, "4"), (t7, "-2")]:
            self.assertEqual(t["task_type"], "number_line_read")
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": expected,
                "room_code": "math-6-control-1"
            })
            self.assertTrue(sub.json()["is_correct"])

        # Task 8: Midpoint of segment on number line (midpoint of -7 and 3 is -2)
        t8 = tasks[7]
        self.assertEqual(t8["task_type"], "number_line_midpoint")
        sub8 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t8["id"],
            "submitted_answer": "-2",
            "room_code": "math-6-control-1"
        })
        self.assertTrue(sub8.json()["is_correct"])

        # Tasks 9-16: 8 arithmetic tasks with integers (-10..10 / addition-subtraction -20..20, one modulo)
        arith_answers = ["-19", "7", "-13", "5", "-56", "54", "-9", "24"]
        for idx, expected in enumerate(arith_answers, start=8):
            t = tasks[idx]
            self.assertEqual(t["task_type"], "input_number")
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": expected,
                "room_code": "math-6-control-1"
            })
            self.assertTrue(sub.json()["is_correct"], f"Failed on arithmetic task {idx+1}: expected {expected}, got {sub.json()}")

        # Task 17: Rectangle on coordinate plane, perimeter and area
        t17 = tasks[16]
        self.assertEqual(t17["task_type"], "coordinate_plane_rect")
        sub17 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t17["id"],
            "submitted_answer": "P=20, S=24",
            "room_code": "math-6-control-1"
        })
        self.assertTrue(sub17.json()["is_correct"])

        # Verify teacher dashboard reflects 17 solved tasks for this student
        dash_resp = self.client.get("/api/teacher/rooms/math-6-control-1/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 17)
        self.assertEqual(student_entry["total_attempts"], 17)

    def test_16_math_6_control_work_2_flow(self):
        # 1. Verify Topic exists in Hierarchy API
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade6 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-6"), None)
        self.assertIsNotNone(grade6)
        math_subj = next((s for s in grade6["subjects"] if s["slug"] == "math"), None)
        self.assertIsNotNone(math_subj)
        topic = next((t for t in math_subj["topics"] if t["room_code"] == "math-6-control-2"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 23)

        # 2. Authenticate student
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Богдан Шевченко",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "Б"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 3. Fetch control work 2 tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-control-2?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 23)

        # 4. Tasks 1-20: Arithmetic with integers (verify correct and incorrect answers)
        arithmetic_expected = [
            "-18", "-5", "-11", "9", "-20", "7", "-11", "5", "-19", "17",
            "-7", "-20", "-42", "-40", "36", "56", "-4", "5", "-7", "-8"
        ]
        for i in range(20):
            t = tasks[i]
            expected = arithmetic_expected[i]
            # Verify incorrect answer is rejected
            wrong_sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": "999",
                "room_code": "math-6-control-2"
            })
            self.assertFalse(wrong_sub.json()["is_correct"], f"Task {i+1} incorrectly accepted '999'")

            # Verify correct answer is accepted
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": expected,
                "room_code": "math-6-control-2"
            })
            self.assertTrue(sub.json()["is_correct"], f"Task {i+1} failed for answer {expected}: {sub.json()}")

        # 5. Task 21: Equation with module |3x - 3| = 9 -> roots 4 and -2 (test order independence: "-2; 4")
        t21 = tasks[20]
        self.assertEqual(t21["task_order"], 21)
        wrong_sub21 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t21["id"],
            "submitted_answer": "4; 2",
            "room_code": "math-6-control-2"
        })
        self.assertFalse(wrong_sub21.json()["is_correct"])

        sub21 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t21["id"],
            "submitted_answer": "-2; 4",
            "room_code": "math-6-control-2"
        })
        self.assertTrue(sub21.json()["is_correct"])

        # 6. Task 22: Equation (x + 3) * (2x + 6) = 0 -> root -3
        t22 = tasks[21]
        self.assertEqual(t22["task_order"], 22)
        wrong_sub22 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t22["id"],
            "submitted_answer": "3",
            "room_code": "math-6-control-2"
        })
        self.assertFalse(wrong_sub22.json()["is_correct"])

        sub22 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t22["id"],
            "submitted_answer": "-3",
            "room_code": "math-6-control-2"
        })
        self.assertTrue(sub22.json()["is_correct"])

        # 7. Task 23: Practical problem -> -10
        t23 = tasks[22]
        self.assertEqual(t23["task_order"], 23)
        wrong_sub23 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t23["id"],
            "submitted_answer": "10",
            "room_code": "math-6-control-2"
        })
        self.assertFalse(wrong_sub23.json()["is_correct"])

        sub23 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": t23["id"],
            "submitted_answer": "-10",
            "room_code": "math-6-control-2"
        })
        self.assertTrue(sub23.json()["is_correct"])

        # 8. Check Teacher Dashboard
        dash_resp = self.client.get("/api/teacher/rooms/math-6-control-2/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 23)
        self.assertEqual(student_entry["total_attempts"], 46)

    def test_17_grade_9_text_processing_test_flow(self):
        """End-to-end test for Grade 9 Informatics: Comprehensive Test on Text Processing Systems (20 tasks)"""
        # 1. Check hierarchy contains Grade 9 Informatics topic with 20 tasks
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade9 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-9"), None)
        self.assertIsNotNone(grade9)
        info_subj = next((s for s in grade9["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(info_subj)
        topic = next((t for t in info_subj["topics"] if t["room_code"] == "info-9-text-processing-test"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 20)

        # 2. Authenticate Grade 9 student
        device_id = f"test-dev-9-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Анастасія Коваленко",
            "device_id": device_id,
            "grade_level": 9,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 3. Fetch topic tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/info-9-text-processing-test?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        data = tasks_resp.json()
        tasks = data["tasks"]
        self.assertEqual(len(tasks), 20)

        # Expected answers for all 20 tasks
        expected_answers = [
            # 1-4: Theme 1
            "A",
            "A, B, C, D, E",
            "A",
            "A, B, C, D",
            # 5-8: Theme 2
            "A, B, C, D, E",
            "A",
            "A",
            "A, B, C, D",
            # 9-11: Theme 3
            "A",
            "A, B, C",
            "A",
            # 12-14: Theme 4
            "A",
            "A",
            "A, B, C",
            # 15-17: Theme 5
            "A",
            "A",
            "A, B, C, D",
            # 18-20: Theme 6
            "A",
            "A, B, C, D, E",
            "A"
        ]

        # 4. Solve each task, verifying wrong submissions are rejected and correct ones accepted
        for i in range(20):
            t = tasks[i]
            correct_ans = expected_answers[i]

            # Submit wrong answer
            wrong_ans = "Z" if t["task_type"] == "choice" else "A, F"
            wrong_sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": wrong_ans,
                "room_code": "info-9-text-processing-test"
            })
            self.assertFalse(wrong_sub.json()["is_correct"], f"Task {i+1} incorrectly accepted '{wrong_ans}'")

            # Submit correct answer (for multichoice, test reverse order e.g. "E, D, C, B, A")
            submission_ans = correct_ans
            if t["task_type"] == "multichoice":
                items = [x.strip() for x in correct_ans.split(",")]
                submission_ans = ", ".join(reversed(items))

            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": submission_ans,
                "room_code": "info-9-text-processing-test"
            })
            self.assertTrue(sub.json()["is_correct"], f"Task {i+1} failed for correct answer '{submission_ans}': {sub.json()}")

        # 5. Verify teacher dashboard monitoring
        dash_resp = self.client.get("/api/teacher/rooms/info-9-text-processing-test/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 20)
        self.assertEqual(student_entry["total_attempts"], 40)

    def test_18_grade_8_coding_and_data_room(self):
        """End-to-end test for Grade 8 Informatics: Coding and Decoding, Data Coding, Information Units (12 tasks)"""
        # 1. Check hierarchy contains Grade 8 Informatics topic with 12 tasks
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade8 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-8"), None)
        self.assertIsNotNone(grade8)
        info_subj = next((s for s in grade8["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(info_subj)
        topic = next((t for t in info_subj["topics"] if t["room_code"] == "info-8-data-coding"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 12)

        # 2. Authenticate Grade 8 student
        device_id = f"test-dev-8-coding-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Максим Бондаренко",
            "device_id": device_id,
            "grade_level": 8,
            "class_letter": "Б"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 3. Fetch topic tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/info-8-data-coding?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        data = tasks_resp.json()
        tasks = data["tasks"]
        self.assertEqual(len(tasks), 12)

        expected_answers = [
            "B",          # Task 1 (choice)
            "A, C, D",    # Task 2 (multichoice)
            "C",          # Task 3 (choice)
            "A, B, C",    # Task 4 (multichoice)
            "B",          # Task 5 (choice)
            "A, B, D",    # Task 6 (multichoice)
            "C",          # Task 7 (choice)
            "B",          # Task 8 (choice)
            "C",          # Task 9 (choice)
            "A, B, D",    # Task 10 (multichoice)
            "B",          # Task 11 (choice)
            "B"           # Task 12 (choice)
        ]

        for i in range(12):
            t = tasks[i]
            correct_ans = expected_answers[i]

            # Submit wrong answer
            wrong_ans = "Z" if t["task_type"] == "choice" else "A, F"
            wrong_sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": wrong_ans,
                "room_code": "info-8-data-coding"
            })
            self.assertFalse(wrong_sub.json()["is_correct"], f"Task {i+1} incorrectly accepted '{wrong_ans}'")

            # Submit correct answer (permuting multichoice to test permutation robustness)
            submission_ans = correct_ans
            if t["task_type"] == "multichoice":
                items = [x.strip() for x in correct_ans.split(",")]
                submission_ans = ", ".join(reversed(items))

            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": submission_ans,
                "room_code": "info-8-data-coding"
            })
            self.assertTrue(sub.json()["is_correct"], f"Task {i+1} failed for correct answer '{submission_ans}': {sub.json()}")

        # 4. Check Teacher Dashboard
        dash_resp = self.client.get("/api/teacher/rooms/info-8-data-coding/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 12)
        self.assertEqual(student_entry["total_attempts"], 24)

    def test_19_gcd_lcm_topic_and_tasks(self):
        device_id = f"test-dev-gcd-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Оксана Ковальчук",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "Б"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 1. Fetch topic tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-gcd-lcm?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        data = tasks_resp.json()
        tasks = data["tasks"]
        self.assertEqual(len(tasks), 14)

        # Expected answers for all 14 tasks
        expected_answers = [
            "A, B, D",          # Task 1 (common divisors of 18 and 24)
            "A, B, E",          # Task 2 (common divisors of 30 and 45)
            "A, B, C, E",       # Task 3 (common divisors of 48 and 72)
            "A, B, C, E",       # Task 4 (common divisors of 24, 36 and 60)
            "A, B, D",          # Task 5 (multiples of 6)
            "A, C, D",          # Task 6 (multiples of 8)
            "A, B, D",          # Task 7 (multiples of 12)
            "A, B, D, E",       # Task 8 (multiples of 15)
            "A, B, D",          # Task 9 (mutually prime pairs: 14 & 15, 8 & 9, 21 & 25)
            "A, B, D",          # Task 10 (mutually prime pairs: 10 & 21, 16 & 27, 35 & 36)
            "2, 2, 2, 3",       # Task 11 (GCD(72, 96) prime factors)
            "18",               # Task 12 (GCD(36, 54, 72))
            "84",               # Task 13 (LCM(28, 42))
            "180"               # Task 14 (LCM(12, 15, 18))
        ]

        # 2. Test Task 11, 12, 13, 14 task types and factor error reporting
        for task_idx in [10, 11, 12, 13]:
            t = tasks[task_idx]
            self.assertEqual(t["task_type"], "prime_factorization", f"Task {task_idx+1} should have task_type prime_factorization")
            # Verify options contain numbers list
            opts = json.loads(t["options"]) if isinstance(t["options"], str) else t["options"]
            self.assertIn("numbers", opts)
            self.assertTrue(len(opts["numbers"]) >= 2)

        # Factor error reports for tasks 11, 12, 13, 14
        factor_errors = [
            (tasks[10], "Невірний множник: 5 для числа 72 (не ділиться націло)"),
            (tasks[11], "Невірний множник: 5 для числа 36 (не ділиться націло)"),
            (tasks[12], "Невірний множник: 5 для числа 28 (не ділиться націло)"),
            (tasks[13], "Невірний множник: 7 для числа 12 (не ділиться націло)")
        ]
        for t, err_msg in factor_errors:
            err_sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": err_msg,
                "room_code": "math-6-gcd-lcm"
            })
            self.assertEqual(err_sub.status_code, 200)
            self.assertFalse(err_sub.json()["is_correct"])

        # 3. Test submitting wrong and correct answers for all 14 tasks
        for i in range(14):
            t = tasks[i]
            correct_ans = expected_answers[i]

            # Submit wrong answer
            wrong_ans = "Z" if t["task_type"] == "choice" else "999"
            if t["task_type"] == "multichoice":
                wrong_ans = "X, Y"
            wrong_sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": wrong_ans,
                "room_code": "math-6-gcd-lcm"
            })
            self.assertFalse(wrong_sub.json()["is_correct"], f"Task {i+1} incorrectly accepted '{wrong_ans}'")

            # Submit correct answer (with permutation if multichoice)
            submission_ans = correct_ans
            if t["task_type"] == "multichoice":
                items = [x.strip() for x in correct_ans.split(",")]
                submission_ans = ", ".join(reversed(items))

            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": submission_ans,
                "room_code": "math-6-gcd-lcm"
            })
            self.assertTrue(sub.json()["is_correct"], f"Task {i+1} failed for correct answer '{submission_ans}': {sub.json()}")

        # 4. Check Teacher Dashboard updates
        dash_resp = self.client.get("/api/teacher/rooms/math-6-gcd-lcm/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 14)
        # 4 initial factor error attempts + 14 wrong attempts + 14 correct attempts = 32 attempts
        self.assertEqual(student_entry["total_attempts"], 32)

    def test_20_grade_9_software_and_os(self):
        """End-to-end test for Grade 9 Informatics: Software, Licensing, OS, Drivers, Installation, Accessibility (20 tasks)"""
        # 1. Check hierarchy contains Grade 9 Informatics topic with 20 tasks
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade9 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-9"), None)
        self.assertIsNotNone(grade9)
        info_subj = next((s for s in grade9["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(info_subj)
        topic = next((t for t in info_subj["topics"] if t["room_code"] == "info-9-software-and-os"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 20)

        # 2. Authenticate Grade 9 student
        device_id = f"test-dev-9-software-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Ярослав Шевченко",
            "device_id": device_id,
            "grade_level": 9,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # 3. Fetch topic tasks
        tasks_resp = self.client.get(f"/api/tasks/topic/info-9-software-and-os?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        data = tasks_resp.json()
        tasks = data["tasks"]
        self.assertEqual(len(tasks), 20)

        expected_answers = [
            # 1-3: Software classification
            "A",                # Task 1 (choice)
            "A, B, C",          # Task 2 (multichoice)
            "A",                # Task 3 (choice)
            # 4-7: Licensing
            "A",                # Task 4 (choice)
            "A",                # Task 5 (choice)
            "A, B, C, D",       # Task 6 (multichoice)
            "A",                # Task 7 (choice)
            # 8-11: OS & Compatibility
            "A, B, C, D",       # Task 8 (multichoice)
            "A",                # Task 9 (choice)
            "A",                # Task 10 (choice)
            "A",                # Task 11 (choice)
            # 12-14: Utilities & Drivers
            "A, B, C, D",       # Task 12 (multichoice)
            "A",                # Task 13 (choice)
            "A",                # Task 14 (choice)
            # 15-17: Installation & Uninstallation
            "A",                # Task 15 (choice)
            "A",                # Task 16 (choice)
            "A",                # Task 17 (choice)
            # 18-20: Digital Accessibility
            "A, B, C, D",       # Task 18 (multichoice)
            "A",                # Task 19 (choice)
            "A, B, C, D"        # Task 20 (multichoice)
        ]

        # 4. Solve each task, verifying wrong submissions are rejected and correct ones accepted
        for i in range(20):
            t = tasks[i]
            correct_ans = expected_answers[i]

            # Submit wrong answer
            wrong_ans = "Z" if t["task_type"] == "choice" else "A, F"
            wrong_sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": wrong_ans,
                "room_code": "info-9-software-and-os"
            })
            self.assertFalse(wrong_sub.json()["is_correct"], f"Task {i+1} incorrectly accepted '{wrong_ans}'")

            # Submit correct answer (permuting multichoice to test permutation robustness)
            submission_ans = correct_ans
            if t["task_type"] == "multichoice":
                items = [x.strip() for x in correct_ans.split(",")]
                submission_ans = ", ".join(reversed(items))

            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": submission_ans,
                "room_code": "info-9-software-and-os"
            })
            self.assertTrue(sub.json()["is_correct"], f"Task {i+1} failed for correct answer '{submission_ans}': {sub.json()}")

        # 5. Verify teacher dashboard monitoring
        dash_resp = self.client.get("/api/teacher/rooms/info-9-software-and-os/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 20)
        self.assertEqual(student_entry["total_attempts"], 40)

    def test_21_grade_6_fractions_cabinets_flow(self):
        """End-to-end test for all 4 new Grade 6 Fractions cabinets (85 tasks total)"""
        # 1. Authenticate Grade 6 student
        device_id = f"test-dev-6-fractions-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Оксана Бондар",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        # === Cabinet 1: math-6-fractions-sr1 (25 tasks) ===
        resp1 = self.client.get(f"/api/tasks/topic/math-6-fractions-sr1?user_id={user_id}")
        self.assertEqual(resp1.status_code, 200)
        tasks1 = resp1.json()["tasks"]
        self.assertEqual(len(tasks1), 25)

        answers_sr1 = [
            "1/5", "1/2", "1/7", "1/9", "1/4",   # 1-5 (negative power)
            "A", "B", "C", "A", "B",             # 6-10 (compare same denom)
            "A", "B", "A", "C", "B",             # 11-15 (compare same num)
            "A, C, E", "B, C, E", "A, C, E", "B, C, E", "A, B, E", # 16-20 (proper fractions)
            "A, C, D", "B, C, E", "A, C, D", "B, C, D", "A, B, D"  # 21-25 (improper fractions)
        ]
        for i, t in enumerate(tasks1):
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": answers_sr1[i],
                "room_code": "math-6-fractions-sr1"
            })
            self.assertTrue(sub.json()["is_correct"], f"Fractions SR1 Task {i+1} failed for {answers_sr1[i]}: {sub.json()}")

        # === Cabinet 2: math-6-fractions-sr2 (20 tasks) ===
        resp2 = self.client.get(f"/api/tasks/topic/math-6-fractions-sr2?user_id={user_id}")
        self.assertEqual(resp2.status_code, 200)
        tasks2 = resp2.json()["tasks"]
        self.assertEqual(len(tasks2), 20)

        answers_sr2 = [
            "A, C, D", "B, C, D", "A, B, D", "A, C, D", "A, B, D", # 1-5 (=1, =2, =3)
            "A, C, D", "A, B, C, E", "B, C, D", "A, B, C, E", "A, B, C", # 6-10 (=3, =4, =1, =2)
            "3 2/5", "2 3/4", "3 2/7", "3 1/6", "4 2/3",          # 11-15 (mixed fractions)
            "3 5/8", "3 4/9", "2 3/5", "3 7/10", "6 1/4"          # 16-20 (mixed fractions)
        ]
        for i, t in enumerate(tasks2):
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": answers_sr2[i],
                "room_code": "math-6-fractions-sr2"
            })
            self.assertTrue(sub.json()["is_correct"], f"Fractions SR2 Task {i+1} failed for {answers_sr2[i]}: {sub.json()}")

        # === Cabinet 3: math-6-fractions-sr3 (20 tasks) ===
        resp3 = self.client.get(f"/api/tasks/topic/math-6-fractions-sr3?user_id={user_id}")
        self.assertEqual(resp3.status_code, 200)
        tasks3 = resp3.json()["tasks"]
        self.assertEqual(len(tasks3), 20)

        answers_sr3 = [
            "0.7", "3.25", "0.019", "1.3", "0.83",                 # 1-5 (decimal convert)
            "5.07", "0.004", "12.345", "0.0009", "2.000017",      # 6-10 (decimal convert)
            "7/10", "2 3/10", "27/100", "1 9/100", "3/1000",      # 11-15 (decimal to fraction/mixed)
            "4 17/100", "81/1000", "5 7/1000", "9/10000", "7 1/10" # 16-20 (decimal to fraction/mixed)
        ]
        for i, t in enumerate(tasks3):
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": answers_sr3[i],
                "room_code": "math-6-fractions-sr3"
            })
            self.assertTrue(sub.json()["is_correct"], f"Fractions SR3 Task {i+1} failed for {answers_sr3[i]}: {sub.json()}")

        # === Cabinet 4: math-6-fractions-add-sub (20 tasks) ===
        resp4 = self.client.get(f"/api/tasks/topic/math-6-fractions-add-sub?user_id={user_id}")
        self.assertEqual(resp4.status_code, 200)
        tasks4 = resp4.json()["tasks"]
        self.assertEqual(len(tasks4), 20)

        answers_add_sub = [
            "5/7", "5/11", "1", "4/7", "1 4/8",
            "2", "6 2/7", "2 4/7", "6", "2 5/8",
            "6 3/9", "2 2/6", "8 2/11", "4 8/14", "4 4/15",
            "4 12/20", "8 3/13", "5", "6 4/16", "4 13/21"
        ]
        for i, t in enumerate(tasks4):
            sub = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": t["id"],
                "submitted_answer": answers_add_sub[i],
                "room_code": "math-6-fractions-add-sub"
            })
            self.assertTrue(sub.json()["is_correct"], f"Fractions Add/Sub Task {i+1} failed for {answers_add_sub[i]}: {sub.json()}")

        # Verify alternative equivalent mathematical formats (improper fraction / simplified fraction)
        alt_test_task5 = tasks4[4] # 5/8 + 7/8 = 1 4/8 or 12/8 or 1 1/2
        sub_alt5 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": alt_test_task5["id"],
            "submitted_answer": "12/8",
            "room_code": "math-6-fractions-add-sub"
        })
        self.assertTrue(sub_alt5.json()["is_correct"])

        alt_test_task8 = tasks4[7] # 4 2/7 - 1 5/7 = 2 4/7 or 18/7
        sub_alt8 = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": alt_test_task8["id"],
            "submitted_answer": "18/7",
            "room_code": "math-6-fractions-add-sub"
        })
        self.assertTrue(sub_alt8.json()["is_correct"])

        # Verify teacher dashboard for all 4 rooms
        for r_code, count in [
            ("math-6-fractions-sr1", 25),
            ("math-6-fractions-sr2", 20),
            ("math-6-fractions-sr3", 20),
            ("math-6-fractions-add-sub", 20)
        ]:
            dash_resp = self.client.get(f"/api/teacher/rooms/{r_code}/dashboard")
            self.assertEqual(dash_resp.status_code, 200)
            dash_data = dash_resp.json()
            student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
            self.assertIsNotNone(student_entry)
            self.assertEqual(student_entry["solved_count"], count)

    def test_22_informatics_9class_styles_and_structure_cabinet(self):
        # 1. Verify Hierarchy API has Grade 9 -> Informatics -> Styles & Structure topic
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade9 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-9"), None)
        self.assertIsNotNone(grade9)

        informatics = next((s for s in grade9["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-9-styles-and-structure"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 10)

        # 2. Verify static materials are served correctly
        for material in (
            "/static/materials/9class/styles/Praktychna_robota_9_Stili_struktura_Ukrainska_poeziia.docx",
            "/static/materials/9class/styles/Instruktsiia_uchnia_Word_2016_Stili.docx",
            "/static/materials/9class/styles/Instruktsiia_uchnia_Chromebook_Google_Docs_Stili.docx",
        ):
            resp = self.client.get(material)
            self.assertEqual(resp.status_code, 200, f"Failed to download material: {material}")
            self.assertGreater(len(resp.content), 0)

        # 3. Verify HTML Room page
        room_page = self.client.get("/room/info-9-styles-and-structure")
        self.assertEqual(room_page.status_code, 200)
        html = room_page.text
        self.assertIn("lab-9-styles-content", html)
        self.assertIn("Praktychna_robota_9_", html)
        self.assertIn("Instruktsiia_uchnia_Word_2016_Stili.docx", html)
        self.assertIn("Instruktsiia_uchnia_Chromebook_Google_Docs_Stili.docx", html)

        # 4. Verify JS handles topic room
        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("info-9-styles-and-structure", student_js)
        self.assertIn("lab9Styles", student_js)

        # 5. Verify Student can fetch and answer tasks
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 9 класу (Стилі)",
            "device_id": device_id,
            "grade_level": 9,
            "class_letter": "Б"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/info-9-styles-and-structure?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 10)

        expected_answers = ["A", "A", "A", "B", "A", "A", "C", "A", "B", "A"]
        for idx, task in enumerate(tasks):
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": expected_answers[idx],
                "room_code": "info-9-styles-and-structure"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"], f"Task {idx+1} failed with {expected_answers[idx]}")

        # Verify teacher dashboard reflects completed tasks
        dash_resp = self.client.get("/api/teacher/rooms/info-9-styles-and-structure/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 10)

    def test_23_informatics_8class_pc_hardware_cabinet(self):
        # 1. Verify Hierarchy API has Grade 8 -> Informatics -> PC Hardware topic
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade8 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-8"), None)
        self.assertIsNotNone(grade8)

        informatics = next((s for s in grade8["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-8-pc-hardware"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 20)
        self.assertIn("Сучасний персональний комп’ютер", topic["name"])

        # 2. Verify static materials (3 presentations) are served correctly
        for material in (
            "/static/materials/8class/proc/Informatyka_9_Suchasnyi_PK_Protsesor_Kharakterystyky_v2.pptx",
            "/static/materials/8class/proc/Informatyka_8_Pamiat_kompiutera_Vnutrishnia_pamiat.pptx",
            "/static/materials/8class/proc/Informatyka_8_Zovnishnia_pamiat.pptx",
        ):
            resp = self.client.get(material)
            self.assertEqual(resp.status_code, 200, f"Failed to download material: {material}")
            self.assertGreater(len(resp.content), 0)

        # 3. Verify HTML Room page
        room_page = self.client.get("/room/info-8-pc-hardware")
        self.assertEqual(room_page.status_code, 200)
        html = room_page.text
        self.assertIn("slide-deck-viewer", html)

        # 4. Verify JS handles topic room
        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("info-8-pc-hardware", student_js)
        self.assertIn("slidesData8Hardware", student_js)

        # 5. Verify Student can fetch and answer all 20 tasks
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (ПК і процесор)",
            "device_id": device_id,
            "grade_level": 8,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/info-8-pc-hardware?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 20)

        expected_answers = [
            "B",             # 1. Що таке ПК
            "A, B, C, D",    # 2. Складові системного блоку
            "B",             # 3. Материнська плата
            "B",             # 4. Що таке CPU
            "A, B, C",       # 5. Характеристики процесора
            "B",             # 6. Тактова частота
            "A",             # 7. Багатоядерність
            "B",             # 8. 64-розрядність
            "B",             # 9. Різниця RAM і накопичувачів
            "A, B, C, D",    # 10. Види внутрішньої пам'яті
            "A",             # 11. Втрата даних у RAM без живлення
            "B",             # 12. Кеш-пам'ять
            "B",             # 13. Регістри CPU
            "B",             # 14. UEFI / BIOS
            "A, B, C, D",    # 15. Зовнішня пам'ять
            "A",             # 16. HDD
            "A, B, C",       # 17. Переваги SSD
            "B",             # 18. Ієрархія швидкості пам'яті
            "A",             # 19. CD vs DVD vs Blu-ray
            "A"              # 20. Ланцюжок руху даних
        ]

        for idx, task in enumerate(tasks):
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": expected_answers[idx],
                "room_code": "info-8-pc-hardware"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"], f"Task {idx+1} failed with {expected_answers[idx]}: {sub_resp.json()}")

        # Verify teacher dashboard reflects completed tasks
        dash_resp = self.client.get("/api/teacher/rooms/info-8-pc-hardware/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 20)

    def test_24_math_6class_fractions_fundamental_property_cabinet(self):
        # 1. Verify Hierarchy API has Grade 6 -> Math -> Fractions Fundamental Property topic
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade6 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-6"), None)
        self.assertIsNotNone(grade6)

        math_subj = next((s for s in grade6["subjects"] if s["slug"] == "math"), None)
        self.assertIsNotNone(math_subj)
        topic = next((t for t in math_subj["topics"] if t["room_code"] == "math-6-fractions-prop"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 30)
        self.assertIn("Основна властивість дробу", topic["name"])

        # 2. Verify HTML Room page
        room_page = self.client.get("/room/math-6-fractions-prop")
        self.assertEqual(room_page.status_code, 200)

        # 3. Verify Student can fetch and answer all 30 tasks
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Основна властивість дробу)",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-fractions-prop?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 30)

        expected_answers = [
            # 1-10: Whole number as fraction
            "7",   # 1. 1 = ?/7
            "15",  # 2. 1 = 15/?
            "12",  # 3. 3 = ?/4
            "30",  # 4. 5 = ?/6
            "5",   # 5. 2 = 10/?
            "20",  # 6. 4 = ?/5
            "7",   # 7. 6 = 42/?
            "21",  # 8. 7 = ?/3
            "4",   # 9. 8 = 32/?
            "72",  # 10. 9 = ?/8
            # 11-20: Apply fundamental property (multiplication / division)
            "8",   # 11. 2/3 = ?/12
            "25",  # 12. 3/5 = 15/?
            "25",  # 13. 5/7 = ?/35
            "54",  # 14. 4/9 = 24/?
            "35",  # 15. 7/8 = ?/40
            "3",   # 16. 18/24 = ?/4
            "3",   # 17. 15/45 = 1/?
            "5",   # 18. 28/35 = 4/?
            "3",   # 19. 36/48 = ?/4
            "6",   # 20. 42/70 = ?/10
            # 21-30: Convert fraction to decimal (tested with dots and commas)
            "0.5",    # 21. 1/2
            "0.25",   # 22. 1/4
            "0,75",   # 23. 3/4 (comma test)
            "0.2",    # 24. 1/5
            "0,8",    # 25. 4/5 (comma test)
            "0.125",  # 26. 1/8
            "0.375",  # 27. 3/8
            "0.35",   # 28. 7/20
            "0,36",   # 29. 9/25 (comma test)
            "0.26"    # 30. 13/50
        ]

        for idx, task in enumerate(tasks):
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": expected_answers[idx],
                "room_code": "math-6-fractions-prop"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"], f"Task {idx+1} failed with {expected_answers[idx]}: {sub_resp.json()}")

        # 4. Verify teacher dashboard reflects completed tasks
        dash_resp = self.client.get("/api/teacher/rooms/math-6-fractions-prop/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 30)

    def test_25_informatics_8class_pc_investigation_cabinet(self):
        # 1. Verify the practical topic remains in the Grade 8 hierarchy
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade8 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-8"), None)
        self.assertIsNotNone(grade8)

        informatics = next((s for s in grade8["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-8-pc-investigation"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 1)
        self.assertIn("Процесор, внутрішня і зовнішня пам'ять", topic["name"])

        # 2. Verify the room remains accessible and the platform instructions are seeded
        room_page = self.client.get("/room/info-8-pc-investigation")
        self.assertEqual(room_page.status_code, 200)
        theory = Path("app/seed_data.py").read_text(encoding="utf-8")
        for section in ("### macOS (комп'ютер Mac)", "### Android (телефон)", "### iOS (iPhone)", "Диспетчер завдань", "msinfo32", "Технічний паспорт"):
            self.assertIn(section, theory)

        # 3. The old quiz has been replaced by one structured practical task
        tasks_resp = self.client.get("/api/tasks/topic/info-8-pc-investigation")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["task_order"], 1)
        self.assertEqual(tasks[0]["task_type"], "device_spec_report")
        self.assertIn("технічний паспорт", tasks[0]["question"].lower())

    def test_26_informatics_9class_hyperlinks_collaboration_cabinet(self):
        # 1. Verify Hierarchy API has Grade 9 -> Informatics -> Hyperlinks topic
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade9 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-9"), None)
        self.assertIsNotNone(grade9)

        informatics = next((s for s in grade9["subjects"] if s["slug"] == "informatics"), None)
        self.assertIsNotNone(informatics)
        topic = next((t for t in informatics["topics"] if t["room_code"] == "info-9-hyperlinks"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 1)
        self.assertIn("Гіперпосилання", topic["name"])
        self.assertFalse(topic["is_archived"])

        # 2. Verify static materials are available via HTTP
        doc_resp = self.client.get("/static/materials/9class/hyperlinks/Vykhidnyi_dokument_Ukrainska_poeziia.docx")
        self.assertEqual(doc_resp.status_code, 200)
        self.assertGreater(len(doc_resp.content), 1000)

        instr_docs = self.client.get("/static/materials/9class/hyperlinks/Instruktsiia_9_Google_Docs_tilky_meniu.docx")
        self.assertEqual(instr_docs.status_code, 200)
        self.assertGreater(len(instr_docs.content), 1000)

        # 3. Verify HTML Room page
        room_page = self.client.get("/room/info-9-hyperlinks")
        self.assertEqual(room_page.status_code, 200)

        # 4. Verify Student session and submitting Google Doc URL
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 9 класу (Гіперпосилання)",
            "device_id": device_id,
            "grade_level": 9,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/info-9-hyperlinks?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertEqual(task["task_type"], "google_doc_url")

        # Submit valid Google Docs share URL
        google_doc_link = "https://docs.google.com/document/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit?usp=sharing"
        sub_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task["id"],
            "submitted_answer": google_doc_link,
            "room_code": "info-9-hyperlinks"
        })
        self.assertEqual(sub_resp.status_code, 200)
        self.assertTrue(sub_resp.json()["is_correct"])

        # 5. Verify teacher dashboard has the student's submission
        dash_resp = self.client.get("/api/teacher/rooms/info-9-hyperlinks/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 1)

    def test_27_math_6class_fraction_reduction_cabinet(self):
        # 1. Verify Hierarchy API has Grade 6 -> Math -> Fraction reduction topic
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grade6 = next((g for g in hierarchy.json()["grades"] if g["slug"] == "grade-6"), None)
        self.assertIsNotNone(grade6)

        math_subj = next((s for s in grade6["subjects"] if s["slug"] == "math"), None)
        self.assertIsNotNone(math_subj)
        topic = next((t for t in math_subj["topics"] if t["room_code"] == "math-6-fraction-reduction"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 20)
        self.assertIn("Скорочення дробів", topic["name"])
        self.assertFalse(topic["is_archived"])

        # 2. Verify Student session & answers for all 20 tasks
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Скорочення дробів)",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "Б"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-fraction-reduction?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 20)

        # 1-10: Reduce fraction by any number (a/b)
        # 11-20: Reduce fraction by largest number (GCD + Fraction format)
        answers = [
            "2/3",  # 1. 4/6 -> 2/3
            "3/4",  # 2. 6/8 -> 3/4
            "2/3",  # 3. 10/15 -> 2/3
            "6/8",  # 4. 12/16 -> 6/8 or 3/4 (reduced by 2)
            "2/3",  # 5. 14/21 -> 2/3
            "3/4",  # 6. 15/20 -> 3/4
            "4/6",  # 7. 12/18 -> 4/6 or 6/9 or 2/3 (reduced by 3)
            "9/12", # 8. 18/24 -> 9/12 or 6/8 or 3/4 (reduced by 2)
            "10/15",# 9. 20/30 -> 10/15 or 4/6 or 2/3 (reduced by 2)
            "12/18",# 10. 24/36 -> 12/18 or 8/12 or 6/9 or 4/6 or 2/3
            # 11-20: Greatest reduction with GCD finding
            "12; 2/3",         # 11. 24/36 (GCD=12) -> 12; 2/3
            "2, 7; 2/3",       # 12. 28/42 (GCD=14, factors: 2, 7) -> 2, 7; 2/3
            "2*2*3; 3/4",      # 13. 36/48 (GCD=12, factors: 2, 2, 3) -> 2*2*3; 3/4
            "15; 3/4",         # 14. 45/60 (GCD=15) -> 15; 3/4
            "2, 2, 2, 3; 2/3", # 15. 48/72 (GCD=24) -> 2, 2, 2, 3; 2/3
            "18; 3/5",         # 16. 54/90 (GCD=18) -> 18; 3/5
            "14; 3/5",         # 17. 42/70 (GCD=14) -> 14; 3/5
            "12; 5/7",         # 18. 60/84 (GCD=12) -> 12; 5/7
            "2, 2, 3, 3; 2/3", # 19. 72/108 (GCD=36) -> 2, 2, 3, 3; 2/3
            "40; 2/3"          # 20. 80/120 (GCD=40) -> 40; 2/3
        ]

        # Test reporting an incorrect factor attempt for task 11 (factorization error)
        task11 = tasks[10]
        err_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task11["id"],
            "submitted_answer": "Невірний множник: 5 для числа 24 (не ділиться націло)",
            "room_code": "math-6-fraction-reduction"
        })
        self.assertEqual(err_resp.status_code, 200)
        self.assertFalse(err_resp.json()["is_correct"])

        # Test single fraction answer also matches
        sub_single_frac = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task11["id"],
            "submitted_answer": "2/3",
            "room_code": "math-6-fraction-reduction"
        })
        self.assertEqual(sub_single_frac.status_code, 200)
        self.assertTrue(sub_single_frac.json()["is_correct"])

        # Now submit all correct answers
        for idx, task in enumerate(tasks):
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": answers[idx],
                "room_code": "math-6-fraction-reduction"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"], f"Task {idx+1} failed with {answers[idx]}: {sub_resp.json()}")

        # 3. Verify teacher dashboard
        dash_resp = self.client.get("/api/teacher/rooms/math-6-fraction-reduction/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 20)

    def test_28_grade_filtering_and_archive_logic(self):
        # 1. Verify Hierarchy API returns is_archived correctly
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grades = hierarchy.json()["grades"]

        grade6 = next((g for g in grades if g["slug"] == "grade-6"), None)
        self.assertIsNotNone(grade6)
        math_subj = next((s for s in grade6["subjects"] if s["slug"] == "math"), None)
        self.assertIsNotNone(math_subj)

        # In Grade 6, topics with 'fraction' or 'дроб' must NOT be archived; others must be archived
        for t in math_subj["topics"]:
            is_fraction_topic = "fraction" in t["slug"] or "дроб" in t["name"].lower()
            if is_fraction_topic or t["slug"] == "math-6-joint-work":
                self.assertFalse(t["is_archived"], f"Topic {t['slug']} should NOT be archived")
            else:
                self.assertTrue(t["is_archived"], f"Topic {t['slug']} should BE archived")

        # In other grades (7, 8, 9), no topic should be archived
        for g in grades:
            if g["slug"] != "grade-6":
                for s in g["subjects"]:
                    for t in s["topics"]:
                        self.assertFalse(t["is_archived"], f"Topic {t['slug']} in {g['slug']} should NOT be archived")

        # 2. Verify select_hierarchy.html template has the grade filtering and archive UI
        hierarchy_html = Path("app/templates/select_hierarchy.html").read_text(encoding="utf-8")
        self.assertIn("grade-filter-bar", hierarchy_html)
        self.assertIn("renderGradeFilterTabs", hierarchy_html)
        self.assertIn("toggleArchiveSection", hierarchy_html)
        self.assertIn("Архівна тема", hierarchy_html)
        self.assertIn("Показати архівні завдання", hierarchy_html)

    def test_29_math_6_fraction_common_denominator_classroom(self):
        # 1. Verify Topic in Hierarchy
        hierarchy = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        grades = hierarchy.json()["grades"]
        grade6 = next((g for g in grades if g["slug"] == "grade-6"), None)
        self.assertIsNotNone(grade6)
        math_subj = next((s for s in grade6["subjects"] if s["slug"] == "math"), None)
        self.assertIsNotNone(math_subj)

        topic = next((t for t in math_subj["topics"] if t["room_code"] == "math-6-fraction-common-denom"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 10)
        self.assertFalse(topic["is_archived"])

        # 2. Verify Student session & tasks
        device_id = f"test-dev-{uuid.uuid4()}"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Зведення дробів)",
            "device_id": device_id,
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-fraction-common-denom?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 10)

        # 3. Test wrong factor report for task 1 (12 vs 5 error)
        task1 = tasks[0]
        err_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task1["id"],
            "submitted_answer": "Невірний множник: 5 для числа 4 (не ділиться націло)",
            "room_code": "math-6-fraction-common-denom"
        })
        self.assertEqual(err_resp.status_code, 200)
        self.assertFalse(err_resp.json()["is_correct"])

        # 4. Test wrong sign or wrong multipliers
        bad_sign_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task1["id"],
            "submitted_answer": "12; 3; 2; <",  # wrong sign (< instead of >)
            "room_code": "math-6-fraction-common-denom"
        })
        self.assertEqual(bad_sign_resp.status_code, 200)
        self.assertFalse(bad_sign_resp.json()["is_correct"])

        bad_mult_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task1["id"],
            "submitted_answer": "12; 2; 3; >",  # swapped multipliers
            "room_code": "math-6-fraction-common-denom"
        })
        self.assertEqual(bad_mult_resp.status_code, 200)
        self.assertFalse(bad_mult_resp.json()["is_correct"])

        # 5. Solve all 10 tasks with various valid formats (semicolon numbers, factor list, structured)
        answers = [
            "12; 3; 2; >",                                                              # 1. 1/4 vs 1/6 (LCM=12, *3 vs *2) -> 3/12 > 2/12
            "2, 5; 2; 1; >",                                                            # 2. 2/5 vs 3/10 (LCM factors: 2, 5, *2 vs *1) -> 4/10 > 3/10
            "2*2*2*3; 3; 2; <",                                                         # 3. 3/8 vs 5/12 (LCM=24, *3 vs *2) -> 9/24 < 10/24
            "НСК: 36 (2, 2, 3, 3) | Дріб 1: *3 -> 15/36 | Дріб 2: *2 -> 14/36 | Знак: >", # 4. 5/12 vs 7/18 (LCM=36, *3 vs *2) -> 15/36 > 14/36
            "60; 4; 3; <",                                                              # 5. 4/15 vs 7/20 (LCM=60, *4 vs *3) -> 16/60 < 21/60
            "42; 3; 2; <",                                                              # 6. 5/14 vs 8/21 (LCM=42, *3 vs *2) -> 15/42 < 16/42
            "48; 3; 2; <",                                                              # 7. 7/16 vs 11/24 (LCM=48, *3 vs *2) -> 21/48 < 22/48
            "72; 4; 3; <",                                                              # 8. 5/18 vs 7/24 (LCM=72, *4 vs *3) -> 20/72 < 21/72
            "60; 3; 2; >",                                                              # 9. 9/20 vs 13/30 (LCM=60, *3 vs *2) -> 27/60 > 26/60
            "72; 3; 2; <"                                                               # 10. 11/24 vs 17/36 (LCM=72, *3 vs *2) -> 33/72 < 34/72
        ]

        for idx, task in enumerate(tasks):
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": answers[idx],
                "room_code": "math-6-fraction-common-denom"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"], f"Task {idx+1} failed with {answers[idx]}: {sub_resp.json()}")

        # 6. Verify teacher dashboard
        dash_resp = self.client.get("/api/teacher/rooms/math-6-fraction-common-denom/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        dash_data = dash_resp.json()
        student_entry = next((s for s in dash_data["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student_entry)
        self.assertEqual(student_entry["solved_count"], 10)
        self.assertEqual(student_entry["total_tasks"], 10)

    def test_30_math_6_fraction_add_sub_classroom(self):
        hierarchy_resp = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy_resp.status_code, 200)
        grade6 = next(g for g in hierarchy_resp.json()["grades"] if g["slug"] == "grade-6")
        math_subj = next(s for s in grade6["subjects"] if s["slug"] == "math")
        topic = next((t for t in math_subj["topics"] if t["room_code"] == "math-6-fraction-add-sub"), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 10)
        self.assertFalse(topic["is_archived"])

        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Додавання дробів)",
            "device_id": f"test-dev-{uuid.uuid4()}",
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/math-6-fraction-add-sub?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 10)
        self.assertTrue(all(task["task_type"] == "fraction_add_sub_steps" for task in tasks))

        task4 = tasks[3]
        for answer in (
            "2 2 3; 3; 2; 1 7/12",
            "2, 2, 3; 3; 2; 1 7/12"
        ):
            factor_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task4["id"],
                "submitted_answer": answer,
                "room_code": "math-6-fraction-add-sub"
            })
            self.assertEqual(factor_resp.status_code, 200)
            self.assertTrue(factor_resp.json()["is_correct"], f"Answer failed: {answer}")

        improper_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task4["id"],
            "submitted_answer": "12; 3; 2; 19/12",
            "room_code": "math-6-fraction-add-sub"
        })
        self.assertEqual(improper_resp.status_code, 200)
        self.assertFalse(improper_resp.json()["is_correct"])

        standalone_improper_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task4["id"],
            "submitted_answer": "19/12",
            "room_code": "math-6-fraction-add-sub"
        })
        self.assertEqual(standalone_improper_resp.status_code, 200)
        self.assertFalse(standalone_improper_resp.json()["is_correct"])

        task1 = tasks[0]
        factor_error = "Невірний множник: 5 для числа 4 (не ділиться націло)"
        err_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task1["id"],
            "submitted_answer": factor_error,
            "room_code": "math-6-fraction-add-sub"
        })
        self.assertEqual(err_resp.status_code, 200)
        self.assertFalse(err_resp.json()["is_correct"])

        for bad_answer in ("12; 2; 3; 5/12", "12; 3; 2; 7/12"):
            bad_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task1["id"],
                "submitted_answer": bad_answer,
                "room_code": "math-6-fraction-add-sub"
            })
            self.assertEqual(bad_resp.status_code, 200)
            self.assertFalse(bad_resp.json()["is_correct"])

        answers = [
            "12; 3; 2; 5/12",
            "2, 2, 2, 3; 2; 3; 7/24",
            "12; 2; 1; 3/12",
            "12; 3; 2; 1 7/12",
            "30; 3; 2; 17/30",
            "24; 4; 3; 1 17/24",
            "30; 2; 3; 7/30",
            "36; 3; 2; 1 7/36",
            "72; 3; 2; 23/72",
            "10; 1; 2; 1 1/2"
        ]
        for idx, task in enumerate(tasks):
            sub_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": answers[idx],
                "room_code": "math-6-fraction-add-sub"
            })
            self.assertEqual(sub_resp.status_code, 200)
            self.assertTrue(sub_resp.json()["is_correct"], f"Task {idx + 1} failed: {sub_resp.json()}")

        dash_resp = self.client.get("/api/teacher/rooms/math-6-fraction-add-sub/dashboard")
        self.assertEqual(dash_resp.status_code, 200)
        student = next((s for s in dash_resp.json()["students"] if s["user_id"] == user_id), None)
        self.assertIsNotNone(student)
        self.assertEqual(student["solved_count"], 10)
        self.assertEqual(student["total_tasks"], 10)
        task1_progress = next(tp for tp in student["tasks_progress"] if tp["task_order"] == 1)
        history_answers = [attempt["submitted_answer"] for attempt in task1_progress["history"]]
        self.assertIn(factor_error, history_answers)
        self.assertIn(answers[0], history_answers)

    def test_31_info_8_device_report_create_update_and_validation(self):
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Технічний паспорт)",
            "device_id": f"test-dev-{uuid.uuid4()}",
            "grade_level": 8,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        room_page = self.client.get("/room/info-8-pc-investigation")
        self.assertEqual(room_page.status_code, 200)
        self.assertIn('id="device-spec-workspace"', room_page.text)

        report_url = f"/api/device-reports/info-8-pc-investigation/{user_id}"
        initial_resp = self.client.get(report_url)
        self.assertEqual(initial_resp.status_code, 200)
        self.assertIsNone(initial_resp.json()["report"])

        computer_report = {
            "device_type": "computer",
            "cpu_model": "Intel Core i5-12400",
            "cpu_cores": 6,
            "cpu_frequency_ghz": 2.5,
            "cpu_bitness": 64,
            "ram_model": "DDR4",
            "ram_capacity_gb": 16,
            "storage_type": "NVMe SSD",
            "storage_capacity_gb": 512
        }
        create_resp = self.client.put(report_url, json=computer_report)
        self.assertEqual(create_resp.status_code, 200, create_resp.text)
        created_report = create_resp.json()["report"]
        self.assertEqual(created_report["device_type"], "computer")
        self.assertIsNone(created_report["phone_platform"])
        self.assertIsNone(created_report["phone_model"])
        report_id = created_report["id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/info-8-pc-investigation?user_id={user_id}")
        self.assertTrue(tasks_resp.json()["tasks"][0]["is_solved"])

        updated_computer_report = {**computer_report, "cpu_model": "AMD Ryzen 5 5600X", "ram_capacity_gb": 32}
        update_resp = self.client.put(report_url, json=updated_computer_report)
        self.assertEqual(update_resp.status_code, 200, update_resp.text)
        self.assertEqual(update_resp.json()["report"]["id"], report_id)
        self.assertEqual(update_resp.json()["report"]["cpu_model"], "AMD Ryzen 5 5600X")
        self.assertEqual(update_resp.json()["report"]["ram_capacity_gb"], 32)

        invalid_phone = {
            **computer_report,
            "device_type": "phone",
            "phone_platform": "android",
            "phone_model": "   "
        }
        invalid_resp = self.client.put(report_url, json=invalid_phone)
        self.assertEqual(invalid_resp.status_code, 422)
        invalid_bitness = {**computer_report, "cpu_bitness": 128}
        self.assertEqual(self.client.put(report_url, json=invalid_bitness).status_code, 422)
        invalid_capacity = {**computer_report, "ram_capacity_gb": 0}
        self.assertEqual(self.client.put(report_url, json=invalid_capacity).status_code, 422)

        phone_report = {
            "device_type": "phone",
            "phone_platform": "android",
            "phone_model": "Google Pixel 8",
            "cpu_model": "Google Tensor G3",
            "cpu_cores": 9,
            "cpu_frequency_ghz": 2.9,
            "cpu_bitness": 64,
            "ram_model": "LPDDR5X",
            "ram_capacity_gb": 8,
            "storage_type": "UFS 3.1",
            "storage_capacity_gb": 128
        }
        phone_resp = self.client.put(report_url, json=phone_report)
        self.assertEqual(phone_resp.status_code, 200, phone_resp.text)
        self.assertEqual(phone_resp.json()["report"]["id"], report_id)
        self.assertEqual(phone_resp.json()["report"]["phone_platform"], "android")
        self.assertEqual(phone_resp.json()["report"]["phone_model"], "Google Pixel 8")

        restored_resp = self.client.get(report_url)
        self.assertEqual(restored_resp.status_code, 200)
        self.assertEqual(restored_resp.json()["report"]["device_type"], "phone")
        self.assertEqual(restored_resp.json()["report"]["cpu_model"], "Google Tensor G3")

    def test_32_phone_specs_verification_api_and_history(self):
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Перевірка телефона)",
            "device_id": f"test-dev-{uuid.uuid4()}",
            "grade_level": 8,
            "class_letter": "Б"
        })
        user_id = auth_resp.json()["user_id"]
        report_url = f"/api/device-reports/info-8-pc-investigation/{user_id}"
        report = {
            "device_type": "phone",
            "phone_platform": "android",
            "phone_model": "Samsung Galaxy A54 5G",
            "cpu_model": "Exynos 1380",
            "cpu_cores": 8,
            "cpu_frequency_ghz": 2.4,
            "cpu_bitness": 64,
            "ram_model": "LPDDR4X",
            "ram_capacity_gb": 8,
            "storage_type": "UFS 2.2",
            "storage_capacity_gb": 128
        }
        save_resp = self.client.put(report_url, json=report)
        self.assertEqual(save_resp.status_code, 200, save_resp.text)
        report_id = save_resp.json()["report"]["id"]

        teacher_list = self.client.get("/api/teacher/rooms/info-8-pc-investigation/device-reports")
        self.assertEqual(teacher_list.status_code, 200)
        current_report = next(report for report in teacher_list.json()["reports"] if report["id"] == report_id)
        self.assertEqual(current_report["verification_history"], [])
        teacher_page = self.client.get("/teacher/room/info-8-pc-investigation")
        self.assertEqual(teacher_page.status_code, 200)
        self.assertIn('id="device-reports-section"', teacher_page.text)
        self.assertIn("teacher.js?v=20261118_1", teacher_page.text)

        reference = {
            "canonical_model": "Samsung Galaxy A54 5G",
            "model_confidence": "high",
            "cpu_model_options": ["Exynos 1380"],
            "cpu_cores_options": [8],
            "cpu_frequency_ghz_options": [2.4, 2.0],
            "cpu_bitness_options": [64],
            "ram_model_options": ["LPDDR4X"],
            "ram_capacity_gb_options": [6, 8],
            "storage_type_options": ["UFS 2.2"],
            "storage_capacity_gb_options": [128, 256],
            "notes": "На ринку доступні варіанти RAM і сховища."
        }
        provider_response = {
            "answer": json.dumps(reference),
            "results": [{"title": "Samsung specifications", "url": "https://www.samsung.com/phones/galaxy-a54/specs/"}],
        }
        with patch("app.services.phone_specs.PhoneSpecsService._request_reference", new_callable=AsyncMock, return_value=provider_response):
            verify_resp = self.client.post(f"/api/teacher/device-reports/{report_id}/verify-phone")
        self.assertEqual(verify_resp.status_code, 200, verify_resp.text)
        verification = verify_resp.json()["verification"]
        self.assertEqual(verification["status"], "completed")
        self.assertEqual(verification["provider"], "tavily-search")
        self.assertEqual(len(verification["comparison"]), 8)
        self.assertTrue(all(item["status"] == "збігається" for item in verification["comparison"]))
        self.assertEqual(verification["sources"][0]["url"], "https://www.samsung.com/phones/galaxy-a54/specs/")

        with patch("app.services.phone_specs.config.TAVILY_API_KEY", ""):
            missing_key_resp = self.client.post(f"/api/teacher/device-reports/{report_id}/verify-phone")
        self.assertEqual(missing_key_resp.status_code, 200, missing_key_resp.text)
        self.assertEqual(missing_key_resp.json()["verification"]["status"], "missing_api_key")

        with patch("app.services.phone_specs.PhoneSpecsService._request_reference", new_callable=AsyncMock, side_effect=PhoneSpecsError("timeout", "Час очікування вичерпано")):
            timeout_resp = self.client.post(f"/api/teacher/device-reports/{report_id}/verify-phone")
        self.assertEqual(timeout_resp.status_code, 200, timeout_resp.text)
        self.assertEqual(timeout_resp.json()["verification"]["status"], "timeout")

        final_list = self.client.get("/api/teacher/rooms/info-8-pc-investigation/device-reports")
        current_report = next(report for report in final_list.json()["reports"] if report["id"] == report_id)
        history = current_report["verification_history"]
        self.assertEqual(len(history), 3)
        self.assertEqual(history[0]["status"], "timeout")
        self.assertEqual(history[1]["status"], "missing_api_key")
        self.assertEqual(history[2]["status"], "completed")

    def test_33_phone_specs_variants_ambiguity_and_incomplete_sources(self):
        service = PhoneSpecsService()
        report = {
            "device_type": "phone",
            "phone_platform": "android",
            "phone_model": "Samsung Galaxy A54 5G",
            "cpu_model": "Exynos 1380",
            "cpu_cores": 12,
            "cpu_frequency_ghz": 2.4,
            "cpu_bitness": 64,
            "ram_model": "LPDDR4X",
            "ram_capacity_gb": 8,
            "storage_type": "UFS 2.2",
            "storage_capacity_gb": 128
        }
        reference = {
            "canonical_model": "Samsung Galaxy A54 5G",
            "model_confidence": "high",
            "cpu_model_options": ["Exynos 1380"],
            "cpu_cores_options": [8],
            "cpu_frequency_ghz_options": [2.4],
            "cpu_bitness_options": [64],
            "ram_model_options": ["LPDDR4X"],
            "ram_capacity_gb_options": [6, 8],
            "storage_type_options": ["UFS 2.2"],
            "storage_capacity_gb_options": [128, 256],
            "notes": "Залежно від конфігурації доступно декілька варіантів."
        }
        source = {"title": "Офіційні характеристики", "url": "https://example.com/specs"}
        result = asyncio.run(service.verify_phone(report, provider=AsyncMock(return_value={
            "answer": json.dumps(reference), "results": [source]
        })))
        self.assertEqual(result.status, "completed")
        statuses = {item["field"]: item["status"] for item in result.comparison}
        self.assertEqual(statuses["cpu_cores"], "розбіжність")
        self.assertEqual(statuses["ram_capacity_gb"], "збігається")
        self.assertEqual(statuses["storage_capacity_gb"], "збігається")

        no_sources = asyncio.run(service.verify_phone(report, provider=AsyncMock(return_value={
            "answer": json.dumps(reference), "results": []
        })))
        self.assertEqual(no_sources.status, "incomplete_sources")
        self.assertTrue(all(item["status"] == "не вдалося перевірити" for item in no_sources.comparison))

        ambiguous_reference = {**reference, "canonical_model": "Невідома модель", "model_confidence": "low"}
        ambiguous = asyncio.run(service.verify_phone(report, provider=AsyncMock(return_value={
            "answer": json.dumps(ambiguous_reference), "results": [source]
        })))
        self.assertEqual(ambiguous.status, "ambiguous_model")
        self.assertTrue(all(item["status"] == "не вдалося перевірити" for item in ambiguous.comparison))

        narrative = asyncio.run(service.verify_phone(report, provider=AsyncMock(return_value={
            "answer": (
                "Samsung Galaxy A54 5G uses the Exynos 1380 octa-core 64-bit processor with a maximum "
                "frequency of 2.4 GHz. It has 6 GB or 8 GB LPDDR4X RAM and 128 GB or 256 GB UFS 2.2 storage."
            ),
            "results": [{
                **source,
                "content": "Galaxy A54 5G specifications: Exynos 1380; 8-core CPU; 6/8 GB RAM; 128/256 GB storage."
            }],
        })))
        self.assertEqual(narrative.status, "completed")
        self.assertEqual(narrative.reference_specs["cpu_model_options"], ["Exynos 1380"])
        self.assertEqual(narrative.reference_specs["cpu_cores_options"], [8])
        self.assertEqual(narrative.reference_specs["ram_capacity_gb_options"], [6.0, 8.0])
        self.assertEqual(narrative.reference_specs["storage_capacity_gb_options"], [128.0, 256.0])

        partial_json = asyncio.run(service.verify_phone(report, provider=AsyncMock(return_value={
            "answer": json.dumps({
                "canonical_model": "Samsung Galaxy A54 5G",
                "model_confidence": "HIGH",
                "cpu_model_options": "Exynos 1380",
                "cpu_cores_options": "8 cores",
                "cpu_frequency_ghz_options": "2.4 GHz",
                "cpu_bitness_options": 64,
                "ram_model_options": "LPDDR4X",
                "ram_capacity_gb_options": "6 or 8 GB",
                "storage_capacity_gb_options": [128, 256],
                "unexpected_provider_field": True,
            }),
            "results": [source],
        })))
        self.assertEqual(partial_json.status, "completed")
        self.assertEqual(partial_json.reference_specs["cpu_cores_options"], [8])
        self.assertEqual(partial_json.reference_specs["ram_capacity_gb_options"], [6.0, 8.0])
        self.assertEqual(partial_json.reference_specs["storage_type_options"], [])

        with self.assertRaises(PhoneSpecsError) as invalid_response:
            asyncio.run(service.verify_phone(report, provider=AsyncMock(return_value={"answer": "not-json"})))
        self.assertEqual(invalid_response.exception.code, "invalid_response")

    def test_34_phone_specs_http_timeout_is_controlled(self):
        captured = {}

        class TavilyResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"answer": "{}", "results": []}

        class TavilyClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return False

            async def post(self, url, headers, json):
                captured.update({"url": url, "headers": headers, "json": json})
                return TavilyResponse()

        class TimeoutClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_value, traceback):
                return False

            async def post(self, *args, **kwargs):
                raise httpx.TimeoutException("timed out")

        service = PhoneSpecsService()
        with patch("app.services.phone_specs.config.TAVILY_API_KEY", "tvly-test-key"), \
                patch("app.services.phone_specs.httpx.AsyncClient", return_value=TavilyClient()):
            response = asyncio.run(service._request_reference("android", "Samsung Galaxy A54 5G"))
        self.assertEqual(response, {"answer": "{}", "results": []})
        self.assertEqual(captured["url"], "https://api.tavily.com/search")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer tvly-test-key")
        self.assertEqual(captured["json"]["include_answer"], "advanced")
        self.assertIn("Samsung Galaxy A54 5G", captured["json"]["query"])

        with patch("app.services.phone_specs.config.TAVILY_API_KEY", "tvly-test-key"), \
                patch("app.services.phone_specs.httpx.AsyncClient", return_value=TimeoutClient()):
            with self.assertRaises(PhoneSpecsError) as timeout:
                asyncio.run(service._request_reference("android", "Samsung Galaxy A54 5G"))
        self.assertEqual(timeout.exception.code, "timeout")

    def test_35_coordinate_plane_and_preschool_math_cabinets(self):
        hierarchy_resp = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy_resp.status_code, 200)
        grades = hierarchy_resp.json()["grades"]
        grade0 = next((grade for grade in grades if grade["slug"] == "grade-0"), None)
        grade6 = next((grade for grade in grades if grade["slug"] == "grade-6"), None)
        self.assertIsNotNone(grade0)
        self.assertIsNotNone(grade6)
        math0 = next(subject for subject in grade0["subjects"] if subject["slug"] == "math")
        math6 = next(subject for subject in grade6["subjects"] if subject["slug"] == "math")
        addition_topic = next(topic for topic in math0["topics"] if topic["room_code"] == "math-0-addition-to-10")
        subtraction_topic = next(topic for topic in math0["topics"] if topic["room_code"] == "math-0-subtraction-to-10")
        coordinate_topic = next(topic for topic in math6["topics"] if topic["room_code"] == "math-6-coordinate-plane")
        self.assertEqual(addition_topic["tasks_count"], 20)
        self.assertEqual(subtraction_topic["tasks_count"], 20)
        self.assertFalse(addition_topic["is_archived"])
        self.assertFalse(subtraction_topic["is_archived"])
        self.assertEqual(coordinate_topic["tasks_count"], 20)
        self.assertTrue(coordinate_topic["is_archived"])

        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Тестовий учень координатної площини й 0 класу",
            "device_id": f"test-dev-{uuid.uuid4()}",
            "grade_level": 0,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200, auth_resp.text)
        user_id = auth_resp.json()["user_id"]

        coordinate_page = self.client.get("/room/math-6-coordinate-plane")
        self.assertEqual(coordinate_page.status_code, 200)
        self.assertIn('id="coordinate-plane-point-badge"', coordinate_page.text)
        self.assertIn("20261124_1", coordinate_page.text)

        db = SessionLocal()
        try:
            coordinate_db_topic = db.query(Topic).filter_by(room_code="math-6-coordinate-plane").first()
            coordinate_tasks = db.query(Task).filter_by(topic_id=coordinate_db_topic.id).order_by(Task.task_order).all()
            self.assertEqual([task.task_type for task in coordinate_tasks[:10]], ["coordinate_plane_read"] * 10)
            self.assertEqual([task.task_type for task in coordinate_tasks[10:]], ["coordinate_plane_point"] * 10)
            for task in coordinate_tasks:
                point = json.loads(task.options_json)["point"]
                self.assertGreaterEqual(point["x"], -6)
                self.assertLessEqual(point["x"], 6)
                self.assertGreaterEqual(point["y"], -5)
                self.assertLessEqual(point["y"], 5)

            first_coordinate = coordinate_tasks[0]
            wrong_resp = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": first_coordinate.id,
                "submitted_answer": "0;0",
                "room_code": "math-6-coordinate-plane"
            })
            self.assertEqual(wrong_resp.status_code, 200)
            self.assertFalse(wrong_resp.json()["is_correct"])
            for task in coordinate_tasks:
                correct_resp = self.client.post("/api/tasks/submit", json={
                    "user_id": user_id,
                    "task_id": task.id,
                    "submitted_answer": task.correct_answer,
                    "room_code": "math-6-coordinate-plane"
                })
                self.assertEqual(correct_resp.status_code, 200)
                self.assertTrue(correct_resp.json()["is_correct"], f"Coordinate task {task.task_order}: {correct_resp.json()}")

            for room_code, operator in (
                ("math-0-addition-to-10", "+"),
                ("math-0-subtraction-to-10", "-")
            ):
                topic = db.query(Topic).filter_by(room_code=room_code).first()
                tasks = db.query(Task).filter_by(topic_id=topic.id).order_by(Task.task_order).all()
                self.assertEqual(len(tasks), 20)
                for task in tasks:
                    match = re.fullmatch(r"Обчисли: (\d+) ([+-]) (\d+) = \?", task.question)
                    self.assertIsNotNone(match, task.question)
                    first, task_operator, second = int(match.group(1)), match.group(2), int(match.group(3))
                    self.assertEqual(task_operator, operator)
                    if operator == "+":
                        self.assertLessEqual(first + second, 10)
                        expected = first + second
                    else:
                        self.assertLessEqual(first, 10)
                        self.assertLessEqual(second, 10)
                        self.assertGreaterEqual(first - second, 0)
                        expected = first - second
                    self.assertEqual(task.task_type, "input_number")
                    self.assertEqual(task.correct_answer, str(expected))
                    answer_resp = self.client.post("/api/tasks/submit", json={
                        "user_id": user_id,
                        "task_id": task.id,
                        "submitted_answer": task.correct_answer,
                        "room_code": room_code
                    })
                    self.assertEqual(answer_resp.status_code, 200)
                    self.assertTrue(answer_resp.json()["is_correct"], f"{room_code} task {task.task_order}: {answer_resp.json()}")
        finally:
            db.close()

        for room_code in ("math-6-coordinate-plane", "math-0-addition-to-10", "math-0-subtraction-to-10"):
            dash_resp = self.client.get(f"/api/teacher/rooms/{room_code}/dashboard")
            self.assertEqual(dash_resp.status_code, 200)
            student = next((entry for entry in dash_resp.json()["students"] if entry["user_id"] == user_id), None)
            self.assertIsNotNone(student)
            self.assertEqual(student["solved_count"], 20)
            self.assertEqual(student["total_tasks"], 20)

    def test_36_info_8_output_devices_monitor_comparison_table(self):
        hierarchy_resp = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy_resp.status_code, 200)
        grade8 = next(grade for grade in hierarchy_resp.json()["grades"] if grade["slug"] == "grade-8")
        informatics = next(subject for subject in grade8["subjects"] if subject["slug"] == "informatics")
        topic = next((topic for topic in informatics["topics"] if topic["room_code"] == "info-8-output-devices"), None)
        self.assertIsNotNone(topic)
        self.assertFalse(topic["is_archived"])
        self.assertEqual(topic["tasks_count"], 1)

        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Пристрої виведення)",
            "device_id": f"test-output-monitor-{uuid.uuid4()}",
            "grade_level": 8,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        room_resp = self.client.get("/room/info-8-output-devices")
        self.assertEqual(room_resp.status_code, 200)
        self.assertIn('id="monitor-comparison-container"', room_resp.text)
        self.assertEqual(room_resp.text.count('data-monitor-field="model"'), 3)
        self.assertIn("20261124_1", room_resp.text)

        tasks_resp = self.client.get(f"/api/tasks/topic/info-8-output-devices?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertEqual(task["task_type"], "monitor_comparison_table")
        self.assertIn("ek.ua/ua", task["question"])

        valid_payload = {"monitors": [
            {
                "model": "ViewSonic VX2728J-2K",
                "manufacturer": "ViewSonic",
                "diagonal": "27",
                "technology": "IPS",
                "resolution": "2560 × 1440",
                "response_time": "1"
            },
            {
                "model": "ASUS TUF Gaming VG27AQ3A",
                "manufacturer": "ASUS",
                "diagonal": "27",
                "technology": "Fast IPS",
                "resolution": "2560 x 1440",
                "response_time": "1"
            },
            {
                "model": "LG UltraGear 27GS60F-B",
                "manufacturer": "LG",
                "diagonal": "27",
                "technology": "IPS",
                "resolution": "1920 × 1080",
                "response_time": "5"
            }
        ]}
        valid_answer = json.dumps(valid_payload, ensure_ascii=False)
        self.assertGreater(len(valid_answer), 200)

        invalid_payloads = []
        missing_field = json.loads(valid_answer)
        del missing_field["monitors"][0]["technology"]
        invalid_payloads.append(missing_field)
        duplicate_model = json.loads(valid_answer)
        duplicate_model["monitors"][1]["model"] = "  viewsonic   vx2728j-2k "
        invalid_payloads.append(duplicate_model)
        invalid_diagonal = json.loads(valid_answer)
        invalid_diagonal["monitors"][0]["diagonal"] = "0"
        invalid_payloads.append(invalid_diagonal)
        invalid_resolution = json.loads(valid_answer)
        invalid_resolution["monitors"][0]["resolution"] = "Full HD"
        invalid_payloads.append(invalid_resolution)
        invalid_payloads.append({"monitors": valid_payload["monitors"][:2]})

        for invalid_payload in invalid_payloads:
            response = self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": json.dumps(invalid_payload, ensure_ascii=False),
                "room_code": "info-8-output-devices"
            })
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json()["is_correct"])

        submit_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": task["id"],
            "submitted_answer": valid_answer,
            "room_code": "info-8-output-devices"
        })
        self.assertEqual(submit_resp.status_code, 200, submit_resp.text)
        self.assertTrue(submit_resp.json()["is_correct"])

        restored_resp = self.client.get(f"/api/tasks/topic/info-8-output-devices?user_id={user_id}")
        self.assertEqual(restored_resp.status_code, 200)
        self.assertEqual(restored_resp.json()["tasks"][0]["last_answer"], valid_answer)
        self.assertTrue(restored_resp.json()["tasks"][0]["is_solved"])

        dashboard_resp = self.client.get("/api/teacher/rooms/info-8-output-devices/dashboard")
        self.assertEqual(dashboard_resp.status_code, 200)
        student = next(entry for entry in dashboard_resp.json()["students"] if entry["user_id"] == user_id)
        task_progress = student["tasks_progress"][0]
        self.assertEqual(student["solved_count"], 1)
        self.assertEqual(task_progress["history"][-1]["submitted_answer"], valid_answer)
        self.assertEqual(len(task_progress["history"]), len(invalid_payloads) + 1)

        teacher_js = Path("app/static/js/teacher.js").read_text(encoding="utf-8")
        self.assertIn("monitor?.[field]", teacher_js)
        self.assertIn("escapeHtml(monitor?.[field]", teacher_js)

    def test_37_math_6_factor_reduction_and_common_factor_cabinets(self):
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Множники)",
            "device_id": f"test-factor-math-{uuid.uuid4()}",
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        reduction_resp = self.client.get(f"/api/tasks/topic/math-6-fraction-factor-reduction?user_id={user_id}")
        self.assertEqual(reduction_resp.status_code, 200)
        reduction_tasks = reduction_resp.json()["tasks"]
        self.assertEqual(len(reduction_tasks), 10)
        self.assertTrue(all(task["task_type"] == "fraction_factor_reduction" for task in reduction_tasks))
        all_factors = []
        for task in reduction_tasks:
            options = json.loads(task["options"])
            numerator = options["numerator_factors"]
            denominator = options["denominator_factors"]
            self.assertEqual((len(numerator), len(denominator)), (2, 2))
            factors = numerator + denominator
            all_factors.extend(factors)
            self.assertEqual(sum(factor < 10 for factor in factors), 1)

            reduced_numerator = numerator[:]
            reduced_denominator = denominator[:]
            for numerator_index in range(len(reduced_numerator)):
                for denominator_index in range(len(reduced_denominator)):
                    common_divisor = math.gcd(
                        reduced_numerator[numerator_index], reduced_denominator[denominator_index]
                    )
                    reduced_numerator[numerator_index] //= common_divisor
                    reduced_denominator[denominator_index] //= common_divisor
            reduced_numerator = [factor for factor in reduced_numerator if factor != 1]
            reduced_denominator = [factor for factor in reduced_denominator if factor != 1]
            self.assertIn((len(reduced_numerator), len(reduced_denominator)), ((1, 2), (2, 1)))
            self.assertEqual(
                math.gcd(math.prod(reduced_numerator), math.prod(reduced_denominator)), 1
            )
        self.assertEqual(sum(factor < 10 for factor in all_factors), 10)
        self.assertEqual(sum(factor >= 10 for factor in all_factors), 30)
        reduction_task = reduction_tasks[0]
        reduction_options = json.loads(reduction_task["options"])
        self.assertEqual(reduction_options["numerator_factors"], [6, 35])
        self.assertEqual(reduction_options["denominator_factors"], [12, 11])
        self.assertNotIn("2/3", reduction_task["hint"])

        def submit(task, room_code, answer):
            return self.client.post("/api/tasks/submit", json={
                "user_id": user_id,
                "task_id": task["id"],
                "submitted_answer": json.dumps(answer, ensure_ascii=False),
                "room_code": room_code
            })

        unreduced = submit(reduction_task, "math-6-fraction-factor-reduction", {
            "type": "fraction_factor_reduction",
            "action": "final",
            "initial_numerator": [6, 35],
            "initial_denominator": [12, 11],
            "numerator": [6, 35],
            "denominator": [12, 11],
            "steps": []
        })
        self.assertEqual(unreduced.status_code, 200)
        self.assertFalse(unreduced.json()["is_correct"])
        self.assertNotIn("30", unreduced.json()["hint"])
        self.assertNotIn("63", unreduced.json()["hint"])

        invalid_step = submit(reduction_task, "math-6-fraction-factor-reduction", {
            "type": "fraction_factor_reduction",
            "action": "invalid_step",
            "numerator_index": 0,
            "denominator_index": 0,
            "numerator_factor": 6,
            "denominator_factor": 12,
            "divisor": 5
        })
        self.assertEqual(invalid_step.status_code, 200)
        self.assertFalse(invalid_step.json()["is_correct"])

        reduced = submit(reduction_task, "math-6-fraction-factor-reduction", {
            "type": "fraction_factor_reduction",
            "action": "final",
            "initial_numerator": [6, 35],
            "initial_denominator": [12, 11],
            "numerator": [35],
            "denominator": [2, 11],
            "steps": [{
                "numerator_index": 0,
                "denominator_index": 0,
                "numerator_factor": 6,
                "denominator_factor": 12,
                "divisor": 6
            }]
        })
        self.assertEqual(reduced.status_code, 200)
        self.assertTrue(reduced.json()["is_correct"])

        factor_resp = self.client.get(f"/api/tasks/topic/math-6-factor-out?user_id={user_id}")
        self.assertEqual(factor_resp.status_code, 200)
        factor_tasks = factor_resp.json()["tasks"]
        self.assertEqual(len(factor_tasks), 10)
        self.assertTrue(all(task["task_type"] == "factor_out_common" for task in factor_tasks))
        self.assertTrue(all(
            re.fullmatch(r"Винеси спільний множник за дужки: \d+ \* \d+ \+ \d+ \* \d+", task["question"])
            for task in factor_tasks
        ))
        factor_task = factor_tasks[0]
        self.assertEqual(factor_task["question"], "Винеси спільний множник за дужки: 14 * 43 + 7 * 14")
        factor_options = json.loads(factor_task["options"])
        self.assertEqual(factor_options, {"mode": "factor_out_common"})

        wrong_result = submit(factor_task, "math-6-factor-out", {
            "type": "factor_out_common", "result": "7*(43+7)"
        })
        self.assertFalse(wrong_result.json()["is_correct"])
        self.assertNotIn("14*(43+7)", wrong_result.json()["hint"])

        correct_factorization = submit(factor_task, "math-6-factor-out", {
            "type": "factor_out_common",
            "result": "14 * (43 + 7)"
        })
        self.assertTrue(correct_factorization.json()["is_correct"])

        dashboard = self.client.get("/api/teacher/rooms/math-6-fraction-factor-reduction/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        student = next(entry for entry in dashboard.json()["students"] if entry["user_id"] == user_id)
        reduction_history = next(item for item in student["tasks_progress"] if item["task_order"] == 1)["history"]
        self.assertEqual(len(reduction_history), 3, reduction_history)
        self.assertIn('"action": "invalid_step"', reduction_history[1]["submitted_answer"])

        factor_dashboard = self.client.get("/api/teacher/rooms/math-6-factor-out/dashboard")
        self.assertEqual(factor_dashboard.status_code, 200)
        factor_student = next(entry for entry in factor_dashboard.json()["students"] if entry["user_id"] == user_id)
        factor_history = next(item for item in factor_student["tasks_progress"] if item["task_order"] == 1)["history"]
        self.assertEqual(len(factor_history), 2)

        reduction_room = self.client.get("/room/math-6-fraction-factor-reduction")
        factor_room = self.client.get("/room/math-6-factor-out")
        self.assertEqual(reduction_room.status_code, 200)
        self.assertEqual(factor_room.status_code, 200)
        self.assertIn('id="fraction-factor-reduction-container"', reduction_room.text)
        self.assertIn('id="factor-out-container"', factor_room.text)
        self.assertNotIn('id="factor-out-inside-input"', factor_room.text)
        self.assertNotIn("Які числа залишаться в дужках?", factor_room.text)
        self.assertIn('placeholder="Наприклад: 14 * (43 + 7)"', factor_room.text)

    def test_38_math_6_fraction_multiplication_cabinet(self):
        room_code = "math-6-fraction-multiplication"
        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 6 класу (Множення дробів)",
            "device_id": f"test-fraction-multiplication-{uuid.uuid4()}",
            "grade_level": 6,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/{room_code}?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        tasks = tasks_resp.json()["tasks"]
        self.assertEqual(len(tasks), 10)
        self.assertTrue(all(task["task_type"] == "fraction_multiplication" for task in tasks))

        first_options = json.loads(tasks[0]["options"])
        self.assertEqual(first_options["mode"], "multiply_then_reduce")
        self.assertEqual(first_options["numbers"], [6, 12])
        self.assertIn(" × ", tasks[0]["question"])
        self.assertNotIn("\\cdot", tasks[0]["question"])
        first_answer = json.dumps({
            "type": "fraction_multiplication", "product": "6/12", "gcd": "6", "result": "1/2"
        })
        first_submit = self.client.post("/api/tasks/submit", json={
            "user_id": user_id, "task_id": tasks[0]["id"],
            "submitted_answer": first_answer, "room_code": room_code
        })
        self.assertTrue(first_submit.json()["is_correct"])

        sixth_options = json.loads(tasks[5]["options"])
        self.assertEqual(sixth_options["mode"], "cross_cancel_then_multiply")
        self.assertEqual(sixth_options["numerator_factors"], [2, 9])
        self.assertEqual(sixth_options["denominator_factors"], [3, 8])
        sixth_answer = json.dumps({
            "type": "fraction_multiplication", "action": "final",
            "initial_numerator": [2, 9], "initial_denominator": [3, 8],
            "numerator": [3], "denominator": [4],
            "steps": [
                {"numerator_index": 0, "denominator_index": 1, "numerator_factor": 2, "denominator_factor": 8, "divisor": 2},
                {"numerator_index": 0, "denominator_index": 0, "numerator_factor": 9, "denominator_factor": 3, "divisor": 3}
            ],
            "result": "3/4"
        })
        sixth_submit = self.client.post("/api/tasks/submit", json={
            "user_id": user_id, "task_id": tasks[5]["id"],
            "submitted_answer": sixth_answer, "room_code": room_code
        })
        self.assertTrue(sixth_submit.json()["is_correct"])

        room_resp = self.client.get(f"/room/{room_code}")
        self.assertEqual(room_resp.status_code, 200)
        self.assertIn('id="fraction-multiplication-container"', room_resp.text)
        self.assertIn('id="fraction-multiplication-final"', room_resp.text)

    def test_39_informatics_8class_modern_computers_cabinet(self):
        room_code = "info-8-modern-computers"
        hierarchy_resp = self.client.get("/api/hierarchy")
        self.assertEqual(hierarchy_resp.status_code, 200)
        grade8 = next(grade for grade in hierarchy_resp.json()["grades"] if grade["slug"] == "grade-8")
        informatics = next(subject for subject in grade8["subjects"] if subject["slug"] == "informatics")
        topic = next((entry for entry in informatics["topics"] if entry["room_code"] == room_code), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 12)
        self.assertIn("Перспективні напрями вдосконалення", topic["name"])

        material_url = "/static/materials/8class/modern_computers/Informatyka_Vydy_suchasnykh_kompiuteriv_zastosuvannia.pptx"
        material_resp = self.client.get(material_url)
        self.assertEqual(material_resp.status_code, 200)
        self.assertGreater(len(material_resp.content), 60_000)

        room_resp = self.client.get(f"/room/{room_code}")
        self.assertEqual(room_resp.status_code, 200)
        self.assertIn("slide-deck-viewer", room_resp.text)
        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("slidesData8ModernComputers", student_js)
        self.assertIn(room_code, student_js)
        self.assertIn(material_url, student_js)
        modern_slides_block = student_js.split("const slidesData8ModernComputers = [", 1)[1].split("\n];", 1)[0]
        self.assertEqual(modern_slides_block.count("        num:"), 20)
        self.assertIn('title: "Розваги та медіа"', modern_slides_block)

        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Сучасні комп’ютери)",
            "device_id": f"test-modern-computers-{uuid.uuid4()}",
            "grade_level": 8,
            "class_letter": "А"
        })
        self.assertEqual(auth_resp.status_code, 200)
        user_id = auth_resp.json()["user_id"]

        tasks_resp = self.client.get(f"/api/tasks/topic/{room_code}?user_id={user_id}")
        self.assertEqual(tasks_resp.status_code, 200)
        task_data = tasks_resp.json()
        self.assertEqual(task_data["topic"]["total_tasks"], 12)
        self.assertIn("10¹⁸ FLOPS", task_data["topic"]["theory_content"])
        self.assertIn("Перспективні напрями вдосконалення", task_data["topic"]["theory_content"])
        self.assertIn(material_url, task_data["topic"]["theory_content"])
        tasks = task_data["tasks"]
        self.assertEqual(len(tasks), 12)
        self.assertTrue(all(task["task_type"] == "choice" for task in tasks))

        answer_resp = self.client.post("/api/tasks/submit", json={
            "user_id": user_id,
            "task_id": tasks[0]["id"],
            "submitted_answer": "A",
            "room_code": room_code
        })
        self.assertEqual(answer_resp.status_code, 200)
        self.assertTrue(answer_resp.json()["is_correct"])

    def test_40_informatics_8class_pc_configuration_cabinet(self):
        room_code = "info-8-pc-configuration"
        hierarchy = self.client.get("/api/hierarchy").json()
        grade8 = next(grade for grade in hierarchy["grades"] if grade["slug"] == "grade-8")
        informatics = next(subject for subject in grade8["subjects"] if subject["slug"] == "informatics")
        topic = next((entry for entry in informatics["topics"] if entry["room_code"] == room_code), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 3)

        auth_resp = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Конфігурація ПК)",
            "device_id": f"test-pc-configuration-{uuid.uuid4()}",
            "grade_level": 8,
            "class_letter": "А"
        })
        user_id = auth_resp.json()["user_id"]
        tasks = self.client.get(f"/api/tasks/topic/{room_code}?user_id={user_id}").json()["tasks"]
        self.assertEqual([json.loads(task["options"])["budget"] for task in tasks], [20000, 30000, 50000])
        self.assertTrue(all(task["task_type"] == "pc_configuration" for task in tasks))

        specs = {
            "system_unit_url": "https://example.com/office-pc",
            "processor": "AMD Ryzen 5 5600G", "cores": "6", "base_frequency": "3,9",
            "ram": "16", "ssd": "512", "video_adapter": "Radeon Graphics",
            "video_adapter_type": "Інтегрований", "video_memory": "Спільна RAM",
            "monitor_url": "https://example.com/monitor", "diagonal": "23,8",
            "resolution": "1920 × 1080", "refresh_rate": "75",
            "system_unit_price": "15500", "monitor_price": "4300",
            "total_price": "19800", "budget": "20000", "remaining": "200"
        }
        answer = json.dumps({"type": "pc_configuration", "computer_class": "office", "specs": specs}, ensure_ascii=False)
        submit = self.client.post("/api/tasks/submit", json={
            "user_id": user_id, "task_id": tasks[0]["id"],
            "submitted_answer": answer, "room_code": room_code
        })
        self.assertTrue(submit.json()["is_correct"])

        over_budget = dict(specs, system_unit_price="18000", monitor_price="4300", total_price="22300", remaining="-2300")
        wrong_answer = json.dumps({"type": "pc_configuration", "computer_class": "office", "specs": over_budget}, ensure_ascii=False)
        wrong_submit = self.client.post("/api/tasks/submit", json={
            "user_id": user_id, "task_id": tasks[0]["id"],
            "submitted_answer": wrong_answer, "room_code": room_code
        })
        self.assertFalse(wrong_submit.json()["is_correct"])

        room = self.client.get(f"/room/{room_code}")
        self.assertIn('id="pc-configuration-container"', room.text)
        self.assertIn('id="pc-configuration-fields"', room.text)
        teacher_js = Path("app/static/js/teacher.js").read_text(encoding="utf-8")
        self.assertIn("renderPcConfigurationForTeacher", teacher_js)
        self.assertIn("Системний блок", teacher_js)
        self.assertIn("У межах бюджету", teacher_js)
        teacher_room = self.client.get(f"/teacher/room/{room_code}")
        self.assertEqual(teacher_room.status_code, 200)
        self.assertIn("teacher.js?v=20261202_computer_evolution_forms_2", teacher_room.text)

    def test_41_informatics_8class_computer_evolution_cabinet(self):
        room_code = "info-8-computer-evolution"
        hierarchy = self.client.get("/api/hierarchy").json()
        grade8 = next(grade for grade in hierarchy["grades"] if grade["slug"] == "grade-8")
        informatics = next(subject for subject in grade8["subjects"] if subject["slug"] == "informatics")
        topic = next((entry for entry in informatics["topics"] if entry["room_code"] == room_code), None)
        self.assertIsNotNone(topic)
        self.assertEqual(topic["tasks_count"], 5)

        auth = self.client.post("/api/auth/student-session", json={
            "name": "Учень 8 класу (Еволюція комп’ютерів)",
            "device_id": f"test-computer-evolution-{uuid.uuid4()}",
            "grade_level": 8, "class_letter": "А"
        }).json()
        task_data = self.client.get(f"/api/tasks/topic/{room_code}?user_id={auth['user_id']}").json()
        self.assertIn("Немає даних", task_data["topic"]["theory_content"])
        tasks = task_data["tasks"]
        self.assertEqual(len(tasks), 5)
        self.assertTrue(all(task["task_type"] == "computer_evolution_form" for task in tasks))

        bases = ["Електромеханічні реле", "Електронні лампи", "Транзистори", "Інтегральні схеми", "Мікропроцесори"]
        names = ["Zuse Z3", "ENIAC", "IBM 1401", "Apollo Guidance Computer", "Altair 8800"]
        years = ["1941", "1945", "1959", "1966", "1975"]
        for index, (task, base, name, year) in enumerate(zip(tasks, bases, names, years), start=1):
            computer = {
                "name": name, "year": year, "country": "Немає даних",
                "developers": "Немає даних", "element_base": base,
                "element_count": "Немає даних", "microprocessor": "—",
                "mass": "Немає даних", "dimensions": "Немає даних",
                "area": "Немає даних", "performance": "Немає даних",
                "memory": "Немає даних", "power": "Немає даних",
                "purpose": "Історичні обчислення",
                "photo_url": "Немає даних",
                "source_url": f"https://example.com/computer-{index}"
            }
            answer = json.dumps({
                "type": "computer_evolution_form", "computer_index": index - 1, "computer": computer
            }, ensure_ascii=False)
            submit = self.client.post("/api/tasks/submit", json={
                "user_id": auth["user_id"], "task_id": task["id"],
                "submitted_answer": answer, "room_code": room_code
            })
            self.assertTrue(submit.json()["is_correct"])

        room = self.client.get(f"/room/{room_code}")
        self.assertIn('id="computer-evolution-container"', room.text)
        self.assertIn('id="computer-evolution-fields"', room.text)
        self.assertNotIn('id="computer-evolution-head"', room.text)
        student_js = Path("app/static/js/student.js").read_text(encoding="utf-8")
        self.assertIn("renderComputerEvolutionForms", student_js)
        self.assertIn("Форма ${computerIndex + 1} із 5", student_js)
        teacher_js = Path("app/static/js/teacher.js").read_text(encoding="utf-8")
        self.assertIn("renderComputerEvolutionForTeacher", teacher_js)
        self.assertIn("Еволюція комп’ютерної техніки", teacher_js)

if __name__ == "__main__":
    unittest.main()
