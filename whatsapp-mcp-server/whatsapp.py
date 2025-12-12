import sqlite3
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, List, Tuple, Any
import os.path
import requests
import json
import audio

MESSAGES_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'whatsapp-bridge', 'store', 'messages.db')

# Read configuration from project root .env file
def get_env_config() -> dict:
    """Read configuration from project root .env file."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env')
    config = {
        'api_port': '8080',
        'db_engine': 'sqlite',
        'db_host': 'localhost',
        'db_port': '3306',
        'db_user': 'root',
        'db_pass': '',
        'db_name': 'whatsapp_bridge'
    }
    
    try:
        if os.path.exists(env_path):
            with open(env_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('API_PORT='):
                        config['api_port'] = line.split('=', 1)[1].strip()
                    elif line.startswith('DB_ENGINE='):
                        config['db_engine'] = line.split('=', 1)[1].strip().lower()
                    elif line.startswith('DB_HOST='):
                        config['db_host'] = line.split('=', 1)[1].strip()
                    elif line.startswith('DB_PORT='):
                        config['db_port'] = line.split('=', 1)[1].strip()
                    elif line.startswith('DB_USER='):
                        config['db_user'] = line.split('=', 1)[1].strip()
                    elif line.startswith('DB_PASS='):
                        config['db_pass'] = line.split('=', 1)[1].strip()
                    elif line.startswith('DB_NAME='):
                        config['db_name'] = line.split('=', 1)[1].strip()
    except Exception as e:
        print(f"Warning: Could not read config from .env: {e}")
    
    return config

ENV_CONFIG = get_env_config()
WHATSAPP_API_BASE_URL = f"http://localhost:{ENV_CONFIG['api_port']}/api"

# Database connection helper
def get_db_connection():
    """Get database connection based on DB_ENGINE configuration."""
    if ENV_CONFIG['db_engine'] == 'mysql':
        import mysql.connector
        return mysql.connector.connect(
            host=ENV_CONFIG['db_host'],
            port=int(ENV_CONFIG['db_port']),
            user=ENV_CONFIG['db_user'],
            password=ENV_CONFIG['db_pass'],
            database=ENV_CONFIG['db_name']
        )
    else:  # sqlite
        return sqlite3.connect(MESSAGES_DB_PATH)

def execute_query(query: str, params: tuple = ()) -> List[Tuple]:
    """Execute a query and return results, handling both MySQL and SQLite."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Convert SQLite query to MySQL if needed
    if ENV_CONFIG['db_engine'] == 'mysql':
        # Replace SQLite syntax with MySQL syntax
        query = query.replace('?', '%s')
    
    cursor.execute(query, params)
    results = cursor.fetchall()
    conn.close()
    return results

