#!/usr/bin/env python3

import os
from pathlib import Path
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
from dataclasses import asdict
from datetime import datetime
import asyncio
import json
from mcp.server.fastmcp import FastMCP

# Load .env from project root directory
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

# Read MCP configuration
MCP_MODE = os.getenv("MCP_MODE", "stdio").lower()
MCP_HOST = os.getenv("MCP_HOST", "localhost")
MCP_PORT = int(os.getenv("MCP_PORT", "9096"))

# Initialize FastMCP server at module level
if MCP_MODE == "streamable":
    mcp = FastMCP(
    name="whatsapp",
    stateless_http=True,  # Stateless for HTTP deployment
    port=MCP_PORT,
    host=MCP_HOST
    )
else:
    mcp = FastMCP("whatsapp")

from whatsapp import (
    search_contacts as whatsapp_search_contacts,
    list_messages as whatsapp_list_messages,
    list_chats as whatsapp_list_chats,
    get_chat as whatsapp_get_chat,
    get_direct_chat_by_contact as whatsapp_get_direct_chat_by_contact,
    get_contact_chats as whatsapp_get_contact_chats,
    get_last_interaction as whatsapp_get_last_interaction,
    get_message_context as whatsapp_get_message_context,
    send_message as whatsapp_send_message,
    send_file as whatsapp_send_file,
    send_audio_message as whatsapp_audio_voice_message,
    download_media as whatsapp_download_media
)

# Helper function to convert dataclasses to dicts with datetime handling
def to_dict(obj):
    """Convert dataclass to dict, handling datetime objects."""
    if obj is None:
        return None
    d = asdict(obj)
    for key, value in d.items():
        if isinstance(value, datetime):
            d[key] = value.isoformat()
    return d

