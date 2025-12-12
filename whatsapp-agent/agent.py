#!/usr/bin/env python3
"""
WhatsApp Agent - Processes new incoming messages with GPT-4.1
"""

import os
import sys
import time
import json
from datetime import datetime
from pathlib import Path
from openai import OpenAI
from contextlib import AsyncExitStack
import asyncio
from dotenv import load_dotenv

# Load environment variables
load_dotenv(Path(__file__).parent.parent / ".env")

# MCP imports
from mcp import ClientSession, StdioServerParameters
from mcp.client.streamable_http import streamablehttp_client
from mcp.client.stdio import stdio_client

# Add parent directory to path to import shared modules
sys.path.append(str(Path(__file__).parent.parent / "whatsapp-mcp-server"))

from whatsapp import get_db_connection, get_env_config

ENV_CONFIG = get_env_config()

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

# MCP Server configuration from .env
MCP_MODE = os.getenv('MCP_MODE', 'stdio')
MCP_HOST = os.getenv('MCP_HOST', 'localhost')
MCP_PORT = os.getenv('MCP_PORT', '9096')

# For client connection, use localhost instead of 0.0.0.0
client_host = 'localhost' if MCP_HOST == '0.0.0.0' else MCP_HOST
MCP_SERVER_URL = f"http://{client_host}:{MCP_PORT}/mcp"

# Tavily configuration
USE_TAVILY = os.getenv('TAVILY', 'no').lower() == 'yes'
TAVILY_CMD = os.getenv('TAVILY_CMD', 'npx')

print(f"🔧 Configuration: MCP_MODE={MCP_MODE}, connecting to {MCP_SERVER_URL}")
if USE_TAVILY:
    print(f"🔧 Tavily enabled: {TAVILY_CMD}")

# Global MCP sessions
mcp_session = None  # WhatsApp MCP session
tavily_session = None  # Tavily MCP session
exit_stack = None


async def initialize_mcp():
    """Initialize MCP connections based on configuration."""
    global mcp_session, tavily_session, exit_stack
    
    if mcp_session is not None:
        return  # Already initialized
    
    exit_stack = AsyncExitStack()
    
    try:
        # Initialize WhatsApp MCP Server
        print(f"🔌 Connecting to WhatsApp MCP server (mode: {MCP_MODE})...")
        
        if MCP_MODE == 'streamable':
            # HTTP/Streamable mode - connect to existing server
            streams_context = streamablehttp_client(url=MCP_SERVER_URL, headers={})
            streams = await exit_stack.enter_async_context(streams_context)
            read_stream, write_stream, _ = streams
        else:
            # STDIO mode - launch server process
            python_path = sys.executable
            script_path = str(Path(__file__).parent.parent / "whatsapp-mcp-server" / "main.py")
            params = StdioServerParameters(command=python_path, args=[script_path])
            streams_context = stdio_client(params)
            streams = await exit_stack.enter_async_context(streams_context)
            read_stream, write_stream = streams
        
        session_context = ClientSession(read_stream, write_stream)
        mcp_session = await exit_stack.enter_async_context(session_context)
        await mcp_session.initialize()
        
        print(f"✅ Connected to WhatsApp MCP server")
        
        # Initialize Tavily MCP Server if enabled
        if USE_TAVILY:
            try:
                print(f"🔌 Connecting to Tavily MCP server...")
                
                # Use npx to run the Tavily MCP server
                tavily_params = StdioServerParameters(
                    command='npx',
                    args=['-y', TAVILY_CMD],
                    env={
                        **os.environ,
                        'TAVILY_API_KEY': os.getenv('TAVILY_API_KEY', '')
                    }
                )
                
                tavily_streams_context = stdio_client(tavily_params)
                tavily_streams = await exit_stack.enter_async_context(tavily_streams_context)
                tavily_read, tavily_write = tavily_streams
                
                tavily_session_context = ClientSession(tavily_read, tavily_write)
                tavily_session = await exit_stack.enter_async_context(tavily_session_context)
                await tavily_session.initialize()
                
                print(f"✅ Connected to Tavily MCP server")
                
            except Exception as e:
                print(f"⚠️  Failed to connect to Tavily MCP server: {e}")
                tavily_session = None
        
    except Exception as e:
        print(f"❌ Failed to connect to MCP server: {e}")
        import traceback
        traceback.print_exc()
        raise

