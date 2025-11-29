import os

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

from dotenv import load_dotenv
load_dotenv()


def get_project_client() -> AIProjectClient:
    project_endpoint = os.getenv('AI_PROJECT_ENDPOINT', '')
    return AIProjectClient(credential=DefaultAzureCredential(),
                           endpoint=project_endpoint)


def list_connections(project_client: AIProjectClient):
    connections = project_client.connections
    print("List all connections:")
    for connection in connections.list():
        print(f"{connection.name} ({connection.type})")

def get_rag_params(use_vector_index: bool = True):
    rag_params = {
        "data_sources": [
            {
                "type": "azure_search",
                "parameters": {
                    "endpoint": os.getenv('AI_SEARCH_ENDPOINT', ''),
                    "index_name": os.getenv('AI_SEARCH_INDEX_NAME', ''),
                    "authentication": {
                        "type": "api_key",
                        "key": os.getenv('AI_SEARCH_KEY', ''),
                    }
                }
            }
        ],
    }

    if use_vector_index:
        rag_params['data_sources'][0]['parameters']['query_type'] = "simple"         # type: ignore
        rag_params['data_sources'][0]['parameters']['embedding_dependency'] = {      # type: ignore
            "type": "deployment_name",
            "deployment_name": os.getenv('EMBEDDING_MODEL_DEPLOYMENT_NAME', ''),
        }

    return rag_params
    

def chat_with_openai(project_client: AIProjectClient, use_rag: bool = False) -> None:
    chat_client = project_client.get_openai_client(api_version="2024-10-21")
    rag_params = get_rag_params() if use_rag else None

    messages = [{"role": "system", "content": "You are a helpful assistant."}]
    while True:
        user_input = input("You: ")
        if user_input.lower() in {"exit", "quit"}:
            break

        messages.append({"role": "user", "content": user_input})
        response = chat_client.chat.completions.create(
            model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
            messages=messages,  # type: ignore
            extra_body=rag_params
        )
        agent_response = response.choices[0].message.content
        messages.append({"role": "assistant", "content": agent_response}) # type:ignore
        print(f"AI: {agent_response}")


def main() -> None:
    try:
        project_client = get_project_client()
        # list_connections(project_client)
        chat_with_openai(project_client, use_rag=True)
    except Exception as ex:
        print(f'Error: {ex}')
        exit(1)

if __name__ == "__main__":
    main()
