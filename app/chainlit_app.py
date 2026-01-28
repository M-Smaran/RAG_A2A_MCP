# =============================================================================
# chainlit_app_with_history.py - ChatGPT-Style Interface with History Sidebar
# =============================================================================

import sys
from pathlib import Path

# Add project root to Python path
current_file = Path(__file__).resolve()
if current_file.parent.name == "app":
    project_root = current_file.parent.parent
else:
    project_root = current_file.parent

sys.path.insert(0, str(project_root))

print("=" * 60)
print(f"📂 Project root: {project_root}")
print(f"📂 client/ exists: {(project_root / 'client').exists()}")
print(f"📂 models/ exists: {(project_root / 'models').exists()}")
print("=" * 60)

import chainlit as cl
from uuid import uuid4
import json
from datetime import datetime
import asyncio
from typing import Optional

try:
    from client.client import A2AClient
    from models.task import Task
    print("✅ Successfully imported modules!")
except ImportError as e:
    print(f"❌ Import failed: {e}")
    raise

# Configuration
AGENT_URL = "http://localhost:10002"
CONVERSATIONS_DIR = "chainlit_conversations"
Path(CONVERSATIONS_DIR).mkdir(exist_ok=True)


# =============================================================================
# Helper Functions
# =============================================================================

def get_all_conversations():
    """Get list of all saved conversations"""
    conversations = []
    if Path(CONVERSATIONS_DIR).exists():
        for filepath in Path(CONVERSATIONS_DIR).glob("*.json"):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # Get first user message as title
                title = "New Chat"
                for msg in data.get('messages', []):
                    if msg.get('role') == 'user':
                        title = msg.get('content', '')[:50]
                        if len(msg.get('content', '')) > 50:
                            title += '...'
                        break
                
                conversations.append({
                    'filename': filepath.name,
                    'filepath': str(filepath),
                    'title': title,
                    'timestamp': data.get('timestamp', ''),
                    'session_id': data.get('sessionId', ''),
                    'message_count': len(data.get('messages', []))
                })
            except:
                continue
    
    # Sort by timestamp, newest first
    conversations.sort(key=lambda x: x['timestamp'], reverse=True)
    return conversations


def save_conversation(session_id: str, messages: list) -> str:
    """Save conversation to file"""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"conversation_{session_id[:8]}_{timestamp}.json"
    filepath = Path(CONVERSATIONS_DIR) / filename
    
    conversation_data = {
        'sessionId': session_id,
        'timestamp': datetime.now().isoformat(),
        'messages': messages,
        'message_count': len(messages)
    }
    
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(conversation_data, f, indent=2, ensure_ascii=False)
    
    return filename


async def show_conversation_list():
    """Display conversation history in a nice format"""
    conversations = get_all_conversations()
    
    if not conversations:
        return await cl.Message(
            content="📂 **No saved conversations yet**\n\nStart chatting to create your first conversation!",
            author="System"
        ).send()
    
    # Create formatted list
    history_text = "📚 **Chat History**\n\n"
    
    for i, conv in enumerate(conversations[:20], 1):  # Show last 20
        timestamp = datetime.fromisoformat(conv['timestamp']).strftime('%b %d, %H:%M')
        history_text += f"{i}. **{conv['title']}**\n"
        history_text += f"   📅 {timestamp} • 💬 {conv['message_count']} messages\n\n"
    
    msg = await cl.Message(
        content=history_text,
        author="System"
    ).send()
    
    # Add load buttons
    actions = []
    for conv in conversations[:10]:  # Show load buttons for first 10
        actions.append(
            cl.Action(
                name=f"load_conv_{conv['filename'][:20]}",
                payload={"filepath": conv['filepath']},
                label=f"📥 {conv['title'][:30]}",
                description=f"Load conversation"
            )
        )
    
    if actions:
        msg.actions = actions
        await msg.update()


# =============================================================================
# Chainlit Event Handlers
# =============================================================================

@cl.on_chat_start
async def start():
    """Initialize chat with history sidebar"""
    session_id = uuid4().hex
    
    cl.user_session.set("session_id", session_id)
    cl.user_session.set("client", A2AClient(url=AGENT_URL))
    cl.user_session.set("message_history", [])
    cl.user_session.set("current_file", None)
    
    # Show conversation history first (like ChatGPT sidebar)
    await show_conversation_list()
    
    # Then show welcome message
    welcome_msg = await cl.Message(
        content=f"""👋 **Welcome to A2A Agent Chat!**

💡 Your chat history is shown above. Click any conversation to continue it.

📝 **Current Session:** `{session_id[:12]}...`

**What can I help you with?**""",
        author="Agent"
    ).send()
    
    # Add quick action buttons
    actions = [
        cl.Action(
            name="show_history",
            payload={"action": "history"},
            label="📚 Show History",
            description="View all conversations"
        ),
        cl.Action(
            name="new_chat",
            payload={"action": "new"},
            label="✨ New Chat",
            description="Start fresh conversation"
        ),
    ]
    
    welcome_msg.actions = actions
    await welcome_msg.update()


