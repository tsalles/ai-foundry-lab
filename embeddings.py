import os
from openai import AzureOpenAI
from dotenv import load_dotenv
load_dotenv()

endpoint = os.getenv("AI_EMBEDDING_ENDPOINT", "")
model_name = os.getenv("AI_EMBEDDING_MODEL_NAME", "")
deployment = os.getenv("AI_EMBEDDING_DEPLOYMENT_NAME", "")

client = AzureOpenAI( # type: ignore
    azure_deployment=deployment,
    api_version="2024-12-01-preview",
    azure_endpoint=endpoint,
    api_key=os.getenv("AI_EMBEDDING_KEY", ""),
)

response = client.embeddings.create(
    input=["first phrase","second phrase","third phrase"],
    model=deployment
)

for item in response.data:
    length = len(item.embedding)
    print(
        f"data[{item.index}]: length={length}, "
        f"[{item.embedding[0]}, {item.embedding[1]}, "
        f"..., {item.embedding[length-2]}, {item.embedding[length-1]}]"
    )
print(response.usage)