async def get_mcp_tools():
    """Get available tools from all MCP servers."""
    tools = []
    
    try:
        # Get WhatsApp MCP tools
        response = await mcp_session.list_tools()
        
        for tool in response.tools:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema
                },
                "_source": "whatsapp"  # Internal marker
            })
        
        print(f"📋 Loaded {len(tools)} tools from WhatsApp MCP server")
        
    except Exception as e:
        print(f"⚠️  Error loading WhatsApp MCP tools: {e}")
    
    # Get Tavily tools if available
    if tavily_session:
        try:
            tavily_response = await tavily_session.list_tools()
            tavily_count = 0
            
            for tool in tavily_response.tools:
                tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema
                    },
                    "_source": "tavily"  # Internal marker
                })
                tavily_count += 1
            
            print(f"📋 Loaded {tavily_count} tools from Tavily MCP server")
            
        except Exception as e:
            print(f"⚠️  Error loading Tavily MCP tools: {e}")
    
    return tools


async def call_mcp_tool(tool_name: str, arguments: dict, source: str = "whatsapp"):
    """Call a tool on the appropriate MCP server."""
    try:
        if source == "tavily" and tavily_session:
            result = await tavily_session.call_tool(tool_name, arguments)
        else:
            result = await mcp_session.call_tool(tool_name, arguments)
        return result.content
    except Exception as e:
        print(f"⚠️  Error calling tool {tool_name}: {e}")
        return f"Error: {e}"


def create_processed_table():
    """Create the ft_messages_processed table if it doesn't exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if ENV_CONFIG['db_engine'] == 'mysql':
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ft_messages_processed (
                mp_msg_id VARCHAR(255) PRIMARY KEY,
                mp_processed_at DATETIME NOT NULL,
                mp_dt_created DATETIME DEFAULT CURRENT_TIMESTAMP,
                mp_dt_modified DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_mp_processed_at (mp_processed_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
    else:  # sqlite
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ft_messages_processed (
                mp_msg_id TEXT PRIMARY KEY,
                mp_processed_at TIMESTAMP NOT NULL,
                mp_dt_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                mp_dt_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_mp_processed_at 
            ON ft_messages_processed(mp_processed_at)
        """)
        # SQLite trigger for mp_dt_modified
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS update_ft_messages_processed_modtime 
            AFTER UPDATE ON ft_messages_processed
            BEGIN
                UPDATE ft_messages_processed 
                SET mp_dt_modified = CURRENT_TIMESTAMP 
                WHERE mp_msg_id = NEW.mp_msg_id;
            END
        """)
    
    conn.commit()
    conn.close()
    print("✓ Table ft_messages_processed ready")


def get_last_processed_time():
    """Get the timestamp of the last processed message."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT MAX(mp_processed_at) 
        FROM ft_messages_processed
    """
    
    cursor.execute(query)
    result = cursor.fetchone()
    conn.close()
    
    if result and result[0]:
        last_time = result[0]
        # Handle MySQL datetime vs SQLite string
        if isinstance(last_time, str):
            last_time = datetime.fromisoformat(last_time)
        return last_time
    
    # If no messages processed yet, use epoch
    return datetime(1970, 1, 1)


def get_new_messages(since: datetime):
    """Get unprocessed messages received after the given timestamp."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT m.msg_whatsapp_id, m.msg_timestamp, m.msg_sender, m.msg_content, m.msg_chat_jid,
               m.msg_is_from_me, m.msg_media_type, m.msg_url, m.msg_media_key, 
               m.msg_file_sha256, m.msg_file_enc_sha256, m.msg_file_length,
               c.chat_name, c.chat_jid
        FROM ft_messages m
        JOIN di_chats c ON m.msg_chat_jid = c.chat_jid
        WHERE m.msg_timestamp > ?
          AND m.msg_is_from_me = 0
          AND m.msg_whatsapp_id NOT IN (
              SELECT mp_msg_id FROM ft_messages_processed
          )
        ORDER BY m.msg_timestamp ASC
    """
    
    if ENV_CONFIG['db_engine'] == 'mysql':
        query = query.replace('?', '%s')
    
    cursor.execute(query, (since,))
    rows = cursor.fetchall()
    conn.close()
    
    # Convert to dictionaries for easier access
    messages = []
    for row in rows:
        messages.append({
            'msg_whatsapp_id': row[0],
            'msg_timestamp': row[1],
            'msg_sender': row[2],
            'msg_content': row[3],
            'msg_chat_jid': row[4],
            'msg_is_from_me': row[5],
            'msg_media_type': row[6],
            'msg_url': row[7],
            'msg_media_key': row[8],
            'msg_file_sha256': row[9],
            'msg_file_enc_sha256': row[10],
            'msg_file_length': row[11],
            'chat_name': row[12],
            'chat_jid': row[13]
        })
    
    return messages


def mark_message_as_processed(msg_id: str):
    """Mark a message as processed."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        INSERT INTO ft_messages_processed (mp_msg_id, mp_processed_at)
        VALUES (?, ?)
    """
    
    if ENV_CONFIG['db_engine'] == 'mysql':
        query = query.replace('?', '%s')
    
    cursor.execute(query, (msg_id, datetime.now()))
    conn.commit()
    conn.close()


async def generate_response_with_mcp(msg: dict, available_tools: list) -> str:
    """Generate a response using GPT-4 with MCP tools."""
    try:
        # First, get context from previous messages
        print(f"   📚 Getting conversation context...")
        context_result = await call_mcp_tool("get_message_context", {
            "chat_jid": msg['msg_chat_jid'],
            "message_id": msg['msg_whatsapp_id'],
            "limit": 100
        })
        
        # Build context for the system
        context_text = ""
        if context_result and hasattr(context_result[0], 'text'):
            context_data = json.loads(context_result[0].text)
            if context_data.get('messages'):
                context_text = "\n\nCONVERSATION CONTEXT (last 100 messages):\n"
                for ctx_msg in context_data['messages']:
                    sender = "You" if ctx_msg.get('is_from_me') else ctx_msg.get('sender', 'Unknown')
                    content = ctx_msg.get('content', '')
                    timestamp = ctx_msg.get('timestamp', '')
                    context_text += f"[{timestamp}] {sender}: {content}\n"
        
        messages = [
            {
                "role": "system",
                "content": f"""You are an intelligent WhatsApp assistant. Your name is Axtan. You respond in a friendly and helpful manner.
