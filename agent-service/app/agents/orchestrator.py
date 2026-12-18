from langchain_core.messages import AIMessage, BaseMessage
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langgraph.types import Command
from app.agents.intent_router import router
from app.agents.schemas import InsuranceAgentState, Intent
from app.agents.chitchat import init_chitchat_agent
from app.agents.insurance_advisor import init_insurance_advisor

# 1.定义节点
# 1.1意图识别节点
def route_node(state: InsuranceAgentState) -> Command[Intent]:
    # 上一轮路由结果（第一轮对话时该键还不存在，用 get 兜底）
    previous_workflow=state.get("active_workflow", "")
    # 获取用户本轮提问问题
    messages = state['messages']
    # 准备上下文
    previous_ai_message = find_previous_ai_message(messages)
    context = f"上轮对话工作流:{previous_workflow}\n  上轮对话AI回复:{previous_ai_message}"

    # 路计算生成本轮路由结果
    result = router.route(messages[-1].text, context)

    # 4.1.返回str，说明是寒暄，直接返回固定回复，跳至END
    if isinstance(result, str):
        return Command(
            update={
                "messages": [AIMessage(content=result)],
                "previous_workflow": previous_workflow,
                "active_workflow": "chitchat",
            },
            goto=END,
        )

    return Command(
        update={
            "active_workflow":result.intent,
            "previous_workflow":previous_workflow,
        },
        goto=result.intent
    )

def find_previous_ai_message(messages: list[BaseMessage]) -> str:
    """查找本轮用户消息之前最近一条可展示的AI回复"""

    for message in reversed(messages[:-1]):
        # 跳过非AIMessage
        if not isinstance(message, AIMessage):
            continue
        # 跳过工具消息
        if message.tool_calls:
            continue
        # 如果是正常AIMessage，直接返回
        if message.text:
            return message.text
    # 如果是空消息
    return ""


# 1.3理赔咨询节点
def claim_node(state: InsuranceAgentState):
    return {"messages": [AIMessage("理赔功能尚未完成~")]}

# 1.5人工
def human_handoff_node(state: InsuranceAgentState):
    return {"messages": [AIMessage("你的请求已转人工，请耐心等待~")]}


# 1.6fallback
def fallback_node(state: InsuranceAgentState):
    return {"messages": [AIMessage("无法识别您的意图，请在说一遍~~~")]}


# 2.创建Graph,用 Edge连接 Node
async def init_insurance_agent(checkpointer):
    # 建造器
    builder = StateGraph(InsuranceAgentState)

    # 添加节点
    builder.add_node("route", route_node)
    chitchat_instance = init_chitchat_agent()
    builder.add_node("chitchat", chitchat_instance.chitchat)
    builder.add_node("recommendation_plan",  init_insurance_advisor())
    builder.add_node("claim", claim_node)
    builder.add_node("human_handoff", human_handoff_node)
    builder.add_node("fallback", fallback_node)

    # 添加 Edge, 连接 Node
    builder.add_edge(START, "route")
    builder.add_edge("recommendation_plan", END)
    builder.add_edge("chitchat", END)
    builder.add_edge("claim", END)
    builder.add_edge("human_handoff", END)
    builder.add_edge("fallback", END)

    # 编译图
    graph = builder.compile(checkpointer=checkpointer)
    return graph