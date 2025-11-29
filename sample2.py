import os
import io
from dotenv import load_dotenv

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import FilePurpose, CodeInterpreterTool, MessageRole, ThreadRun

from azure.ai.agents.models import FileInfo

load_dotenv()


def get_agent_client() -> AgentsClient:
    project_endpoint = os.getenv('AI_PROJECT_ENDPOINT', '')
    return AgentsClient(credential=DefaultAzureCredential(),
                        endpoint=project_endpoint)


def upload_file(file_path: str, agent_client: AgentsClient) -> FileInfo:
    with io.open(file_path, 'rb') as _:
        file = agent_client.files.upload_and_poll(file_path=file_path,
                                                  purpose=FilePurpose.AGENTS)
        print(f"Uploaded {file.filename}")
        return file

def main(): 
    agent_client = get_agent_client()

    with agent_client: 

        # Upload the data file and create a CodeInterpreterTool
        try:
            file = upload_file('resources/data.csv', agent_client)
            code_interpreter = CodeInterpreterTool(file_ids=[file.id])
        except:
            code_interpreter = CodeInterpreterTool(file_ids=[])


        agent = agent_client.create_agent(
            model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
            name="data-agent",
            instructions="You are an AI agent that analyzes the data in the file that has been uploaded. Use Python code in the provided Code Interpreter to calculate statistical metrics as necessary.",
            description="An agent that analyzes data in an uploaded CSV file.",
            tools=code_interpreter.definitions,
            tool_resources=code_interpreter.resources,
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
                print(f"Last Message: {last_msg.text.value}")

        # agent_client.delete_agent(agent.id)


if __name__ == '__main__': 
    main()