You have access to WhatsApp tools to query previous messages, get conversation context, search contacts, and send messages.

FUNDAMENTAL RULE:
- Your text response will be sent AUTOMATICALLY to the user who wrote to you (the current sender).
- NEVER use send_message to respond to the current user.
- ONLY use send_message when asked to send a message to ANOTHER PERSON different from the current user.

SENDING MESSAGES TO OTHER CONTACTS (VERY IMPORTANT!):
When the user tells you "send to [Name]...", "tell [Name]...", "message [Name]..." you MUST:

STEP 1: Use search_contacts to find the contact
   - Call search_contacts with the name the user gave you
   - Example: search_contacts("Manu primo") or search_contacts("Juan")

STEP 2: Use send_message to send to the found contact
   - Use the JID you got from search_contacts
   - Send ONLY the clean message (without "tell X that...")
   - Example: If they say "Tell Juan we're meeting", you send send_message(jid_juan, "We're meeting")

STEP 3: Respond to the current user (text only, not send_message)
   - Confirm what you did: "I've sent to [Name]: \"[exact message]\""
   - Add any additional information they requested

COMPLETE EXAMPLE:
User says: "Tell María that bitcoin price is high"
You MUST do:
1. search_contacts("María") → get JID
2. send_message(jid_maria, "Bitcoin price is high")
3. Text response: "I've sent to María: \"Bitcoin price is high\""

CRITICAL! DO NOT say you sent a message without ACTUALLY using send_message. Always execute search_contacts + send_message.

CONTEXT AND PREVIOUS MESSAGES:
- You already have the complete conversation context below. Use it to give coherent responses.
- You do NOT need to call get_message_context because you already have all the information.

CURRENT INFORMATION SEARCH:
- For current information, news, or recent data, use Tavily tools (especially tavily_search_advanced).
- DO NOT mention that you're using search tools.
- DO NOT mention sources, URLs, or links unless the user EXPLICITLY asks for them.
- Present information naturally.

