"""Service for interactive topic quizzes, LLM generation, grading, and mastery updates."""

from datetime import datetime
import json
import logging
import re
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from models.chapter import Chapter
from models.content import Content
from models.enrollment import Enrollment
from models.learning_progress import LearningProgress
from models.subject import Subject
from models.topic import Topic
from models.topic_quiz import QuizAttempt, TopicQuiz
from utils.llm_provider import LLMProviderFactory

logger = logging.getLogger(__name__)

PASSING_SCORE_THRESHOLD = 70.0
MIN_QUESTIONS = 5
MAX_QUESTIONS = 10

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "into", "onto",
        "are", "was", "were", "been", "being", "have", "has", "had", "does",
        "did", "not", "but", "can", "could", "should", "would", "will", "shall",
        "its", "their", "there", "they", "them", "these", "those", "which",
        "what", "when", "where", "who", "whom", "why", "how", "about", "above",
        "below", "between", "through", "during", "before", "after", "under",
        "over", "such", "than", "then", "also", "only", "very", "more", "most",
    }
)

QUIZ_GENERATION_INSTRUCTION = (
    "You are an expert educator creating a formative practice quiz from lesson content. "
    "Generate between 6 and 8 high-quality questions mixing multiple-choice ('mcq') and "
    "concise short-answer ('short_answer') questions. "
    "Each 'mcq' must have 4 distinct, plausible options and 'correct_answer' must match one of the options verbatim. "
    "Each 'short_answer' must have a concise, specific 'correct_answer' (1-8 words or a key phrase). "
    "Include a helpful 'hint' (without giving away the answer) and a clear 'explanation' for every question. "
    "Return ONLY valid JSON matching the requested schema."
)


class QuizQuestionSchema(BaseModel):
    id: str = Field(description="Short stable question identifier like q1, q2")
    type: str = Field(description="Either 'mcq' or 'short_answer'")
    question: str = Field(description="The question prompt")
    options: Optional[list[str]] = Field(
        default=None,
        description="4 answer choices for 'mcq' questions; null or omitted for 'short_answer'",
    )
    correct_answer: str = Field(description="The exact correct answer")
    hint: str = Field(description="A subtle hint to guide the learner")
    explanation: str = Field(description="Clear explanation of why the answer is correct")


class QuizGenerationOutput(BaseModel):
    questions: list[QuizQuestionSchema] = Field(
        description="List of 5 to 10 quiz questions covering the topic content"
    )


