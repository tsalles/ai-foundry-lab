import os
import io
from dotenv import load_dotenv

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    MessageRole,
    ThreadRun,
    AzureAISearchTool,
    AzureAISearchQueryType
)
from azure.ai.projects.models import ConnectionType
from azure.ai.projects import AIProjectClient

load_dotenv()


def get_project_client() -> AIProjectClient:
    project_endpoint = os.getenv('AI_PROJECT_ENDPOINT', '')
    return AIProjectClient(credential=DefaultAzureCredential(),
                           endpoint=project_endpoint)


def get_agent_client() -> AgentsClient:
    project_endpoint = os.getenv('AI_PROJECT_ENDPOINT', '')
    return AgentsClient(credential=DefaultAzureCredential(),
                        endpoint=project_endpoint)


agent_instruction = """
You are an AI agent that retrieves operation catalog information from a knowledge base.
Always answer based on data you retrieve from the structured-ops-index.
You must return the operation id, operation name and corresponding score.
Use the following JSON for your output, without explanation and any additional text:

{
  "operation_id": "string",
  "operation_name": "string",
  "score": float
}
"""
def main(): 
    agent_client = get_agent_client()
    project_client = get_project_client()

    # Define the Azure AI Search connection ID and index name
    azure_ai_conn_id = project_client.connections.get_default(ConnectionType.AZURE_AI_SEARCH).id
    index_name = os.getenv('AI_SEARCH_INDEX_NAME', '')
    
    ai_search = AzureAISearchTool(
        index_connection_id=azure_ai_conn_id,
        index_name=index_name,
        query_type=AzureAISearchQueryType.VECTOR_SEMANTIC_HYBRID,  # Use VECTOR_SEMANTIC_HYBRID query type
        top_k=3,  # Retrieve the top 3 results
        filter="",  # Optional filter for search results
    )

    with agent_client: 
        agent = agent_client.create_agent(
            model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
            name="catalog-agent",
            instructions=agent_instruction,
            description="An agent that retrieves operation catalog information from a knowledge base.",
            tools=ai_search.definitions,
            tool_resources=ai_search.resources,
        )
        print(f"Using agent: {agent.name}")
        
        thread = agent_client.threads.create()
        while True:
            user_prompt = input("Enter a prompt (or type 'quit' to exit): ")
            if user_prompt.lower() == "quit":
                break
            if len(user_prompt) == 0:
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
                print(f"Last Message: {last_msg}")

        # agent_client.delete_agent(agent.id)


if __name__ == '__main__': 
    main()

