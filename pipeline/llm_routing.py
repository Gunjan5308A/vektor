from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

class plan(BaseModel):
    engine: str = Field(description="select a engine 2d or 3d for the flow")
    plan: str = Field(description="generate lesson plan from uers prompt for a education video")


model = ChatOpenAI(api_key="",
                   base_url="",
                   model="")


structured_llm = structured_llm = model.with_structured_output(plan, method="json_schema")

sys_prompt = """ You  are planner agent inside a video generation workflow.
Your task is to decide between 3d and 2d model and generate a plan for how we should 
strucutere  a video on  a educational niche.

eg:
user: expain dot product

plan: show 2 vector, show vector a projecting to vector b using cosX * h, show scalling b vector with projected a vector.

response format:
{
engine: "", #uses 3d or 2d

plan: ""
}
"""

prompt = ChatPromptTemplate.from_messages([
    ("system", sys_prompt),
    ("user", "{input}")
])


chain = prompt | structured_llm

def plan_llm():
    response = chain.invoke({"input": "Provide details about the movie Inception"})
    return response