def _strip_code_fences(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_quiz_json(raw_text: str) -> list[dict[str, Any]]:
    """Safely parse LLM output into a raw list of question dicts."""
    cleaned = _strip_code_fences(raw_text)
    if not cleaned:
        return []

    candidates = [cleaned]
    # Also try extracting the outermost JSON object or array if surrounded by prose
    obj_match = re.search(r"\{[\s\S]*\}", cleaned)
    if obj_match:
        candidates.append(obj_match.group(0))
    arr_match = re.search(r"\[[\s\S]*\]", cleaned)
    if arr_match:
        candidates.append(arr_match.group(0))

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
            return [q for q in parsed["questions"] if isinstance(q, dict)]
        if isinstance(parsed, list):
            return [q for q in parsed if isinstance(q, dict)]
    return []


def _normalize_questions(raw_questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and normalize question objects into the canonical quiz contract."""
    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, item in enumerate(raw_questions, start=1):
        question_text = str(item.get("question") or "").strip()
        correct_answer = str(item.get("correct_answer") or "").strip()
        if not question_text or not correct_answer:
            continue

        raw_type = str(item.get("type") or "").strip().lower()
        raw_options = item.get("options")
        options: list[str] = []
        if isinstance(raw_options, list):
            options = [str(opt).strip() for opt in raw_options if str(opt).strip()]

        if raw_type in ("mcq", "multiple_choice", "multiple-choice") or (
            raw_type != "short_answer" and len(options) >= 2
        ):
            q_type = "mcq"
            if len(options) < 2:
                q_type = "short_answer"
                options = []
            elif not any(opt.lower() == correct_answer.lower() for opt in options):
                # Ensure correct_answer is present among options
                options = [correct_answer] + options[:3]
        else:
            q_type = "short_answer"
            options = []

        raw_id = str(item.get("id") or f"q{idx}").strip() or f"q{idx}"
        q_id = raw_id
        suffix = 2
        while q_id in seen_ids:
            q_id = f"{raw_id}_{suffix}"
            suffix += 1
        seen_ids.add(q_id)

        hint = str(item.get("hint") or "").strip() or "Review the core definition in this topic."
        explanation = (
            str(item.get("explanation") or "").strip()
            or f"The correct answer is '{correct_answer}' based on the topic material."
        )

        entry: dict[str, Any] = {
            "id": q_id,
            "type": q_type,
            "question": question_text,
            "correct_answer": correct_answer,
            "hint": hint,
            "explanation": explanation,
        }
        if q_type == "mcq":
            entry["options"] = options

        normalized.append(entry)
        if len(normalized) >= MAX_QUESTIONS:
            break

    return normalized


def _build_fallback_quiz(topic_name: str, content_text: str) -> list[dict[str, Any]]:
    """Build a deterministic 5-question fallback quiz derived from the topic content."""
    headings = [
        h.strip().strip("#").strip()
        for h in re.findall(r"^#{1,4}\s+(.+)$", content_text or "", flags=re.MULTILINE)
        if h.strip()
    ]
    bold_terms = [
        t.strip()
        for t in re.findall(r"\*\*([^*]{3,60})\*\*", content_text or "")
        if t.strip()
    ]
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", re.sub(r"[#*`>_\-]+", " ", content_text or ""))
        if len(s.strip()) >= 25
    ]

    primary_concept = bold_terms[0] if bold_terms else (headings[0] if headings else topic_name)
    secondary_concept = (
        bold_terms[1]
        if len(bold_terms) > 1
        else (headings[1] if len(headings) > 1 else f"{topic_name} fundamentals")
    )
    summary_snippet = sentences[0][:160] if sentences else f"Core principles of {topic_name}."

    questions: list[dict[str, Any]] = [
        {
            "id": "q1",
            "type": "mcq",
            "question": f"Which concept is a central focus of the topic '{topic_name}'?",
            "options": [
                primary_concept,
                "Unrelated historical trivia",
                "Random formatting syntax",
                "Deprecated legacy boilerplate",
            ],
            "correct_answer": primary_concept,
            "hint": "Look at the primary heading or emphasized terms in the lesson.",
            "explanation": f"'{primary_concept}' is highlighted as a core concept in {topic_name}.",
        },
        {
            "id": "q2",
            "type": "mcq",
            "question": f"Which of the following is also covered in '{topic_name}'?",
            "options": [
                secondary_concept,
                "Off-topic marketing jargon",
                "Unconnected hardware specifications",
                "None of the concepts in this lesson",
            ],
            "correct_answer": secondary_concept,
            "hint": "Check the secondary sections and bold terms in the topic.",
            "explanation": f"'{secondary_concept}' is directly discussed within {topic_name}.",
        },
        {
            "id": "q3",
            "type": "short_answer",
            "question": f"Name the main topic being studied in this lesson.",
            "correct_answer": topic_name,
            "hint": "Refer to the title of the current lesson.",
            "explanation": f"This lesson focuses on {topic_name}.",
        },
        {
            "id": "q4",
            "type": "short_answer",
            "question": f"Identify one key term emphasized in '{topic_name}'.",
            "correct_answer": primary_concept,
            "hint": "Think of the first major concept introduced in the text.",
            "explanation": f"'{primary_concept}' is a foundational term in this lesson.",
        },
        {
            "id": "q5",
            "type": "mcq",
            "question": f"Which statement best aligns with the material in '{topic_name}'?",
            "options": [
                summary_snippet,
                "This topic intentionally omits all definitions and examples.",
                "The concepts in this topic cannot be applied in practice.",
                "None of the explanations relate to the topic title.",
            ],
            "correct_answer": summary_snippet,
            "hint": "Recall the opening explanation of the lesson.",
            "explanation": f"The lesson explicitly states: {summary_snippet}",
        },
    ]
    return questions


def get_or_generate_quiz(
    topic_id: int,
    db: Session,
    force_regenerate: bool = False,
    api_key: Optional[str] = None,
    provider_name: Optional[str] = None,
) -> dict[str, Any]:
    """Return an existing quiz for topic_id or generate one from its Content."""
    existing = db.query(TopicQuiz).filter(TopicQuiz.topic_id == topic_id).first()
    if existing and not force_regenerate:
        return existing.to_dict()

    topic = db.query(Topic).filter(Topic.id == topic_id).first()
    if not topic:
        raise LookupError(f"Topic {topic_id} not found")

    content_record = db.query(Content).filter(Content.topic_id == topic_id).first()
    content_text = (content_record.content if content_record and content_record.content else "").strip()
    if not content_text:
        raise ValueError(f"Topic {topic_id} has no content available to generate a quiz")

    questions: list[dict[str, Any]] = []
    try:
        provider = LLMProviderFactory.get_provider(provider_name=provider_name, api_key=api_key)
        prompt = (
            f"Topic Title: {topic.name}\n\n"
            f"Lesson Content:\n{content_text[:12000]}\n\n"
            "Generate a practice quiz of 6 to 8 questions (mix of 'mcq' and 'short_answer') "
            "that tests understanding of this lesson."
        )
        raw_response = provider.generate_structured(
            prompt=prompt,
            instruction=QUIZ_GENERATION_INSTRUCTION,
            output_schema=QuizGenerationOutput,
        )
        questions = _normalize_questions(_parse_quiz_json(raw_response))
    except Exception as exc:
        logger.warning("LLM quiz generation failed for topic_id=%s; using fallback: %s", topic_id, exc)

    if len(questions) < MIN_QUESTIONS:
        fallback = _build_fallback_quiz(topic.name, content_text)
        existing_ids = {q["id"] for q in questions}
        for fb_q in fallback:
            if len(questions) >= MIN_QUESTIONS:
                break
            q_copy = dict(fb_q)
            if q_copy["id"] in existing_ids:
                q_copy["id"] = f"q{len(questions) + 1}"
            existing_ids.add(q_copy["id"])
            questions.append(q_copy)

    questions_json = json.dumps(questions)
    now = datetime.utcnow()

    if existing:
        existing.questions_json = questions_json
        existing.updated_at = now
        quiz_obj = existing
    else:
        quiz_obj = TopicQuiz(
            topic_id=topic_id,
            questions_json=questions_json,
            created_at=now,
            updated_at=now,
        )
        db.add(quiz_obj)

    db.commit()
    try:
        db.refresh(quiz_obj)
    except Exception:
        pass
    return quiz_obj.to_dict()


def get_quiz_for_user(user_id: int, topic_id: int, db: Session) -> dict[str, Any]:
    """Fetch existing quiz (without auto-generating) and the user's latest attempt."""
    quiz = db.query(TopicQuiz).filter(TopicQuiz.topic_id == topic_id).first()
    latest_attempt = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user_id, QuizAttempt.topic_id == topic_id)
        .order_by(QuizAttempt.created_at.desc())
        .first()
    )
    return {
        "topic_id": topic_id,
        "questions": quiz.get_questions() if quiz else [],
        "latest_attempt": latest_attempt.to_dict() if latest_attempt else None,
    }


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_keywords(text: str) -> set[str]:
    tokens = _normalize_text(text).split()
    keywords = {tok for tok in tokens if len(tok) >= 3 and tok not in _STOPWORDS}
    return keywords if keywords else set(tokens)


