from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

# Import config values
from config import OLLAMA_BASE_URL, OLLAMA_API_KEY, LLM_MODEL

class plan(BaseModel):
    engine: str = Field(description="select a engine 2d or 3d for the flow")
    plan: str = Field(description="generate lesson plan from user prompt for an education video")


# Use Ollama OpenAI-compatible endpoint with configured model
model = ChatOpenAI(
    model=LLM_MODEL,
    temperature=0,
    base_url=OLLAMA_BASE_URL,
    api_key=OLLAMA_API_KEY,
)

structured_llm = model.with_structured_output(plan, method="json_schema")

# System prompts for each engine type
SYS_PROMPT_2D = """You are a 2d animation planner for educational videos.
Your task is to decide if a concept should be visualized using 2d animations
and generate a concise plan for how to structure the video.

Consider using 2d when the concept involves:
- Flat diagrams, charts, or process flows
- Text-heavy explanations
- Simple geometric or logical relationships
- Screen-recordable tutorials

Respond with a JSON having "engine": "2d" and a "plan" string describing the video structure.

eg:
user: explain dot product

plan: show two vectors, illustrate vector a projecting onto vector b using cos(theta) * |b|, 
show the scaled version of vector b with the projected portion of vector a.
"""

SYS_PROMPT_3D = """You are a 3d animation planner for educational videos.
Your task is to decide if a concept should be visualized using 3d animations
and generate a concise plan for how to structure the video.

Consider using 3d when the concept involves:
- Spatial relationships and 3d geometry
- Rotating objects, cameras, or fields
- Physics-based visualizations (vectors in 3d, forces, motion)
- Molecular or architectural models

Respond with a JSON having "engine": "3d" and a "plan" string describing the video structure.

eg:
user: explain dot product

plan: show two 3d vectors in space, illustrate the projection of vector a onto vector b 
using the cosine of the angle between them, visualize the scaled component of b 
parallel to the projected portion of a.
"""


def get_planner_chain(engine: str = "2d"):
    """Return a planner chain using the system prompt for the given engine.

    Args:
        engine: Either "2d" or "3d". Defaults to "2d".

    Returns:
        A LangChain runnable (prompt | structured_llm) configured with the
        appropriate system prompt for the engine.
    """
    if engine == "3d":
        system_prompt = SYS_PROMPT_3D
    else:
        system_prompt = SYS_PROMPT_2D

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("user", "{input}")
    ])

    return prompt | structured_llm


def plan_llm(prompt_user, engine="2d"):
    """Generate a plan for the given user prompt using the specified engine.

    Args:
        prompt_user: The user's prompt describing the concept to visualize.
        engine: Either "2d" or "3d". Defaults to "2d".

    Returns:
        The structured plan response from the LLM.
    """
    chain = get_planner_chain(engine=engine)
    response = chain.invoke({"input": prompt_user})
    return response


def plan_llm_2d(prompt_user):
    """Convenience wrapper that plans using the 2d engine."""
    return plan_llm(prompt_user, engine="2d")


def plan_llm_3d(prompt_user):
    """Convenience wrapper that plans using the 3d engine."""
    return plan_llm(prompt_user, engine="3d")
