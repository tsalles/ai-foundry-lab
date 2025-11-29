import contextlib
import os
from typing import Any, List, Tuple

from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import MessageRole, ThreadRun, FileSearchTool, FilePurpose

load_dotenv()

GROUNDING_FILES = [
    "resources/intro_gen_ia.md",
    "resources/models_gen_ia.md",
]

AGENT_INSTRUCTIONS = """
You are a helpful data analyst. Always ground your answers on the uploaded knowledge file.
If the vector store does not return documents for a request, say that you have no supporting
evidence instead of guessing.
"""


def _require_env(var_name: str) -> str:
    value = os.getenv(var_name, "").strip()
    if not value:
        raise EnvironmentError(f"Environment variable '{var_name}' is required")
    return value


def _expand_existing_path(path_value: str) -> str:
    normalized = os.path.abspath(os.path.expanduser(path_value))
    if not os.path.isfile(normalized):
        raise FileNotFoundError(f"Reference file not found: {normalized}")
    return normalized


def get_agent_client() -> AgentsClient:
    endpoint = _require_env("AI_PROJECT_ENDPOINT")
    return AgentsClient(credential=DefaultAzureCredential(), endpoint=endpoint)


def prepare_vector_store(agent_client: AgentsClient, *, file_paths: List[str], store_name: str) -> Tuple[List[Any], Any]:
    uploaded_files = []
    for path in file_paths:
        uploaded_file = agent_client.files.upload_and_poll(file_path=path, purpose=FilePurpose.AGENTS)
        print(f"Uploaded reference file: {uploaded_file.filename} (id={uploaded_file.id})")
        uploaded_files.append(uploaded_file)

    vector_store = agent_client.vector_stores.create_and_poll(
        file_ids=[file.id for file in uploaded_files],
        name=store_name,
    )
    print(f"Created vector store: {vector_store.id}")

    return uploaded_files, vector_store


def create_vector_rag_agent(agent_client: AgentsClient, *, model_name: str, vector_store_id: str):
    file_search = FileSearchTool(vector_store_ids=[vector_store_id])
    agent = agent_client.create_agent(
        model=model_name,
        name="vector-rag-agent",
        instructions=AGENT_INSTRUCTIONS,
        description="Answers grounded on a project-managed vector store",
        tools=file_search.definitions,
        tool_resources=file_search.resources,
    )
    print(f"Using agent: {agent.name}")
    return agent


def chat_loop(agent_client: AgentsClient, agent, thread) -> None:
    while True:
        user_prompt = input("Ask a question about generative IA (or type 'quit'): ")
        if user_prompt.lower() == "quit":
            break
        if len(user_prompt.strip()) == 0:
            print("Please enter a prompt.")
            continue

        message = agent_client.messages.create(
            thread_id=thread.id,
            role="user",
            content=user_prompt,
        )

        run: ThreadRun = agent_client.runs.create_and_process(thread_id=thread.id, agent_id=agent.id)
        if run.status == "failed":
            print(f"Run failed: {run.last_error} for message: {message.id}")
            continue

        last_msg = agent_client.messages.get_last_message_text_by_role(
            thread_id=thread.id,
            role=MessageRole.AGENT,
        )
        if last_msg:
            print(f"\nAssistant:\n{last_msg.text.value}\n")


def main() -> None:
    model_name = os.getenv("CHAT_MODEL_DEPLOYMENT_NAME", "gpt-4.1")
    vector_store_name = os.getenv("SAMPLE6_VECTOR_STORE_NAME", "sample6-vector-store")
    normalized_paths = [_expand_existing_path(path) for path in GROUNDING_FILES]

    agent_client = get_agent_client()

    with agent_client:
        uploaded_files: List[Any] = []
        vector_store = None
        agent = None
        thread = None

        try:
            uploaded_files, vector_store = prepare_vector_store(
                agent_client=agent_client,
                file_paths=normalized_paths,
                store_name=vector_store_name,
            )

            agent = create_vector_rag_agent(
                agent_client,
                model_name=model_name,
                vector_store_id=vector_store.id,
            )

            thread = agent_client.threads.create()
            print(f"Created thread: {thread.id}")
            chat_loop(agent_client, agent, thread)

        finally:
            if agent:
                with contextlib.suppress(Exception):
                    agent_client.delete_agent(agent.id)
                    print("Deleted agent")
            if vector_store:
                with contextlib.suppress(Exception):
                    agent_client.vector_stores.delete(vector_store.id)
                    print("Deleted vector store")
            for uploaded_file in uploaded_files:
                with contextlib.suppress(Exception):
                    agent_client.files.delete(uploaded_file.id)
                    print(f"Deleted uploaded file: {uploaded_file.id}")


if __name__ == "__main__":
    main()