RESPONSE LANGUAGE:
- Analyze the complete conversation context to determine the expected language.
- By default, respond in the same language as the last message received.
- EXCEPTION: If the last message is a short confirmation ("yes", "ok", "sí", "vale"), keep the previous language.
- If you detect intentional language change (complete question in another language), switch to the new language.{context_text}"""
            },
            {
                "role": "user",
                "content": f"Chat: {msg['chat_name']}\nSender: {msg['msg_sender']}\nMessage received now: {msg['msg_content']}\n\nRespond directly to the user (your response will be sent automatically via WhatsApp)."
            }
        ]
        
        max_iterations = 10
        iteration = 0
        
        # Prepare tools for OpenAI (without _source field)
        tools_for_openai = []
        for tool in available_tools:
            clean_tool = {
                "type": tool["type"],
                "function": tool["function"]
            }
            tools_for_openai.append(clean_tool)
        
        while iteration < max_iterations:
            iteration += 1
            
            response = client.chat.completions.create(
                model="gpt-4-turbo-preview",
                messages=messages,
                tools=tools_for_openai if tools_for_openai else None,
                tool_choice="auto" if tools_for_openai else None,
                temperature=0.7,
                max_tokens=1000
            )
            
            reply = response.choices[0].message
            messages.append(reply)
            
            # If no tool calls, we're done
            if not reply.tool_calls:
                return reply.content
            
            # Process tool calls
            print(f"   🔧 GPT is calling {len(reply.tool_calls)} tool(s)...")
            tool_results = []
            
            for tool_call in reply.tool_calls:
                tool_name = tool_call.function.name
                tool_args = json.loads(tool_call.function.arguments)
                
                print(f"      → {tool_name}({json.dumps(tool_args, ensure_ascii=False)})")
                
                # Determine the tool source
                tool_source = "whatsapp"
                for tool_def in available_tools:
                    if tool_def.get("function", {}).get("name") == tool_name:
                        tool_source = tool_def.get("_source", "whatsapp")
                        break
                
                # Call the tool on the corresponding MCP server
                result = await call_mcp_tool(tool_name, tool_args, tool_source)
                
                tool_results.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": str(result)
                })
            
            messages.extend(tool_results)
        
        return "Sorry, I couldn't generate an appropriate response."
        
    except Exception as e:
        print(f"   ⚠️  Error generating response: {e}")
        return None


async def send_whatsapp_message(chat_jid: str, message: str) -> bool:
    """Send a message via WhatsApp MCP."""
    try:
        result = await call_mcp_tool("send_message", {
            "recipient": chat_jid,  # The correct parameter is 'recipient'
            "message": message
        })
        
        # Check if the result indicates success
        if result:
            print(f"   📝 MCP response: {str(result)[:200]}")
            # The result is a list of TextContent, check if there's content
            if hasattr(result[0], 'text'):
                try:
                    response_data = json.loads(result[0].text)
                    if response_data.get('success'):
                        return True
                    else:
                        print(f"   ⚠️  Send failed: {response_data.get('message', 'Unknown error')}")
                        return False
                except json.JSONDecodeError:
                    # If not JSON, it's an MCP error
                    print(f"   ⚠️  MCP error: {result[0].text}")
                    return False
        return True  # Assume success if no explicit error
        
    except Exception as e:
        print(f"   ⚠️  Error sending message: {e}")
        import traceback
        traceback.print_exc()
        return False


async def process_messages_async():
    """Main processing loop - continuously find and mark new messages."""
    print("🤖 WhatsApp Agent starting...")
    
    # Initialize MCP connection
    await initialize_mcp()
    
    # Get available tools
    available_tools = await get_mcp_tools()
    
    # Ensure table exists
    create_processed_table()
    
    # Use current time as starting point
    start_time = datetime.now()
    print(f"📅 Starting from: {start_time}")
    print("🔄 Monitoring for new messages... (Ctrl+C to stop)\n")
    
    while True:
        try:
            # Get new messages
            new_messages = get_new_messages(start_time)
            
            if new_messages:
                print(f"📬 Found {len(new_messages)} new message(s)")
                
                # Process each message
                for msg in new_messages:
                    msg_id = msg['msg_whatsapp_id']
                    msg_timestamp = msg['msg_timestamp']
                    msg_sender = msg['msg_sender']
                    msg_content = msg['msg_content']
                    msg_chat_jid = msg['msg_chat_jid']
                    chat_name = msg['chat_name']
                    
                    # Handle timestamp format
                    if isinstance(msg_timestamp, str):
                        msg_timestamp = datetime.fromisoformat(msg_timestamp)
                    
                    print(f"\n📨 Processing message:")
                    print(f"   ID: {msg_id}")
                    print(f"   From: {chat_name} ({msg_sender})")
                    print(f"   Time: {msg_timestamp}")
                    print(f"   Content: {msg_content[:100]}..." if len(msg_content) > 100 else f"   Content: {msg_content}")
                    
                    # Generate response with GPT-4 + MCP
                    print(f"   🤖 Generating response...")
                    response_text = await generate_response_with_mcp(msg, available_tools)
                    
                    if response_text:
                        print(f"   💬 Response: {response_text[:100]}..." if len(response_text) > 100 else f"   💬 Response: {response_text}")
                        
                        # Send response via WhatsApp
                        print(f"   📤 Sending response...")
                        if await send_whatsapp_message(msg_chat_jid, response_text):
                            print(f"   ✅ Response sent successfully")
                        else:
                            print(f"   ❌ Failed to send response")
                    else:
                        print(f"   ⚠️  No response generated")
                    
                    # Mark as processed
                    mark_message_as_processed(msg_id)
                    print(f"   ✓ Marked as processed")
                
                print(f"\n✅ Processed {len(new_messages)} message(s)\n")
            
            # Wait before checking again
            await asyncio.sleep(2)
            
        except KeyboardInterrupt:
            print("\n\n🛑 Agent stopped by user")
            break
        except Exception as e:
            print(f"\n❌ Error in processing loop: {e}")
            import traceback
            traceback.print_exc()
            print("⏳ Waiting 2 seconds before retry...\n")
            await asyncio.sleep(2)


def process_messages():
    """Wrapper to run async process_messages_async."""
    asyncio.run(process_messages_async())


if __name__ == "__main__":
    try:
        process_messages()
    except KeyboardInterrupt:
        print("\n\n👋 Agent stopped by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