def execute_single(query: str, params: tuple = ()) -> Optional[Tuple]:
    """Execute a query and return single result."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if ENV_CONFIG['db_engine'] == 'mysql':
        query = query.replace('?', '%s')
    
    cursor.execute(query, params)
    result = cursor.fetchone()
    conn.close()
    return result

@dataclass
class Message:
    timestamp: datetime
    sender: str
    content: str
    is_from_me: bool
    chat_jid: str
    id: str
    chat_name: Optional[str] = None
    media_type: Optional[str] = None

@dataclass
class Chat:
    jid: str
    name: Optional[str]
    last_message_time: Optional[datetime]
    last_message: Optional[str] = None
    last_sender: Optional[str] = None
    last_is_from_me: Optional[bool] = None

    @property
    def is_group(self) -> bool:
        """Determine if chat is a group based on JID pattern."""
        return self.jid.endswith("@g.us")

@dataclass
class Contact:
    phone_number: str
    name: Optional[str]
    jid: str

@dataclass
class MessageContext:
    message: Message
    before: List[Message]
    after: List[Message]

def get_sender_name(sender_jid: str) -> str:
    try:
        # First try matching by exact JID
        result = execute_single("""
            SELECT chat_name
            FROM di_chats
            WHERE chat_jid = ?
            LIMIT 1
        """, (sender_jid,))
        
        # If no result, try looking for the number within JIDs
        if not result:
            # Extract the phone number part if it's a JID
            if '@' in sender_jid:
                phone_part = sender_jid.split('@')[0]
            else:
                phone_part = sender_jid
                
            result = execute_single("""
                SELECT chat_name
                FROM di_chats
                WHERE chat_jid LIKE ?
                LIMIT 1
            """, (f"%{phone_part}%",))
        
        if result and result[0]:
            return result[0]
        else:
            return sender_jid
        
    except Exception as e:
        print(f"Database error while getting sender name: {e}")
        return sender_jid
    finally:
        if 'conn' in locals():
            conn.close()

def format_message(message: Message, show_chat_info: bool = True) -> None:
    """Print a single message with consistent formatting."""
    output = ""
    
    if show_chat_info and message.chat_name:
        output += f"[{message.timestamp:%Y-%m-%d %H:%M:%S}] Chat: {message.chat_name} "
    else:
        output += f"[{message.timestamp:%Y-%m-%d %H:%M:%S}] "
        
    content_prefix = ""
    if hasattr(message, 'media_type') and message.media_type:
        content_prefix = f"[{message.media_type} - Message ID: {message.id} - Chat JID: {message.chat_jid}] "
    
    try:
        sender_name = get_sender_name(message.sender) if not message.is_from_me else "Me"
        output += f"From: {sender_name}: {content_prefix}{message.content}\n"
    except Exception as e:
        print(f"Error formatting message: {e}")
    return output

def format_messages_list(messages: List[Message], show_chat_info: bool = True) -> None:
    output = ""
    if not messages:
        output += "No messages to display."
        return output
    
    for message in messages:
        output += format_message(message, show_chat_info)
    return output

def list_messages(
    after: Optional[str] = None,
    before: Optional[str] = None,
    sender_phone_number: Optional[str] = None,
    chat_jid: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 20,
    page: int = 0,
    include_context: bool = True,
    context_before: int = 1,
    context_after: int = 1
) -> List[Message]:
    """Get messages matching the specified criteria with optional context."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Build base query using correct column names
        query_parts = ["SELECT ft_messages.msg_timestamp, ft_messages.msg_sender, di_chats.chat_name, ft_messages.msg_content, ft_messages.msg_is_from_me, di_chats.chat_jid, ft_messages.msg_whatsapp_id, ft_messages.msg_media_type FROM ft_messages"]
        query_parts.append("JOIN di_chats ON ft_messages.msg_chat_jid = di_chats.chat_jid")
        where_clauses = []
        params = []
        
        # Add filters
        if after:
            try:
                after = datetime.fromisoformat(after)
            except ValueError:
                raise ValueError(f"Invalid date format for 'after': {after}. Please use ISO-8601 format.")
            
            where_clauses.append("ft_messages.msg_timestamp > ?")
            params.append(after)

        if before:
            try:
                before = datetime.fromisoformat(before)
            except ValueError:
                raise ValueError(f"Invalid date format for 'before': {before}. Please use ISO-8601 format.")
            
            where_clauses.append("ft_messages.msg_timestamp < ?")
            params.append(before)

        if sender_phone_number:
            where_clauses.append("ft_messages.msg_sender = ?")
            params.append(sender_phone_number)
            
        if chat_jid:
            where_clauses.append("ft_messages.msg_chat_jid = ?")
            params.append(chat_jid)
            
        if query:
            where_clauses.append("LOWER(ft_messages.msg_content) LIKE LOWER(?)")
            params.append(f"%{query}%")
            
        if where_clauses:
            query_parts.append("WHERE " + " AND ".join(where_clauses))
            
        # Add pagination
        offset = page * limit
        query_parts.append("ORDER BY ft_messages.msg_timestamp DESC")
        query_parts.append("LIMIT ? OFFSET ?")
        params.extend([limit, offset])
        
        # Convert query for MySQL if needed
        final_query = " ".join(query_parts)
        if ENV_CONFIG['db_engine'] == 'mysql':
            final_query = final_query.replace('?', '%s')
        
        cursor.execute(final_query, tuple(params))
        messages = cursor.fetchall()
        
        result = []
        for msg in messages:
            # Handle timestamp - MySQL returns datetime object, SQLite returns string
            msg_timestamp = msg[0]
            if isinstance(msg_timestamp, str):
                msg_timestamp = datetime.fromisoformat(msg_timestamp)
            
            message = Message(
                timestamp=msg_timestamp,
                sender=msg[1],
                chat_name=msg[2],
                content=msg[3],
                is_from_me=msg[4],
                chat_jid=msg[5],
                id=msg[6],
                media_type=msg[7]
            )
            result.append(message)
            
        if include_context and result:
            # Add context for each message
            messages_with_context = []
            for msg in result:
                context = get_message_context(msg.id, context_before, context_after)
                messages_with_context.extend(context.before)
                messages_with_context.append(context.message)
                messages_with_context.extend(context.after)
            
            return messages_with_context
            
        # Return messages without context
        return result    
        
    except Exception as e:
        print(f"Database error: {e}")
        import traceback
        traceback.print_exc()
        return []
    finally:
        if 'conn' in locals():
            conn.close()