# Create the MCP server with optional port configuration
def create_server(port: int = None, host: str = "localhost") -> FastMCP:
    """Create and configure the WhatsApp MCP server."""
    
    # Configure server settings based on whether we have a port
    if port:
        mcp = FastMCP(
            name="whatsapp",
            stateless_http=True,  # Stateless for HTTP deployment
            port=port,
            host=host
        )
    else:
        mcp = FastMCP(name="whatsapp")
    
    @mcp.tool()
    def search_contacts(query: str) -> List[Dict[str, Any]]:
        """Search WhatsApp contacts by name or phone number.
        
        Args:
            query: Search term to match against contact names or phone numbers
        """
        contacts = whatsapp_search_contacts(query)
        return [to_dict(contact) for contact in contacts]
    
    @mcp.tool()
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
    ) -> List[Dict[str, Any]]:
        """Get WhatsApp messages matching specified criteria with optional context.
        
        Args:
            after: Optional ISO-8601 formatted string to only return messages after this date
            before: Optional ISO-8601 formatted string to only return messages before this date
            sender_phone_number: Optional phone number to filter messages by sender
            chat_jid: Optional chat JID to filter messages by chat
            query: Optional search term to filter messages by content
            limit: Maximum number of messages to return (default 20)
            page: Page number for pagination (default 0)
            include_context: Whether to include messages before and after matches (default True)
            context_before: Number of messages to include before each match (default 1)
            context_after: Number of messages to include after each match (default 1)
        """
        messages = whatsapp_list_messages(
            after=after,
            before=before,
            sender_phone_number=sender_phone_number,
            chat_jid=chat_jid,
            query=query,
            limit=limit,
            page=page,
            include_context=include_context,
            context_before=context_before,
            context_after=context_after
        )
        return [to_dict(msg) for msg in messages]

    @mcp.tool()
    def list_chats(
        query: Optional[str] = None,
        limit: int = 20,
        page: int = 0,
        include_last_message: bool = True,
        sort_by: str = "last_active"
    ) -> List[Dict[str, Any]]:
        """Get WhatsApp chats matching specified criteria.
        
        Args:
            query: Optional search term to filter chats by name or JID
            limit: Maximum number of chats to return (default 20)
            page: Page number for pagination (default 0)
            include_last_message: Whether to include the last message in each chat (default True)
            sort_by: Field to sort results by, either "last_active" or "name" (default "last_active")
        """
        chats = whatsapp_list_chats(
            query=query,
            limit=limit,
            page=page,
            include_last_message=include_last_message,
            sort_by=sort_by
        )
        return [to_dict(chat) for chat in chats]

    @mcp.tool()
    def get_chat(chat_jid: str, include_last_message: bool = True) -> Dict[str, Any]:
        """Get WhatsApp chat metadata by JID.
        
        Args:
            chat_jid: The JID of the chat to retrieve
            include_last_message: Whether to include the last message (default True)
        """
        chat = whatsapp_get_chat(chat_jid, include_last_message)
        if chat is None:
            return {"error": "Chat not found"}
        return to_dict(chat)

    @mcp.tool()
    def get_direct_chat_by_contact(sender_phone_number: str) -> Dict[str, Any]:
        """Get WhatsApp chat metadata by sender phone number.
        
        Args:
            sender_phone_number: The phone number to search for
        """
        chat = whatsapp_get_direct_chat_by_contact(sender_phone_number)
        if chat is None:
            return {"error": "Chat not found"}
        return to_dict(chat)

    @mcp.tool()
    def get_contact_chats(jid: str, limit: int = 20, page: int = 0) -> List[Dict[str, Any]]:
        """Get all WhatsApp chats involving the contact.
        
        Args:
            jid: The contact's JID to search for
            limit: Maximum number of chats to return (default 20)
            page: Page number for pagination (default 0)
        """
        chats = whatsapp_get_contact_chats(jid, limit, page)
        return [to_dict(chat) for chat in chats]

    @mcp.tool()
    def get_last_interaction(jid: str) -> str:
        """Get most recent WhatsApp message involving the contact.
        
        Args:
            jid: The JID of the contact to search for
        """
        message = whatsapp_get_last_interaction(jid)
        return message

    @mcp.tool()
    def get_message_context(
        message_id: str,
        before: int = 5,
        after: int = 5
    ) -> Dict[str, Any]:
        """Get context around a specific WhatsApp message.
        
        Args:
            message_id: The ID of the message to get context for
            before: Number of messages to include before the target message (default 5)
            after: Number of messages to include after the target message (default 5)
        """
        context = whatsapp_get_message_context(message_id, before, after)
        return {
            "message": to_dict(context.message),
            "before": [to_dict(msg) for msg in context.before],
            "after": [to_dict(msg) for msg in context.after]
        }

    @mcp.tool()
    def send_message(
        recipient: str,
        message: str
    ) -> Dict[str, Any]:
        """Send a WhatsApp message to a person or group. For group chats use the JID.

        Args:
            recipient: The recipient - either a phone number with country code but no + or other symbols,
                    or a JID (e.g., "123456789@s.whatsapp.net" or a group JID like "123456789@g.us")
            message: The message text to send
        
        Returns:
            A dictionary containing success status and a status message
        """
        # Validate input
        if not recipient:
            return {
                "success": False,
                "message": "Recipient must be provided"
            }
        
        # Call the whatsapp_send_message function with the unified recipient parameter
        success, status_message = whatsapp_send_message(recipient, message)
        return {
            "success": success,
            "message": status_message
        }

    @mcp.tool()
    def send_file(recipient: str, media_path: str) -> Dict[str, Any]:
        """Send a file such as a picture, raw audio, video or document via WhatsApp to the specified recipient. For group messages use the JID.
        
        Args:
            recipient: The recipient - either a phone number with country code but no + or other symbols,
                    or a JID (e.g., "123456789@s.whatsapp.net" or a group JID like "123456789@g.us")
            media_path: The absolute path to the media file to send (image, video, document)
        
        Returns:
            A dictionary containing success status and a status message
        """
        
        # Call the whatsapp_send_file function
        success, status_message = whatsapp_send_file(recipient, media_path)
        return {
            "success": success,
            "message": status_message
        }

    @mcp.tool()
    def send_audio_message(recipient: str, media_path: str) -> Dict[str, Any]:
        """Send any audio file as a WhatsApp audio message to the specified recipient. For group messages use the JID. If it errors due to ffmpeg not being installed, use send_file instead.
        
        Args:
            recipient: The recipient - either a phone number with country code but no + or other symbols,
                    or a JID (e.g., "123456789@s.whatsapp.net" or a group JID like "123456789@g.us")
            media_path: The absolute path to the audio file to send (will be converted to Opus .ogg if it's not a .ogg file)
        
        Returns:
            A dictionary containing success status and a status message
        """
        success, status_message = whatsapp_audio_voice_message(recipient, media_path)
        return {
            "success": success,
            "message": status_message
        }

    @mcp.tool()
    def download_media(message_id: str, chat_jid: Optional[str] = None, return_base64: bool = False) -> Dict[str, Any]:
        """Download media from a WhatsApp message and get the local file path or base64 content.
        
        Args:
            message_id: The ID of the message containing the media
            chat_jid: Optional JID of the chat containing the message (auto-detected if not provided)
            return_base64: If True, returns base64-encoded file content instead of file path
        
        Returns:
            A dictionary containing success status, a status message, and either the file path or base64 content
        """
        result = whatsapp_download_media(message_id, chat_jid, return_base64)
        
        if result:
            if return_base64:
                return {
                    "success": True,
                    "message": "Media downloaded and encoded successfully",
                    "base64_content": result
                }
            else:
                return {
                    "success": True,
                    "message": "Media downloaded successfully",
                    "file_path": result
                }
        else:
            return {
                "success": False,
                "message": "Failed to download media"
            }

    return mcp

def main():
    """Run the WhatsApp MCP server."""
    if MCP_MODE == "streamable":
        print(f"Starting WhatsApp MCP HTTP server on {MCP_HOST}:{MCP_PORT}")
        mcp = create_server(MCP_PORT, MCP_HOST)
        mcp.run(transport="streamable-http")
    else:
        # stdio mode (default for Claude Desktop)
        mcp.run(transport="stdio")

if __name__ == "__main__":
    main()
