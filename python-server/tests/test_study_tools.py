"""Unit tests for interactive topic quizzes, flashcards, SM-2 scheduling, and routes."""

from datetime import datetime, timedelta
import json
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Clean dependency stubs when running in a minimal stdlib-only .venv
# ---------------------------------------------------------------------------
_USING_STUB_SQLALCHEMY = False

if "dotenv" not in sys.modules:
    _dotenv = types.ModuleType("dotenv")
    _dotenv.load_dotenv = lambda *a, **kw: None
    sys.modules["dotenv"] = _dotenv

if "requests" not in sys.modules:
    _req = types.ModuleType("requests")
    _req.get = MagicMock()
    _req.post = MagicMock()
    _req.head = MagicMock()
    sys.modules["requests"] = _req

if "bcrypt" not in sys.modules:
    _bcrypt = types.ModuleType("bcrypt")
    _bcrypt.gensalt = lambda: b"salt"
    _bcrypt.hashpw = lambda p, s: b"hash"
    sys.modules["bcrypt"] = _bcrypt

if "jose" not in sys.modules:
    _jose = types.ModuleType("jose")

    class _JWTError(Exception):
        pass

    _jose.JWTError = _JWTError
    _jose.jwt = MagicMock()
    sys.modules["jose"] = _jose

try:
    import pydantic  # noqa: F401
except ModuleNotFoundError:
    _pyd = types.ModuleType("pydantic")

    class _FieldInfo:
        def __init__(self, default=..., default_factory=None, **kwargs):
            self.default = default
            self.default_factory = default_factory

    def _Field(default=..., default_factory=None, **kwargs):
        return _FieldInfo(default=default, default_factory=default_factory, **kwargs)

    class _BaseModel:
        def __init__(self, **kwargs):
            cls_attrs = {}
            for base in reversed(type(self).__mro__):
                cls_attrs.update(getattr(base, "__dict__", {}))
            annotations = {}
            for base in reversed(type(self).__mro__):
                annotations.update(getattr(base, "__annotations__", {}))
            for field_name in annotations:
                if field_name in kwargs:
                    setattr(self, field_name, kwargs[field_name])
                elif field_name in cls_attrs:
                    val = cls_attrs[field_name]
                    if isinstance(val, _FieldInfo):
                        if val.default_factory is not None:
                            setattr(self, field_name, val.default_factory())
                        elif val.default is not ...:
                            setattr(self, field_name, val.default)
                        else:
                            raise ValueError(f"Missing required field: {field_name}")
                    else:
                        setattr(self, field_name, val)
                else:
                    setattr(self, field_name, None)

        def model_dump(self):
            return dict(self.__dict__)

    _pyd.BaseModel = _BaseModel
    _pyd.Field = _Field
    sys.modules["pydantic"] = _pyd

try:
    import fastapi  # noqa: F401