def get_message_context(
    message_id: str,
    before: int = 5,
    after: int = 5
) -> MessageContext:
    """Get context around a specific message."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get the target message first
        query1 = """
            SELECT ft_messages.msg_timestamp, ft_messages.msg_sender, di_chats.chat_name, ft_messages.msg_content, 
                   ft_messages.msg_is_from_me, di_chats.chat_jid, ft_messages.msg_whatsapp_id, ft_messages.msg_chat_jid, ft_messages.msg_media_type
            FROM ft_messages
            JOIN di_chats ON ft_messages.msg_chat_jid = di_chats.chat_jid
            WHERE ft_messages.msg_whatsapp_id = ?
        """
        if ENV_CONFIG['db_engine'] == 'mysql':
            query1 = query1.replace('?', '%s')
            
        cursor.execute(query1, (message_id,))
        msg_data = cursor.fetchone()
        
        if not msg_data:
            raise ValueError(f"Message with ID {message_id} not found")
        
        # Handle timestamp
        msg_timestamp = msg_data[0]
        if isinstance(msg_timestamp, str):
            msg_timestamp = datetime.fromisoformat(msg_timestamp)
            
        target_message = Message(
            timestamp=msg_timestamp,
            sender=msg_data[1],
            chat_name=msg_data[2],
            content=msg_data[3],
            is_from_me=msg_data[4],
            chat_jid=msg_data[5],
            id=msg_data[6],
            media_type=msg_data[8]
        )
        
        # Get messages before
        query2 = """
            SELECT ft_messages.msg_timestamp, ft_messages.msg_sender, di_chats.chat_name, ft_messages.msg_content, 
                   ft_messages.msg_is_from_me, di_chats.chat_jid, ft_messages.msg_whatsapp_id, ft_messages.msg_media_type
            FROM ft_messages
            JOIN di_chats ON ft_messages.msg_chat_jid = di_chats.chat_jid
            WHERE ft_messages.msg_chat_jid = ? AND ft_messages.msg_timestamp < ?
            ORDER BY ft_messages.msg_timestamp DESC
            LIMIT ?
        """
        if ENV_CONFIG['db_engine'] == 'mysql':
            query2 = query2.replace('?', '%s')
            
        cursor.execute(query2, (msg_data[7], msg_data[0], before))
        
        before_messages = []
        for msg in cursor.fetchall():
            ts = msg[0]
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
            before_messages.append(Message(
                timestamp=ts,
                sender=msg[1],
                chat_name=msg[2],
                content=msg[3],
                is_from_me=msg[4],
                chat_jid=msg[5],
                id=msg[6],
                media_type=msg[7]
            ))
        
        # Get messages after
        query3 = """
            SELECT ft_messages.msg_timestamp, ft_messages.msg_sender, di_chats.chat_name, ft_messages.msg_content, 
                   ft_messages.msg_is_from_me, di_chats.chat_jid, ft_messages.msg_whatsapp_id, ft_messages.msg_media_type
            FROM ft_messages
            JOIN di_chats ON ft_messages.msg_chat_jid = di_chats.chat_jid
            WHERE ft_messages.msg_chat_jid = ? AND ft_messages.msg_timestamp > ?
            ORDER BY ft_messages.msg_timestamp ASC
            LIMIT ?
        """
        if ENV_CONFIG['db_engine'] == 'mysql':
            query3 = query3.replace('?', '%s')
            
        cursor.execute(query3, (msg_data[7], msg_data[0], after))
        
        after_messages = []
        for msg in cursor.fetchall():
            ts = msg[0]
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
            after_messages.append(Message(
                timestamp=ts,
                sender=msg[1],
                chat_name=msg[2],
                content=msg[3],
                is_from_me=msg[4],
                chat_jid=msg[5],
                id=msg[6],
                media_type=msg[7]
            ))
        
        return MessageContext(
            message=target_message,
            before=before_messages,
            after=after_messages
        )
        
    except Exception as e:
        print(f"Database error: {e}")
        raise
    finally:
        if 'conn' in locals():
            conn.close()


def list_chats(
    query: Optional[str] = None,
    limit: int = 20,
    page: int = 0,
    include_last_message: bool = True,
    sort_by: str = "last_active"
) -> List[Chat]:
    """Get chats matching the specified criteria."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Build base query using correct column names
        query_parts = ["""
            SELECT 
                di_chats.chat_jid,
                di_chats.chat_name,
                di_chats.chat_last_message_time,
                ft_messages.msg_content as last_message,
                ft_messages.msg_sender as last_sender,
                ft_messages.msg_is_from_me as last_is_from_me
            FROM di_chats
        """]
        
        if include_last_message:
            query_parts.append("""
                LEFT JOIN ft_messages ON di_chats.chat_jid = ft_messages.msg_chat_jid 
                AND di_chats.chat_last_message_time = ft_messages.msg_timestamp
            """)
            
        where_clauses = []
        params = []
        
        if query:
            where_clauses.append("(LOWER(di_chats.chat_name) LIKE LOWER(?) OR di_chats.chat_jid LIKE ?)")
            params.extend([f"%{query}%", f"%{query}%"])
            
        if where_clauses:
            query_parts.append("WHERE " + " AND ".join(where_clauses))
            
        # Add sorting
        order_by = "di_chats.chat_last_message_time DESC" if sort_by == "last_active" else "di_chats.chat_name"
        query_parts.append(f"ORDER BY {order_by}")
        
        # Add pagination
        offset = (page ) * limit
        query_parts.append("LIMIT ? OFFSET ?")
        params.extend([limit, offset])
        
        # Convert query for MySQL if needed
        final_query = " ".join(query_parts)
        if ENV_CONFIG['db_engine'] == 'mysql':
            final_query = final_query.replace('?', '%s')
        
        cursor.execute(final_query, tuple(params))
        chats = cursor.fetchall()
        
        result = []
        for chat_data in chats:
            # Handle timestamp - MySQL returns datetime object, SQLite returns string
            last_msg_time = chat_data[2]
            if last_msg_time and isinstance(last_msg_time, str):
                last_msg_time = datetime.fromisoformat(last_msg_time)
            
            chat = Chat(
                jid=chat_data[0],
                name=chat_data[1],
                last_message_time=last_msg_time,
                last_message=chat_data[3],
                last_sender=chat_data[4],
                last_is_from_me=chat_data[5]
            )
            result.append(chat)
            
        return result
        
    except Exception as e:
        print(f"Database error: {e}")
        return []
    finally:
        if 'conn' in locals():
            conn.close()


