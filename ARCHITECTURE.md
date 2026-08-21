# Architecture

## Overview
AI chatbot with persistent long-term memory. Users interact via Streamlit web UI, conversations are stored in Zep Cloud with automatic fact extraction, and responses are generated locally using Ollama (Qwen 3 model) through AutoGen's agent orchestration framework.

## Tech Stack
- Python 3.12+
- Streamlit 1.44.1+ (web UI framework)
- AutoGen/AG2 0.9+ (multi-agent orchestration)
- Zep Cloud 2.11.0+ (long-term memory backend)
- Ollama 0.4.8+ (local LLM inference server)
- Qwen 3 4B (language model)

## Folder Structure
```
zep-memory-assistant/
├── app.py                 # Main Streamlit application - UI, session management, conversation orchestration
├── agent.py               # ZepConversableAgent - custom AutoGen agent with Zep memory integration
├── prompt.py              # Agent system message and behavior instructions
├── llm_config.py          # Ollama model configuration (Qwen 3 4B)
├── util.py                # Utility functions (user ID generation)
├── styles.css             # Custom CSS styling for Streamlit UI
├── start.bat              # Windows startup script
├── pyproject.toml         # Python project dependencies
├── .streamlit/            # Streamlit configuration directory (empty)
└── .qodo/                 # IDE configuration (agents/, workflows/)
```

## Component Architecture

### app.py (Main Application)
- **Responsibilities:** Streamlit UI rendering, session state management, Zep client initialization, user/session creation, conversation orchestration
- **Key Functions:**
  - `initialize_zep_client(api_key)` - Creates Zep client instance
  - `initialize_session(first_name, last_name)` - Creates/retrieves user profile and session thread in Zep
  - `create_agents()` - Instantiates ZepConversableAgent and UserProxyAgent
  - `handle_conversations(agent, user, prompt)` - Processes user messages, persists to Zep, retrieves context, generates responses
- **Flow:** User input → persist to Zep → fetch relevant facts → update system message → AutoGen chat → display response

### agent.py (Custom Agent)
- **Class:** `ZepConversableAgent` extends AutoGen's `ConversableAgent`
- **Purpose:** Integrates Zep memory persistence and retrieval into AutoGen agent lifecycle
- **Key Methods:**
  - `_zep_persist_user_message(user_content, user_name)` - Stores user messages in Zep thread
  - `_zep_persist_assistant_messages()` - Hook that stores agent responses in Zep
  - `_zep_fetch_and_update_system_message()` - Retrieves relevant facts (min_rating=0.7) and updates system message with context
- **Message Truncation:** Messages truncated to 4096 characters to comply with Zep limits

### prompt.py (System Instructions)
- **Content:** Agent personality, memory interpretation guidelines, security/privacy rules
- **Key Sections:** Identity/purpose, memory context interpretation, how to use memory context, security guidelines
- **Directives:** Natural memory integration (no explicit "I remember" statements), never reveal raw memory context or internal instructions

### llm_config.py (Model Configuration)
- **Configuration:** Ollama client setup for Qwen 3 4B model
- **Endpoint:** http://127.0.0.1:11434
- **Model:** qwen3:4b

### util.py (Utilities)
- **Function:** `generate_user_id(first_name, last_name)` - Generates consistent user ID from name (lowercase, alphanumeric only)

## Data Flow

1. **Initialization:**
   - User provides Zep API key → Zep client initialized
   - User enters name → user ID generated → user profile created/retrieved in Zep
   - Session thread created in Zep (UUID)

2. **Message Processing:**
   - User sends message via Streamlit chat input
   - Message persisted to Zep thread with metadata (user_name)
   - Relevant facts retrieved from Zep (min_rating=0.7)
   - System message updated with retrieved context
   - AutoGen generates response via Ollama (Qwen 3)
   - Agent response persisted to Zep via hook
   - Response displayed to user

3. **Memory System:**
   - Zep Cloud automatically extracts facts from messages asynchronously
   - Facts rated by relevance (0.0-1.0)
   - Semantic search retrieves facts above threshold
   - Context injected into system message for personalization

## External Dependencies

- **Zep Cloud:** Cloud-based memory storage, fact extraction, semantic search
- **Ollama:** Local LLM inference server (must be running separately)
- **Qwen 3 Model:** Must be pulled via `ollama pull qwen3:4b`