except ModuleNotFoundError:
    _fa = types.ModuleType("fastapi")
    _fa_sec = types.ModuleType("fastapi.security")

    class _HTTPException(Exception):
        def __init__(self, status_code: int, detail: str = ""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class _RouteRecord:
        def __init__(self, method: str, path: str, endpoint):
            self.method = method
            self.path = path
            self.endpoint = endpoint

    class _APIRouter:
        def __init__(self, prefix: str = "", tags=None):
            self.prefix = prefix
            self.tags = tags or []
            self.routes = []

        def _register(self, method: str, path: str):
            def decorator(fn):
                self.routes.append(_RouteRecord(method, self.prefix + path, fn))
                return fn

            return decorator

        def get(self, path: str, **kwargs):
            return self._register("GET", path)

        def post(self, path: str, **kwargs):
            return self._register("POST", path)

        def put(self, path: str, **kwargs):
            return self._register("PUT", path)

        def delete(self, path: str, **kwargs):
            return self._register("DELETE", path)

    def _Depends(dependency=None):
        return dependency

    def _Body(default=None, **kwargs):
        return default

    class _HTTPBearer:
        def __init__(self, auto_error: bool = True):
            self.auto_error = auto_error

    class _HTTPAuthorizationCredentials:
        def __init__(self, scheme: str = "Bearer", credentials: str = ""):
            self.scheme = scheme
            self.credentials = credentials

    _fa.APIRouter = _APIRouter
    _fa.Body = _Body
    _fa.Depends = _Depends
    _fa.HTTPException = _HTTPException
    _fa.Query = lambda default=None, **kwargs: default
    _fa.Path = lambda default=None, **kwargs: default
    _fa.Header = lambda default=None, **kwargs: default
    _fa.Request = object
    _fa.Response = object
    _fa_sec.HTTPBearer = _HTTPBearer
    _fa_sec.HTTPAuthorizationCredentials = _HTTPAuthorizationCredentials
    sys.modules["fastapi"] = _fa
    sys.modules["fastapi.security"] = _fa_sec

try:
    import sqlalchemy  # noqa: F401
except ModuleNotFoundError:
    _USING_STUB_SQLALCHEMY = True

    class _Predicate:
        def __init__(self, attr_name: str, op: str, value):
            self.attr_name = attr_name
            self.op = op
            self.value = value

        def matches(self, obj) -> bool:
            actual = getattr(obj, self.attr_name, None)
            if self.op == "eq":
                return actual == self.value
            if self.op == "in":
                return actual in self.value
            return False

    class _OrderBy:
        def __init__(self, attr_name: str, descending: bool = False):
            self.attr_name = attr_name
            self.descending = descending

    class _ColumnDescriptor:
        def __init__(self, *args, default=None, nullable=True, primary_key=False, **kwargs):
            self.name = None
            self.default = default
            self.nullable = nullable
            self.primary_key = primary_key

        def __set_name__(self, owner, name):
            self.name = name

        def __get__(self, instance, owner):
            if instance is None:
                return self
            return instance.__dict__.get(self.name, None)

        def __set__(self, instance, value):
            instance.__dict__[self.name] = value

        def __eq__(self, other):
            return _Predicate(self.name, "eq", other)

        def in_(self, values):
            return _Predicate(self.name, "in", list(values))

        def asc(self):
            return _OrderBy(self.name, descending=False)

        def desc(self):
            return _OrderBy(self.name, descending=True)

    class _Base:
        def __init__(self, **kwargs):
            for cls in reversed(type(self).__mro__):
                for attr_name, attr_val in cls.__dict__.items():
                    if isinstance(attr_val, _ColumnDescriptor):
                        if attr_name in kwargs:
                            setattr(self, attr_name, kwargs[attr_name])
                        elif attr_val.default is not None:
                            default_val = attr_val.default() if callable(attr_val.default) else attr_val.default
                            setattr(self, attr_name, default_val)
                        else:
                            setattr(self, attr_name, None)
            for k, v in kwargs.items():
                setattr(self, k, v)

    _sa = types.ModuleType("sqlalchemy")
    _sa.__path__ = []
    _sa_ext = types.ModuleType("sqlalchemy.ext")
    _sa_ext.__path__ = []
    _sa_decl = types.ModuleType("sqlalchemy.ext.declarative")
    _sa_orm = types.ModuleType("sqlalchemy.orm")
    _sa_exc = types.ModuleType("sqlalchemy.exc")

    class _SQLAlchemyError(Exception):
        pass

    _sa_exc.SQLAlchemyError = _SQLAlchemyError
    _sa_exc.OperationalError = _SQLAlchemyError
    _sa_exc.IntegrityError = _SQLAlchemyError

    _sa.create_engine = lambda *a, **kw: MagicMock()
    _sa.Column = _ColumnDescriptor
    _sa.Integer = int
    _sa.String = lambda *a, **kw: str
    _sa.Text = str
    _sa.Boolean = bool
    _sa.DateTime = datetime
    _sa.Float = float
    _sa.ForeignKey = lambda *a, **kw: None
    _sa.UniqueConstraint = lambda *a, **kw: None
    _sa.Index = lambda *a, **kw: None
    _sa.CheckConstraint = lambda *a, **kw: None
    _sa.func = MagicMock()
    _sa_decl.declarative_base = lambda: _Base
    _sa_orm.sessionmaker = lambda *a, **kw: MagicMock()
    _sa_orm.relationship = lambda *a, **kw: None
    _sa_orm.backref = lambda *a, **kw: None
    _sa_orm.joinedload = lambda *a, **kw: None
    _sa_orm.Session = object

    sys.modules["sqlalchemy"] = _sa
    sys.modules["sqlalchemy.ext"] = _sa_ext
    sys.modules["sqlalchemy.ext.declarative"] = _sa_decl
    sys.modules["sqlalchemy.orm"] = _sa_orm
    sys.modules["sqlalchemy.exc"] = _sa_exc

# Now import the application modules under test
from fastapi import HTTPException  # noqa: E402
from models.chapter import Chapter  # noqa: E402
from models.content import Content  # noqa: E402
from models.enrollment import Enrollment  # noqa: E402
from models.flashcard import Flashcard, FlashcardReview  # noqa: E402
from models.learning_progress import LearningProgress  # noqa: E402
from models.subject import Subject  # noqa: E402
from models.topic import Topic  # noqa: E402
from models.topic_quiz import QuizAttempt, TopicQuiz  # noqa: E402
from routes.flashcard_routes import (  # noqa: E402
    FlashcardGenerateRequest,
    FlashcardReviewRequest,
    flashcard_router,
    generate_topic_flashcards,
    get_topic_flashcards,
    review_flashcard,
)
from routes.quiz_routes import (  # noqa: E402
    QuizAnswerItem,
    QuizGenerateRequest,
    QuizSubmitRequest,
    generate_topic_quiz,
    get_topic_quiz,
    quiz_router,
    submit_topic_quiz,
)
from services.flashcard_service import (  # noqa: E402
    compute_sm2,
    get_due_flashcards,
    get_or_generate_flashcards,
    record_review,
)
from services.quiz_service import (  # noqa: E402
    get_or_generate_quiz,
    get_quiz_for_user,
    grade_answer,
    submit_quiz_attempt,
)


# ---------------------------------------------------------------------------
# Lightweight in-memory DB session for deterministic unit testing
# ---------------------------------------------------------------------------
class _InMemoryQuery:
    def __init__(self, rows: list):
        self._rows = list(rows)

    def filter(self, *predicates):
        filtered = self._rows
        for pred in predicates:
            filtered = [row for row in filtered if pred.matches(row)]
        return _InMemoryQuery(filtered)

    def order_by(self, order_spec):
        sorted_rows = sorted(
            self._rows,
            key=lambda r: getattr(r, order_spec.attr_name) or datetime.min,
            reverse=order_spec.descending,
        )
        return _InMemoryQuery(sorted_rows)

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class InMemorySession:
    """In-memory session supporting add/delete/flush/commit/refresh/query."""

    def __init__(self):
        self._tables: dict[type, list] = {}
        self._counters: dict[type, int] = {}

    def add(self, obj):
        model_cls = type(obj)
        rows = self._tables.setdefault(model_cls, [])
        if getattr(obj, "id", None) is None:
            next_id = self._counters.get(model_cls, 0) + 1
            self._counters[model_cls] = next_id
            obj.id = next_id
        else:
            self._counters[model_cls] = max(self._counters.get(model_cls, 0), int(obj.id))
        if obj not in rows:
            rows.append(obj)

    def delete(self, obj):
        model_cls = type(obj)
        rows = self._tables.get(model_cls, [])
        if obj in rows:
            rows.remove(obj)

    def flush(self):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass

    def refresh(self, obj):
        pass

    def query(self, model_cls):
        return _InMemoryQuery(self._tables.get(model_cls, []))


def _make_session():
    if _USING_STUB_SQLALCHEMY:
        return InMemorySession()
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from extensions import Base
    from models.course import Course  # noqa: F401
    from models.user import User  # noqa: F401

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def _seed_topic_hierarchy(db):
    subject = Subject(id=10, course_id=100, name="Biology")
    chapter = Chapter(subject_id=10, name="Cell Structure")
    chapter.id = 20
    topic = Topic(id=30, chapter_id=20, name="Photosynthesis", has_content=True)
    content = Content(
        id=40,
        topic_id=30,
        content=(
            "# Photosynthesis\n\n"
            "**Chlorophyll**: Green pigment that absorbs light energy in plant cells.\n"
            "**Light-Dependent Reactions**: Convert solar energy into ATP and NADPH in the thylakoid.\n"
            "**Calvin Cycle**: Uses ATP and NADPH to fix carbon dioxide into glucose in the stroma.\n"
            "## Summary\n"
            "Photosynthesis converts light energy, water, and carbon dioxide into glucose and oxygen."
        ),
    )
    enrollment = Enrollment(id=50, user_id=7, course_id=100, status="active", progress_percentage=0.0)
    for obj in (subject, chapter, topic, content, enrollment):
        db.add(obj)
    db.commit()
    return topic, enrollment


class TestSM2Scheduler(unittest.TestCase):
    def test_first_review_good_and_progression(self):
        # Rep 0 -> 1 (1 day)
        step1 = compute_sm2(quality=4, repetitions=0, interval_days=0, ease_factor=2.5)
        self.assertEqual(step1["repetitions"], 1)
        self.assertEqual(step1["interval_days"], 1)
        self.assertAlmostEqual(step1["ease_factor"], 2.5, places=4)

        # Rep 1 -> 2 (6 days)
        step2 = compute_sm2(
            quality=4,
            repetitions=step1["repetitions"],
            interval_days=step1["interval_days"],
            ease_factor=step1["ease_factor"],
        )
        self.assertEqual(step2["repetitions"], 2)
        self.assertEqual(step2["interval_days"], 6)
        self.assertAlmostEqual(step2["ease_factor"], 2.5, places=4)

        # Rep 2 -> 3 (round(6 * 2.5) = 15 days)
        step3 = compute_sm2(
            quality=4,
            repetitions=step2["repetitions"],
            interval_days=step2["interval_days"],
            ease_factor=step2["ease_factor"],
        )
        self.assertEqual(step3["repetitions"], 3)
        self.assertEqual(step3["interval_days"], 15)

    def test_easy_increases_ease_factor(self):
        res = compute_sm2(quality=5, repetitions=2, interval_days=6, ease_factor=2.5)
        self.assertEqual(res["repetitions"], 3)
        self.assertAlmostEqual(res["ease_factor"], 2.6, places=4)
        self.assertEqual(res["interval_days"], round(6 * 2.6))

    def test_hard_decreases_ease_factor_and_keeps_progress(self):
        res = compute_sm2(quality=3, repetitions=1, interval_days=1, ease_factor=2.5)
        self.assertEqual(res["repetitions"], 2)
        self.assertEqual(res["interval_days"], 6)
        self.assertAlmostEqual(res["ease_factor"], 2.36, places=4)

    def test_again_resets_repetitions_and_interval(self):
        res = compute_sm2(quality=1, repetitions=4, interval_days=25, ease_factor=2.5)
        self.assertEqual(res["repetitions"], 0)
        self.assertEqual(res["interval_days"], 1)
        self.assertLess(res["ease_factor"], 2.5)

    def test_ease_factor_floor_is_1_3(self):
        res = compute_sm2(quality=0, repetitions=3, interval_days=10, ease_factor=1.35)
        self.assertEqual(res["ease_factor"], 1.3)
        self.assertEqual(res["repetitions"], 0)
        self.assertEqual(res["interval_days"], 1)

    def test_invalid_quality_raises_value_error(self):
        for bad in (-1, 6, True, "4"):
            with self.assertRaises(ValueError):
                compute_sm2(quality=bad, repetitions=0, interval_days=0, ease_factor=2.5)


class TestQuizServiceAndGrading(unittest.TestCase):
    def test_grade_answer_mcq_and_short_answer(self):
        mcq = {
            "id": "q1",
            "type": "mcq",
            "options": ["Chlorophyll", "Mitochondria", "Ribosome", "Nucleus"],
            "correct_answer": "Chlorophyll",
        }
        self.assertTrue(grade_answer(mcq, "chlorophyll"))
        self.assertTrue(grade_answer(mcq, "A"))
        self.assertFalse(grade_answer(mcq, "Mitochondria"))

        short_q = {
            "id": "q2",
            "type": "short_answer",
            "correct_answer": "Converts light energy into chemical energy",
        }
        self.assertTrue(grade_answer(short_q, "It converts light energy to chemical energy"))
        self.assertFalse(grade_answer(short_q, "Cellular respiration in animals"))

    @patch("services.quiz_service.LLMProviderFactory.get_provider")
    def test_generate_quiz_and_submit_updates_learning_progress(self, mock_get_provider):
        db = _make_session()
        _seed_topic_hierarchy(db)

        fake_provider = MagicMock()
        fake_questions = [
            {
                "id": "q1",
                "type": "mcq",
                "question": "Which pigment absorbs light energy?",
                "options": ["Chlorophyll", "Hemoglobin", "Keratin", "Melanin"],
                "correct_answer": "Chlorophyll",
                "hint": "Makes plants green.",
                "explanation": "Chlorophyll absorbs light energy in chloroplasts.",
            },
            {
                "id": "q2",
                "type": "mcq",
                "question": "Where does the Calvin Cycle occur?",
                "options": ["Stroma", "Nucleus", "Cytoplasm", "Vacuole"],
                "correct_answer": "Stroma",
                "hint": "Fluid surrounding thylakoids.",
                "explanation": "The Calvin Cycle takes place in the chloroplast stroma.",
            },
            {
                "id": "q3",
                "type": "short_answer",
                "question": "Name the sugar produced by photosynthesis.",
                "correct_answer": "Glucose",
                "hint": "A 6-carbon simple sugar.",
                "explanation": "Photosynthesis produces glucose.",
            },
            {
                "id": "q4",
                "type": "short_answer",
                "question": "Which gas is released as a byproduct?",
                "correct_answer": "Oxygen",
                "hint": "Essential for aerobic respiration.",
                "explanation": "Water splitting releases oxygen gas.",
            },
            {
                "id": "q5",
                "type": "mcq",
                "question": "Which molecules power the Calvin Cycle?",
                "options": ["ATP and NADPH", "DNA and RNA", "ADP only", "Oxygen only"],
                "correct_answer": "ATP and NADPH",
                "hint": "Produced by light-dependent reactions.",
                "explanation": "Light-dependent reactions supply ATP and NADPH.",
            },
        ]
        fake_provider.generate_structured.return_value = (
            "```json\n" + json.dumps({"questions": fake_questions}) + "\n```"
        )
        mock_get_provider.return_value = fake_provider

        quiz = get_or_generate_quiz(topic_id=30, db=db)
        self.assertEqual(quiz["topic_id"], 30)
        self.assertEqual(len(quiz["questions"]), 5)

        # Submit failing attempt (2/5 = 40%) -> should NOT mark LearningProgress complete
        fail_res = submit_quiz_attempt(
            user_id=7,
            topic_id=30,
            answers=[
                {"question_id": "q1", "answer": "Chlorophyll"},
                {"question_id": "q2", "answer": "Stroma"},
                {"question_id": "q3", "answer": "Wrong"},
                {"question_id": "q4", "answer": "Wrong"},
                {"question_id": "q5", "answer": "DNA and RNA"},
            ],
            db=db,
        )
        self.assertEqual(fail_res["score"], 40.0)
        self.assertFalse(fail_res["passed"])
        self.assertFalse(fail_res["progress_updated"])
        progress = db.query(LearningProgress).filter(LearningProgress.topic_id == 30).first()
        self.assertIsNone(progress)

        # Submit passing attempt (4/5 = 80%) -> marks LearningProgress.completed = True
        pass_res = submit_quiz_attempt(
            user_id=7,
            topic_id=30,
            answers=[
                {"question_id": "q1", "answer": "Chlorophyll"},
                {"question_id": "q2", "answer": "Stroma"},
                {"question_id": "q3", "answer": "glucose"},
                {"question_id": "q4", "answer": "oxygen gas"},
                {"question_id": "q5", "answer": "DNA and RNA"},
            ],
            db=db,
        )
        self.assertEqual(pass_res["score"], 80.0)
        self.assertEqual(pass_res["correct_count"], 4)
        self.assertEqual(pass_res["total_count"], 5)
        self.assertTrue(pass_res["passed"])
        self.assertTrue(pass_res["progress_updated"])

        progress = db.query(LearningProgress).filter(LearningProgress.topic_id == 30).first()
        self.assertIsNotNone(progress)
        self.assertTrue(progress.completed)
        self.assertIsNotNone(progress.completed_at)

    @patch("services.quiz_service.LLMProviderFactory.get_provider")
    def test_quiz_fallback_when_llm_raises(self, mock_get_provider):
        db = _make_session()
        _seed_topic_hierarchy(db)
        mock_get_provider.side_effect = RuntimeError("LLM offline")

        quiz = get_or_generate_quiz(topic_id=30, db=db)
        self.assertEqual(len(quiz["questions"]), 5)
        self.assertTrue(all(q.get("hint") and q.get("explanation") for q in quiz["questions"]))


class TestFlashcardServiceAndRoutes(unittest.TestCase):
    @patch("services.flashcard_service.LLMProviderFactory.get_provider")
    def test_generate_flashcards_review_and_due_counts(self, mock_get_provider):
        db = _make_session()
        _seed_topic_hierarchy(db)

        fake_provider = MagicMock()
        fake_cards = [
            {"front": f"Term {i}", "back": f"Definition {i}", "hint": f"Hint {i}"}
            for i in range(1, 7)
        ]
        fake_provider.generate_structured.return_value = json.dumps({"cards": fake_cards})
        mock_get_provider.return_value = fake_provider

        cards = get_or_generate_flashcards(topic_id=30, db=db)
        self.assertEqual(len(cards), 6)

        base_time = datetime(2026, 1, 1, 12, 0, 0)
        deck_before = get_due_flashcards(user_id=7, topic_id=30, db=db, now=base_time)
        self.assertEqual(deck_before["total_count"], 6)
        self.assertEqual(deck_before["due_count"], 6)

        # Review card 1 with Good (4) -> next_review_at is +1 day, no longer due at base_time
        first_card_id = cards[0]["id"]
        rev1 = record_review(user_id=7, flashcard_id=first_card_id, quality=4, db=db, now=base_time)
        self.assertEqual(rev1["repetitions"], 1)
        self.assertEqual(rev1["interval_days"], 1)
        self.assertEqual(rev1["next_review_at"], (base_time + timedelta(days=1)).isoformat())

        deck_after = get_due_flashcards(user_id=7, topic_id=30, db=db, now=base_time)
        self.assertEqual(deck_after["due_count"], 5)

        # 2 days later, card 1 is due again
        deck_later = get_due_flashcards(
            user_id=7, topic_id=30, db=db, now=base_time + timedelta(days=2)
        )
        self.assertEqual(deck_later["due_count"], 6)

    @patch("services.quiz_service.LLMProviderFactory.get_provider")
    @patch("services.flashcard_service.LLMProviderFactory.get_provider")
    def test_route_contracts_and_error_handling(self, mock_fc_provider, mock_q_provider):
        db = _make_session()
        _seed_topic_hierarchy(db)

        # Verify router prefixes
        self.assertEqual(quiz_router.prefix, "/api/topics")
        self.assertEqual(flashcard_router.prefix, "/api/topics")

        # Empty GET before generation
        initial_quiz = get_topic_quiz(topic_id=30, current_user_id=7, db=db)
        self.assertEqual(initial_quiz["topic_id"], 30)
        self.assertEqual(initial_quiz["questions"], [])
        self.assertIsNone(initial_quiz["latest_attempt"])

        # Generate quiz via route (using fallback when provider raises)
        mock_q_provider.side_effect = RuntimeError("offline")
        gen_quiz = generate_topic_quiz(
            topic_id=30,
            payload=QuizGenerateRequest(force_regenerate=True),
            current_user_id=7,
            db=db,
        )
        self.assertEqual(len(gen_quiz["questions"]), 5)

        # Submit via route
        answers = [
            QuizAnswerItem(question_id=q["id"], answer=q["correct_answer"])
            for q in gen_quiz["questions"]
        ]
        sub_res = submit_topic_quiz(
            topic_id=30,
            payload=QuizSubmitRequest(answers=answers),
            current_user_id=7,
            db=db,
        )
        self.assertEqual(sub_res["score"], 100.0)
        self.assertTrue(sub_res["passed"])

        # Generate flashcards via route (using fallback when provider raises)
        mock_fc_provider.side_effect = RuntimeError("offline")
        deck = generate_topic_flashcards(
            topic_id=30,
            payload=FlashcardGenerateRequest(force_regenerate=True),
            current_user_id=7,
            db=db,
        )
        self.assertGreaterEqual(deck["total_count"], 6)
        self.assertEqual(deck["due_count"], deck["total_count"])

        # Review flashcard via route
        card_id = deck["cards"][0]["id"]
        sm2_res = review_flashcard(
            flashcard_id=card_id,
            payload=FlashcardReviewRequest(quality=5),
            current_user_id=7,
            db=db,
        )
        self.assertEqual(sm2_res["repetitions"], 1)
        self.assertEqual(sm2_res["interval_days"], 1)
        self.assertAlmostEqual(sm2_res["ease_factor"], 2.6, places=4)

        # GET flashcards reflects updated due_count
        fetched = get_topic_flashcards(topic_id=30, current_user_id=7, db=db)
        self.assertEqual(fetched["due_count"], deck["total_count"] - 1)

        # 404 on unknown flashcard
        with self.assertRaises(HTTPException) as ctx:
            review_flashcard(
                flashcard_id=999999,
                payload=FlashcardReviewRequest(quality=4),
                current_user_id=7,
                db=db,
            )
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
