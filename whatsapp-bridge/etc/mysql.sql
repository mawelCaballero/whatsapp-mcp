-- WhatsApp Bridge MySQL Database Schema
-- This schema defines the database structure for storing WhatsApp chats and messages
-- Converted from SQLite to MySQL for improved performance

-- NOTE: Tables will only be created if they don't exist
-- Data is preserved between restarts

-- Chats table: stores information about conversations
CREATE TABLE IF NOT EXISTS di_chats (
    chat_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    chat_jid VARCHAR(255) NOT NULL UNIQUE,
    chat_name VARCHAR(500),
    chat_last_message_time TIMESTAMP NULL,
    chat_dt_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    chat_dt_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_chat_jid (chat_jid),
    INDEX idx_chat_last_message_time (chat_last_message_time),
    INDEX idx_chat_dt_created (chat_dt_created),
    INDEX idx_chat_dt_modified (chat_dt_modified)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Messages table: stores individual messages
CREATE TABLE IF NOT EXISTS ft_messages (
    msg_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    msg_whatsapp_id VARCHAR(255) NOT NULL,
    msg_chat_jid VARCHAR(255) NOT NULL,
    msg_sender VARCHAR(255),
    msg_content TEXT,
    msg_timestamp TIMESTAMP NOT NULL,
    msg_is_from_me BOOLEAN DEFAULT 0,
    msg_media_type VARCHAR(50),
    msg_filename VARCHAR(500),
    msg_url TEXT,
    msg_media_key BLOB,
    msg_file_sha256 BLOB,
    msg_file_enc_sha256 BLOB,
    msg_file_length BIGINT,
    msg_dt_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    msg_dt_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY unique_whatsapp_msg (msg_whatsapp_id, msg_chat_jid),
    FOREIGN KEY (msg_chat_jid) REFERENCES di_chats(chat_jid) ON DELETE CASCADE,
    INDEX idx_msg_chat_timestamp (msg_chat_jid, msg_timestamp),
    INDEX idx_msg_timestamp (msg_timestamp),
    INDEX idx_msg_sender (msg_sender),
    INDEX idx_msg_is_from_me (msg_is_from_me),
    INDEX idx_msg_media_type (msg_media_type),
    INDEX idx_msg_dt_created (msg_dt_created),
    INDEX idx_msg_dt_modified (msg_dt_modified)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

