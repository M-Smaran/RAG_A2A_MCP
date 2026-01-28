# =============================================================================
# streamlit_ui_complete.py - Complete Multi-Agent MCP UI
# =============================================================================
# 🎯 Purpose:
# Production-ready Streamlit UI for your complete multi-agent MCP system
# - Connects to OrchestratorAgent (port 10002) via A2AClient
# - Shows which A2A agents were called (TellTimeAgent, GreetingAgent)
# - Shows which MCP tools were used (from mcp_config.json)
# - ChatGPT-style sidebar with conversation history
# - Auto-save conversations
# - Beautiful badges for agents and tools
# =============================================================================

import sys
from pathlib import Path

# Add project root to path
current_file = Path(__file__).resolve()
project_root = current_file.parent.parent
sys.path.insert(0, str(project_root))

print(f"📂 Project root: {project_root}")

import streamlit as st
import asyncio
import json
from datetime import datetime
from uuid import uuid4

# Import your A2A client and models
try:
    from client.client import A2AClient
    from models.task import Task
    print("✅ Successfully imported A2AClient and Task")
except ImportError as e:
    st.error(f"❌ Import failed: {e}")
    st.error(f"Project root: {project_root}")
    st.error("Make sure client/ and models/ have __init__.py files!")
    st.stop()

# Configuration
ORCHESTRATOR_URL = "http://localhost:10002"  # Your OrchestratorAgent
CONVERSATIONS_DIR = "conversations"
Path(CONVERSATIONS_DIR).mkdir(exist_ok=True)