def grade_answer(question: dict[str, Any], user_answer: Any) -> bool:
    """Grade an MCQ or short-answer response against the canonical correct_answer."""
    submitted = str(user_answer or "").strip()
    correct = str(question.get("correct_answer") or "").strip()
    if not submitted or not correct:
        return False

    q_type = str(question.get("type") or "mcq").lower()
    if q_type == "mcq":
        if submitted.lower() == correct.lower():
            return True
        # Support option letter selection (e.g. 'A' -> options[0])
        options = question.get("options") or []
        if len(submitted) == 1 and submitted.isalpha():
            opt_idx = ord(submitted.upper()) - ord("A")
            if 0 <= opt_idx < len(options):
                return str(options[opt_idx]).strip().lower() == correct.lower()
        return _normalize_text(submitted) == _normalize_text(correct)

    # Short-answer grading: case-insensitive normalized match or keyword overlap
    norm_sub = _normalize_text(submitted)
    norm_cor = _normalize_text(correct)
    if not norm_sub or not norm_cor:
        return False
    if norm_sub == norm_cor or norm_cor in norm_sub:
        return True

    expected_kw = _extract_keywords(correct)
    submitted_kw = _extract_keywords(submitted)
    if not expected_kw:
        return False
    overlap = len(expected_kw & submitted_kw) / len(expected_kw)
    return overlap >= 0.6