def search_contacts(query: str) -> List[Contact]:
    """Search contacts by name or phone number."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Split query into characters to support partial matching
        search_pattern = '%' + query + '%'
        
        final_query = """
            SELECT DISTINCT 
                chat_jid,
                chat_name
            FROM di_chats
            WHERE 
                (LOWER(chat_name) LIKE LOWER(?) OR LOWER(chat_jid) LIKE LOWER(?))
                AND chat_jid NOT LIKE '%@g.us'
            ORDER BY chat_name, chat_jid
            LIMIT 50
        """
        
        if ENV_CONFIG['db_engine'] == 'mysql':
            final_query = final_query.replace('?', '%s')
        
        cursor.execute(final_query, (search_pattern, search_pattern))
        
        contacts = cursor.fetchall()
        
        result = []
        for contact_data in contacts:
            contact = Contact(
                phone_number=contact_data[0].split('@')[0],
                name=contact_data[1],
                jid=contact_data[0]
            )
            result.append(contact)
            
        return result
        
    except Exception as e:
        print(f"Database error: {e}")
        return []
    finally:
        if 'conn' in locals():
            conn.close()


def get_contact_chats(jid: str, limit: int = 20, page: int = 0) -> List[Chat]:
    """Get all chats involving the contact.
    
    Args:
        jid: The contact's JID to search for
        limit: Maximum number of chats to return (default 20)
        page: Page number for pagination (default 0)
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = """
            SELECT DISTINCT
                c.chat_jid,
                c.chat_name,
                c.chat_last_message_time,
                m.msg_content as last_message,
                m.msg_sender as last_sender,
                m.msg_is_from_me as last_is_from_me
            FROM di_chats c
            JOIN ft_messages m ON c.chat_jid = m.msg_chat_jid
            WHERE m.msg_sender = ? OR c.chat_jid = ?
            ORDER BY c.chat_last_message_time DESC
            LIMIT ? OFFSET ?
        """
        
        if ENV_CONFIG['db_engine'] == 'mysql':
            query = query.replace('?', '%s')
        
        cursor.execute(query, (jid, jid, limit, page * limit))
        
        chats = cursor.fetchall()
        
        result = []
        for chat_data in chats:
            # Handle timestamp
            last_msg_time = chat_data[2]
            if last_msg_time and isinstance(last_msg_time, str):
                last_msg_time = datetime.fromisoformat(last_msg_time)
            
            chat = Chat(
                jid=chat_data[0],
                name=chat_data[1],
                last_message_time=last_msg_time,
                last_message=chat_data[3],
                last_sender=chat_data[4],
                last_is_from_me=chat_data[5]
            )
            result.append(chat)
            
        return result
        
    except Exception as e:
        print(f"Database error: {e}")
        return []
    finally:
        if 'conn' in locals():
            conn.close()