# Page config
st.set_page_config(
    page_title="Multi-Agent MCP Chat",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    /* Chat message styling */
    .stChatMessage {
        padding: 1rem;
        border-radius: 0.8rem;
        margin-bottom: 1rem;
    }
    
    .stChatMessage[data-testid="user-message"] {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    }
    
    .stChatMessage[data-testid="assistant-message"] {
        background: #f7f7f8;
        border: 1px solid #e0e0e0;
    }
    
    /* Sidebar dark theme */
    [data-testid="stSidebar"] {
        background: #1a1a1a !important;
    }
    
    [data-testid="stSidebar"] * {
        color: white !important;
    }
    
    /* Agent badges */
    .agent-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 12px;
        font-size: 11px;
        font-weight: 600;
        margin: 2px 4px 2px 0;
    }
    
    .badge-orchestrator { background: #667eea; color: white; }
    .badge-telltime { background: #48bb78; color: white; }
    .badge-greeting { background: #ed8936; color: white; }
    .badge-unknown { background: #718096; color: white; }
    
    /* MCP tool badges */
    .mcp-badge {
        display: inline-block;
        background: #f56565;
        color: white;
        padding: 3px 10px;
        border-radius: 8px;
        font-size: 10px;
        font-weight: 600;
        margin: 2px 4px 2px 0;
    }
    
    /* Status indicators */
    .status-dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        margin-right: 6px;
    }
    .status-connected { background: #48bb78; }
    .status-disconnected { background: #f56565; }
    
    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

# Initialize session state
if "session_id" not in st.session_state:
    st.session_state.session_id = uuid4().hex
    st.session_state.messages = []
    st.session_state.client = A2AClient(url=ORCHESTRATOR_URL)
    st.session_state.current_file = None


# =============================================================================
# Helper Functions
# =============================================================================

def save_conversation():
    """Save current conversation to JSON"""
    if not st.session_state.messages:
        return None
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"conv_{st.session_state.session_id[:8]}_{timestamp}.json"
    filepath = Path(CONVERSATIONS_DIR) / filename
    
    # Extract title from first user message
    title = "New Chat"
    for msg in st.session_state.messages:
        if msg["role"] == "user":
            title = msg["content"][:50]
            if len(msg["content"]) > 50:
                title += "..."
            break
    
    data = {
        'sessionId': st.session_state.session_id,
        'timestamp': datetime.now().isoformat(),
        'title': title,
        'messages': st.session_state.messages,
        'message_count': len(st.session_state.messages)
    }
    
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    return filename


def load_conversation(filepath):
    """Load conversation from file"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        st.session_state.session_id = data['sessionId']
        st.session_state.messages = data['messages']
        st.session_state.current_file = filepath.name
        st.rerun()
    except Exception as e:
        st.error(f"Error loading conversation: {e}")


def get_conversations():
    """Get all saved conversations"""
    conversations = []
    
    if Path(CONVERSATIONS_DIR).exists():
        for filepath in Path(CONVERSATIONS_DIR).glob("*.json"):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                conversations.append({
                    'filepath': filepath,
                    'title': data.get('title', 'Untitled')[:40],
                    'timestamp': data.get('timestamp', ''),
                    'message_count': len(data.get('messages', []))
                })
            except:
                continue
    
    conversations.sort(key=lambda x: x['timestamp'], reverse=True)
    return conversations


def parse_agent_response(task_history):
    """
    Parse task history to detect which agents/tools were used.
    This is a heuristic based on response content.
    """
    agents_used = set()
    tools_used = set()
    
    if not task_history or len(task_history) < 2:
        return list(agents_used), list(tools_used)
    
    # Get the agent's response text
    agent_message = task_history[-1]
    if agent_message.role == "agent" and agent_message.parts:
        response_text = agent_message.parts[0].text.lower()
        
        # Detect A2A agents mentioned
        if "telltimeagent" in response_text or "time agent" in response_text:
            agents_used.add("TellTimeAgent")
        if "greetingagent" in response_text or "greeting agent" in response_text:
            agents_used.add("GreetingAgent")
        
        # Detect MCP tools mentioned
        if any(word in response_text for word in ["file", "read", "write", "filesystem"]):
            tools_used.add("filesystem")
        if any(word in response_text for word in ["search", "web", "internet"]):
            tools_used.add("web_search")
        if any(word in response_text for word in ["calculate", "math", "compute"]):
            tools_used.add("calculator")
        if any(word in response_text for word in ["command", "execute", "shell"]):
            tools_used.add("shell")
    
    # Default to Orchestrator if no specific agents detected
    if not agents_used:
        agents_used.add("Orchestrator")
    
    return list(agents_used), list(tools_used)


async def send_to_orchestrator(message: str, session_id: str):
    """Send message to OrchestratorAgent via A2AClient"""
    # Create payload matching your TaskSendParams structure
    payload = {
        "id": uuid4().hex,
        "sessionId": session_id,
        "message": {
            "role": "user",
            "parts": [{"type": "text", "text": message}]
        }
    }
    
    try:
        # Send task to orchestrator using A2AClient
        task = await st.session_state.client.send_task(payload)
        
        # Extract response from task history
        if task.history and len(task.history) > 1:
            agent_message = task.history[-1]
            response_text = agent_message.parts[0].text
            
            # Parse to detect agents and tools used
            agents, tools = parse_agent_response(task.history)
            
            return {
                "response": response_text,
                "agents": agents,
                "tools": tools,
                "task_id": task.id,
                "status": task.status.state,
                "success": True
            }
        else:
            return {
                "response": "No response from orchestrator",
                "agents": ["Error"],
                "tools": [],
                "task_id": None,
                "status": "failed",
                "success": False
            }
    except Exception as e:
        return {
            "response": f"Error: {str(e)}",
            "agents": ["Error"],
            "tools": [],
            "task_id": None,
            "status": "error",
            "success": False,
            "error": str(e)
        }


def check_orchestrator_status():
    """Check if orchestrator is reachable"""
    try:
        import httpx
        response = httpx.get(
            f"{ORCHESTRATOR_URL}/.well-known/agent.json",
            timeout=2
        )
        return response.status_code == 200
    except:
        return False


# =============================================================================
# SIDEBAR - Chat History & System Info
# =============================================================================

with st.sidebar:
    st.title("🤖 Multi-Agent MCP Chat")
    
    # New chat button
    if st.button("✨ New Chat", use_container_width=True, type="primary"):
        st.session_state.session_id = uuid4().hex
        st.session_state.messages = []
        st.session_state.current_file = None
        st.rerun()
    
    st.markdown("---")
    
    # System Status
    st.subheader("⚙️ System Status")
    
    is_connected = check_orchestrator_status()
    status_dot_class = "status-connected" if is_connected else "status-disconnected"
    status_text = "Connected" if is_connected else "Disconnected"
    
    st.markdown(
        f'<span class="status-dot {status_dot_class}"></span><b>{status_text}</b>',
        unsafe_allow_html=True
    )
    st.caption(f"Orchestrator: `{ORCHESTRATOR_URL}`")
    st.caption(f"Session: `{st.session_state.session_id[:12]}...`")
    
    st.markdown("---")
    
    # Architecture Info
    with st.expander("ℹ️ System Info"):
        st.markdown("""
        **A2A Agents:**
        - 🎯 OrchestratorAgent (Routes queries)
        - ⏰ TellTimeAgent (Current time)
        - 👋 GreetingAgent (Poetic greetings)
        
        **MCP Tools** (from mcp_config.json):
        - 📁 Filesystem operations
        - 🔍 Web search
        - 🧮 Calculator
        - 🛠️ Custom tools
        
        The orchestrator uses Google ADK + Gemini to automatically route your query to the right agent or MCP tool!
        """)
    
    st.markdown("---")
    
    # Chat History
    st.subheader("📚 Chat History")
    
    conversations = get_conversations()
    
    if conversations:
        for conv in conversations[:15]:
            try:
                timestamp = datetime.fromisoformat(conv['timestamp']).strftime('%b %d, %H:%M')
            except:
                timestamp = "Unknown"
            
            col1, col2 = st.columns([4, 1])
            
            with col1:
                if st.button(
                    f"💬 {conv['title']}", 
                    key=conv['filepath'].name,
                    use_container_width=True
                ):
                    load_conversation(conv['filepath'])
            
            with col2:
                if st.button("🗑️", key=f"del_{conv['filepath'].name}"):
                    try:
                        conv['filepath'].unlink()
                        st.rerun()
                    except:
                        pass
            
            st.caption(f"📅 {timestamp} • {conv['message_count']} msgs")
            st.markdown("")
    else:
        st.info("💭 No conversations yet\n\nStart chatting to create your first conversation!")
    
    st.markdown("---")
    
    # Save button
    if st.session_state.messages and len(st.session_state.messages) >= 2:
        if st.button("💾 Save Chat", use_container_width=True):
            filename = save_conversation()
            if filename:
                st.success("✅ Saved!")
                st.rerun()


# =============================================================================
# MAIN CHAT AREA
# =============================================================================

st.title("🤖 Multi-Agent Assistant with MCP")

st.markdown("""
**Welcome!** This UI connects to your **OrchestratorAgent** which routes queries to:
- 🤖 **A2A Agents** (TellTimeAgent, GreetingAgent)
- 🛠️ **MCP Tools** (filesystem, web_search, calculator, etc.)
""")

if not is_connected:
    st.warning("⚠️ **Orchestrator not connected!** Make sure it's running on port 10002")

st.markdown("---")

# Display chat messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        
        # Show metadata for assistant messages
        if message["role"] == "assistant" and "metadata" in message:
            meta = message["metadata"]
            
            # Show agents used
            if meta.get("agents"):
                agents_html = ""
                for agent in meta["agents"]:
                    badge_class = {
                        "Orchestrator": "badge-orchestrator",
                        "TellTimeAgent": "badge-telltime",
                        "GreetingAgent": "badge-greeting"
                    }.get(agent, "badge-unknown")
                    agents_html += f'<span class="agent-badge {badge_class}">{agent}</span> '
                
                st.markdown(f"**🤖 Agents:** {agents_html}", unsafe_allow_html=True)
            
            # Show MCP tools used
            if meta.get("tools"):
                tools_html = " ".join([
                    f'<span class="mcp-badge">🛠️ {tool}</span>' 
                    for tool in meta["tools"]
                ])
                st.markdown(f"**Tools:** {tools_html}", unsafe_allow_html=True)

# Chat input
if prompt := st.chat_input("Ask me anything... (e.g., 'What time is it?' or 'Greet me')"):
    # Add user message
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })
    
    with st.chat_message("user"):
        st.markdown(prompt)
    
    # Get response from orchestrator
    with st.chat_message("assistant"):
        with st.spinner("🤔 Thinking..."):
            try:
                # Run async function
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    send_to_orchestrator(prompt, st.session_state.session_id)
                )
                loop.close()
                
                if result["success"]:
                    # Display response
                    st.markdown(result["response"])
                    
                    # Display agent badges
                    if result["agents"]:
                        agents_html = ""
                        for agent in result["agents"]:
                            badge_class = {
                                "Orchestrator": "badge-orchestrator",
                                "TellTimeAgent": "badge-telltime",
                                "GreetingAgent": "badge-greeting"
                            }.get(agent, "badge-unknown")
                            agents_html += f'<span class="agent-badge {badge_class}">{agent}</span> '
                        
                        st.markdown(f"**🤖 Agents:** {agents_html}", unsafe_allow_html=True)
                    
                    # Display MCP tool badges
                    if result["tools"]:
                        tools_html = " ".join([
                            f'<span class="mcp-badge">🛠️ {tool}</span>' 
                            for tool in result["tools"]
                        ])
                        st.markdown(f"**Tools:** {tools_html}", unsafe_allow_html=True)
                    
                    # Add to history
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": result["response"],
                        "metadata": {
                            "agents": result["agents"],
                            "tools": result["tools"],
                            "status": result["status"],
                            "task_id": result["task_id"]
                        }
                    })
                    
                    # Auto-save after each exchange
                    if len(st.session_state.messages) >= 2:
                        save_conversation()
                else:
                    st.error(f"❌ {result['response']}")
                    if "error" in result:
                        st.error(f"Details: {result['error']}")
                
            except Exception as e:
                st.error(f"❌ **Error:** {str(e)}")
                st.error("**Troubleshooting:**")
                st.error("1. Make sure OrchestratorAgent is running: `python agents/host_agent/entry.py --port 10002`")
                st.error("2. Check that client/ and models/ have __init__.py files")
                st.error("3. Verify you're running from the project root")

# Welcome message for empty chat
if not st.session_state.messages:
    st.info("""
    👋 **Welcome to Multi-Agent MCP Chat!**
    
    **🎯 Try these examples:**
    
    1. **"What time is it?"**
       → Routes to TellTimeAgent
       
    2. **"Greet me"**
       → Routes to GreetingAgent (which calls TellTimeAgent internally)
       
    3. **"Calculate 156 * 89"**
       → Uses MCP calculator tool
       
    4. **"Search for Python tutorials"**
       → Uses MCP web_search tool
       
    5. **"List files in the current directory"**
       → Uses MCP filesystem tool
    
    **💡 Tips:**
    - Watch the **agent badges** to see which agent handled your query
    - Check the **MCP tool badges** to see which tools were used
    - All conversations are **auto-saved** in the sidebar
    - The **green/red dot** shows orchestrator connection status
    """)