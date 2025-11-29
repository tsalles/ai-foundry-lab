import os
import base64
import mimetypes
from typing import List

from dotenv import load_dotenv

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    MessageRole,
    ThreadRun,
    MessageInputContentBlock,
    MessageInputTextBlock,
    MessageInputImageUrlBlock,
    MessageImageUrlParam,
)

load_dotenv()


def get_agent_client() -> AgentsClient:
    project_endpoint = os.getenv('AI_PROJECT_ENDPOINT', '')
    return AgentsClient(credential=DefaultAzureCredential(),
                        endpoint=project_endpoint)

def encode_image_to_base64(image_path: str) -> tuple[str, str]:
    """Reads the image bytes, returns (base64_string, mime_type)."""
    if not image_path:
        raise ValueError("Image path is empty")

    normalized_path = os.path.expanduser(image_path.strip())
    if not os.path.isfile(normalized_path):
        raise FileNotFoundError(f"Image not found: {normalized_path}")

    mime_type, _ = mimetypes.guess_type(normalized_path)
    if not mime_type:
        mime_type = "image/jpeg"

    with open(normalized_path, 'rb') as image_file:
        data = base64.b64encode(image_file.read()).decode('utf-8')

    return data, mime_type

def main(): 
    agent_client = get_agent_client()

    with agent_client: 

        agent = agent_client.create_agent(
            model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4o'), # use a model that supports image analysis, such as gpt-4o
            name="vision-data-agent",
            instructions=(
                "You are an AI agent that receives a user prompt plus an optional image. "
                "Combine the textual instructions with visual clues from the image to provide insights, "
                "descriptions, or recommended actions. Always mention how the image influenced your answer when an image is provided."
            ),
            description="Analyzes multimodal (text + image) input and returns helpful responses.",
        )
        print(f"Using agent: {agent.name}")
        
        thread = agent_client.threads.create()
        image_path = ''
        while True:
            if not image_path:
                image_path = input("Provide an image path (or press Enter to skip): ").strip() or 'resources/receipt.jpeg'
            user_prompt = input("Enter a prompt (or type 'image' to change image or 'quit' to exit): ")

            if user_prompt.lower() == "quit":
                break
            if user_prompt.lower() == "image":
                image_path = ''
                continue

            if len(user_prompt) == 0:
                print("Please enter a prompt.")
                continue

            image_data = None
            mime_type = None

            if image_path:
                try:
                    image_data, mime_type = encode_image_to_base64(image_path)
                except Exception as exc:
                    print(f"Failed to load image: {exc}")
                    continue

            content_blocks: List[MessageInputContentBlock] = []
            user_text = user_prompt.strip()
            if user_text:
                content_blocks.append(MessageInputTextBlock(text=user_text))

            if image_data:
                data_url = f"data:{mime_type};base64,{image_data}"
                image_param = MessageImageUrlParam(url=data_url)
                content_blocks.append(
                    MessageInputImageUrlBlock(image_url=image_param)
                )

            if not content_blocks:
                print("Nothing to send. Please provide text or an image.")
                continue

            message = agent_client.messages.create(
                thread_id=thread.id,
                role="user",
                content=content_blocks,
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
                print(f"Last Message: {last_msg.text.value}")

        # agent_client.delete_agent(agent.id)


if __name__ == '__main__': 
    main()