def get_last_interaction(jid: str) -> str:
    """Get most recent message involving the contact."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = """
            SELECT 
                m.msg_timestamp,
                m.msg_sender,
                c.chat_name,
                m.msg_content,
                m.msg_is_from_me,
                c.chat_jid,
                m.msg_whatsapp_id,
                m.msg_media_type
            FROM ft_messages m
            JOIN di_chats c ON m.msg_chat_jid = c.chat_jid
            WHERE m.msg_sender = ? OR c.chat_jid = ?
            ORDER BY m.msg_timestamp DESC
            LIMIT 1
        """
        
        if ENV_CONFIG['db_engine'] == 'mysql':
            query = query.replace('?', '%s')
        
        cursor.execute(query, (jid, jid))
        
        msg_data = cursor.fetchone()
        
        if not msg_data:
            return "No messages found for this contact"
        
        # Handle timestamp - MySQL returns datetime object, SQLite returns string
        msg_timestamp = msg_data[0]
        if isinstance(msg_timestamp, str):
            msg_timestamp = datetime.fromisoformat(msg_timestamp)
            
        message = Message(
            timestamp=msg_timestamp,
            sender=msg_data[1],
            chat_name=msg_data[2],
            content=msg_data[3],
            is_from_me=msg_data[4],
            chat_jid=msg_data[5],
            id=msg_data[6],
            media_type=msg_data[7]
        )
        
        return format_message(message)
        
    except Exception as e:
        print(f"Database error: {e}")
        return f"Error retrieving message: {str(e)}"
    finally:
        if 'conn' in locals():
            conn.close()


def get_chat(chat_jid: str, include_last_message: bool = True) -> Optional[Chat]:
    """Get chat metadata by JID."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = """
            SELECT 
                c.chat_jid,
                c.chat_name,
                c.chat_last_message_time,
                m.msg_content as last_message,
                m.msg_sender as last_sender,
                m.msg_is_from_me as last_is_from_me
            FROM di_chats c
        """
        
        if include_last_message:
            query += """
                LEFT JOIN ft_messages m ON c.chat_jid = m.msg_chat_jid 
                AND c.chat_last_message_time = m.msg_timestamp
            """
            
        query += " WHERE c.chat_jid = ?"
        
        if ENV_CONFIG['db_engine'] == 'mysql':
            query = query.replace('?', '%s')
        
        cursor.execute(query, (chat_jid,))
        chat_data = cursor.fetchone()
        
        if not chat_data:
            return None
        
        # Handle timestamp
        last_msg_time = chat_data[2]
        if last_msg_time and isinstance(last_msg_time, str):
            last_msg_time = datetime.fromisoformat(last_msg_time)
            
        return Chat(
            jid=chat_data[0],
            name=chat_data[1],
            last_message_time=last_msg_time,
            last_message=chat_data[3],
            last_sender=chat_data[4],
            last_is_from_me=chat_data[5]
        )
        
    except Exception as e:
        print(f"Database error: {e}")
        return None
    finally:
        if 'conn' in locals():
            conn.close()


def get_direct_chat_by_contact(sender_phone_number: str) -> Optional[Chat]:
    """Get chat metadata by sender phone number."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = """
            SELECT 
                c.chat_jid,
                c.chat_name,
                c.chat_last_message_time,
                m.msg_content as last_message,
                m.msg_sender as last_sender,
                m.msg_is_from_me as last_is_from_me
            FROM di_chats c
            LEFT JOIN ft_messages m ON c.chat_jid = m.msg_chat_jid 
                AND c.chat_last_message_time = m.msg_timestamp
            WHERE c.chat_jid LIKE ? AND c.chat_jid NOT LIKE '%@g.us'
            LIMIT 1
        """
        
        # Convert query parameters for MySQL
        if ENV_CONFIG['db_engine'] == 'mysql':
            query = query.replace('?', '%s')
        
        cursor.execute(query, (f"%{sender_phone_number}%",))
        chat_data = cursor.fetchone()
        
        if not chat_data:
            return None
        
        # Handle timestamp
        last_msg_time = chat_data[2]
        if last_msg_time and isinstance(last_msg_time, str):
            last_msg_time = datetime.fromisoformat(last_msg_time)
            
        return Chat(
            jid=chat_data[0],
            name=chat_data[1],
            last_message_time=last_msg_time,
            last_message=chat_data[3],
            last_sender=chat_data[4],
            last_is_from_me=chat_data[5]
        )
        
    except Exception as e:
        print(f"Database error: {e}")
        return None
    finally:
        if 'conn' in locals():
            conn.close()

def send_message(recipient: str, message: str) -> Tuple[bool, str]:
    try:
        # Validate input
        if not recipient:
            return False, "Recipient must be provided"
        
        url = f"{WHATSAPP_API_BASE_URL}/send"
        payload = {
            "recipient": recipient,
            "message": message,
        }
        
        response = requests.post(url, json=payload)
        
        # Check if the request was successful
        if response.status_code == 200:
            result = response.json()
            return result.get("success", False), result.get("message", "Unknown response")
        else:
            return False, f"Error: HTTP {response.status_code} - {response.text}"
            
    except requests.RequestException as e:
        return False, f"Request error: {str(e)}"
    except json.JSONDecodeError:
        return False, f"Error parsing response: {response.text}"
    except Exception as e:
        return False, f"Unexpected error: {str(e)}"

def send_file(recipient: str, media_path: str) -> Tuple[bool, str]:
    try:
        # Validate input
        if not recipient:
            return False, "Recipient must be provided"
        
        if not media_path:
            return False, "Media path must be provided"
        
        if not os.path.isfile(media_path):
            return False, f"Media file not found: {media_path}"
        
        url = f"{WHATSAPP_API_BASE_URL}/send"
        payload = {
            "recipient": recipient,
            "media_path": media_path
        }
        
        response = requests.post(url, json=payload)
        
        # Check if the request was successful
        if response.status_code == 200:
            result = response.json()
            return result.get("success", False), result.get("message", "Unknown response")
        else:
            return False, f"Error: HTTP {response.status_code} - {response.text}"
            
    except requests.RequestException as e:
        return False, f"Request error: {str(e)}"
    except json.JSONDecodeError:
        return False, f"Error parsing response: {response.text}"
    except Exception as e:
        return False, f"Unexpected error: {str(e)}"

def send_audio_message(recipient: str, media_path: str) -> Tuple[bool, str]:
    try:
        # Validate input
        if not recipient:
            return False, "Recipient must be provided"
        
        if not media_path:
            return False, "Media path must be provided"
        
        if not os.path.isfile(media_path):
            return False, f"Media file not found: {media_path}"

        if not media_path.endswith(".ogg"):
            try:
                media_path = audio.convert_to_opus_ogg_temp(media_path)
            except Exception as e:
                return False, f"Error converting file to opus ogg. You likely need to install ffmpeg: {str(e)}"
        
        url = f"{WHATSAPP_API_BASE_URL}/send"
        payload = {
            "recipient": recipient,
            "media_path": media_path
        }
        
        response = requests.post(url, json=payload)
        
        # Check if the request was successful
        if response.status_code == 200:
            result = response.json()
            return result.get("success", False), result.get("message", "Unknown response")
        else:
            return False, f"Error: HTTP {response.status_code} - {response.text}"
            
    except requests.RequestException as e:
        return False, f"Request error: {str(e)}"
    except json.JSONDecodeError:
        return False, f"Error parsing response: {response.text}"
    except Exception as e:
        return False, f"Unexpected error: {str(e)}"

def download_media(message_id: str, chat_jid: Optional[str] = None, return_base64: bool = False) -> Optional[str]:
    """Download media from a message and return the local file path or base64 content.
    
    Args:
        message_id: The ID of the message containing the media
        chat_jid: The JID of the chat containing the message (optional, will be auto-detected if not provided)
        return_base64: If True, returns base64-encoded file content instead of file path
    
    Returns:
        The local file path if return_base64=False, or base64-encoded content if return_base64=True
        Returns None if download fails
    """
    try:
        import base64
        
        # If chat_jid not provided, look it up in the database
        if not chat_jid:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = "SELECT msg_chat_jid FROM ft_messages WHERE msg_whatsapp_id = ?"
            if ENV_CONFIG['db_engine'] == 'mysql':
                query = query.replace('?', '%s')
            
            cursor.execute(query, (message_id,))
            result = cursor.fetchone()
            conn.close()
            
            if not result:
                print(f"Message {message_id} not found in database")
                return None
            
            chat_jid = result[0]
            print(f"Auto-detected chat_jid: {chat_jid} for message {message_id}")
        
        url = f"{WHATSAPP_API_BASE_URL}/download"
        payload = {
            "message_id": message_id,
            "chat_jid": chat_jid
        }
        
        response = requests.post(url, json=payload)
        
        if response.status_code == 200:
            result = response.json()
            if result.get("success", False):
                path = result.get("path")
                print(f"Media downloaded successfully: {path}")
                
                # If base64 is requested, read the file and encode it
                if return_base64:
                    if not os.path.exists(path):
                        print(f"File not found: {path}")
                        return None
                    
                    with open(path, 'rb') as f:
                        file_content = f.read()
                        b64_content = base64.b64encode(file_content).decode('utf-8')
                        print(f"File encoded to base64 ({len(b64_content)} characters)")
                        return b64_content
                
                return path
            else:
                print(f"Download failed: {result.get('message', 'Unknown error')}")
                return None
        else:
            print(f"Error: HTTP {response.status_code} - {response.text}")
            return None
            
    except requests.RequestException as e:
        print(f"Request error: {str(e)}")
        return None
    except json.JSONDecodeError:
        print(f"Error parsing response: {response.text}")
        return None
    except Exception as e:
        print(f"Unexpected error: {str(e)}")
        return None