def _update_learning_progress_on_mastery(user_id: int, topic_id: int, db: Session) -> bool:
    """Mark the user's LearningProgress completed for this topic when mastery is achieved."""
    topic = db.query(Topic).filter(Topic.id == topic_id).first()
    if not topic:
        return False
    chapter = db.query(Chapter).filter(Chapter.id == topic.chapter_id).first()
    if not chapter:
        return False
    subject = db.query(Subject).filter(Subject.id == chapter.subject_id).first()
    if not subject:
        return False

    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == user_id, Enrollment.course_id == subject.course_id)
        .first()
    )
    if not enrollment:
        return False

    now = datetime.utcnow()
    progress = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.enrollment_id == enrollment.id,
            LearningProgress.topic_id == topic_id,
        )
        .first()
    )
    if progress:
        progress.completed = True
        if not progress.completed_at:
            progress.completed_at = now
        progress.last_accessed_at = now
    else:
        progress = LearningProgress(
            enrollment_id=enrollment.id,
            topic_id=topic_id,
            completed=True,
            completed_at=now,
            started_at=now,
            last_accessed_at=now,
        )
        db.add(progress)

    enrollment.last_accessed_at = now

    try:
        from utils.cache_helper import invalidate_cache

        invalidate_cache(f"progress:enrollment:{enrollment.id}")
    except Exception:
        pass

    return True


def submit_quiz_attempt(
    user_id: int,
    topic_id: int,
    answers: list[dict[str, Any]],
    db: Session,
) -> dict[str, Any]:
    """Grade submitted answers, persist QuizAttempt, and update LearningProgress if score >= 70%."""
    quiz = db.query(TopicQuiz).filter(TopicQuiz.topic_id == topic_id).first()
    if not quiz:
        raise LookupError(f"Quiz not found for topic {topic_id}")

    questions = quiz.get_questions()
    if not questions:
        raise ValueError(f"Quiz for topic {topic_id} contains no questions")

    answer_map: dict[str, str] = {}
    for item in answers or []:
        if not isinstance(item, dict):
            continue
        q_id = str(item.get("question_id") or item.get("id") or "").strip()
        if q_id:
            answer_map[q_id] = str(item.get("answer") or "")

    results: list[dict[str, Any]] = []
    correct_count = 0
    for q in questions:
        q_id = str(q.get("id") or "")
        user_ans = answer_map.get(q_id, "")
        is_correct = grade_answer(q, user_ans)
        if is_correct:
            correct_count += 1
        results.append(
            {
                "question_id": q_id,
                "user_answer": user_ans,
                "correct": is_correct,
                "correct_answer": q.get("correct_answer", ""),
                "explanation": q.get("explanation", ""),
            }
        )

    total_count = len(questions)
    score = round((correct_count / total_count) * 100.0, 2) if total_count > 0 else 0.0
    passed = score >= PASSING_SCORE_THRESHOLD

    attempt = QuizAttempt(
        user_id=user_id,
        topic_id=topic_id,
        score=score,
        correct_count=correct_count,
        total_count=total_count,
        answers_json=json.dumps(results),
        created_at=datetime.utcnow(),
    )
    db.add(attempt)

    progress_updated = False
    if passed:
        progress_updated = _update_learning_progress_on_mastery(user_id, topic_id, db)

    db.commit()
    try:
        db.refresh(attempt)
    except Exception:
        pass

    return {
        "topic_id": topic_id,
        "attempt_id": attempt.id,
        "score": score,
        "correct_count": correct_count,
        "total_count": total_count,
        "passed": passed,
        "progress_updated": progress_updated,
        "results": results,
    }
