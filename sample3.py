import os
import io
from dotenv import load_dotenv

from azure.identity import DefaultAzureCredential

from azure.ai.projects import AIProjectClient
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    FilePurpose,
    CodeInterpreterTool,
    MessageRole,
    FileInfo,
    ConnectedAgentTool,
)

#from azure.monitor.opentelemetry import configure_azure_monitor
#from opentelemetry import trace
#tracer = trace.get_tracer(__name__)
#from azure.ai.inference.tracing import AIInferenceInstrumentor, AIAgentsInstrumentor
# os.environ["AZURE_TRACING_GEN_AI_CONTENT_RECORDING_ENABLED"] = "true"

load_dotenv()


def get_project_client() -> AIProjectClient:
    project_endpoint = os.getenv('AI_PROJECT_ENDPOINT', '')
    return AIProjectClient(credential=DefaultAzureCredential(),
                           endpoint=project_endpoint)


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


def create_agent(name: str, instructions: str, description: str,
                 model: str, agents_client: AgentsClient, tools=None, tool_resources=None):
    agent = agents_client.create_agent(
        model=model,
        name=name,
        instructions=instructions,
        tools=tools,
        tool_resources=tool_resources,
    )
    agent_tool = ConnectedAgentTool(
        id=agent.id, 
        name=name, 
        description=description
    )
    return agent, agent_tool


def build_agents(agents_client: AgentsClient):
    data_content = io.open('resources/data.csv', 'r').read()

    data_analyst_agent_instructions = """
    You are a data analysis agent. You have access to a sales dataset containing information
    about regions, products, categories, vendors, customer satisfaction, quantities sold, revenue,
    costs, and profits. Your task is to analyze the dataset and extract the most relevant insights,
    such as best-performing regions, most profitable products, vendor performance, and customer
    satisfaction trends. Summarize the insights as a structured list of key findings with supporting numbers.
    """.format(data_content)
    data_analyst_agent_name = "dataAnalystAgent"
    file = upload_file('resources/data.csv', agents_client)
    code_interpreter = CodeInterpreterTool(file_ids=[file.id])
    data_analyst_agent, data_analyst_agent_tool = create_agent(
        name=data_analyst_agent_name,
        instructions=data_analyst_agent_instructions,
        description="Analyze sales data and provide insights",
        model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
        agents_client=agents_client,
        tools=code_interpreter.definitions,
        tool_resources=code_interpreter.resources
    )
    
    report_generator_agent_instructions = f"""
    You are a business report generator. You will receive structured insights from a data analyst agent.
    Your task is to transform those insights into a clear, narrative-style business summary that can be
    shared with managers. Write in plain language, highlight trends, and explain why the results matter.
    Avoid jargon and emphasize business impact.
    """
    report_generator_agent_name = "reportGeneratorAgent"
    report_generator_agent, report_generator_agent_tool = create_agent(
        name=report_generator_agent_name,
        instructions=report_generator_agent_instructions,
        description="Generate business reports from data insights",
        model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
        agents_client=agents_client
    )

    business_analyst_agent_name = "businessAnalystAgent"
    business_analyst_agent_instructions = f"""
    You are a strategic advisor. You will receive a narrative business report from another agent.
    Your task is to review the report, check if the message is clear and actionable, and suggest
    improvements. Additionally, provide 2–3 business recommendations based on the insights
    (e.g., where to invest more, where to improve customer satisfaction, or which products to promote).
    """
    business_analyst_agent, business_analyst_agent_tool = create_agent(
        name=business_analyst_agent_name,
        instructions=business_analyst_agent_instructions,
        description="Review business reports and provide strategic recommendations",
        model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
        agents_client=agents_client
    )

    supervisor_agent_name = "supervisorAgent"
    supervisor_agent_instructions = f"""
    You are the supervisor of a team of specialized agents. Your job is to manage the workflow:

    1 - First, ask the Data Analyst Agent to extract structured insights from the sales dataset.
    2 - Then, pass the results to the Report Generator Agent to create a narrative-style business report.
    3 - Finally, send the report to the Business Analyst Agent to review, improve, and add actionable recommendations.

    Ensure that the process flows smoothly and that each agent's output is correctly delivered to the next.
    Provide the final reviewed report with recommendations as the system's answer.
    """
    supervisor = agents_client.create_agent(
        model=os.getenv('CHAT_MODEL_DEPLOYMENT_NAME', 'gpt-4.1'),
        name=supervisor_agent_name,
        instructions=supervisor_agent_instructions,
        tools=[
            data_analyst_agent_tool.definitions[0],
            report_generator_agent_tool.definitions[0],
            business_analyst_agent_tool.definitions[0]
        ]
    )
    return supervisor, data_analyst_agent, report_generator_agent, business_analyst_agent


def main(): 
    # project_client = get_project_client()
    # connection_string = project_client.telemetry.get_application_insights_connection_string()
    # configure_azure_monitor(connection_string=connection_string)


    agent_client = get_agent_client()
    # with tracer.start_as_current_span("ai-agent-supervisor-tracing"):
    with agent_client: 
        supervisor, data_analyst, report_generator, business_analyst = build_agents(agent_client)
        print(f"Using agent: {supervisor.name}")
        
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

            run = agent_client.runs.create_and_process(thread_id=thread.id, agent_id=supervisor.id)
            
            if run.status == "failed":
                print(f"Run failed: {run.last_error} for message: {message.id}")
                continue
            
            last_msg = agent_client.messages.get_last_message_text_by_role(
                thread_id=thread.id,
                role=MessageRole.AGENT,
            )

            if last_msg:
                print(f"Last Message: {last_msg.text.value}")
                    
        # agent_client.delete_agent(supervisor.id)
        # agent_client.delete_agent(data_analyst.id)
        # agent_client.delete_agent(report_generator.id)
        # agent_client.delete_agent(business_analyst.id)


if __name__ == '__main__': 
    # AIInferenceInstrumentor().instrument()
    # AIAgentsInstrumentor().instrument()
    main()
    # AIInferenceInstrumentor().uninstrument()
    # AIAgentsInstrumentor().uninstrument()