@cl.on_message
async def main(message: cl.Message):
    """Handle incoming messages"""
    session_id = cl.user_session.get("session_id")
    client = cl.user_session.get("client")
    message_history = cl.user_session.get("message_history", [])
    
    # Store user message
    message_history.append({
        "role": "user",
        "content": message.content,
        "timestamp": datetime.now().isoformat()
    })
    
    # Auto-save after each exchange
    current_file = cl.user_session.get("current_file")
    
    # Create response
    msg = cl.Message(content="", author="Agent")
    await msg.send()
    
    # Create payload
    payload = {
        "id": uuid4().hex,
        "sessionId": session_id,
        "message": {
            "role": "user",
            "parts": [{"type": "text", "text": message.content}]
        }
    }
    
    jsonrpc_request = {
        "jsonrpc": "2.0",
        "id": uuid4().hex,
        "method": "tasks/send",
        "params": payload
    }
    
    try:
        await msg.stream_token("🤔 ")
        await asyncio.sleep(0.2)
        
        # Send to agent
        task = await client.send_task(jsonrpc_request)
        
        msg.content = ""
        
        if task.history and len(task.history) > 1:
            reply = task.history[-1]
            response_text = reply.parts[0].text
            
            # Stream response
            words = response_text.split()
            for i, word in enumerate(words):
                await msg.stream_token(word + " ")
                if i % 5 == 0:
                    await asyncio.sleep(0.03)
            
            # Store agent message
            message_history.append({
                "role": "agent",
                "content": response_text,
                "timestamp": datetime.now().isoformat()
            })
        else:
            await msg.stream_token("❌ No response from agent")
        
        await msg.update()
        cl.user_session.set("message_history", message_history)
        
        # Auto-save conversation after each exchange
        if len(message_history) >= 2:  # At least one user + one agent message
            filename = save_conversation(session_id, message_history)
            cl.user_session.set("current_file", filename)
        
    except Exception as e:
        msg.content = f"❌ **Error:** {str(e)}\n\nCheck if agent is running at `{AGENT_URL}`"
        await msg.update()


@cl.action_callback("show_history")
async def on_show_history(action: cl.Action):
    """Show conversation history"""
    await show_conversation_list()
    await action.remove()


@cl.action_callback("new_chat")
async def on_new_chat(action: cl.Action):
    """Start new chat"""
    new_session_id = uuid4().hex
    cl.user_session.set("session_id", new_session_id)
    cl.user_session.set("message_history", [])
    cl.user_session.set("current_file", None)
    
    await cl.Message(
        content=f"""✨ **New Chat Started!**

📝 **Session:** `{new_session_id[:12]}...`

What would you like to discuss?""",
        author="System"
    ).send()
    
    await action.remove()


@cl.action_callback("load_conv_.*")
async def on_load_conversation(action: cl.Action):
    """Load a specific conversation"""
    filepath = Path(action.payload["filepath"])
    
    if not filepath.exists():
        await cl.Message(
            content="❌ Conversation not found!",
            author="System"
        ).send()
        return
    
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    cl.user_session.set("session_id", data['sessionId'])
    cl.user_session.set("message_history", data['messages'])
    cl.user_session.set("current_file", filepath.name)
    
    await cl.Message(
        content=f"""📥 **Loaded:** {filepath.name}

💬 {len(data['messages'])} messages loaded

**Conversation replay:**""",
        author="System"
    ).send()
    
    # Replay messages
    for msg in data['messages']:
        role = msg['role']
        content = msg['content']
        timestamp = datetime.fromisoformat(msg['timestamp']).strftime('%H:%M')
        
        author = "You" if role == "user" else "Agent"
        
        await cl.Message(
            content=f"*[{timestamp}]* {content}",
            author=author
        ).send()
        
        await asyncio.sleep(0.05)
    
    await cl.Message(
        content="✅ **Continue this conversation below!**",
        author="System"
    ).send()
    
    await action.remove()


@cl.on_chat_resume
async def on_resume(thread):
    """Resume conversation from thread"""
    # Show history when resuming
    await show_conversation_list()


print("\n" + "=" * 60)
print("🚀 Chainlit with ChatGPT-style history loaded!")
print("=" * 60)