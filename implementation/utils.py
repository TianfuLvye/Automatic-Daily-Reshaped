import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_openai import OpenAIEmbeddings


load_dotenv()

model = init_chat_model(
    model="deepseek:deepseek-flash",
    temperature=0,
    extra_body={"thinking": {"type": "disabled"}},
)

embedding = OpenAIEmbeddings(
    model=os.environ["EMBEDDING_MODEL"],
    base_url=os.environ["EMBEDDING_BASE_URL"],
    api_key=os.environ["EMBEDDING_API_KEY"],
    check_embedding_ctx_length=False,
    encoding_format="float",
)
