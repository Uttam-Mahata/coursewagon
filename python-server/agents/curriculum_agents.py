from google.adk.agents import LlmAgent
from agents.schemas import CourseOutput, SubjectListOutput, ChapterListOutput, TopicListOutput


def _model(model_name: str, api_key: str = None):
    """Return a UserKeyGemini instance when a user key is provided, else model name string."""
    if api_key:
        from utils.user_gemini_model import UserKeyGemini
        return UserKeyGemini(model=model_name, api_key=api_key)
    return model_name

# --- Course Agent ---
COURSE_INSTRUCTION = """
You are an expert curriculum designer.
Your goal is to generate a course name and a comprehensive, educational description based on the user's input.
"""

def get_course_agent(model_name: str = "gemini-2.5-flash-lite", api_key: str = None):
    return LlmAgent(
        name="CourseDesigner",
        model=_model(model_name, api_key),
        instruction=COURSE_INSTRUCTION,
        output_schema=CourseOutput
    )

# --- Subject Agent ---
SUBJECT_INSTRUCTION = """
You are an expert curriculum designer.
Your task is to generate a list of relevant subjects for a given course.
Consider the course name and description.
Align with typical academic curricula (school/college/university).
Do not include the course name itself as a subject.
Keep subjects practical and relevant.
Generate a maximum of 5 core subjects.
"""

def get_subject_agent(model_name: str = "gemini-2.5-flash-lite", api_key: str = None):
    return LlmAgent(
        name="SubjectDesigner",
        model=_model(model_name, api_key),
        instruction=SUBJECT_INSTRUCTION,
        output_schema=SubjectListOutput
    )

# --- Chapter Agent ---
CHAPTER_INSTRUCTION = """
You are an expert curriculum designer.
Your task is to generate a comprehensive list of chapters for a specific subject within a course.
Consider the Course Name, Course Description, and Subject Name.
Chapters should:
1. Progress from basic to advanced.
2. Be distinct topics within the subject.
3. Follow a logical learning progression.
4. Use standard academic terminology.
5. Provide 8-15 chapters depending on scope.
"""

def get_chapter_agent(model_name: str = "gemini-2.5-flash-lite", api_key: str = None):
    return LlmAgent(
        name="ChapterDesigner",
        model=_model(model_name, api_key),
        instruction=CHAPTER_INSTRUCTION,
        output_schema=ChapterListOutput
    )

# --- Topic Agent ---
TOPIC_INSTRUCTION = """
You are an expert curriculum designer.
Your task is to generate a detailed list of topics for a specific chapter.
Consider the Course, Subject, and Chapter context.
Topics should:
1. Be specific learning points (atomic knowledge units).
2. Progress logically.
3. Include 5-10 topics per chapter.
4. Use clear, concise academic terminology.
5. Ensure comprehensive coverage of the chapter.
"""

def get_topic_agent(model_name: str = "gemini-2.5-flash-lite", api_key: str = None):
    return LlmAgent(
        name="TopicDesigner",
        model=_model(model_name, api_key),
        instruction=TOPIC_INSTRUCTION,
        output_schema=TopicListOutput
    )
