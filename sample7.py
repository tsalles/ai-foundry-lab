import asyncio
import os
from random import randint
from typing import Annotated

from dotenv import load_dotenv

from agent_framework import tool
from agent_framework.azure import AzureOpenAIResponsesClient
from azure.identity import DefaultAzureCredential
from pydantic import Field

load_dotenv()

AGENT_INSTRUCTIONS = """
You are a helpful assistant with access to a weather tool.
When asked about weather, use the get_weather tool to retrieve the current conditions.
Keep your answers concise and friendly.
"""


@tool(approval_mode="never_require")
def get_weather(
    location: Annotated[str, Field(description="The city or location to get the weather for.")],
) -> str:
    """Get the current weather conditions for a given location."""
    conditions = ["sunny", "cloudy", "rainy", "stormy", "snowy", "windy"]
    temp = randint(5, 35)
    condition = conditions[randint(0, len(conditions) - 1)]
    return f"The weather in {location} is {condition} with a temperature of {temp}°C."


def get_agent_client() -> AzureOpenAIResponsesClient:
    project_endpoint = os.getenv("AI_PROJECT_ENDPOINT", "")
    deployment_name = os.getenv("CHAT_MODEL_DEPLOYMENT_NAME", "gpt-4.1")
    return AzureOpenAIResponsesClient(
        project_endpoint=project_endpoint,
        deployment_name=deployment_name,
        credential=DefaultAzureCredential(),
    )


async def chat_loop() -> None:
    client = get_agent_client()
    agent = client.as_agent(
        name="maf-assistant",
        instructions=AGENT_INSTRUCTIONS,
        tools=get_weather,
    )
    print(f"Using agent: {agent.name}")

    session = agent.create_session()
    while True:
        user_prompt = input("You: ").strip()
        if user_prompt.lower() in {"quit", "exit"}:
            break
        if not user_prompt:
            print("Please enter a prompt.")
            continue

        result = await agent.run(user_prompt, session=session)
        print(f"Agent: {result}\n")


def main() -> None:
    try:
        asyncio.run(chat_loop())
    except Exception as ex:
        print(f"Error: {ex}")
        exit(1)


if __name__ == "__main__":
    main()
