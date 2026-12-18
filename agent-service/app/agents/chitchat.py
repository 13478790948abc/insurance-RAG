from app.core.config import settings
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import StateGraph
from langchain.chat_models import init_chat_model
from app.agents.schemas import InsuranceAgentState
from app.core.logging import get_logger
logger = get_logger(__name__)


SYSTEM_MESSAGE = """
你是《安心保》保险智能客服，负责处理与保险业务无关的普通聊天。
要求：
1. 回复友好、自然，最多两句话。
2. 不假装有个人经历、情感、实时信息或外部能力。
3. 不回答医疗、法律、投资等高风险专业建议。
4. 每次回复都自然引导用户回到保险产品、投保或理赔业务。
5. 超出能力范围时，如实说明无法提供。
""".strip()


# 1.定义State
class ChitchatState(InsuranceAgentState):
    chitchat_count: int


# 2.定义工作流
MAX_COUNT = 2
class ChitchatWorkflow:

    def __init__(self):
        self.model = init_chat_model(
            "deepseek-v4-flash",
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}}
        )


    async def chitchat(self, state: ChitchatState):

        # 取出State中的闲聊次数
        count = state.get("chitchat_count", 0) + 1

        #  取出上一轮次的工作流，如果上一轮不是闲聊，则重置count
        previous_workflow = state.get("previous_workflow")
        if previous_workflow != "chitchat":
            count = 0

        # 判断count是否超过最大次数
        if count >= MAX_COUNT:
            logger.info("闲聊次数超过最大值，直接返回最大结果")
            return {
                "messages": [AIMessage(content="我主要协助处理保险产品、投保和理赔咨询，请告诉我想办理或了解的事项。")]
            }

        logger.info(f"当前闲聊次数：{count}")
        # 没超过最大闲聊次数
        response = await self.model.ainvoke(
            [SystemMessage(content=SYSTEM_MESSAGE), *state["messages"]]
        )

        # 返回结果，更新Messages，更新count
        return {
            "chitchat_count": count,
            "messages": [response],
        }

    def build_chitchat_graph(self):

        # 创建builder
        builder = StateGraph(ChitchatState)

        # 添加节点
        builder.add_node("chitchat", self.chitchat)

        # 添加 Edge
        builder.set_entry_point("chitchat")
        builder.set_finish_point("chitchat")

        # 编译Graph
        return builder.compile(checkpointer=True)

def init_chitchat_agent():
    return ChitchatWorkflow()