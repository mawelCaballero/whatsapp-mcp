-- WhatsApp Bridge SQLite Database Schema
-- This schema defines the database structure for storing WhatsApp chats and messages
-- SQLite version with same nomenclature as MySQL

-- Drop tables if they exist (for clean re-initialization)
DROP TABLE IF EXISTS ft_messages;
DROP TABLE IF EXISTS di_chats;

-- Chats table: stores information about conversations
CREATE TABLE IF NOT EXISTS di_chats (
    chat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_jid TEXT NOT NULL UNIQUE,
    chat_name TEXT,
    chat_last_message_time TIMESTAMP,
    chat_dt_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    chat_dt_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Messages table: stores individual messages
CREATE TABLE IF NOT EXISTS ft_messages (
    msg_id INTEGER PRIMARY KEY AUTOINCREMENT,
    msg_whatsapp_id TEXT NOT NULL,
    msg_chat_jid TEXT NOT NULL,
    msg_sender TEXT,
    msg_content TEXT,
    msg_timestamp TIMESTAMP NOT NULL,
    msg_is_from_me BOOLEAN DEFAULT 0,
    msg_media_type TEXT,
    msg_filename TEXT,
    msg_url TEXT,
    msg_media_key BLOB,
    msg_file_sha256 BLOB,
    msg_file_enc_sha256 BLOB,
    msg_file_length INTEGER,
    msg_dt_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    msg_dt_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(msg_whatsapp_id, msg_chat_jid),
    FOREIGN KEY (msg_chat_jid) REFERENCES di_chats(chat_jid) ON DELETE CASCADE
);
-- Indexes for performance optimization
CREATE INDEX IF NOT EXISTS idx_chat_jid ON di_chats(chat_jid);
CREATE INDEX IF NOT EXISTS idx_chat_last_message_time ON di_chats(chat_last_message_time);
CREATE INDEX IF NOT EXISTS idx_chat_dt_created ON di_chats(chat_dt_created);
CREATE INDEX IF NOT EXISTS idx_chat_dt_modified ON di_chats(chat_dt_modified);

CREATE INDEX IF NOT EXISTS idx_msg_whatsapp_id ON ft_messages(msg_whatsapp_id);
CREATE INDEX IF NOT EXISTS idx_msg_chat_timestamp ON ft_messages(msg_chat_jid, msg_timestamp);
CREATE INDEX IF NOT EXISTS idx_msg_timestamp ON ft_messages(msg_timestamp);
CREATE INDEX IF NOT EXISTS idx_msg_sender ON ft_messages(msg_sender);
CREATE INDEX IF NOT EXISTS idx_msg_is_from_me ON ft_messages(msg_is_from_me);
CREATE INDEX IF NOT EXISTS idx_msg_media_type ON ft_messages(msg_media_type);
CREATE INDEX IF NOT EXISTS idx_msg_dt_created ON ft_messages(msg_dt_created);
CREATE INDEX IF NOT EXISTS idx_msg_dt_modified ON ft_messages(msg_dt_modified);
CREATE INDEX IF NOT EXISTS idx_msg_dt_modified ON ft_messages(msg_dt_modified);
