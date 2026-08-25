from typing import Union, Dict
from autogen import ConversableAgent, Agent
from zep_cloud.client import Zep
from zep_cloud import Message

from memory import DEFAULT_MIN_FACT_RATING, UserContext, build_memory_context


class ZepConversableAgent(ConversableAgent):  # Agent with Zep memory
    """A custom ConversableAgent that integrates with Zep for long-term memory."""

    def __init__(
        self,
        name: str,
        system_message: str,
        llm_config: dict,
        function_map: dict,
        human_input_mode: str,
        zep_client: Zep,
        context: UserContext,
        min_fact_rating: float = DEFAULT_MIN_FACT_RATING,
    ):
        super().__init__(
            name=name,
            system_message=system_message,
            llm_config=llm_config,
            human_input_mode=human_input_mode,
            function_map=function_map,
        )
        # Explicit identity dependencies: who owns the memory and which
        # conversation is active. The agent never learns how auth happened.
        self.zep_client = zep_client
        self.context = context
        self.min_fact_rating = min_fact_rating
        # Store the original system message as we will update it with relevant facts from Zep
        self.original_system_message = system_message
        self.register_hook(
            "process_message_before_send", self._zep_persist_assistant_messages
        )
        # Note: Persisting user messages needs to happen *before* the agent
        # processes them to fetch relevant facts. We'll handle this outside
        # the hook based on Streamlit input.

    @property
    def thread_id(self) -> str:
        return self.context.thread_id

    def _zep_persist_assistant_messages(
        self,
        message: Union[Dict, str],
        sender: Agent,
        recipient: Agent,
        silent: bool,
    ):
        """Agent sends a message to the user. Add the message to Zep."""
        if sender == self:
            if isinstance(message, dict):
                content = message.get("content", "")
            else:
                content = str(message)

            if content:
                # Truncate if exceeds Zep's 4096 character limit
                MAX_CONTENT_LENGTH = 4096
                if len(content) > MAX_CONTENT_LENGTH:
                    content = content[:MAX_CONTENT_LENGTH - 50] + "\n\n[Message truncated due to length]"

                zep_message = Message(
                    role_type="assistant",
                    role="assistant",
                    content=content,
                    metadata={"agent_name": self.name}
                )
                self.zep_client.thread.add_messages(
                    thread_id=self.context.thread_id, messages=[zep_message]
                )
        return message

    def _zep_fetch_and_update_system_message(self, query: str):
        """Fetch relevant facts (user-level + thread-level) and update system message."""
        context = build_memory_context(
            self.zep_client,
            context=self.context,
            query=query,
            min_fact_rating=self.min_fact_rating,
        )

        # Update the system message for the next inference
        self.update_system_message(
            self.original_system_message
            + f"\n\nRelevant facts about the user and prior conversation:\n{context}"
        )

    def _zep_persist_user_message(self, user_content: str, user_name: str | None = None):
        """User sends a message to the agent. Add the message to Zep."""
        if user_content:
            # Truncate if exceeds Zep's 4096 character limit
            MAX_CONTENT_LENGTH = 4096
            if len(user_content) > MAX_CONTENT_LENGTH:
                user_content = user_content[:MAX_CONTENT_LENGTH - 50] + "\n\n[Message truncated due to length]"

            metadata = {}
            if user_name:
                metadata["user_name"] = user_name

            zep_message = Message(
                role_type="user",
                role="user",
                content=user_content,
                metadata=metadata or None,
            )
            self.zep_client.thread.add_messages(
                thread_id=self.context.thread_id, messages=[zep_message]
            )
